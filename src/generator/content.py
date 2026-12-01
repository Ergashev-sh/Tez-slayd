"""Gemini-powered presentation content generation."""

from __future__ import annotations

import json
from typing import Any

from google import genai
from google.genai import types

from src.config import settings
from src.gemini_retry import generate_content_with_retry


def validate_presentation(data: Any, slide_count: int) -> dict:
    """Validate the generated presentation structure."""

    if isinstance(slide_count, bool) or not isinstance(slide_count, int) or not 10 <= slide_count <= 25:
        raise ValueError("Slaydlar soni 10 dan 25 tagacha bo'lishi kerak.")

    if not isinstance(data, dict):
        raise ValueError("Gemini javobi JSON obyekt bo'lishi kerak.")

    for field in ("title", "subtitle", "language"):
        value = data.get(field)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"Taqdimotning '{field}' maydoni bo'sh.")

    outline = data.get("outline")
    if not isinstance(outline, list) or len(outline) != 3:
        raise ValueError("Reja aynan 3 ta asosiy bo'limdan iborat bo'lishi kerak.")

    if not all(isinstance(item, str) and item.strip() for item in outline):
        raise ValueError("Rejadagi bo'limlar matn ko'rinishida bo'lishi kerak.")

    slides = data.get("slides")
    if not isinstance(slides, list) or len(slides) != slide_count:
        raise ValueError(f"Aynan {slide_count} ta slayd yaratilishi kerak.")

    plan_content = slides[1].get("content") if isinstance(slides[1], dict) else None
    if not isinstance(plan_content, list) or len(plan_content) != 3:
        raise ValueError("Reja slaydida aynan 3 ta band bo'lishi kerak.")
    if [item.strip().casefold() for item in plan_content if isinstance(item, str)] != [
        item.strip().casefold() for item in outline
    ]:
        raise ValueError("Reja slaydi bandlari asosiy 3 ta reja bilan mos bo'lishi kerak.")

    expected_kinds = (
        ["title", "plan", "introduction"]
        + ["content"] * (slide_count - 6)
        + ["conclusion", "references", "thanks"]
    )

    for index, (slide, expected_kind) in enumerate(
        zip(slides, expected_kinds), start=1
    ):
        if not isinstance(slide, dict):
            raise ValueError(f"{index}-slayd noto'g'ri formatda.")

        if type(slide.get("number")) is not int or slide["number"] != index:
            raise ValueError(f"{index}-slayd raqami noto'g'ri.")

        if slide.get("kind") != expected_kind:
            raise ValueError(
                f"{index}-slayd turi '{expected_kind}' bo'lishi kerak."
            )

        title = slide.get("title")
        if not isinstance(title, str) or not title.strip():
            raise ValueError(f"{index}-slayd sarlavhasi bo'sh.")

        content = slide.get("content")
        if not isinstance(content, list) or not 1 <= len(content) <= 6:
            raise ValueError(
                f"{index}-slayd mazmuni 1 dan 6 tagacha fikrdan iborat bo'lishi kerak."
            )

        if not all(isinstance(item, str) and item.strip() for item in content):
            raise ValueError(f"{index}-slaydda bo'sh yoki noto'g'ri matn bor.")

        notes = slide.get("notes")
        if not isinstance(notes, str):
            raise ValueError(f"{index}-slayd izohi matn ko'rinishida bo'lishi kerak.")

    references = slides[-2]["content"]
    if len(references) < 3:
        raise ValueError("Manbalar slaydida kamida 3 ta manba bo'lishi kerak.")
    normalized_references = {
        " ".join(source.casefold().split()) for source in references
    }
    if len(normalized_references) < 3:
        raise ValueError("Manbalar slaydida kamida 3 ta takrorlanmaydigan manba bo'lishi kerak.")

    thanks_text = " ".join([slides[-1]["title"], *slides[-1]["content"]]).casefold()
    thanks_text = "".join(
        char for char in thanks_text if char.isalnum() or char.isspace()
    )
    if "etiboringiz uchun rahmat" not in " ".join(thanks_text.split()):
        raise ValueError("Oxirgi slaydda 'E'tiboringiz uchun rahmat' yozuvi bo'lishi kerak.")

    return data


