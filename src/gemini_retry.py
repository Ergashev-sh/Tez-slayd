"""Bounded Gemini retries with a process-wide guard for exhausted daily quota."""

from __future__ import annotations

import logging
import re
import threading
import time
from collections.abc import Callable
from typing import Any

logger = logging.getLogger("tez-slayd.gemini")

_RETRYABLE_STATUS_CODES = {408, 425, 429, 500, 502, 503, 504}
_RETRYABLE_NAMES = {
    "resourceexhausted", "toomanyrequests", "serviceunavailable",
    "deadlineexceeded", "internalservererror", "temporarilyunavailable",
    "connectionerror", "timeout", "timeouterror", "servererror",
}
_QUOTA_LOCK = threading.Lock()
_QUOTA_BLOCKED_UNTIL = 0.0


class GeminiDailyQuotaExceeded(RuntimeError):
    """Raised when Gemini's daily request quota is exhausted."""


def _is_daily_quota_exhausted(error: Exception) -> bool:
    """Daily quota exhaustion is not transient and must never be retried."""
    message = str(error).casefold()
    markers = (
        "per day limit exceeded",
        "requests per day",
        "generate_content_free_tier_requests",
        "daily request limit",
        "daily quota",
        "quota exceeded for metric",
    )
    return isinstance(error, GeminiDailyQuotaExceeded) or any(
        marker in message for marker in markers
    )


def _retry_after_seconds(error: Exception) -> float:
    """Read Google's 'Please retry in 19h47m...' hint when present."""
    message = str(error)
    match = re.search(
        r"retry in\s+(?:(\d+(?:\.\d+)?)h)?"
        r"(?:(\d+(?:\.\d+)?)m)?"
        r"(?:(\d+(?:\.\d+)?)s)?",
        message,
        flags=re.IGNORECASE,
    )
    if not match:
        return 24 * 60 * 60
    hours, minutes, seconds = (float(value or 0) for value in match.groups())
    return max(60.0, hours * 3600 + minutes * 60 + seconds)


def _activate_quota_guard(error: Exception) -> float:
    global _QUOTA_BLOCKED_UNTIL
    remaining = _retry_after_seconds(error)
    with _QUOTA_LOCK:
        _QUOTA_BLOCKED_UNTIL = max(_QUOTA_BLOCKED_UNTIL, time.time() + remaining)
        return max(0.0, _QUOTA_BLOCKED_UNTIL - time.time())


def quota_block_remaining() -> float:
    with _QUOTA_LOCK:
        return max(0.0, _QUOTA_BLOCKED_UNTIL - time.time())


def _quota_guard_error(remaining: float) -> GeminiDailyQuotaExceeded:
    hours = int(remaining // 3600)
    minutes = int((remaining % 3600) // 60)
    return GeminiDailyQuotaExceeded(
        "Gemini API kunlik so‘rov kvotasi tugagan. "
        f"Yangi so‘rovlar taxminan {hours} soat {minutes} daqiqadan keyin ochiladi."
    )


def _is_retryable(error: Exception) -> bool:
    """Recognize transient failures, excluding exhausted daily quota."""
    if _is_daily_quota_exhausted(error):
        return False
    if isinstance(error, (TimeoutError, ConnectionError)):
        return True

    name = error.__class__.__name__.replace("_", "").lower()
    if name in _RETRYABLE_NAMES:
        return True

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

    message = str(error).upper()
    if "DEADLINE_EXCEEDED" in message:
        return True
    if re.search(r"(?<!\d)(?:408|425|429|500|502|503|504)(?!\d)", message):
        return True
    return False


def call_with_retry(
    operation: Callable[[], Any],
    *,
    attempts: int = 3,
    base_delay: float = 2.0,
    sleep: Callable[[float], None] = time.sleep,
) -> Any:
    """Run a bounded retry; never call Gemini while its daily quota is blocked."""
    if attempts < 1:
        raise ValueError("attempts kamida 1 bo‘lishi kerak.")

    remaining = quota_block_remaining()
    if remaining > 0:
        raise _quota_guard_error(remaining)

    for attempt in range(1, attempts + 1):
        try:
            return operation()
        except Exception as error:
            if _is_daily_quota_exhausted(error):
                remaining = _activate_quota_guard(error)
                logger.error(
                    "Gemini kunlik kvotasi tugadi. Yangi so‘rovlar %.0f soniyaga bloklandi.",
                    remaining,
                )
                raise _quota_guard_error(remaining) from error
            if attempt >= attempts or not _is_retryable(error):
                raise
            delay = base_delay * (2 ** (attempt - 1))
            logger.warning(
                "Gemini vaqtinchalik xatosi; %s/%s urinishdan so‘ng %.1f soniya kutamiz (%s): %s",
                attempt, attempts, delay, error.__class__.__name__, error,
            )
            sleep(delay)

    raise RuntimeError("Gemini so‘rovi kutilmagan tarzda yakunlandi.")


def generate_content_with_retry(
    client: Any,
    *,
    attempts: int = 3,
    base_delay: float = 2.0,
    **kwargs: Any,
) -> Any:
    """Call google-genai generate_content with bounded transient retries.

    Retry settings are kept separate from SDK request kwargs so they are never
    accidentally sent to the Gemini API.
    """
    return call_with_retry(
        lambda: client.models.generate_content(**kwargs),
        attempts=attempts,
        base_delay=base_delay,
    )
