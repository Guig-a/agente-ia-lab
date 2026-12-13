import unicodedata

from pydantic import BaseModel

from squads.spec.baseline import BriefingCase
from squads.spec.schemas import Especificacao


def _normalizar(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto)
    base = "".join(char for char in sem_acento if not unicodedata.combining(char))
    return " ".join(base.lower().split())


def cobre_texto(texto: str, item: str) -> bool:
    return _normalizar(item) in _normalizar(texto)


class Medida(BaseModel):
    arquitetura: str
    caso: str
    repeticao: int
    status: str
    schema_valido: bool
    checklist_total: int
    checklist_cobertos: int
    lacunas_total: int
    lacunas_cobertas: int
    proibidos_encontrados: list[str]
    llm_calls: int
    input_tokens: int | None
    output_tokens: int | None
    duracao_segundos: float
    detalhe: str


def medir(
    caso: BriefingCase,
    *,
    arquitetura: str,
    repeticao: int,
    spec: Especificacao | None,
    perguntas: list[str],
    llm_calls: int,
    input_tokens: int | None,
    output_tokens: int | None,
    duracao_segundos: float,
    status: str,
    detalhe: str = "",
) -> Medida:
    documento = "" if spec is None else spec.model_dump_json()
    cobertos = [item for item in caso.checklist if cobre_texto(documento, item)]
    lacunas = [item for item in caso.lacunas if any(cobre_texto(pergunta, item) for pergunta in perguntas)]
    proibidos = [item for item in caso.proibidos if cobre_texto(documento, item)]
    return Medida(
        arquitetura=arquitetura,
        caso=caso.id,
        repeticao=repeticao,
        status=status,
        schema_valido=spec is not None and status == "concluido",
        checklist_total=len(caso.checklist),
        checklist_cobertos=len(cobertos),
        lacunas_total=len(caso.lacunas),
        lacunas_cobertas=len(lacunas),
        proibidos_encontrados=proibidos,
        llm_calls=llm_calls,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        duracao_segundos=duracao_segundos,
        detalhe=detalhe,
    )
