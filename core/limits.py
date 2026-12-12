from dataclasses import dataclass

from core.config import Settings


@dataclass(frozen=True)
class Limits:
    max_review_rounds: int
    max_supervisor_steps: int
    max_llm_calls_per_run: int


def limits_from_settings(settings: Settings) -> Limits:
    return Limits(
        max_review_rounds=settings.max_review_rounds,
        max_supervisor_steps=settings.max_supervisor_steps,
        max_llm_calls_per_run=settings.max_llm_calls_per_run,
    )
