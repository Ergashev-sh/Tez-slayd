"""Bounded retry helper for transient Gemini API failures.

Only transient network, timeout, rate-limit and server errors are retried.
Authentication, validation and other permanent errors fail immediately.
"""
from __future__ import annotations

import logging
import time
from collections.abc import Callable
from typing import Any

logger = logging.getLogger("tez-slayd.gemini")


_RETRYABLE_STATUS_CODES = {408, 425, 429, 500, 502, 503, 504}
_RETRYABLE_NAMES = {
    "resourceexhausted",
    "toomanyrequests",
    "serviceunavailable",
    "deadlineexceeded",
    "internalservererror",
    "temporarilyunavailable",
    "connectionerror",
    "timeout",
    "timeouterror",
}


def _is_retryable(error: Exception) -> bool:
    if isinstance(error, (TimeoutError, ConnectionError)):
        return True

    name = error.__class__.__name__.replace("_", "").lower()
    if name in _RETRYABLE_NAMES:
        return True

    for attribute in ("status_code", "code"):
        value = getattr(error, attribute, None)
        try:
            if int(value) in _RETRYABLE_STATUS_CODES:
                return True
        except (TypeError, ValueError):
            continue

    return False


def call_with_retry(
    operation: Callable[[], Any],
    *,
    attempts: int = 3,
    base_delay: float = 1.0,
    sleep: Callable[[float], None] = time.sleep,
) -> Any:
    """Run an API operation with short exponential backoff."""
    if attempts < 1:
        raise ValueError("attempts kamida 1 bo‘lishi kerak.")

    for attempt in range(1, attempts + 1):
        try:
            return operation()
        except Exception as error:
            if attempt >= attempts or not _is_retryable(error):
                raise
            delay = base_delay * (2 ** (attempt - 1))
            logger.warning(
                "Gemini vaqtinchalik xatosi; %s/%s urinishdan so‘ng %.1f soniya kutamiz (%s).",
                attempt, attempts, delay, error.__class__.__name__,
            )
            sleep(delay)

    raise RuntimeError("Gemini so‘rovi kutilmagan tarzda yakunlandi.")


def generate_content_with_retry(client: Any, **kwargs: Any) -> Any:
    """Call google-genai generate_content with bounded transient retries."""
    return call_with_retry(lambda: client.models.generate_content(**kwargs))
