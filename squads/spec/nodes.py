import json
import time

from langgraph.types import interrupt

from core.config import Settings
from core.events import EventLog
from core.llm import LlmBudget, complete_structured
from squads.spec.prompts import (
    ANALISTA_SYSTEM,
    ENTREVISTADOR_SYSTEM,
    ESTIMADOR_SYSTEM,
    REVISOR_SYSTEM,
    SUPERVISOR_SYSTEM,
    analista_revisao_user_prompt,
    analista_user_prompt,
    entrevistador_user_prompt,
    estimador_user_prompt,
    revisor_user_prompt,
    supervisor_user_prompt,
)
from squads.spec.schemas import Analise, Decisao, Entrevista, Estimativa, Respostas, Revisao
from squads.spec.state import SpecState
from squads.spec.tools import ToolArgumentError, executar_ferramenta


def _token_delta(after: int | None, before: int | None) -> int | None:
    if after is None:
        return None
    return after - (before or 0)


def _clip(text: str, limit: int = 180) -> str:
    cleaned = " ".join(text.split())
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: limit - 1].rstrip() + "…"


def _take_event(
    events: EventLog,
    budget: LlmBudget,
    *,
    node: str,
    started: float,
    calls_before: int,
    input_before: int | None,
    output_before: int | None,
    detail: str,
) -> dict[str, object]:
    event = {
        "node": node,
        "duration_seconds": round(time.perf_counter() - started, 1),
        "llm_calls": budget.calls - calls_before,
        "input_tokens": _token_delta(budget.input_tokens, input_before),
        "output_tokens": _token_delta(budget.output_tokens, output_before),
        "detail": detail,
    }
    events.record(
        node=node,
        duration_seconds=float(event["duration_seconds"]),
        llm_calls=int(event["llm_calls"]),
        input_tokens=event["input_tokens"] if isinstance(event["input_tokens"], int) else None,
        output_tokens=event["output_tokens"] if isinstance(event["output_tokens"], int) else None,
    )
    return event


def _calls_after(state: SpecState, budget: LlmBudget, calls_before: int) -> int:
    return state["llm_calls"] + (budget.calls - calls_before)


def _analise_json(state: SpecState) -> str:
    return json.dumps(
        {
            "resumo": state["resumo"],
            "premissas": state["premissas"],
            "requisitos_funcionais": state["requirements"],
            "requisitos_nao_funcionais": state["requisitos_nao_funcionais"],
            "historias_de_usuario": state["historias_de_usuario"],
            "riscos": state["riscos"],
            "perguntas_em_aberto": state["perguntas_em_aberto"],
        },
        ensure_ascii=False,
    )


DESTINOS = ("entrevistador", "analista", "estimador", "revisor", "finalizar")


def normalizar_destino(valor: str) -> tuple[str, str | None]:
    if valor in DESTINOS:
        return valor, None
    return "finalizar", f"Destino fora da lista: {valor}."


def _assinatura(state: SpecState) -> str:
    payload = {
        "resumo": state["resumo"],
        "requirements": state["requirements"],
        "modules": state["modules"],
        "aprovado": state["aprovado"],
        "problemas": state["problemas"],
        "review_round": state["review_round"],
        "perguntas": state["perguntas"],
        "respostas": state["respostas"],
        "pular_pausa": state["pular_pausa"],
    }
    return json.dumps(payload, ensure_ascii=False, sort_keys=True)


def _estado_para_prompt(state: SpecState, settings: Settings) -> str:
    if state["pular_pausa"] or state["perguntas"] or state["respostas"]:
        entrevista = "feita"
    else:
        entrevista = "pendente"
    analise = "presente" if state["resumo"] else "ausente"
    if not state["resumo"] or state["analise_versao"] > state["revisao_versao"]:
        revisao = "sem"
    elif state["aprovado"]:
        revisao = "aprovada"
    elif state["review_round"] >= settings.max_review_rounds:
        revisao = "esgotada"
    else:
        revisao = "reprovada"
    modulos = "presentes" if state["modules"] else "ausentes"
    return "\n".join(
        [
            f"entrevista: {entrevista}",
            f"analise: {analise}",
            f"revisao: {revisao}",
            f"versao: {state['analise_versao']} julgada: {state['revisao_versao']}",
            f"rodada: {state['review_round']} de {settings.max_review_rounds}",
            f"modulos: {modulos}",
            f"passos: {state['supervisor_steps']} de {settings.max_supervisor_steps}",
        ]
    )


