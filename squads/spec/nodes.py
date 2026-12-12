import json
import time

from core.config import Settings
from core.events import EventLog
from core.llm import LlmBudget, complete_structured
from squads.spec.prompts import (
    ANALISTA_SYSTEM,
    ESTIMADOR_SYSTEM,
    REVISOR_SYSTEM,
    analista_revisao_user_prompt,
    analista_user_prompt,
    estimador_user_prompt,
    revisor_user_prompt,
)
from squads.spec.schemas import Analise, Estimativa, Revisao
from squads.spec.state import SpecState


def _token_delta(after: int | None, before: int | None) -> int | None:
    if after is None:
        return None
    return after - (before or 0)


def _record(
    events: EventLog,
    budget: LlmBudget,
    *,
    node: str,
    started: float,
    calls_before: int,
    input_before: int | None,
    output_before: int | None,
) -> None:
    events.record(
        node=node,
        duration_seconds=time.perf_counter() - started,
        llm_calls=budget.calls - calls_before,
        input_tokens=_token_delta(budget.input_tokens, input_before),
        output_tokens=_token_delta(budget.output_tokens, output_before),
    )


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
        )
    else:
        user = analista_user_prompt(state["briefing"])
    analise = complete_structured(
        settings,
        system=ANALISTA_SYSTEM,
        user=user,
        schema=Analise,
        budget=budget,
    )
    _record(
        events,
        budget,
        node="analista",
        started=started,
        calls_before=calls_before,
        input_before=input_before,
        output_before=output_before,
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
        "llm_calls": budget.calls,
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
    _record(
        events,
        budget,
        node="revisor",
        started=started,
        calls_before=calls_before,
        input_before=input_before,
        output_before=output_before,
    )
    review_round = state["review_round"] + 1
    exhausted = (not revisao.aprovado) and review_round >= settings.max_review_rounds
    return {
        "aprovado": revisao.aprovado,
        "problemas": [item.model_dump() for item in revisao.problemas],
        "review_round": review_round,
        "ressalvas": (
            [f"{item.tipo}: {item.descricao}" for item in revisao.problemas] if exhausted else []
        ),
        "llm_calls": budget.calls,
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
    _record(
        events,
        budget,
        node="estimador",
        started=started,
        calls_before=calls_before,
        input_before=input_before,
        output_before=output_before,
    )
    return {
        "modules": [item.model_dump() for item in estimativa.modulos],
        "estimate": {
            "total_dias": sum(item.estimativa_dias for item in estimativa.modulos),
        },
        "llm_calls": budget.calls,
    }
