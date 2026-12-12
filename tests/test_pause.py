import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.postgres import PostgresSaver

from core.config import Settings
from squads.spec.runs import latest_spec_run, read_spec_run, resume_spec_run, start_spec_run
from squads.spec.schemas import Analise, Decisao, Entrevista, Estimativa, Modulo, Pergunta, Revisao
from tests.test_spec_graph import _analise, _settings


def _decisao_do_pipeline(user: str) -> Decisao:
    if "entrevista: pendente" in user:
        return Decisao(destino="entrevistador", justificativa="A entrevista ainda não aconteceu.")
    if "analise: ausente" in user:
        return Decisao(destino="analista", justificativa="Ainda não há análise.")
    if "revisao: reprovada" in user:
        return Decisao(destino="analista", justificativa="A revisão pediu correção.")
    if "revisao: sem" in user:
        return Decisao(destino="revisor", justificativa="A análise ainda não foi revisada.")
    if "modulos: ausentes" in user:
        return Decisao(destino="estimador", justificativa="Ainda não há módulos.")
    return Decisao(destino="finalizar", justificativa="Análise, revisão e módulos já estão prontos.")


def _install_pause_fake(monkeypatch: pytest.MonkeyPatch, prompts: list[str]) -> None:
    def fake_complete(settings, *, system, user, schema, budget, max_tokens=None):
        budget.consume()
        budget.add_usage(1, 1)
        if schema is Decisao:
            return _decisao_do_pipeline(user)
        if schema is Entrevista:
            return Entrevista(
                suficiente=False,
                perguntas=[Pergunta(texto="Em qual bairro?", bloqueante=True)],
            )
        if schema is Analise:
            prompts.append(user)
            return _analise()
        if schema is Revisao:
            return Revisao(aprovado=True, problemas=[])
        return Estimativa(
            modulos=[
                Modulo(nome="Pedidos", descricao="Criação de um pedido.", estimativa_dias=0)
            ]
        )

    monkeypatch.setattr("squads.spec.nodes.complete_structured", fake_complete)


def test_answer_resumes_the_same_thread_and_reaches_the_analyst(monkeypatch) -> None:
    prompts: list[str] = []
    _install_pause_fake(monkeypatch, prompts)
    saver = InMemorySaver()

    started = start_spec_run(_settings(), saver, "Quero um app de entregas.")

    assert started.briefing == "Quero um app de entregas."
    assert started.status == "aguardando_respostas"
    assert started.perguntas[0]["texto"] == "Em qual bairro?"
    assert started.documento is None

    finished = resume_spec_run(_settings(), saver, started.run_id, ["Só no Centro."])

    assert finished.status == "concluido"
    assert finished.respostas == ["Só no Centro."]
    assert "Pergunta: Em qual bairro?" in prompts[0]
    assert "Resposta: Só no Centro." in prompts[0]
    assert finished.documento is not None
    assert finished.documento["requisitos_funcionais"][0]["identificador"] == "RF-01"


def test_pause_survives_a_new_postgres_connection(monkeypatch) -> None:
    prompts: list[str] = []
    _install_pause_fake(monkeypatch, prompts)
    settings = _settings()
    database_url = Settings().database_url
    try:
        first = PostgresSaver.from_conn_string(database_url)
        saver = first.__enter__()
        saver.setup()
    except Exception as error:
        pytest.skip(f"Postgres indisponivel: {error}")

    try:
        started = start_spec_run(settings, saver, "Quero um app de entregas.")
    finally:
        first.__exit__(None, None, None)

    second = PostgresSaver.from_conn_string(database_url)
    restored = second.__enter__()
    try:
        paused = read_spec_run(settings, restored, started.run_id)
        latest = latest_spec_run(settings, restored)
        assert latest is not None
        assert latest.run_id == started.run_id
        assert latest.briefing == "Quero um app de entregas."
        assert paused.status == "aguardando_respostas"
        assert paused.perguntas[0]["texto"] == "Em qual bairro?"
        finished = resume_spec_run(settings, restored, started.run_id, ["Só no Centro."])
    finally:
        second.__exit__(None, None, None)

    assert finished.status == "concluido"
    assert "Pergunta: Em qual bairro?" in prompts[0]
    assert "Resposta: Só no Centro." in prompts[0]
