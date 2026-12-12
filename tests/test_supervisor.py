from langgraph.graph import END

from core.events import EventLog
from core.llm import LlmBudget
from squads.spec.graph import build_supervisor_graph, route_supervisor
from squads.spec.nodes import normalizar_destino
from squads.spec.schemas import (
    Analise,
    Decisao,
    Entrevista,
    Estimativa,
    Modulo,
    Problema,
    Revisao,
)
from squads.spec.state import initial_state
from tests.test_pause import _decisao_do_pipeline
from tests.test_spec_graph import _analise, _settings


def test_unknown_destination_finishes_instead_of_running_a_node() -> None:
    assert normalizar_destino("internet") == ("finalizar", "Destino fora da lista: internet.")
    state = initial_state("Quero um app.")
    state["destino"] = "internet"
    assert route_supervisor(state) == "finalizar"


def test_supervisor_edges_replace_the_fixed_order() -> None:
    graph = build_supervisor_graph(_settings(), LlmBudget(4), EventLog())
    edges = {(edge.source, edge.target) for edge in graph.get_graph().edges}

    assert ("__start__", "supervisor") in edges
    assert ("supervisor", "entrevistador") in edges
    assert ("supervisor", "analista") in edges
    assert ("supervisor", "revisor") in edges
    assert ("supervisor", "estimador") in edges
    assert ("supervisor", END) in edges or ("supervisor", "__end__") in edges
    assert ("entrevistador", "aguardar") in edges
    assert ("entrevistador", "supervisor") in edges
    assert ("aguardar", "supervisor") in edges
    assert ("analista", "supervisor") in edges
    assert ("revisor", "supervisor") in edges
    assert ("estimador", "supervisor") in edges
    assert ("analista", "revisor") not in edges
    assert ("revisor", "estimador") not in edges


def test_step_ceiling_stops_before_another_decision(monkeypatch) -> None:
    calls: list[type] = []

    def fake_complete(settings, *, system, user, schema, budget, max_tokens=None):
        calls.append(schema)
        budget.consume()
        if schema is Decisao:
            return Decisao(destino="analista", justificativa="Segue o analista.")
        assert schema is Analise
        return _analise()

    monkeypatch.setattr("squads.spec.nodes.complete_structured", fake_complete)
    graph = build_supervisor_graph(_settings(max_supervisor_steps=1), LlmBudget(8), EventLog())
    state = graph.invoke(initial_state("Quero um app."))

    assert calls == [Decisao, Analise]
    assert state["destino"] == "finalizar"
    assert state["ressalvas"] == ["O supervisor atingiu o teto de passos."]


def test_same_agent_stops_when_the_state_does_not_change(monkeypatch) -> None:
    analyst_calls = 0

    def fake_complete(settings, *, system, user, schema, budget, max_tokens=None):
        nonlocal analyst_calls
        budget.consume()
        if schema is Decisao:
            return Decisao(destino="analista", justificativa="De novo o analista.")
        assert schema is Analise
        analyst_calls += 1
        return _analise()

    monkeypatch.setattr("squads.spec.nodes.complete_structured", fake_complete)
    graph = build_supervisor_graph(_settings(max_supervisor_steps=8), LlmBudget(20), EventLog())
    state = graph.invoke(initial_state("Quero um app."))

    assert analyst_calls == 3
    assert state["destino"] == "finalizar"
    assert state["ressalvas"] == [
        "O supervisor escolheu analista três vezes sem mudança no estado."
    ]


def test_supervisor_can_skip_the_reviewer(monkeypatch) -> None:
    script = ["analista", "estimador", "finalizar"]
    cursor = 0
    seen: list[type] = []

    def fake_complete(settings, *, system, user, schema, budget, max_tokens=None):
        nonlocal cursor
        seen.append(schema)
        budget.consume()
        if schema is Decisao:
            destino = script[cursor]
            cursor += 1
            return Decisao(destino=destino, justificativa=f"Escolhe {destino}.")
        if schema is Analise:
            return _analise()
        assert schema is Estimativa
        return Estimativa(
            modulos=[Modulo(nome="Pedidos", descricao="Criação de um pedido.", estimativa_dias=0)]
        )

    monkeypatch.setattr("squads.spec.nodes.complete_structured", fake_complete)
    events = EventLog()
    graph = build_supervisor_graph(_settings(), LlmBudget(8), events)
    state = graph.invoke(initial_state("Quero um app."))

    assert seen == [Decisao, Analise, Decisao, Estimativa, Decisao]
    assert [event.node for event in events.events] == [
        "supervisor",
        "analista",
        "supervisor",
        "estimador",
        "supervisor",
    ]
    assert state["modules"][0]["nome"] == "Pedidos"
    assert state["review_round"] == 0


def test_rewritten_analysis_goes_back_to_the_reviewer(monkeypatch) -> None:
    def fake_complete(settings, *, system, user, schema, budget, max_tokens=None):
        budget.consume()
        if schema is Decisao:
            return _decisao_do_pipeline(user)
        if schema is Entrevista:
            return Entrevista(suficiente=True, perguntas=[])
        if schema is Analise:
            return _analise()
        if schema is Revisao:
            return Revisao(
                aprovado=False,
                problemas=[
                    Problema(
                        tipo="lacuna",
                        descricao="Falta a plataforma.",
                        correcao="Registre a plataforma em perguntas em aberto.",
                    )
                ],
            )
        assert schema is Estimativa
        return Estimativa(
            modulos=[Modulo(nome="Pedidos", descricao="Criação de um pedido.", estimativa_dias=0)]
        )

    monkeypatch.setattr("squads.spec.nodes.complete_structured", fake_complete)
    events = EventLog()
    graph = build_supervisor_graph(_settings(max_review_rounds=2), LlmBudget(20), events)
    state = graph.invoke(initial_state("Quero um app."))

    assert [event.node for event in events.events] == [
        "supervisor",
        "entrevistador",
        "supervisor",
        "analista",
        "supervisor",
        "revisor",
        "supervisor",
        "analista",
        "supervisor",
        "revisor",
        "supervisor",
        "estimador",
        "supervisor",
    ]
    assert state["analise_versao"] == 2
    assert state["revisao_versao"] == 2
    assert state["destino"] == "finalizar"
    assert state["modules"][0]["nome"] == "Pedidos"
