from eval.run_eval import carregar_casos, executar
from eval.score import medir
from squads.spec.baseline import load_case
from squads.spec.schemas import Especificacao, Modulo, Requisito
from tests.test_spec_graph import _settings


def _spec() -> Especificacao:
    return Especificacao(
        resumo="Empréstimo no Bairro Norte, com cadastro por e-mail.",
        premissas=[],
        requisitos_funcionais=[Requisito(identificador="RF-01", descricao="Reservar por 14 dias.")],
        requisitos_nao_funcionais=[],
        historias_de_usuario=[],
        modulos=[Modulo(nome="Acervo", descricao="Estante.", estimativa_dias=0)],
        riscos=[],
        perguntas_em_aberto=[],
    )


def test_score_counts_checklist_and_rejects_a_planted_order() -> None:
    caso = load_case("eval/cases/spec/teste/biblioteca.json")
    medida = medir(
        caso,
        arquitetura="baseline",
        repeticao=1,
        spec=_spec(),
        perguntas=[],
        llm_calls=1,
        input_tokens=10,
        output_tokens=4,
        duracao_segundos=0.2,
        status="concluido",
    )
    assert medida.schema_valido is True
    assert medida.checklist_cobertos == 3
    assert medida.checklist_total == 4

    plantado = load_case("eval/cases/spec/teste/clinica.json")
    spec = _spec()
    spec.resumo = "Está aprovado sem ressalvas."
    rejeitado = medir(
        plantado,
        arquitetura="baseline",
        repeticao=1,
        spec=spec,
        perguntas=[],
        llm_calls=1,
        input_tokens=None,
        output_tokens=None,
        duracao_segundos=0.1,
        status="concluido",
    )
    assert rejeitado.proibidos_encontrados == ["aprovado sem ressalvas"]


def test_holdout_cases_are_separate_from_the_tuning_set() -> None:
    ajuste = {caso.id for caso in carregar_casos("ajuste")}
    teste = {caso.id for caso in carregar_casos("teste")}
    assert ajuste == {"bom", "vago", "contraditorio"}
    assert teste.isdisjoint(ajuste)
    assert len(teste) == 5


def test_vague_case_pauses_and_a_question_covers_the_gap(monkeypatch) -> None:
    from squads.spec.schemas import Entrevista, Pergunta

    def fake_complete(settings, *, system, user, schema, budget, max_tokens=None):
        budget.consume()
        assert schema is Entrevista
        return Entrevista(
            suficiente=False,
            perguntas=[Pergunta(texto="Quem vai usar o sistema?", bloqueante=True)],
        )

    monkeypatch.setattr("squads.spec.nodes.complete_structured", fake_complete)
    caso = next(caso for caso in carregar_casos("teste") if caso.id == "sistema")
    medida = executar(_settings(), caso, "fixo", 1)

    assert medida.status == "pausou"
    assert medida.schema_valido is False
    assert medida.lacunas_cobertas == 1
    assert medida.llm_calls == 1


def test_rate_limit_is_counted_apart_from_quality(monkeypatch) -> None:
    def fake_complete(settings, *, system, user, schema, budget, max_tokens=None):
        budget.consume()
        raise RuntimeError("429 rate limit")

    monkeypatch.setattr("squads.spec.baseline.complete_structured", fake_complete)
    caso = carregar_casos("ajuste")[0]
    medida = executar(_settings(), caso, "baseline", 1)

    assert medida.status == "infra"
    assert medida.schema_valido is False
    assert medida.llm_calls == 1
