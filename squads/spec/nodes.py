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
    analista_revisao_user_prompt,
    analista_user_prompt,
    entrevistador_user_prompt,
    estimador_user_prompt,
    revisor_user_prompt,
)
from squads.spec.schemas import Analise, Entrevista, Estimativa, Respostas, Revisao
from squads.spec.state import SpecState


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
        )
    else:
        user = analista_user_prompt(state["briefing"], state["respostas"])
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
    total_dias = sum(item.estimativa_dias for item in estimativa.modulos)
    event = _take_event(
        events,
        budget,
        node="estimador",
        started=started,
        calls_before=calls_before,
        input_before=input_before,
        output_before=output_before,
        detail=f"{len(estimativa.modulos)} módulos, {total_dias:g} dias.",
    )
    return {
        "modules": [item.model_dump() for item in estimativa.modulos],
        "estimate": {"total_dias": total_dias},
        "events": [event],
        "llm_calls": _calls_after(state, budget, calls_before),
    }