def run_supervisor(
    state: SpecState,
    settings: Settings,
    budget: LlmBudget,
    events: EventLog,
) -> dict[str, object]:
    started = time.perf_counter()
    calls_before = budget.calls
    input_before = budget.input_tokens
    output_before = budget.output_tokens

    def encerrar(detail: str, ressalva: str | None = None) -> dict[str, object]:
        event = _take_event(
            events,
            budget,
            node="supervisor",
            started=started,
            calls_before=calls_before,
            input_before=input_before,
            output_before=output_before,
            detail=detail,
        )
        update: dict[str, object] = {
            "destino": "finalizar",
            "justificativa": detail,
            "supervisor_steps": state["supervisor_steps"] + 1,
            "events": [event],
            "llm_calls": _calls_after(state, budget, calls_before),
        }
        if ressalva:
            update["ressalvas"] = [*state["ressalvas"], ressalva]
        return update

    if state["supervisor_steps"] >= settings.max_supervisor_steps:
        return encerrar(
            f"Teto de {settings.max_supervisor_steps} passos. Encerra.",
            "O supervisor atingiu o teto de passos.",
        )

    decisao = complete_structured(
        settings,
        system=SUPERVISOR_SYSTEM,
        user=supervisor_user_prompt(_estado_para_prompt(state, settings), state["briefing"]),
        schema=Decisao,
        budget=budget,
    )
    destino, erro = normalizar_destino(decisao.destino)
    if erro:
        return encerrar(erro, erro)

    assinatura = _assinatura(state)
    if destino == state["ultimo_destino"] and assinatura == state["assinatura"]:
        repeticoes = state["repeticoes_iguais"] + 1
    else:
        repeticoes = 1
    if repeticoes >= 3:
        return encerrar(
            f"{destino} repetiria sem mudar o estado. Encerra.",
            f"O supervisor escolheu {destino} três vezes sem mudança no estado.",
        )

    detail = _clip(decisao.justificativa)
    event = _take_event(
        events,
        budget,
        node="supervisor",
        started=started,
        calls_before=calls_before,
        input_before=input_before,
        output_before=output_before,
        detail=detail,
    )
    return {
        "destino": destino,
        "justificativa": decisao.justificativa,
        "supervisor_steps": state["supervisor_steps"] + 1,
        "ultimo_destino": destino,
        "assinatura": assinatura,
        "repeticoes_iguais": repeticoes,
        "events": [event],
        "llm_calls": _calls_after(state, budget, calls_before),
    }


def run_entrevistador(
    state: SpecState,
    settings: Settings,
    budget: LlmBudget,
    events: EventLog,
) -> dict[str, object]:
    started = time.perf_counter()
    calls_before = budget.calls
    input_before = budget.input_tokens
    output_before = budget.output_tokens
    entrevista = complete_structured(
        settings,
        system=ENTREVISTADOR_SYSTEM,
        user=entrevistador_user_prompt(state["briefing"]),
        schema=Entrevista,
        budget=budget,
    )
    perguntas = [item.model_dump() for item in entrevista.perguntas[:5]]
    pula = entrevista.suficiente or not perguntas
    bloqueantes = sum(1 for item in perguntas if item["bloqueante"])
    pergunta_label = "1 pergunta" if len(perguntas) == 1 else f"{len(perguntas)} perguntas"
    bloqueante_label = (
        "1 bloqueante" if bloqueantes == 1 else f"{bloqueantes} bloqueantes"
    )
    event = _take_event(
        events,
        budget,
        node="entrevistador",
        started=started,
        calls_before=calls_before,
        input_before=input_before,
        output_before=output_before,
        detail=(
            "Briefing suficiente. Segue sem pausa."
            if pula
            else f"{pergunta_label}, {bloqueante_label}."
        ),
    )
    return {
        "perguntas": perguntas,
        "pular_pausa": pula,
        "events": [event],
        "llm_calls": _calls_after(state, budget, calls_before),
    }


def run_aguardar(state: SpecState) -> dict[str, object]:
    respostas = interrupt({"perguntas": state["perguntas"]}, response_schema=Respostas)
    if isinstance(respostas, Respostas):
        itens = respostas.itens
    else:
        itens = Respostas.model_validate(respostas).itens
    return {"respostas": itens}


