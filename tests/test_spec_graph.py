from core.config import Settings
from core.events import EventLog
from core.llm import LlmBudget
from squads.spec.graph import build_spec_graph, run_spec_graph
from squads.spec.schemas import (
    Analise,
    Entrevista,
    Estimativa,
    HistoriaUsuario,
    Modulo,
    Problema,
    Requisito,
    Revisao,
)


def _settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "llm_provider": "anthropic",
        "llm_api_key": "chave-de-teste",
        "llm_model": "claude-haiku-5-5",
        "max_review_rounds": 2,
    }
    values.update(overrides)
    return Settings(**values)


def _analise() -> Analise:
    return Analise(
        resumo="App de entregas ainda vago.",
        premissas=["Plataforma indefinida."],
        requisitos_funcionais=[Requisito(identificador="RF-01", descricao="Criar um pedido.")],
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


def _entrevista_pronta() -> Entrevista:
    return Entrevista(suficiente=True, perguntas=[])


def test_review_can_return_to_analista_or_continue_to_estimador() -> None:
    graph = build_spec_graph(_settings(), LlmBudget(4), EventLog())
    edges = {(edge.source, edge.target) for edge in graph.get_graph().edges}

    assert ("__start__", "entrevistador") in edges
    assert ("entrevistador", "aguardar") in edges
    assert ("entrevistador", "analista") in edges
    assert ("aguardar", "analista") in edges
    assert ("analista", "revisor") in edges
    assert ("revisor", "analista") in edges
    assert ("revisor", "estimador") in edges
    assert ("estimador", "__end__") in edges


def test_estimador_receives_the_analista_requirements_from_shared_state(monkeypatch) -> None:
    def fake_complete(settings, *, system, user, schema, budget, max_tokens=None):
        budget.consume()
        budget.add_usage(11, 7)
        if schema is Entrevista:
            return _entrevista_pronta()
        if schema is Analise:
            return _analise()
        if schema is Revisao:
            return Revisao(aprovado=True, problemas=[])
        assert schema is Estimativa
        assert "RF-01" in user
        return Estimativa(
            modulos=[
                Modulo(nome="Pedidos", descricao="Criação de um pedido.", estimativa_dias=0)
            ]
        )

    monkeypatch.setattr("squads.spec.nodes.complete_structured", fake_complete)

    spec, events, state = run_spec_graph(_settings(), "Quero um app de entregas.", LlmBudget(4))

    assert spec.requisitos_funcionais[0].identificador == "RF-01"
    assert spec.modulos[0].estimativa_dias == 8.5
    assert state["requirements"][0]["identificador"] == "RF-01"
    assert state["estimate"]["total_dias"] == 8.5
    assert state["llm_calls"] == 4
    assert state["ressalvas"] == []
    assert [event.node for event in events.events] == [
        "entrevistador",
        "analista",
        "revisor",
        "estimador",
    ]
    assert events.events[0].llm_calls == 1
    assert events.events[0].input_tokens == 11
    assert events.events[3].output_tokens == 7


def test_strict_reviewer_stops_at_the_round_ceiling_and_keeps_reservations(monkeypatch) -> None:
    analyst_prompts: list[str] = []

    def fake_complete(settings, *, system, user, schema, budget, max_tokens=None):
        budget.consume()
        budget.add_usage(3, 2)
        if schema is Entrevista:
            return _entrevista_pronta()
        if schema is Analise:
            analyst_prompts.append(user)
            return _analise()
        if schema is Revisao:
            return Revisao(
                aprovado=False,
                problemas=[
                    Problema(
                        tipo="contradicao",
                        descricao="O pedido exige conta e também dispensa conta.",
                        correcao="Escolha uma regra de cadastro e mova a outra para perguntas em aberto.",
                    )
                ],
            )
        return Estimativa(
            modulos=[Modulo(nome="Pedidos", descricao="Criação de um pedido.", estimativa_dias=0)]
        )

    monkeypatch.setattr("squads.spec.nodes.complete_structured", fake_complete)

    spec, events, state = run_spec_graph(
        _settings(max_review_rounds=2),
        "Quero um app de entregas.",
        LlmBudget(8),
    )

    assert spec.requisitos_funcionais[0].identificador == "RF-01"
    assert [event.node for event in events.events] == [
        "entrevistador",
        "analista",
        "revisor",
        "analista",
        "revisor",
        "estimador",
    ]
    assert state["review_round"] == 2
    assert state["aprovado"] is False
    assert state["llm_calls"] == 6
    assert state["ressalvas"] == [
        "contradicao: O pedido exige conta e também dispensa conta."
    ]
    assert "Escolha uma regra de cadastro" in analyst_prompts[1]
    assert "<revisao>" in analyst_prompts[1]
