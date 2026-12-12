import json
import sys
from typing import Literal

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from core.config import Settings, get_settings
from core.events import EventLog
from core.limits import limits_from_settings
from core.llm import LlmBudget
from squads.spec.baseline import load_case
from squads.spec.nodes import (
    run_aguardar,
    run_analista,
    run_entrevistador,
    run_estimador,
    run_revisor,
    run_supervisor,
)
from squads.spec.schemas import Especificacao
from squads.spec.state import SpecState, especificacao_from_state, initial_state


def route_supervisor(
    state: SpecState,
) -> Literal["entrevistador", "analista", "estimador", "revisor", "finalizar"]:
    destino = state["destino"]
    if destino == "entrevistador":
        return "entrevistador"
    if destino == "analista":
        return "analista"
    if destino == "estimador":
        return "estimador"
    if destino == "revisor":
        return "revisor"
    return "finalizar"


def _bind_workers(
    settings: Settings,
    budget: LlmBudget,
    events: EventLog,
) -> dict[str, object]:
    def entrevistador(state: SpecState) -> dict[str, object]:
        return run_entrevistador(state, settings, budget, events)

    def aguardar(state: SpecState) -> dict[str, object]:
        return run_aguardar(state)

    def analista(state: SpecState) -> dict[str, object]:
        return run_analista(state, settings, budget, events)

    def revisor(state: SpecState) -> dict[str, object]:
        return run_revisor(state, settings, budget, events)

    def estimador(state: SpecState) -> dict[str, object]:
        return run_estimador(state, settings, budget, events)

    return {
        "entrevistador": entrevistador,
        "aguardar": aguardar,
        "analista": analista,
        "revisor": revisor,
        "estimador": estimador,
    }


def build_spec_graph(
    settings: Settings,
    budget: LlmBudget,
    events: EventLog,
    checkpointer: object | None = None,
) -> CompiledStateGraph[SpecState]:
    workers = _bind_workers(settings, budget, events)

    def route_after_interview(state: SpecState) -> Literal["aguardar", "analista"]:
        if state["pular_pausa"]:
            return "analista"
        return "aguardar"

    def route_after_review(state: SpecState) -> Literal["analista", "estimador"]:
        if state["aprovado"] or state["review_round"] >= settings.max_review_rounds:
            return "estimador"
        return "analista"

    graph = StateGraph(SpecState)
    graph.add_node("entrevistador", workers["entrevistador"])
    graph.add_node("aguardar", workers["aguardar"])
    graph.add_node("analista", workers["analista"])
    graph.add_node("revisor", workers["revisor"])
    graph.add_node("estimador", workers["estimador"])
    graph.add_edge(START, "entrevistador")
    graph.add_conditional_edges(
        "entrevistador",
        route_after_interview,
        {"aguardar": "aguardar", "analista": "analista"},
    )
    graph.add_edge("aguardar", "analista")
    graph.add_edge("analista", "revisor")
    graph.add_conditional_edges(
        "revisor",
        route_after_review,
        {"analista": "analista", "estimador": "estimador"},
    )
    graph.add_edge("estimador", END)
    if checkpointer is None:
        return graph.compile()
    return graph.compile(checkpointer=checkpointer)


def build_supervisor_graph(
    settings: Settings,
    budget: LlmBudget,
    events: EventLog,
    checkpointer: object | None = None,
) -> CompiledStateGraph[SpecState]:
    workers = _bind_workers(settings, budget, events)

    def supervisor(state: SpecState) -> dict[str, object]:
        return run_supervisor(state, settings, budget, events)

    def route_after_interview(state: SpecState) -> Literal["aguardar", "supervisor"]:
        if state["pular_pausa"]:
            return "supervisor"
        return "aguardar"

    graph = StateGraph(SpecState)
    graph.add_node("supervisor", supervisor)
    graph.add_node("entrevistador", workers["entrevistador"])
    graph.add_node("aguardar", workers["aguardar"])
    graph.add_node("analista", workers["analista"])
    graph.add_node("revisor", workers["revisor"])
    graph.add_node("estimador", workers["estimador"])
    graph.add_edge(START, "supervisor")
    graph.add_conditional_edges(
        "supervisor",
        route_supervisor,
        {
            "entrevistador": "entrevistador",
            "analista": "analista",
            "estimador": "estimador",
            "revisor": "revisor",
            "finalizar": END,
        },
    )
    graph.add_conditional_edges(
        "entrevistador",
        route_after_interview,
        {"aguardar": "aguardar", "supervisor": "supervisor"},
    )
    graph.add_edge("aguardar", "supervisor")
    graph.add_edge("analista", "supervisor")
    graph.add_edge("revisor", "supervisor")
    graph.add_edge("estimador", "supervisor")
    if checkpointer is None:
        return graph.compile()
    return graph.compile(checkpointer=checkpointer)


def run_spec_graph(
    settings: Settings,
    briefing: str,
    budget: LlmBudget | None = None,
) -> tuple[Especificacao, EventLog, SpecState]:
    limits = limits_from_settings(settings)
    active_budget = budget or LlmBudget(limits.max_llm_calls_per_run)
    events = EventLog()
    graph = build_spec_graph(settings, active_budget, events)
    state = graph.invoke(initial_state(briefing))
    return especificacao_from_state(state), events, state


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("Uso: python -m squads.spec.graph <caminho-do-caso.json>")

    case = load_case(sys.argv[1])
    settings = get_settings()
    budget = LlmBudget(limits_from_settings(settings).max_llm_calls_per_run)
    events = EventLog()
    graph = build_spec_graph(settings, budget, events, InMemorySaver())
    state = graph.invoke(initial_state(case.briefing), {"configurable": {"thread_id": "cli"}})
    pending = state.get("__interrupt__") or ()
    if pending:
        print(
            json.dumps(
                {
                    "status": "aguardando_respostas",
                    "perguntas": pending[0].value["perguntas"],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        print("Esta pausa morre com o processo. Para retomar depois de reiniciar, use a API.")
        return
    spec = especificacao_from_state(state)
    document = spec.model_dump()
    document["ressalvas"] = state["ressalvas"]
    print(json.dumps(document, ensure_ascii=False, indent=2))
    for event in events.events:
        print(
            f"{event.node}: chamadas={event.llm_calls} "
            f"entrada={event.input_tokens} saida={event.output_tokens} "
            f"duracao={event.duration_seconds:.1f}s"
        )
    print(
        f"llm_calls={state['llm_calls']} rodadas={state['review_round']} "
        f"aprovado={state['aprovado']} total_dias={state['estimate'].get('total_dias')}"
    )


if __name__ == "__main__":
    main()
