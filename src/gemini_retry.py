"""Bounded retry helper for transient Gemini API failures.

Only transient network, timeout, rate-limit and server errors are retried.
Authentication, validation and other permanent errors fail immediately.
"""
from __future__ import annotations

import logging
import re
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
    "servererror",
}


def _is_retryable(error: Exception) -> bool:
    """Recognize transient failures across google-genai exception versions."""
    if isinstance(error, (TimeoutError, ConnectionError)):
        return True

    name = error.__class__.__name__.replace("_", "").lower()
    if name in _RETRYABLE_NAMES:
        return True

    # SDK versions expose the HTTP status differently. Check common fields,
    # including the nested response object used by some transport adapters.
    candidates = [
        getattr(error, "status_code", None),
        getattr(error, "code", None),
        getattr(getattr(error, "response", None), "status_code", None),
    ]
    for value in candidates:
        try:
            if int(value) in _RETRYABLE_STATUS_CODES:
                return True
        except (TypeError, ValueError):
            continue

    # Some Google API errors expose only a formatted message, e.g.
    # "504 DEADLINE_EXCEEDED" without a directly readable status attribute.
    message = str(error).upper()
    if "DEADLINE_EXCEEDED" in message:
        return True
    if re.search(r"(?<!\\d)(?:408|425|429|500|502|503|504)(?!\\d)", message):
        return True

    return False


def call_with_retry(
    operation: Callable[[], Any],
    *,
    attempts: int = 4,
    base_delay: float = 2.0,
    sleep: Callable[[float], None] = time.sleep,
) -> Any:
    """Run an API operation with bounded exponential backoff."""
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
                "Gemini vaqtinchalik xatosi; %s/%s urinishdan so‘ng %.1f soniya kutamiz (%s): %s",
                attempt, attempts, delay, error.__class__.__name__, error,
            )
            sleep(delay)

    raise RuntimeError("Gemini so‘rovi kutilmagan tarzda yakunlandi.")


def generate_content_with_retry(client: Any, **kwargs: Any) -> Any:
    """Call google-genai generate_content with bounded transient retries."""
    return call_with_retry(lambda: client.models.generate_content(**kwargs))
