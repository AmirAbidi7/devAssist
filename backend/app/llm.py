"""Model factory and the retry/fallback policy.

We own the retry budget: models are built with ``max_retries=0`` so that
"at most 3 attempts, then one fallback attempt" is literally true instead of
whatever the SDK defaults to.
"""

import asyncio
import random
from collections.abc import Awaitable, Callable

from langchain_groq import ChatGroq
from pydantic import BaseModel

RETRYABLE_STATUS = {429, 500, 502, 503, 504}


class ModelUnavailable(RuntimeError):
    pass


def is_retryable(exc: BaseException) -> bool:
    status = getattr(exc, "status_code", None) or getattr(exc, "status", None)
    if status in RETRYABLE_STATUS:
        return True
    name = type(exc).__name__
    if name in {"RateLimitError", "APITimeoutError", "APIConnectionError", "TimeoutException"}:
        return True
    return isinstance(exc, (TimeoutError, asyncio.TimeoutError, ConnectionError))


async def with_retry_fallback(
    primary: Callable[[], Awaitable],
    fallback: Callable[[], Awaitable],
    *,
    attempts: int = 3,
    base_delay_s: float = 0.5,
) -> object:
    """Try primary up to ``attempts`` times (retryable errors only), then fallback once."""
    last_exc: BaseException | None = None
    for attempt in range(attempts):
        try:
            return await primary()
        except ModelUnavailable:
            raise
        except Exception as exc:
            last_exc = exc
            if not is_retryable(exc):
                raise ModelUnavailable(f"non-retryable model error: {exc}") from exc
            if attempt < attempts - 1:
                delay = base_delay_s * (2**attempt) + random.uniform(0, 0.25)
                await asyncio.sleep(delay)
    try:
        return await fallback()
    except Exception as exc:
        raise ModelUnavailable(f"primary and fallback models failed: {last_exc}; {exc}") from exc


def make_chat_model(model_name: str, *, api_key: str, timeout_s: float = 30.0) -> ChatGroq:
    return ChatGroq(
        model=model_name,
        groq_api_key=api_key,
        request_timeout=timeout_s,
        max_retries=0,
        temperature=0,
    )


async def call_structured(
    schema: type[BaseModel],
    messages: list,
    *,
    primary_model,
    fallback_model,
) -> BaseModel:
    """Structured-output call with the policy above.

    Uses Groq's native JSON-schema mode (``method="json_schema"``, strict),
    verified live against openai/gpt-oss-120b and -20b on 2026-12-13.
    """

    async def _call(model) -> BaseModel:
        runnable = model.with_structured_output(schema, method="json_schema", strict=True)
        return await runnable.ainvoke(messages)

    result = await with_retry_fallback(lambda: _call(primary_model), lambda: _call(fallback_model))
    assert isinstance(result, BaseModel)
    return result
