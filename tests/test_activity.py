from langgraph.checkpoint.memory import InMemorySaver

from squads.spec.runs import iter_start_events
from squads.spec.schemas import Entrevista, Pergunta
from tests.test_spec_graph import _settings


def test_stream_shows_the_interviewer_before_the_model_returns(monkeypatch) -> None:
    seen: list[str] = []

    def fake_complete(settings, *, system, user, schema, budget, max_tokens=None):
        seen.append("llm")
        budget.consume()
        budget.add_usage(1, 1)
        assert schema is Entrevista
        return Entrevista(
            suficiente=False,
            perguntas=[Pergunta(texto="Em qual bairro?", bloqueante=True)],
        )

    monkeypatch.setattr("squads.spec.nodes.complete_structured", fake_complete)
    events = iter_start_events(_settings(), InMemorySaver(), "Quero um app.")

    started = next(events)
    assert started["kind"] == "start"
    assert started["node"] == "entrevistador"
    assert seen == []

    finished = next(events)
    assert finished["kind"] == "finish"
    assert finished["node"] == "entrevistador"
    assert finished["detail"] == "1 pergunta, 1 bloqueante."
    assert seen == ["llm"]

    done = next(events)
    assert done["kind"] == "done"
    assert done["view"]["status"] == "aguardando_respostas"
    assert done["view"]["events"][0]["node"] == "entrevistador"
