import uuid
from collections.abc import Iterator
from typing import Literal

from langgraph.types import Command
from pydantic import BaseModel

from core.config import Settings
from core.events import EventLog
from core.limits import limits_from_settings
from core.llm import LlmBudget
from squads.spec.graph import build_supervisor_graph
from squads.spec.state import especificacao_from_state, initial_state


class RunNotFound(LookupError):
    pass


class RunAlreadyFinished(RuntimeError):
    pass


class RunView(BaseModel):
    run_id: str
    status: Literal["aguardando_respostas", "concluido"]
    briefing: str
    perguntas: list[dict[str, str | bool]]
    respostas: list[str]
    documento: dict[str, object] | None
    ressalvas: list[str]
    llm_calls: int
    events: list[dict[str, object]]


def _config(run_id: str) -> dict[str, dict[str, str]]:
    return {"configurable": {"thread_id": run_id}}


def _view(graph: object, run_id: str) -> RunView:
    snapshot = graph.get_state(_config(run_id))
    values = dict(snapshot.values or {})
    if not values:
        raise RunNotFound(run_id)
    waiting = len(snapshot.next) > 0
    ressalvas = [str(item) for item in values.get("ressalvas", [])]
    documento = None
    if not waiting:
        spec = especificacao_from_state(values)  # type: ignore[arg-type]
        documento = spec.model_dump()
        documento["ressalvas"] = ressalvas
    perguntas = list(values.get("perguntas") or [])
    respostas = [str(item) for item in values.get("respostas") or []]
    return RunView(
        run_id=run_id,
        status="aguardando_respostas" if waiting else "concluido",
        briefing=str(values.get("briefing") or ""),
        perguntas=perguntas,
        respostas=respostas,
        documento=documento,
        ressalvas=ressalvas if not waiting else [],
        llm_calls=int(values.get("llm_calls") or 0),
        events=list(values.get("events") or []),
    )


def start_spec_run(settings: Settings, checkpointer: object, briefing: str) -> RunView:
    run_id = str(uuid.uuid4())
    budget = LlmBudget(limits_from_settings(settings).max_llm_calls_per_run)
    graph = build_supervisor_graph(settings, budget, EventLog(), checkpointer)
    graph.invoke(initial_state(briefing), _config(run_id))
    return _view(graph, run_id)


def resume_spec_run(
    settings: Settings,
    checkpointer: object,
    run_id: str,
    respostas: list[str],
) -> RunView:
    budget = LlmBudget(limits_from_settings(settings).max_llm_calls_per_run)
    graph = build_supervisor_graph(settings, budget, EventLog(), checkpointer)
    config = _config(run_id)
    snapshot = graph.get_state(config)
    if not snapshot.values:
        raise RunNotFound(run_id)
    if not snapshot.next:
        raise RunAlreadyFinished(run_id)
    budget.calls = int(snapshot.values.get("llm_calls") or 0)
    graph.invoke(Command(resume={"itens": respostas}), config)
    return _view(graph, run_id)


def _task_event(chunk: object) -> dict[str, object] | None:
    payload = chunk
    if isinstance(chunk, tuple):
        payload = chunk[-1]
    if not isinstance(payload, dict):
        return None
    name = payload.get("name")
    if not isinstance(name, str) or name.startswith("__") or name == "aguardar":
        return None
    task_id = str(payload.get("id") or name)
    if "result" not in payload and "error" not in payload:
        return {"kind": "start", "id": task_id, "node": name}
    result = payload.get("result")
    detail = ""
    duration: float | None = None
    if isinstance(result, dict):
        recorded = result.get("events")
        if isinstance(recorded, list) and recorded and isinstance(recorded[0], dict):
            detail = str(recorded[0].get("detail") or "")
            raw_duration = recorded[0].get("duration_seconds")
            if isinstance(raw_duration, int | float):
                duration = float(raw_duration)
    error = payload.get("error")
    if isinstance(error, str) and error:
        detail = error
    return {
        "kind": "finish",
        "id": task_id,
        "node": name,
        "detail": detail,
        "duration_seconds": duration,
    }


def _stream_graph(graph: object, graph_input: object, run_id: str) -> Iterator[dict[str, object]]:
    try:
        for chunk in graph.stream(graph_input, _config(run_id), stream_mode="tasks"):
            event = _task_event(chunk)
            if event is not None:
                yield event
    except Exception as error:
        yield {"kind": "error", "detail": str(error)}
        return
    yield {"kind": "done", "view": _view(graph, run_id).model_dump(mode="json")}


def iter_start_events(
    settings: Settings,
    checkpointer: object,
    briefing: str,
) -> Iterator[dict[str, object]]:
    run_id = str(uuid.uuid4())
    budget = LlmBudget(limits_from_settings(settings).max_llm_calls_per_run)
    graph = build_supervisor_graph(settings, budget, EventLog(), checkpointer)
    yield from _stream_graph(graph, initial_state(briefing), run_id)


def iter_resume_events(
    settings: Settings,
    checkpointer: object,
    run_id: str,
    respostas: list[str],
) -> Iterator[dict[str, object]]:
    budget = LlmBudget(limits_from_settings(settings).max_llm_calls_per_run)
    graph = build_supervisor_graph(settings, budget, EventLog(), checkpointer)
    config = _config(run_id)
    snapshot = graph.get_state(config)
    if not snapshot.values:
        raise RunNotFound(run_id)
    if not snapshot.next:
        raise RunAlreadyFinished(run_id)
    budget.calls = int(snapshot.values.get("llm_calls") or 0)
    yield from _stream_graph(graph, Command(resume={"itens": respostas}), run_id)


def latest_spec_run(settings: Settings, checkpointer: object) -> RunView | None:
    newest = next(checkpointer.list(None, limit=1), None)
    if newest is None:
        return None
    run_id = str(newest.config["configurable"]["thread_id"])
    return read_spec_run(settings, checkpointer, run_id)


def read_spec_run(settings: Settings, checkpointer: object, run_id: str) -> RunView:
    graph = build_supervisor_graph(
        settings,
        LlmBudget(limits_from_settings(settings).max_llm_calls_per_run),
        EventLog(),
        checkpointer,
    )
    return _view(graph, run_id)
