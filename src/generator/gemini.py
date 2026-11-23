"""Gemini API orqali taqdimot outline va slayd mazmunini yaratish."""

from __future__ import annotations

import asyncio
import json
import logging
import re
from dataclasses import dataclass, field

from google import genai
from google.genai import types as genai_types

from src.config import settings

logger = logging.getLogger("tez-slayd.gemini")

# Retry sozlamalari
_MAX_RETRIES = 3
_RETRY_DELAYS = [5, 15, 30]  # soniyalar
_RETRYABLE_CODES = {429, 500, 502, 503, 504}


@dataclass
class SlideContent:
    title: str
    bullets: list[str] = field(default_factory=list)
    speaker_note: str = ""


@dataclass
class PresentationOutline:
    topic: str
    slide_count: int
    slides: list[SlideContent] = field(default_factory=list)


def _client() -> genai.Client:
    return genai.Client(api_key=settings.gemini_api_key)


_OUTLINE_PROMPT = """\
Sen professional taqdimot yozuvchisisan. Quyidagi mavzu bo'yicha {slide_count} ta slaydli \
PowerPoint taqdimot uchun tarkib yaratib ber.

Mavzu: {topic}

Qoidalar:
- Birinchi slayd — muqova (sarlavha + qisqa tavsif).
- Oxirgi slayd — "E'tiboringiz uchun rahmat" (hech qanday matn yo'q, faqat shu sarlavha).
- Oxiridan oldingi slayd — xulosa.
- Qolgan slaydlar — asosiy kontent, mantiqiy ketma-ketlikda.
- Har bir slaydda 3–5 ta qisqa bullet nuqta bo'lsin (muqova va yakuniy slayddan tashqari).
- Bullet nuqtalar lo'nda, aniq va ma'lumotli bo'lsin.
- Barcha matn o'zbek tilida bo'lsin.

Faqat JSON qaytarasan, boshqa hech narsa yozma. Format:
{{
  "slides": [
    {{
      "title": "Slayd sarlavhasi",
      "bullets": ["birinchi nuqta", "ikkinchi nuqta"],
      "speaker_note": "Slayd bo'yicha qisqa izoh"
    }}
  ]
}}
"""


def _is_retryable_error(exc: Exception) -> bool:
    """Xato retry qilishga yaroqli ekanligini tekshiradi."""
    err_str = str(exc)
    # 504 DEADLINE_EXCEEDED, 429 RESOURCE_EXHAUSTED, 503 UNAVAILABLE
    for code in _RETRYABLE_CODES:
        if str(code) in err_str:
            return True
    for keyword in ("DEADLINE_EXCEEDED", "RESOURCE_EXHAUSTED", "UNAVAILABLE", "timeout"):
        if keyword.lower() in err_str.lower():
            return True
    return False


def _parse_outline(raw: str, topic: str) -> PresentationOutline:
    """Gemini JSON javobini PresentationOutline ga o'giradi."""
    raw = raw.strip()
    # Markdown kod bloki ichida kelsa tozalaymiz
    raw = re.sub(r"^```(?:json)?\s*", "", raw)
    raw = re.sub(r"\s*```$", "", raw)

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        logger.error("Gemini noto'g'ri JSON qaytardi: %s", raw[:300])
        raise ValueError("Gemini javobini parse qilib bo'lmadi.") from exc

    slides = [
        SlideContent(
            title=s.get("title", ""),
            bullets=s.get("bullets", []),
            speaker_note=s.get("speaker_note", ""),
        )
        for s in data.get("slides", [])
    ]

    if not slides:
        raise ValueError("Gemini bo'sh slayd ro'yxati qaytardi.")

    return PresentationOutline(topic=topic, slide_count=len(slides), slides=slides)


async def generate_outline(topic: str, slide_count: int) -> PresentationOutline:
    """Gemini orqali taqdimot tarkibini yaratadi (retry bilan)."""
    if not settings.gemini_api_key:
        raise RuntimeError("GEMINI_API_KEY .env faylida sozlanmagan.")

    client = _client()
    prompt = _OUTLINE_PROMPT.format(topic=topic, slide_count=slide_count)
    last_exc: Exception | None = None

    for attempt in range(_MAX_RETRIES):
        try:
            logger.info(
                "Gemini so'rovi yuborilmoqda (urinish %d/%d): mavzu=%r slayd=%d",
                attempt + 1, _MAX_RETRIES, topic, slide_count,
            )
            # Blocking Gemini call ni thread pool da ishlatamiz
            response = await asyncio.get_event_loop().run_in_executor(
                None,
                lambda: client.models.generate_content(
                    model="gemini-2.0-flash",
                    contents=prompt,
                    config=genai_types.GenerateContentConfig(
                        temperature=0.7,
                        max_output_tokens=4096,
                    ),
                ),
            )

            # Gemini ba'zida None qaytarishi mumkin (bloklanganida yoki bo'sh javobda)
            if not response.text:
                logger.error("Gemini bo'sh yoki bloklangan javob qaytardi.")
                raise ValueError("Gemini javob bermadi. Mavzuni o'zgartirib qayta urining.")

            outline = _parse_outline(response.text, topic)
            logger.info("Outline tayyor: %d ta slayd yaratildi.", len(outline.slides))
            return outline

        except ValueError:
            # Parse xatolari — retry qilishdan foyda yo'q
            raise
        except Exception as exc:
            last_exc = exc
            if _is_retryable_error(exc) and attempt < _MAX_RETRIES - 1:
                delay = _RETRY_DELAYS[attempt]
                logger.warning(
                    "Gemini so'rovi muvaffaqiyatsiz (urinish %d/%d): %s. "
                    "%d soniyadan so'ng qayta uriniladi...",
                    attempt + 1, _MAX_RETRIES, exc, delay,
                )
                await asyncio.sleep(delay)
            else:
                break

    # Barcha urinishlar muvaffaqiyatsiz
    logger.error("Gemini %d ta urinishdan so'ng javob bermadi: %s", _MAX_RETRIES, last_exc)
    raise RuntimeError(
        f"Gemini API so'rovi {_MAX_RETRIES} ta urinishdan so'ng bajarilmadi. "
        "Iltimos, biroz kuting va qayta urining."
    ) from last_exc
