import json
from collections.abc import Iterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from langgraph.checkpoint.postgres import PostgresSaver
from pydantic import BaseModel, ValidationError

from core.config import get_settings
from squads.spec.runs import (
    RunAlreadyFinished,
    RunNotFound,
    iter_resume_events,
    iter_start_events,
    latest_spec_run,
    read_spec_run,
    resume_spec_run,
    start_spec_run,
)


class BriefingIn(BaseModel):
    briefing: str


class AnswersIn(BaseModel):
    respostas: list[str]


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    with PostgresSaver.from_conn_string(settings.database_url) as checkpointer:
        checkpointer.setup()
        app.state.settings = settings
        app.state.checkpointer = checkpointer
        yield


app = FastAPI(title="Agents Lab", lifespan=lifespan)
DIST = Path(__file__).resolve().parents[1] / "web" / "dist"


def _sse(events: Iterator[dict[str, object]]) -> StreamingResponse:
    def encode() -> Iterator[str]:
        for event in events:
            yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        encode(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/squads/spec/runs/stream")
def stream_create(body: BriefingIn) -> StreamingResponse:
    return _sse(iter_start_events(app.state.settings, app.state.checkpointer, body.briefing))


@app.post("/squads/spec/runs")
def create_run(body: BriefingIn) -> dict[str, object]:
    view = start_spec_run(app.state.settings, app.state.checkpointer, body.briefing)
    return view.model_dump()


@app.get("/squads/spec/runs/latest")
def get_latest_run() -> dict[str, object]:
    view = latest_spec_run(app.state.settings, app.state.checkpointer)
    if view is None:
        raise HTTPException(status_code=404, detail="Nenhuma execucao ainda.")
    return view.model_dump()


@app.get("/squads/spec/runs/{run_id}")
def get_run(run_id: str) -> dict[str, object]:
    try:
        view = read_spec_run(app.state.settings, app.state.checkpointer, run_id)
    except RunNotFound as error:
        raise HTTPException(status_code=404, detail="Execucao nao encontrada.") from error
    return view.model_dump()


@app.post("/squads/spec/runs/{run_id}/answers/stream")
def stream_answers(run_id: str, body: AnswersIn) -> StreamingResponse:
    try:
        current = read_spec_run(app.state.settings, app.state.checkpointer, run_id)
    except RunNotFound as error:
        raise HTTPException(status_code=404, detail="Execucao nao encontrada.") from error
    if current.status == "concluido":
        raise HTTPException(status_code=409, detail="Esta execucao ja terminou.")
    return _sse(
        iter_resume_events(
            app.state.settings,
            app.state.checkpointer,
            run_id,
            body.respostas,
        )
    )


@app.post("/squads/spec/runs/{run_id}/answers")
def answer_run(run_id: str, body: AnswersIn) -> dict[str, object]:
    try:
        view = resume_spec_run(
            app.state.settings,
            app.state.checkpointer,
            run_id,
            body.respostas,
        )
    except RunNotFound as error:
        raise HTTPException(status_code=404, detail="Execucao nao encontrada.") from error
    except RunAlreadyFinished as error:
        raise HTTPException(status_code=409, detail="Esta execucao ja terminou.") from error
    except ValidationError as error:
        raise HTTPException(status_code=422, detail="Respostas invalidas.") from error
    return view.model_dump()


if DIST.is_dir():
    app.mount("/", StaticFiles(directory=DIST, html=True), name="web")
