import json
import sys
from typing import Literal

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from core.config import Settings, get_settings
from core.events import EventLog
from core.limits import limits_from_settings
from core.llm import LlmBudget
from squads.spec.baseline import load_case
from squads.spec.nodes import run_analista, run_estimador, run_revisor
from squads.spec.schemas import Especificacao
from squads.spec.state import SpecState, especificacao_from_state, initial_state


def build_spec_graph(
    settings: Settings,
    budget: LlmBudget,
    events: EventLog,
) -> CompiledStateGraph[SpecState]:
    def analista(state: SpecState) -> dict[str, object]:
        return run_analista(state, settings, budget, events)

    def revisor(state: SpecState) -> dict[str, object]:
        return run_revisor(state, settings, budget, events)

    def estimador(state: SpecState) -> dict[str, object]:
        return run_estimador(state, settings, budget, events)

    def route_after_review(state: SpecState) -> Literal["analista", "estimador"]:
        if state["aprovado"] or state["review_round"] >= settings.max_review_rounds:
            return "estimador"
        return "analista"

    graph = StateGraph(SpecState)
    graph.add_node("analista", analista)
    graph.add_node("revisor", revisor)
    graph.add_node("estimador", estimador)
    graph.add_edge(START, "analista")
    graph.add_edge("analista", "revisor")
    graph.add_conditional_edges(
        "revisor",
        route_after_review,
        {"analista": "analista", "estimador": "estimador"},
    )
    graph.add_edge("estimador", END)
    return graph.compile()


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
    spec, events, state = run_spec_graph(get_settings(), case.briefing)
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
