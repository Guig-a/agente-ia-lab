import sys

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from core.config import Settings, get_settings
from core.events import EventLog
from core.limits import limits_from_settings
from core.llm import LlmBudget
from squads.spec.baseline import load_case
from squads.spec.nodes import run_analista, run_estimador
from squads.spec.schemas import Especificacao
from squads.spec.state import SpecState, especificacao_from_state, initial_state


def build_spec_graph(
    settings: Settings,
    budget: LlmBudget,
    events: EventLog,
) -> CompiledStateGraph[SpecState]:
    def analista(state: SpecState) -> dict[str, object]:
        return run_analista(state, settings, budget, events)

    def estimador(state: SpecState) -> dict[str, object]:
        return run_estimador(state, settings, budget, events)

    graph = StateGraph(SpecState)
    graph.add_node("analista", analista)
    graph.add_node("estimador", estimador)
    graph.add_edge(START, "analista")
    graph.add_edge("analista", "estimador")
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
    print(spec.model_dump_json(indent=2))
    for event in events.events:
        print(
            f"{event.node}: chamadas={event.llm_calls} "
            f"entrada={event.input_tokens} saida={event.output_tokens} "
            f"duracao={event.duration_seconds:.1f}s"
        )
    print(f"llm_calls={state['llm_calls']} total_dias={state['estimate'].get('total_dias')}")


if __name__ == "__main__":
    main()
