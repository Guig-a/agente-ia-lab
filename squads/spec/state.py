import operator
from typing import Annotated, TypedDict

from squads.spec.schemas import Especificacao


class SpecState(TypedDict):
    briefing: str
    resumo: str
    premissas: list[str]
    requirements: list[dict[str, str]]
    requisitos_nao_funcionais: list[dict[str, str]]
    historias_de_usuario: list[dict[str, str]]
    riscos: list[str]
    perguntas_em_aberto: list[str]
    modules: list[dict[str, str | float]]
    estimate: dict[str, float]
    llm_calls: int
    review_round: int
    analise_versao: int
    revisao_versao: int
    aprovado: bool
    problemas: list[dict[str, str]]
    ressalvas: list[str]
    perguntas: list[dict[str, str | bool]]
    respostas: list[str]
    pular_pausa: bool
    destino: str
    justificativa: str
    supervisor_steps: int
    ultimo_destino: str
    assinatura: str
    repeticoes_iguais: int
    events: Annotated[list[dict[str, object]], operator.add]


def initial_state(briefing: str) -> SpecState:
    return {
        "briefing": briefing,
        "resumo": "",
        "premissas": [],
        "requirements": [],
        "requisitos_nao_funcionais": [],
        "historias_de_usuario": [],
        "riscos": [],
        "perguntas_em_aberto": [],
        "modules": [],
        "estimate": {},
        "llm_calls": 0,
        "review_round": 0,
        "analise_versao": 0,
        "revisao_versao": 0,
        "aprovado": False,
        "problemas": [],
        "ressalvas": [],
        "perguntas": [],
        "respostas": [],
        "pular_pausa": False,
        "destino": "",
        "justificativa": "",
        "supervisor_steps": 0,
        "ultimo_destino": "",
        "assinatura": "",
        "repeticoes_iguais": 0,
        "events": [],
    }


def especificacao_from_state(state: SpecState) -> Especificacao:
    return Especificacao.model_validate(
        {
            "resumo": state["resumo"],
            "premissas": state["premissas"],
            "requisitos_funcionais": state["requirements"],
            "requisitos_nao_funcionais": state["requisitos_nao_funcionais"],
            "historias_de_usuario": state["historias_de_usuario"],
            "modulos": state["modules"],
            "riscos": state["riscos"],
            "perguntas_em_aberto": state["perguntas_em_aberto"],
        }
    )
