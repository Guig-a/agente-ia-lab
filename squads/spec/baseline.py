import json
import sys
from typing import Literal

from pydantic import BaseModel

from core.config import Settings, get_settings
from core.limits import limits_from_settings
from core.llm import LlmBudget, complete_structured
from squads.spec.prompts import BASELINE_SYSTEM, baseline_user_prompt
from squads.spec.schemas import Especificacao


class BriefingCase(BaseModel):
    id: str
    titulo: str
    perfil: Literal["completo", "vago", "contraditorio"]
    briefing: str
    conjunto: Literal["ajuste", "teste"] = "ajuste"
    checklist: list[str] = []
    lacunas: list[str] = []
    proibidos: list[str] = []


def run_baseline(
    settings: Settings,
    briefing: str,
    budget: LlmBudget | None = None,
) -> Especificacao:
    limits = limits_from_settings(settings)
    active_budget = budget or LlmBudget(limits.max_llm_calls_per_run)
    return complete_structured(
        settings,
        system=BASELINE_SYSTEM,
        user=baseline_user_prompt(briefing),
        schema=Especificacao,
        budget=active_budget,
    )


def load_case(path: str) -> BriefingCase:
    with open(path, encoding="utf-8") as handle:
        return BriefingCase.model_validate(json.load(handle))


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("Uso: python -m squads.spec.baseline <caminho-do-caso.json>")

    case = load_case(sys.argv[1])
    spec = run_baseline(get_settings(), case.briefing)
    print(spec.model_dump_json(indent=2))


if __name__ == "__main__":
    main()
