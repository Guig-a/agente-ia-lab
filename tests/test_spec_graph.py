from core.config import Settings
from core.events import EventLog
from core.llm import LlmBudget
from squads.spec.graph import build_spec_graph, run_spec_graph
from squads.spec.schemas import Analise, Estimativa, HistoriaUsuario, Modulo, Requisito


def test_pipeline_goes_from_analista_to_estimador() -> None:
    settings = Settings(
        llm_provider="anthropic",
        llm_api_key="chave-de-teste",
        llm_model="claude-haiku-5-5",
    )
    graph = build_spec_graph(settings, LlmBudget(4), EventLog())
    edges = {(edge.source, edge.target) for edge in graph.get_graph().edges}

    assert ("__start__", "analista") in edges
    assert ("analista", "estimador") in edges
    assert ("estimador", "__end__") in edges


def test_estimador_receives_the_analista_requirements_from_shared_state(monkeypatch) -> None:
    def fake_complete(settings, *, system, user, schema, budget, max_tokens=None):
        budget.consume()
        budget.add_usage(11, 7)
        if schema is Analise:
            return Analise(
                resumo="App de entregas ainda vago.",
                premissas=["Plataforma indefinida."],
                requisitos_funcionais=[
                    Requisito(identificador="RF-01", descricao="Criar um pedido.")
                ],
                requisitos_nao_funcionais=[],
                historias_de_usuario=[
                    HistoriaUsuario(
                        papel="cliente",
                        objetivo="pedir uma entrega",
                        motivo="não se deslocar",
                    )
                ],
                riscos=["Escopo indefinido."],
                perguntas_em_aberto=["Qual plataforma?"],
            )
        assert schema is Estimativa
        assert "RF-01" in user
        return Estimativa(
            modulos=[
                Modulo(
                    nome="Pedidos",
                    descricao="Criação de um pedido.",
                    estimativa_dias=0,
                )
            ]
        )

    monkeypatch.setattr("squads.spec.nodes.complete_structured", fake_complete)
    settings = Settings(
        llm_provider="anthropic",
        llm_api_key="chave-de-teste",
        llm_model="claude-haiku-5-5",
    )

    spec, events, state = run_spec_graph(settings, "Quero um app de entregas.", LlmBudget(4))

    assert spec.requisitos_funcionais[0].identificador == "RF-01"
    assert spec.modulos[0].estimativa_dias == 0
    assert state["requirements"][0]["identificador"] == "RF-01"
    assert state["estimate"]["total_dias"] == 0
    assert state["llm_calls"] == 2
    assert [event.node for event in events.events] == ["analista", "estimador"]
    assert events.events[0].llm_calls == 1
    assert events.events[0].input_tokens == 11
    assert events.events[1].output_tokens == 7
