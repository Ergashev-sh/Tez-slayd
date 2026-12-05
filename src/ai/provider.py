"""Provider-neutral AI generation interface with a bounded Gemini adapter.

The SDK is imported lazily so contract tests and non-AI application paths do not
require a live API key or initialize a network client.
"""
from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass
from typing import Any, Callable, Protocol


class AIProviderError(RuntimeError):
    """Base class for safe, user-presentable AI provider failures."""


class AIProviderTimeout(AIProviderError):
    """The provider did not respond within the configured timeout."""


class AIRateLimitError(AIProviderError):
    """The provider rejected the request because of quota/rate limits."""


class AIUnavailableError(AIProviderError):
    """The provider is temporarily unavailable."""


class AIResponseError(AIProviderError):
    """The provider returned an empty or invalid structured response."""


class AIProvider(Protocol):
    def generate_json(
        self, prompt: str, *, response_schema: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """Generate one JSON object from a prompt."""


@dataclass(frozen=True)
class GeminiConfig:
    api_key: str
    model: str = "gemini-3.5-flash-lite"
    timeout_ms: int = 60_000
    max_attempts: int = 3
    initial_backoff_seconds: float = 1.0
    max_backoff_seconds: float = 8.0
    max_output_tokens: int = 16_384
    temperature: float = 0.35

    @classmethod
    def from_env(cls) -> "GeminiConfig":
        api_key = os.getenv("GEMINI_API_KEY", "").strip()
        if not api_key:
            raise AIProviderError("GEMINI_API_KEY sozlamasi topilmadi.")

        model = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()
        if not model:
            raise AIProviderError("GEMINI_MODEL bo‘sh bo‘lishi mumkin emas.")

        def integer(name: str, default: int, minimum: int, maximum: int) -> int:
            raw = os.getenv(name, str(default)).strip()
            try:
                value = int(raw)
            except ValueError as exc:
                raise AIProviderError(f"{name} butun son bo‘lishi kerak.") from exc
            if not minimum <= value <= maximum:
                raise AIProviderError(f"{name} {minimum}–{maximum} oralig‘ida bo‘lishi kerak.")
            return value

        def decimal(name: str, default: float, minimum: float, maximum: float) -> float:
            raw = os.getenv(name, str(default)).strip()
            try:
                value = float(raw)
            except ValueError as exc:
                raise AIProviderError(f"{name} son bo‘lishi kerak.") from exc
            if not minimum <= value <= maximum:
                raise AIProviderError(f"{name} {minimum}–{maximum} oralig‘ida bo‘lishi kerak.")
            return value

        return cls(
            api_key=api_key,
            model=model,
            timeout_ms=integer("GEMINI_TIMEOUT_MS", 60_000, 1_000, 180_000),
            max_attempts=integer("GEMINI_MAX_ATTEMPTS", 3, 1, 4),
            initial_backoff_seconds=decimal("GEMINI_RETRY_BASE_SECONDS", 1.0, 0.1, 10.0),
            max_backoff_seconds=decimal("GEMINI_RETRY_MAX_SECONDS", 8.0, 0.1, 30.0),
            max_output_tokens=integer("GEMINI_MAX_OUTPUT_TOKENS", 16_384, 256, 32_768),
            temperature=decimal("GEMINI_TEMPERATURE", 0.35, 0.0, 1.0),
        )


def _status_code(error: Exception) -> int | None:
    for candidate in (
        getattr(error, "status_code", None),
        getattr(error, "code", None),
        getattr(getattr(error, "response", None), "status_code", None),
    ):
        try:
            if candidate is not None:
                return int(candidate)
        except (TypeError, ValueError):
            continue
    return None


def _is_timeout(error: Exception) -> bool:
    return isinstance(error, TimeoutError) or "timeout" in type(error).__name__.lower() or "timed out" in str(error).lower()


def _retryable(error: Exception) -> bool:
    return _is_timeout(error) or _status_code(error) in {429, 500, 502, 503, 504}


class GeminiProvider:
    """Google Gemini implementation of the provider-neutral JSON interface."""

    def __init__(
        self,
        config: GeminiConfig | None = None,
        *,
        client: Any | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.config = config or GeminiConfig.from_env()
        self._sleep = sleep
        if client is not None:
            self._client = client
            self._types = None
        else:
            try:
                from google import genai
                from google.genai import types
            except ImportError as exc:
                raise AIProviderError(
                    "Gemini SDK o‘rnatilmagan. requirements.txt dagi google-genai paketini o‘rnating."
                ) from exc
            self._types = types
            self._client = genai.Client(
                api_key=self.config.api_key,
                http_options=types.HttpOptions(timeout=self.config.timeout_ms),
            )

    def _generate_once(
        self, prompt: str, response_schema: dict[str, Any] | None
    ) -> dict[str, Any]:
        if self._types is None:
            config: Any = {
                "response_mime_type": "application/json",
                "temperature": self.config.temperature,
                "max_output_tokens": self.config.max_output_tokens,
            }
            if response_schema is not None:
                config["response_schema"] = response_schema
        else:
            kwargs: dict[str, Any] = {
                "response_mime_type": "application/json",
                "temperature": self.config.temperature,
                "max_output_tokens": self.config.max_output_tokens,
            }
            if response_schema is not None:
                kwargs["response_schema"] = response_schema
            config = self._types.GenerateContentConfig(**kwargs)

        response = self._client.models.generate_content(
            model=self.config.model,
            contents=prompt,
            config=config,
        )
        raw_text = getattr(response, "text", None)
        if not isinstance(raw_text, str) or not raw_text.strip():
            raise AIResponseError("Gemini bo‘sh javob qaytardi.")
        try:
            payload = json.loads(raw_text)
        except json.JSONDecodeError as exc:
            raise AIResponseError("Gemini JSON formatida yaroqli javob qaytarmadi.") from exc
        if not isinstance(payload, dict):
            raise AIResponseError("Gemini javobi JSON obyekt bo‘lishi kerak.")
        return payload

    def generate_json(
        self, prompt: str, *, response_schema: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("AI prompt bo‘sh bo‘lishi mumkin emas.")

        last_error: Exception | None = None
        for attempt in range(self.config.max_attempts):
            try:
                return self._generate_once(prompt.strip(), response_schema)
            except AIResponseError:
                # Invalid model output is a content/format problem, not a transport
                # failure. A separate bounded repair stage may handle it later.
                raise
            except Exception as exc:
                last_error = exc
                if not _retryable(exc) or attempt + 1 >= self.config.max_attempts:
                    break
                delay = min(
                    self.config.initial_backoff_seconds * (2 ** attempt),
                    self.config.max_backoff_seconds,
                )
                self._sleep(delay)

        assert last_error is not None
        status = _status_code(last_error)
        if _is_timeout(last_error):
            raise AIProviderTimeout(
                "AI server javobi belgilangan vaqt ichida kelmadi. Keyinroq qayta urinib ko‘ring."
            ) from last_error
        if status == 429:
            raise AIRateLimitError(
                "Gemini so‘rov limiti yoki kvotasi vaqtincha tugadi. Birozdan keyin qayta urinib ko‘ring."
            ) from last_error
        if _retryable(last_error):
            raise AIUnavailableError(
                "Gemini xizmati vaqtincha ishlamayapti. Keyinroq qayta urinib ko‘ring."
            ) from last_error
        raise AIProviderError("Gemini so‘rovini bajarib bo‘lmadi. Sozlamalarni tekshiring.") from last_error
