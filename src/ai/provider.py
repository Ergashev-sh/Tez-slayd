"""Provider-neutral asynchronous JSON generation adapter.

The adapter isolates provider SDK details from presentation parsing and rendering.
It returns raw text; callers remain responsible for parsing and validating the
shared presentation content contract.
"""
from __future__ import annotations

import asyncio
from typing import Protocol, runtime_checkable

from google import genai
from google.genai import types as genai_types


@runtime_checkable
class AIProvider(Protocol):
    """Minimal interface required by the presentation content pipeline."""

    async def generate_json(self, prompt: str, *, max_output_tokens: int = 8192) -> str:
        """Generate a JSON-formatted response as text."""


class GeminiProvider:
    """Google Gemini implementation of the AIProvider protocol."""

    def __init__(self, *, api_key: str, model: str, client=None, temperature: float = 0.70) -> None:
        if client is None and not (isinstance(api_key, str) and api_key.strip()):
            raise ValueError("GEMINI_API_KEY sozlanmagan.")
        if not isinstance(model, str) or not model.strip():
            raise ValueError("GEMINI_MODEL bo'sh bo'lmasligi kerak.")
        self.model = model.strip()
        if not isinstance(temperature, (int, float)) or isinstance(temperature, bool):
            raise ValueError("temperature son bo'lishi kerak.")
        if not 0.65 <= float(temperature) <= 0.75:
            raise ValueError("temperature 0.65–0.75 oralig'ida bo'lishi kerak.")
        self.temperature = float(temperature)
        self._client = client or genai.Client(api_key=api_key.strip())

    def _generate_sync(self, prompt: str, max_output_tokens: int) -> str:
        response = self._client.models.generate_content(
            model=self.model,
            contents=prompt,
            config=genai_types.GenerateContentConfig(
                max_output_tokens=max(8192, max_output_tokens),
                temperature=self.temperature,
                response_mime_type="application/json",
            ),
        )
        response_text = getattr(response, "text", None)
        if not isinstance(response_text, str) or not response_text.strip():
            raise ValueError("Gemini JSON javob qaytarmadi.")
        return response_text.strip()

    async def generate_json(self, prompt: str, *, max_output_tokens: int = 8192) -> str:
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError("AI prompt bo'sh bo'lmasligi kerak.")
        if type(max_output_tokens) is not int or not 1024 <= max_output_tokens <= 32768:
            raise ValueError("max_output_tokens 1024–32768 oralig'ida bo'lishi kerak.")
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(
            None, self._generate_sync, prompt, max_output_tokens
        )
