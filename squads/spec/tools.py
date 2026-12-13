import unicodedata
from dataclasses import dataclass

import psycopg
from pydantic import BaseModel, Field, ValidationError

from core.config import Settings
from core.events import EventLog


class ToolArgumentError(ValueError):
    """O argumento não passou na validação. A ferramenta não chegou a rodar."""


class ToolDenied(PermissionError):
    """Este agente não tem essa ferramenta na lista permitida."""


class ConsultaEstimativa(BaseModel):
    modulo: str = Field(min_length=2, max_length=80)


@dataclass(frozen=True)
class Faixa:
    chave: str
    minimo: float
    maximo: float


@dataclass(frozen=True)
class FaixaEncontrada:
    dias: float
    minimo: float
    maximo: float
    chave: str


CATALOGO: tuple[Faixa, ...] = (
    Faixa("pedido", 5, 12),
    Faixa("pagamento", 8, 20),
    Faixa("cadastro", 2, 5),
    Faixa("autenticacao", 3, 8),
    Faixa("busca", 3, 8),
    Faixa("entrega", 5, 15),
    Faixa("notificacao", 2, 6),
    Faixa("sorteio", 3, 8),
    Faixa("estoque", 4, 10),
    Faixa("catalogo", 3, 8),
    Faixa("anuncio", 3, 8),
    Faixa("rifa", 4, 10),
)

_FERRAMENTA = "consultar_tabela_de_estimativas"


def _normalizar(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto)
    base = "".join(char for char in sem_acento if not unicodedata.combining(char))
    return "".join(char.lower() if char.isalnum() else " " for char in base)


def faixa_para_modulo(modulo: str, linhas: list[Faixa]) -> Faixa | None:
    nome = _normalizar(modulo)
    encontradas = [linha for linha in linhas if linha.chave in nome]
    if not encontradas:
        return None
    return max(encontradas, key=lambda linha: len(linha.chave))


def carregar_faixas(settings: Settings) -> list[Faixa]:
    with psycopg.connect(settings.database_url) as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS estimativa_faixa (
                    chave text PRIMARY KEY,
                    minimo_dias double precision NOT NULL,
                    maximo_dias double precision NOT NULL
                )
                """
            )
            cursor.executemany(
                """
                INSERT INTO estimativa_faixa (chave, minimo_dias, maximo_dias)
                VALUES (%s, %s, %s)
                ON CONFLICT (chave) DO UPDATE
                SET minimo_dias = EXCLUDED.minimo_dias,
                    maximo_dias = EXCLUDED.maximo_dias
                """,
                [(faixa.chave, faixa.minimo, faixa.maximo) for faixa in CATALOGO],
            )
            cursor.execute("SELECT chave, minimo_dias, maximo_dias FROM estimativa_faixa")
            rows = cursor.fetchall()
        connection.commit()
    return [Faixa(str(chave), float(minimo), float(maximo)) for chave, minimo, maximo in rows]


def executar_ferramenta(
    agente: str,
    nome: str,
    argumentos: dict[str, object],
    settings: Settings,
    events: EventLog,
) -> FaixaEncontrada | None:
    if agente != "estimador" or nome != _FERRAMENTA:
        raise ToolDenied(f"{agente} não pode chamar {nome}.")
    try:
        consulta = ConsultaEstimativa.model_validate(argumentos)
    except ValidationError as error:
        mensagem = "Argumento inválido. Informe o nome do módulo, entre 2 e 80 caracteres."
        events.record_tool(
            agent=agente,
            name=nome,
            arguments=argumentos,
            result=mensagem,
            ok=False,
        )
        raise ToolArgumentError(mensagem) from error

    faixa = faixa_para_modulo(consulta.modulo, carregar_faixas(settings))
    if faixa is None:
        texto = f"Sem faixa para {consulta.modulo}."
        events.record_tool(
            agent=agente,
            name=nome,
            arguments={"modulo": consulta.modulo},
            result=texto,
            ok=True,
        )
        return None
    dias = (faixa.minimo + faixa.maximo) / 2
    texto = f"{consulta.modulo}: {dias:g} dias, faixa {faixa.minimo:g}–{faixa.maximo:g}."
    events.record_tool(
        agent=agente,
        name=nome,
        arguments={"modulo": consulta.modulo},
        result=texto,
        ok=True,
    )
    return FaixaEncontrada(dias=dias, minimo=faixa.minimo, maximo=faixa.maximo, chave=faixa.chave)
