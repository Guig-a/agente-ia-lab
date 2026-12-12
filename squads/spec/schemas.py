from typing import Literal

from pydantic import BaseModel, Field


class Requisito(BaseModel):
    identificador: str = Field(description="Código curto, como RF-01 ou RNF-01.")
    descricao: str


class HistoriaUsuario(BaseModel):
    papel: str
    objetivo: str
    motivo: str


class Modulo(BaseModel):
    nome: str
    descricao: str
    estimativa_dias: float = Field(ge=0, description="Esforço do módulo em dias.")


class Analise(BaseModel):
    resumo: str
    premissas: list[str]
    requisitos_funcionais: list[Requisito]
    requisitos_nao_funcionais: list[Requisito]
    historias_de_usuario: list[HistoriaUsuario]
    riscos: list[str]
    perguntas_em_aberto: list[str]


class Pergunta(BaseModel):
    texto: str
    bloqueante: bool


class Entrevista(BaseModel):
    suficiente: bool
    perguntas: list[Pergunta]


class Respostas(BaseModel):
    itens: list[str]


class Problema(BaseModel):
    tipo: Literal["contradicao", "lacuna", "item_vago"]
    descricao: str
    correcao: str


class Revisao(BaseModel):
    aprovado: bool
    problemas: list[Problema]


class Estimativa(BaseModel):
    modulos: list[Modulo]


class Decisao(BaseModel):
    destino: Literal["entrevistador", "analista", "estimador", "revisor", "finalizar"]
    justificativa: str


class Especificacao(BaseModel):
    resumo: str
    premissas: list[str]
    requisitos_funcionais: list[Requisito]
    requisitos_nao_funcionais: list[Requisito]
    historias_de_usuario: list[HistoriaUsuario]
    modulos: list[Modulo]
    riscos: list[str]
    perguntas_em_aberto: list[str]
