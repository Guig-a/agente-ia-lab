from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from langgraph.checkpoint.postgres import PostgresSaver
from pydantic import BaseModel, ValidationError

from core.config import get_settings
from squads.spec.runs import (
    RunAlreadyFinished,
    RunNotFound,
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


@app.post("/squads/spec/runs")
def create_run(body: BriefingIn) -> dict[str, object]:
    view = start_spec_run(app.state.settings, app.state.checkpointer, body.briefing)
    return view.model_dump()


@app.get("/squads/spec/runs/{run_id}")
def get_run(run_id: str) -> dict[str, object]:
    try:
        view = read_spec_run(app.state.settings, app.state.checkpointer, run_id)
    except RunNotFound as error:
        raise HTTPException(status_code=404, detail="Execucao nao encontrada.") from error
    return view.model_dump()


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
