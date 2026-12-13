import argparse
import sys
import time
import uuid
from pathlib import Path

from langgraph.checkpoint.memory import InMemorySaver

from core.config import Settings, get_settings
from core.events import EventLog
from core.limits import limits_from_settings
from core.llm import LlmBudget, LlmCallLimitError, is_transient_llm_error
from eval.score import Medida, medir
from squads.spec.baseline import BriefingCase, load_case, run_baseline
from squads.spec.graph import build_spec_graph, build_supervisor_graph
from squads.spec.schemas import Especificacao
from squads.spec.state import especificacao_from_state, initial_state

CASOS = Path(__file__).resolve().parent / "cases" / "spec"
ARQUITETURAS = ("baseline", "fixo", "supervisor")


def carregar_casos(conjunto: str) -> list[BriefingCase]:
    casos = [load_case(str(path)) for path in sorted(CASOS.rglob("*.json"))]
    return [caso for caso in casos if caso.conjunto == conjunto]


def _perguntas(state: dict[str, object]) -> list[str]:
    pending = state.get("__interrupt__") or ()
    if not pending:
        return []
    primeiro = pending[0]
    valor = getattr(primeiro, "value", primeiro)
    if not isinstance(valor, dict):
        return []
    textos: list[str] = []
    for item in valor.get("perguntas") or []:
        if isinstance(item, dict):
            textos.append(str(item.get("texto") or ""))
        else:
            textos.append(str(item))
    return textos


def _invocar(
    settings: Settings,
    briefing: str,
    budget: LlmBudget,
    events: EventLog,
    builder: object,
) -> dict[str, object]:
    graph = builder(settings, budget, events, InMemorySaver())
    return graph.invoke(initial_state(briefing), {"configurable": {"thread_id": str(uuid.uuid4())}})


def executar(
    settings: Settings,
    caso: BriefingCase,
    arquitetura: str,
    repeticao: int,
) -> Medida:
    limits = limits_from_settings(settings)
    budget = LlmBudget(limits.max_llm_calls_per_run)
    events = EventLog()
    started = time.perf_counter()
    spec: Especificacao | None = None
    perguntas: list[str] = []
    status = "concluido"
    detalhe = ""
    try:
        if arquitetura == "baseline":
            spec = run_baseline(settings, caso.briefing, budget)
        elif arquitetura == "fixo":
            state = _invocar(settings, caso.briefing, budget, events, build_spec_graph)
            perguntas = _perguntas(state)
            if perguntas:
                status = "pausou"
            else:
                spec = especificacao_from_state(state)
        elif arquitetura == "supervisor":
            state = _invocar(settings, caso.briefing, budget, events, build_supervisor_graph)
            perguntas = _perguntas(state)
            if perguntas:
                status = "pausou"
            else:
                spec = especificacao_from_state(state)
        else:
            raise ValueError(f"Arquitetura desconhecida: {arquitetura}")
    except LlmCallLimitError as error:
        status = "limite"
        detalhe = str(error)
    except Exception as error:
        status = "infra" if is_transient_llm_error(error) else "erro"
        detalhe = str(error)
    duracao = round(time.perf_counter() - started, 1)
    return medir(
        caso,
        arquitetura=arquitetura,
        repeticao=repeticao,
        spec=spec,
        perguntas=perguntas,
        llm_calls=budget.calls,
        input_tokens=budget.input_tokens,
        output_tokens=budget.output_tokens,
        duracao_segundos=duracao,
        status=status,
        detalhe=detalhe,
    )


def _tabela(medidas: list[Medida]) -> str:
    linhas = [
        "| Caso | Arquitetura | Status | Checklist | Lacunas | Proibidos | Chamadas |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for medida in medidas:
        checklist = f"{medida.checklist_cobertos}/{medida.checklist_total}"
        lacunas = f"{medida.lacunas_cobertas}/{medida.lacunas_total}"
        proibidos = str(len(medida.proibidos_encontrados))
        linhas.append(
            f"| {medida.caso} | {medida.arquitetura} | {medida.status} | {checklist} | {lacunas} | {proibidos} | {medida.llm_calls} |"
        )
    return "\n".join(linhas)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Compara baseline, pipeline fixo e supervisor.")
    parser.add_argument("--conjunto", choices=("ajuste", "teste"), default="teste")
    parser.add_argument("--repeticoes", type=int, default=1)
    parser.add_argument("--arquiteturas", default="baseline,fixo,supervisor")
    args = parser.parse_args(argv)
    if args.repeticoes < 1:
        raise SystemExit("Use pelo menos 1 repetição. Para uma conclusão, use 3.")
    nomes = [nome.strip() for nome in args.arquiteturas.split(",") if nome.strip()]
    desconhecidas = [nome for nome in nomes if nome not in ARQUITETURAS]
    if desconhecidas:
        raise SystemExit(f"Arquitetura desconhecida: {', '.join(desconhecidas)}")
    casos = carregar_casos(args.conjunto)
    if not casos:
        raise SystemExit(f"Nenhum caso no conjunto {args.conjunto}.")
    settings = get_settings()
    medidas: list[Medida] = []
    for caso in casos:
        for arquitetura in nomes:
            for repeticao in range(1, args.repeticoes + 1):
                medida = executar(settings, caso, arquitetura, repeticao)
                medidas.append(medida)
                print(
                    f"{caso.id} {arquitetura} #{repeticao}: {medida.status} "
                    f"chamadas={medida.llm_calls}",
                    file=sys.stderr,
                )
    print(_tabela(medidas))


if __name__ == "__main__":
    main()
