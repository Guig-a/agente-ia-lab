from langgraph.checkpoint.memory import InMemorySaver

from squads.spec.runs import iter_start_events
from squads.spec.schemas import Decisao, Entrevista, Pergunta
from tests.test_spec_graph import _settings


def test_stream_shows_the_supervisor_before_the_model_returns(monkeypatch) -> None:
    seen: list[str] = []

    def fake_complete(settings, *, system, user, schema, budget, max_tokens=None):
        seen.append(schema.__name__)
        budget.consume()
        budget.add_usage(1, 1)
        if schema is Decisao:
            return Decisao(destino="entrevistador", justificativa="O pedido está vago.")
        assert schema is Entrevista
        return Entrevista(
            suficiente=False,
            perguntas=[Pergunta(texto="Em qual bairro?", bloqueante=True)],
        )

    monkeypatch.setattr("squads.spec.nodes.complete_structured", fake_complete)
    events = iter_start_events(_settings(), InMemorySaver(), "Quero um app.")

    started = next(events)
    assert started["kind"] == "start"
    assert started["node"] == "supervisor"
    assert seen == []

    finished = next(events)
    assert finished["kind"] == "finish"
    assert finished["node"] == "supervisor"
    assert seen == ["Decisao"]

    interviewer = next(events)
    assert interviewer["kind"] == "start"
    assert interviewer["node"] == "entrevistador"
    assert seen == ["Decisao"]

    interviewer_done = next(events)
    assert interviewer_done["kind"] == "finish"
    assert interviewer_done["detail"] == "1 pergunta, 1 bloqueante."
    assert seen == ["Decisao", "Entrevista"]

    done = next(events)
    assert done["kind"] == "done"
    assert done["view"]["status"] == "aguardando_respostas"
    assert [event["node"] for event in done["view"]["events"]] == [
        "supervisor",
        "entrevistador",
    ]
