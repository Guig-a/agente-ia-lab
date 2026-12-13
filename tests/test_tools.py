import pytest

from core.config import Settings
from core.events import EventLog
from core.llm import LlmBudget
from squads.spec.graph import run_spec_graph
from squads.spec.schemas import Analise, Entrevista, Estimativa, Modulo, Revisao
from squads.spec.tools import (
    CATALOGO,
    ToolArgumentError,
    ToolDenied,
    carregar_faixas,
    executar_ferramenta,
    faixa_para_modulo,
)
from tests.test_spec_graph import _analise, _entrevista_pronta, _settings


def test_only_the_estimator_can_read_the_table() -> None:
    with pytest.raises(ToolDenied):
        executar_ferramenta(
            "analista",
            "consultar_tabela_de_estimativas",
            {"modulo": "Pedidos"},
            _settings(),
            EventLog(),
        )


def test_invalid_module_name_is_rejected_before_the_table() -> None:
    events = EventLog()
    with pytest.raises(ToolArgumentError, match="Argumento inválido"):
        executar_ferramenta(
            "estimador",
            "consultar_tabela_de_estimativas",
            {"modulo": " "},
            _settings(),
            events,
        )
    assert events.tools[0].ok is False
    assert events.tools[0].name == "consultar_tabela_de_estimativas"


def test_known_module_uses_the_middle_of_the_range() -> None:
    faixa = faixa_para_modulo("Pedidos", list(CATALOGO))
    assert faixa is not None
    assert faixa.chave == "pedido"
    events = EventLog()
    encontrada = executar_ferramenta(
        "estimador",
        "consultar_tabela_de_estimativas",
        {"modulo": "Pedidos"},
        _settings(),
        events,
    )
    assert encontrada is not None
    assert encontrada.dias == 8.5
    assert events.tools[0].ok is True
    assert events.tools[0].arguments == {"modulo": "Pedidos"}


def test_unknown_module_stays_without_a_range() -> None:
    events = EventLog()
    encontrada = executar_ferramenta(
        "estimador",
        "consultar_tabela_de_estimativas",
        {"modulo": "Foguetes"},
        _settings(),
        events,
    )
    assert encontrada is None
    assert "Sem faixa" in events.tools[0].result


def test_estimator_replaces_invented_days_with_the_table(monkeypatch) -> None:
    def fake_complete(settings, *, system, user, schema, budget, max_tokens=None):
        budget.consume()
        if schema is Entrevista:
            return _entrevista_pronta()
        if schema is Analise:
            return _analise()
        if schema is Revisao:
            return Revisao(aprovado=True, problemas=[])
        assert schema is Estimativa
        return Estimativa(
            modulos=[
                Modulo(nome="Pedidos", descricao="Criação de um pedido.", estimativa_dias=40),
                Modulo(nome="Foguetes", descricao="Fora da tabela.", estimativa_dias=9),
            ]
        )

    monkeypatch.setattr("squads.spec.nodes.complete_structured", fake_complete)
    spec, events, state = run_spec_graph(_settings(), "Quero um app.", LlmBudget(4))

    assert spec.modulos[0].estimativa_dias == 8.5
    assert spec.modulos[1].estimativa_dias == 0
    assert state["estimate"]["total_dias"] == 8.5
    assert [tool.arguments["modulo"] for tool in events.tools] == ["Pedidos", "Foguetes"]


def test_table_is_readable_from_postgres() -> None:
    try:
        linhas = carregar_faixas(Settings())
    except Exception as error:
        pytest.skip(f"Postgres indisponivel: {error}")
    assert any(linha.chave == "pedido" and linha.minimo == 5 and linha.maximo == 12 for linha in linhas)
