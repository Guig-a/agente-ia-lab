import logging
import time
from typing import Literal, Never, TypeVar

from anthropic import Anthropic
from google import genai
from google.genai import types
from pydantic import BaseModel

from core.config import Settings

logger = logging.getLogger(__name__)

TRANSIENT_LLM_MARKERS = ("429", "503", "529", "RESOURCE_EXHAUSTED", "UNAVAILABLE", "OVERLOADED")
ProviderName = Literal["gemini", "anthropic"]
# Temperatura baixa para a linha de base variar menos entre execuções.
BASELINE_TEMPERATURE = 0.2

SchemaT = TypeVar("SchemaT", bound=BaseModel)


class LlmCallLimitError(RuntimeError):
    def __init__(self, max_calls: int) -> None:
        super().__init__(
            f"Teto de chamadas ao LLM atingido ({max_calls} por execucao). "
            "Aumente MAX_LLM_CALLS_PER_RUN ou reduza as chamadas desta execucao."
        )
        self.max_calls = max_calls


class LlmBudget:
    """Conta chamadas de uma execução e impede que um ciclo passe do teto."""

    def __init__(self, max_calls: int) -> None:
        if max_calls < 1:
            raise ValueError("MAX_LLM_CALLS_PER_RUN precisa ser pelo menos 1.")
        self.max_calls = max_calls
        self.calls = 0

    def consume(self) -> None:
        if self.calls >= self.max_calls:
            raise LlmCallLimitError(self.max_calls)
        self.calls += 1


def is_transient_llm_error(error: Exception) -> bool:
    message = str(error).upper()
    return any(marker in message for marker in TRANSIENT_LLM_MARKERS)


def _require_provider(settings: Settings) -> tuple[ProviderName, str]:
    provider = settings.llm_provider.strip().lower()
    if provider not in ("gemini", "anthropic"):
        raise ValueError("LLM_PROVIDER invalido. Use 'gemini' ou 'anthropic'.")
    if not settings.llm_api_key or not settings.llm_model:
        raise ValueError("Configure LLM_PROVIDER, LLM_API_KEY e LLM_MODEL no .env.")
    if provider == "gemini":
        return "gemini", settings.llm_model
    return "anthropic", settings.llm_model


def _never(provider: Never) -> Never:
    raise RuntimeError(f"Provider nao tratado: {provider}")


def _complete_gemini(
    settings: Settings,
    *,
    model: str,
    system: str,
    user: str,
    schema: type[SchemaT],
    token_limit: int,
) -> SchemaT:
    client = genai.Client(api_key=settings.llm_api_key)
    response = client.models.generate_content(
        model=model,
        contents=user,
        config=types.GenerateContentConfig(
            system_instruction=system,
            max_output_tokens=token_limit,
            temperature=BASELINE_TEMPERATURE,
            response_mime_type="application/json",
            response_schema=schema,
        ),
    )
    parsed = response.parsed
    return _validated_output(parsed, schema)


def _complete_anthropic(
    settings: Settings,
    *,
    model: str,
    system: str,
    user: str,
    schema: type[SchemaT],
    token_limit: int,
) -> SchemaT:
    client = Anthropic(api_key=settings.llm_api_key)
    response = client.messages.parse(
        model=model,
        max_tokens=token_limit,
        system=system,
        messages=[{"role": "user", "content": user}],
        output_format=schema,
    )
    return _validated_output(response.parsed_output, schema)


def _validated_output(parsed: object, schema: type[SchemaT]) -> SchemaT:
    if parsed is None:
        raise ValueError("O LLM nao retornou uma saida estruturada.")
    if isinstance(parsed, schema):
        return parsed
    return schema.model_validate(parsed)


def _complete_structured_once(
    settings: Settings,
    *,
    provider: ProviderName,
    model: str,
    system: str,
    user: str,
    schema: type[SchemaT],
    token_limit: int,
) -> SchemaT:
    match provider:
        case "gemini":
            return _complete_gemini(
                settings,
                model=model,
                system=system,
                user=user,
                schema=schema,
                token_limit=token_limit,
            )
        case "anthropic":
            return _complete_anthropic(
                settings,
                model=model,
                system=system,
                user=user,
                schema=schema,
                token_limit=token_limit,
            )
        case unreachable:
            return _never(unreachable)


def complete_structured(
    settings: Settings,
    *,
    system: str,
    user: str,
    schema: type[SchemaT],
    budget: LlmBudget,
    max_tokens: int | None = None,
) -> SchemaT:
    provider, model = _require_provider(settings)
    token_limit = max_tokens or settings.llm_max_tokens
    last_error: Exception | None = None

    for attempt in range(1, settings.llm_retry_attempts + 1):
        budget.consume()
        try:
            return _complete_structured_once(
                settings,
                provider=provider,
                model=model,
                system=system,
                user=user,
                schema=schema,
                token_limit=token_limit,
            )
        except ValueError:
            raise
        except Exception as error:
            last_error = error
            if attempt >= settings.llm_retry_attempts or not is_transient_llm_error(error):
                raise
            delay = settings.llm_retry_delay_seconds * attempt
            logger.warning(
                "LLM transitorio (tentativa %s/%s). Nova tentativa em %.1fs. erro=%s",
                attempt,
                settings.llm_retry_attempts,
                delay,
                error,
            )
            time.sleep(delay)

    raise RuntimeError("Falha ao chamar o LLM.") from last_error
