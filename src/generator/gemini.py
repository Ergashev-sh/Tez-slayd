"""Gemini API orqali taqdimot outline va slayd mazmunini yaratish."""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field

from google import genai
from google.genai import types as genai_types

from src.config import settings

logger = logging.getLogger("tez-slayd.gemini")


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


def generate_outline(topic: str, slide_count: int) -> PresentationOutline:
    """Gemini orqali taqdimot tarkibini yaratadi."""
    if not settings.gemini_api_key:
        raise RuntimeError("GEMINI_API_KEY .env faylida sozlanmagan.")

    client = _client()
    prompt = _OUTLINE_PROMPT.format(topic=topic, slide_count=slide_count)

    logger.info("Gemini so'rovi yuborilmoqda: mavzu=%r slayd=%d", topic, slide_count)
    response = client.models.generate_content(
        model="gemini-2.0-flash",
        contents=prompt,
        config=genai_types.GenerateContentConfig(
            temperature=0.7,
            max_output_tokens=4096,
        ),
    )

    # Gemini ba'zida None qaytarishi mumkin (bloklanganida yoki bo'sh javobda)
    if not response.text:
        logger.error("Gemini bo'sh yoki bloklangan javob qaytardi.")
        raise ValueError("Gemini javob bermadi. Mavzuni o'zgartirib qayta urining.")

    raw = response.text.strip()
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

    logger.info("Outline tayyor: %d ta slayd yaratildi.", len(slides))
    return PresentationOutline(topic=topic, slide_count=len(slides), slides=slides)