def run_analista(
    state: SpecState,
    settings: Settings,
    budget: LlmBudget,
    events: EventLog,
) -> dict[str, object]:
    started = time.perf_counter()
    calls_before = budget.calls
    input_before = budget.input_tokens
    output_before = budget.output_tokens
    if state["problemas"]:
        user = analista_revisao_user_prompt(
            state["briefing"],
            _analise_json(state),
            json.dumps(state["problemas"], ensure_ascii=False),
            state["respostas"],
            state["perguntas"],
        )
    else:
        user = analista_user_prompt(state["briefing"], state["respostas"], state["perguntas"])
    analise = complete_structured(
        settings,
        system=ANALISTA_SYSTEM,
        user=user,
        schema=Analise,
        budget=budget,
    )
    event = _take_event(
        events,
        budget,
        node="analista",
        started=started,
        calls_before=calls_before,
        input_before=input_before,
        output_before=output_before,
        detail=_clip(analise.resumo),
    )
    return {
        "resumo": analise.resumo,
        "premissas": analise.premissas,
        "requirements": [item.model_dump() for item in analise.requisitos_funcionais],
        "requisitos_nao_funcionais": [
            item.model_dump() for item in analise.requisitos_nao_funcionais
        ],
        "historias_de_usuario": [item.model_dump() for item in analise.historias_de_usuario],
        "riscos": analise.riscos,
        "perguntas_em_aberto": analise.perguntas_em_aberto,
        "analise_versao": state["analise_versao"] + 1,
        "events": [event],
        "llm_calls": _calls_after(state, budget, calls_before),
    }


def run_revisor(
    state: SpecState,
    settings: Settings,
    budget: LlmBudget,
    events: EventLog,
) -> dict[str, object]:
    started = time.perf_counter()
    calls_before = budget.calls
    input_before = budget.input_tokens
    output_before = budget.output_tokens
    revisao = complete_structured(
        settings,
        system=REVISOR_SYSTEM,
        user=revisor_user_prompt(state["briefing"], _analise_json(state)),
        schema=Revisao,
        budget=budget,
    )
    review_round = state["review_round"] + 1
    exhausted = (not revisao.aprovado) and review_round >= settings.max_review_rounds
    if revisao.aprovado:
        review_detail = "Aprovado. Chama o estimador."
    elif exhausted:
        review_detail = f"Reprovado. Segue com {len(revisao.problemas)} ressalvas."
    else:
        review_detail = f"Reprovado. Devolve ao analista ({len(revisao.problemas)} problemas)."
    event = _take_event(
        events,
        budget,
        node="revisor",
        started=started,
        calls_before=calls_before,
        input_before=input_before,
        output_before=output_before,
        detail=review_detail,
    )
    return {
        "aprovado": revisao.aprovado,
        "problemas": [item.model_dump() for item in revisao.problemas],
        "review_round": review_round,
        "revisao_versao": state["analise_versao"],
        "ressalvas": (
            [f"{item.tipo}: {item.descricao}" for item in revisao.problemas] if exhausted else []
        ),
        "events": [event],
        "llm_calls": _calls_after(state, budget, calls_before),
    }


def run_estimador(
    state: SpecState,
    settings: Settings,
    budget: LlmBudget,
    events: EventLog,
) -> dict[str, object]:
    started = time.perf_counter()
    calls_before = budget.calls
    input_before = budget.input_tokens
    output_before = budget.output_tokens
    estimativa = complete_structured(
        settings,
        system=ESTIMADOR_SYSTEM,
        user=estimador_user_prompt(state["briefing"], _analise_json(state)),
        schema=Estimativa,
        budget=budget,
    )
    modulos: list[dict[str, str | float]] = []
    notas: list[str] = []
    for item in estimativa.modulos:
        try:
            faixa = executar_ferramenta(
                "estimador",
                "consultar_tabela_de_estimativas",
                {"modulo": item.nome},
                settings,
                events,
            )
        except ToolArgumentError as error:
            dias = 0.0
            notas.append(f"{item.nome}: {error}")
        else:
            if faixa is None:
                dias = 0.0
                notas.append(f"{item.nome}: sem faixa")
            else:
                dias = faixa.dias
                notas.append(f"{item.nome}: {dias:g} ({faixa.minimo:g}–{faixa.maximo:g})")
        gravado = item.model_dump()
        gravado["estimativa_dias"] = dias
        modulos.append(gravado)
    total_dias = sum(float(item["estimativa_dias"]) for item in modulos)
    resumo_faixas = _clip("; ".join(notas)) if notas else "Nenhum módulo."
    event = _take_event(
        events,
        budget,
        node="estimador",
        started=started,
        calls_before=calls_before,
        input_before=input_before,
        output_before=output_before,
        detail=f"{len(modulos)} módulos, {total_dias:g} dias. {resumo_faixas}",
    )
    return {
        "modules": modulos,
        "estimate": {"total_dias": total_dias},
        "events": [event],
        "llm_calls": _calls_after(state, budget, calls_before),
    }