def _build_prompt(topic: str, slide_count: int, language: str) -> str:
    content_count = slide_count - 6

    return f"""
Sen professional ilmiy taqdimot muallifisan.
Quyidagi mavzu bo'yicha PowerPoint uchun to'liq va mazmunli
taqdimot matnini yarat.

MAVZU: {topic}
SLAYDLAR SONI: {slide_count}
TIL: {language}

QAT'IY TUZILMA:
1. title — titul slaydi.
2. plan — aynan 3 ta asosiy reja.
3. introduction — kirish.
4 dan {3 + content_count} gacha — asosiy mazmun.
{slide_count - 2}. conclusion — alohida xulosa.
{slide_count - 1}. references — foydalanilgan manbalar.
{slide_count}. thanks — "E'tiboringiz uchun rahmat!"

Asosiy mazmun {content_count} ta slayddan iborat bo'lsin.
Uchta reja bo'limi mazmunan teng taqsimlansin.
Har bir slaydda 3-5 ta qisqa, lekin mazmunli fikr bo'lsin.
Bir xil fikrlarni turli slaydlarda takrorlama.
Ilmiy aniqlik, mantiqiy izchillik va mavzuga mos terminlardan foydalan.
Kirish va xulosa asosiy mazmunni takrorlamasin.
Titul slaydida mavzu nomi va qisqa izoh bo'lsin.
Manbalar slaydida kamida 3 ta ishonchli manba keltir.
Manba ma'lumotlarini to'qib chiqarma; aniq bilmagan URL yoki
muallif ma'lumotlarini o'ylab topma.

FAQAT quyidagi JSON tuzilmasida javob ber.
Markdown yoki izoh yozma:

{{
  "title": "Taqdimot nomi",
  "subtitle": "Qisqa izoh",
  "language": "{language}",
  "outline": [
    "Birinchi reja",
    "Ikkinchi reja",
    "Uchinchi reja"
  ],
  "slides": [
    {{
      "number": 1,
      "kind": "title",
      "title": "Slayd sarlavhasi",
      "content": ["Qisqa izoh"],
      "notes": "Taqdimotchi uchun izoh"
    }}
  ]
}}

slides massivida aynan {slide_count} ta element bo'lsin.
Har bir elementda number, kind, title, content va notes bo'lsin.
kind qiymatlari: title, plan, introduction, content,
conclusion, references, thanks.
"""


def generate_presentation_content(
    topic: str,
    slide_count: int = 10,
    language: str = "O'zbek",
) -> dict:
    """Generate and validate presentation content with Gemini."""

    if not isinstance(topic, str):
        raise ValueError("Mavzu matn ko'rinishida bo'lishi kerak.")

    topic = topic.strip()
    if len(topic) < 3:
        raise ValueError("Mavzu kamida 3 ta belgidan iborat bo'lishi kerak.")

    if len(topic) > 500:
        raise ValueError("Mavzu 500 belgidan oshmasligi kerak.")

    if isinstance(slide_count, bool) or not isinstance(slide_count, int) or not 10 <= slide_count <= 25:
        raise ValueError("Slaydlar soni 10 dan 25 tagacha bo'lishi kerak.")

    if not isinstance(language, str) or not language.strip():
        raise ValueError("Taqdimot tili ko'rsatilishi kerak.")

    if not settings.gemini_api_key:
        raise RuntimeError("GEMINI_API_KEY sozlanmagan.")

    client = genai.Client(api_key=settings.gemini_api_key)

    model_name = "gemini-3.8-flash"
    response = generate_content_with_retry(
        client,
        model=model_name,
        contents=_build_prompt(topic, slide_count, language),
        config=types.GenerateContentConfig(
            temperature=0.4,
            response_mime_type="application/json",
        ),
    )

    if not response.text:
        raise RuntimeError("Gemini bo'sh javob qaytardi.")

    try:
        data = json.loads(response.text)
    except json.JSONDecodeError as exc:
        raise ValueError("Gemini javobi to'g'ri JSON formatida emas.") from exc

    return validate_presentation(data, slide_count)
