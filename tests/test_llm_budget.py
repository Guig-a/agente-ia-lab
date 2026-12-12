import pytest

from core.config import Settings
from core.llm import LlmBudget, LlmCallLimitError, complete_structured
from squads.spec.schemas import Especificacao


def test_budget_rejects_the_call_that_would_pass_the_ceiling() -> None:
    budget = LlmBudget(1)

    budget.consume()

    with pytest.raises(LlmCallLimitError, match="Teto de chamadas ao LLM atingido"):
        budget.consume()
    assert budget.calls == 1


def test_budget_requires_a_positive_ceiling() -> None:
    with pytest.raises(ValueError, match="pelo menos 1"):
        LlmBudget(0)


def test_complete_structured_stops_before_the_provider_when_the_budget_is_spent() -> None:
    settings = Settings(
        llm_provider="gemini",
        llm_api_key="chave-de-teste",
        llm_model="gemini-3.1-flash-lite",
        max_llm_calls_per_run=1,
    )
    budget = LlmBudget(settings.max_llm_calls_per_run)
    budget.consume()

    with pytest.raises(LlmCallLimitError, match="Teto de chamadas ao LLM atingido"):
        complete_structured(
            settings,
            system="sistema",
            user="usuario",
            schema=Especificacao,
            budget=budget,
        )

    assert budget.calls == 1


def test_anthropic_stops_before_the_provider_when_the_budget_is_spent() -> None:
    settings = Settings(
        llm_provider="anthropic",
        llm_api_key="chave-de-teste",
        llm_model="claude-haiku-5-5",
        max_llm_calls_per_run=1,
    )
    budget = LlmBudget(settings.max_llm_calls_per_run)
    budget.consume()

    with pytest.raises(LlmCallLimitError, match="Teto de chamadas ao LLM atingido"):
        complete_structured(
            settings,
            system="sistema",
            user="usuario",
            schema=Especificacao,
            budget=budget,
        )

    assert budget.calls == 1


def test_unknown_provider_fails_without_consuming_the_budget() -> None:
    settings = Settings(
        llm_provider="ollama",
        llm_api_key="chave-de-teste",
        llm_model="modelo-local",
    )
    budget = LlmBudget(2)

    with pytest.raises(ValueError, match="anthropic"):
        complete_structured(
            settings,
            system="sistema",
            user="usuario",
            schema=Especificacao,
            budget=budget,
        )

    assert budget.calls == 0
