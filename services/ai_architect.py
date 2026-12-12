"""Two-stage AI architecture for Gamma-level presentation content."""
from __future__ import annotations

import json
import math
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


LayoutType = Literal[
    "cover",
    "split_image",
    "bento_3",
    "bento_4",
    "timeline_steps",
    "big_stats",
    "comparison",
    "chart_insight",
]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class OutlineSlide(StrictModel):
    title: str = Field(min_length=1, max_length=55)
    purpose: str = Field(min_length=1, max_length=180)
    layout_type: LayoutType


class PresentationOutline(StrictModel):
    topic: str = Field(min_length=1, max_length=300)
    slide_count: int = Field(ge=10, le=25)
    slides: list[OutlineSlide]

    @field_validator("slides")
    @classmethod
    def validate_slide_count(cls, slides: list[OutlineSlide], info) -> list[OutlineSlide]:
        slide_count = info.data.get("slide_count")
        if slide_count is not None and len(slides) != slide_count:
            raise ValueError("slides soni slide_count qiymatiga teng bo‘lishi kerak.")
        return slides


class Card(StrictModel):
    icon: str = Field(min_length=1, max_length=50)
    card_title: str = Field(min_length=1, max_length=35)
    card_text: str = Field(min_length=1, max_length=110)


class CardSmall(StrictModel):
    icon: str = Field(min_length=1, max_length=50)
    card_title: str = Field(min_length=1, max_length=30)
    card_text: str = Field(min_length=1, max_length=90)


class Step(StrictModel):
    step_num: str = Field(pattern=r"^(0[1-9]|[1-9][0-9])$")
    step_title: str = Field(min_length=1, max_length=35)
    step_desc: str = Field(min_length=1, max_length=100)


class Metric(StrictModel):
    value: str = Field(min_length=1, max_length=20)
    label: str = Field(min_length=1, max_length=35)
    subtext: str = Field(min_length=1, max_length=70)


class ComparisonColumn(StrictModel):
    header: str = Field(min_length=1, max_length=30)
    points: list[str] = Field(min_length=3, max_length=4)

    @field_validator("points")
    @classmethod
    def validate_points(cls, points: list[str]) -> list[str]:
        cleaned = [str(value).strip() for value in points]
        if any(not value or len(value) > 65 for value in cleaned):
            raise ValueError("Har bir taqqoslash bandi 1–65 belgi oralig‘ida bo‘lishi kerak.")
        return cleaned


class CoverSlide(StrictModel):
    layout_type: Literal["cover"] = "cover"
    title: str = Field(min_length=1, max_length=55)
    subtitle: str = Field(min_length=1, max_length=110)
    tag: str = Field(min_length=1, max_length=25)
    image_query: str = Field(min_length=1, max_length=100)


class SplitImageSlide(StrictModel):
    layout_type: Literal["split_image"] = "split_image"
    title: str = Field(min_length=1, max_length=50)
    body: str = Field(min_length=1, max_length=220)
    highlights: list[str] = Field(min_length=1, max_length=3)
    image_position: Literal["left", "right"]
    image_query: str = Field(min_length=1, max_length=100)

    @field_validator("highlights")
    @classmethod
    def validate_highlights(cls, highlights: list[str]) -> list[str]:
        cleaned = [str(value).strip() for value in highlights]
        if any(not value or len(value) > 45 for value in cleaned):
            raise ValueError("Har bir highlight 1–45 belgi oralig‘ida bo‘lishi kerak.")
        return cleaned


class Bento3Slide(StrictModel):
    layout_type: Literal["bento_3"] = "bento_3"
    title: str = Field(min_length=1, max_length=50)
    cards: list[Card] = Field(min_length=3, max_length=3)


class Bento4Slide(StrictModel):
    layout_type: Literal["bento_4"] = "bento_4"
    title: str = Field(min_length=1, max_length=50)
    cards: list[CardSmall] = Field(min_length=4, max_length=4)


class TimelineStepsSlide(StrictModel):
    layout_type: Literal["timeline_steps"] = "timeline_steps"
    title: str = Field(min_length=1, max_length=50)
    steps: list[Step] = Field(min_length=3, max_length=4)


class BigStatsSlide(StrictModel):
    layout_type: Literal["big_stats"] = "big_stats"
    title: str = Field(min_length=1, max_length=50)
    metrics: list[Metric] = Field(min_length=3, max_length=3)


class ComparisonSlide(StrictModel):
    layout_type: Literal["comparison"] = "comparison"
    title: str = Field(min_length=1, max_length=50)
    left_col: ComparisonColumn
    right_col: ComparisonColumn


class ChartInsightSlide(StrictModel):
    layout_type: Literal["chart_insight"] = "chart_insight"
    title: str = Field(min_length=1, max_length=50)
    insight_text: str = Field(min_length=1, max_length=180)
    chart_type: Literal["bar", "pie"]
    labels: list[str] = Field(min_length=4, max_length=5)
    values: list[float] = Field(min_length=4, max_length=5)

    @field_validator("labels")
    @classmethod
    def validate_labels(cls, labels: list[str]) -> list[str]:
        cleaned = [str(item).strip() for item in labels]
        if any(len(item) > 50 for item in cleaned):
            raise ValueError("Har bir chart label 50 belgidan oshmasligi kerak.")
        return cleaned

    @field_validator("values")
    @classmethod
    def validate_values(cls, values: list[float]) -> list[float]:
        if any(not math.isfinite(float(value)) for value in values):
            raise ValueError("Chart qiymatlari chekli son bo‘lishi kerak.")
        return values


ALTERNATIVE_LAYOUTS: dict[str, tuple[str, ...]] = {
    "cover": ("big_stats", "split_image"),
    "split_image": ("bento_3", "timeline_steps"),
    "bento_3": ("timeline_steps", "comparison"),
    "bento_4": ("bento_3", "comparison"),
    "timeline_steps": ("bento_3", "chart_insight"),
    "big_stats": ("bento_4", "chart_insight"),
    "comparison": ("bento_3", "split_image"),
    "chart_insight": ("big_stats", "bento_4"),
}


def prevent_layout_repetition(slides: list[dict]) -> list[dict]:
    """Replace every consecutive duplicate layout in a normalized copy."""
    result = [dict(slide) for slide in slides]
    for index in range(1, len(result)):
        current = str(result[index].get("layout_type") or "")
        previous = str(result[index - 1].get("layout_type") or "")
        if current == previous:
            for candidate in ALTERNATIVE_LAYOUTS.get(current, ("bento_3",)):
                following = str(result[index + 1].get("layout_type") or "") if index + 1 < len(result) else ""
                if candidate != previous and candidate != following:
                    result[index]["layout_type"] = candidate
                    break
    return result


LAYOUT_PROMPTS: dict[str, str] = {
    "cover": "title max 55; subtitle max 110; tag max 25; image_query 2-3 inglizcha so‘z.",
    "split_image": "title max 50; body max 220; highlights max 3, har biri max 45; image_position left/right; image_query.",
    "bento_3": "title max 50; cards aynan 3: icon, card_title max 35, card_text max 110.",
    "bento_4": "title max 50; cards aynan 4: icon, card_title max 30, card_text max 90.",
    "timeline_steps": "title max 50; steps 3 yoki 4: step_num 01/02..., step_title max 35, step_desc max 100.",
    "big_stats": "title max 50; metrics aynan 3: value, label max 35, subtext max 70.",
    "comparison": "title max 50; left_col/right_col header max 30, points 3-4 ta har biri max 65.",
    "chart_insight": "title max 50; insight_text max 180; chart_type bar/pie; labels 4-5; values 4-5 son.",
}


def build_outline_prompt(topic: str, slide_count: int) -> str:
    return (
        "Taqdimot uchun avval outline qaytar. "
        "Faqat JSON obyekt: {\"topic\":\"...\",\"slide_count\":N,\"slides\":["
        "{\"title\":\"...\",\"purpose\":\"...\",\"layout_type\":\"...\"}]}. "
        f"Mavzu: {topic}; slaydlar: {slide_count}. "
        "layout_type faqat cover, split_image, bento_3, bento_4, timeline_steps, "
        "big_stats, comparison, chart_insight bo‘lsin. "
        "Birinchi slayd cover, oxirgi references/thanks uchun mos layout bo‘lsin; "
        "ketma-ket bir xil layout ishlatmang."
    )


def build_slides_prompt(outline: PresentationOutline) -> str:
    rules = "\n".join(f"- {name}: {rule}" for name, rule in LAYOUT_PROMPTS.items())
    return (
        "Tasdiqlangan reja asosida to‘liq slayd JSON kontentini qaytar. "
        "Faqat {\"slides\":[...]} JSON obyektini qaytar. "
        "Har bir elementda layout_type va quyidagi maydonlar bo‘lsin:\n"
        f"{rules}\n"
        "Belgi limitlarini qattiq saqla, matnni qisqartir. "
        f"Outline: {outline.model_dump_json(ensure_ascii=False)}"
    )


def parse_json_object(raw: str) -> dict:
    text = raw.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
    value = json.loads(text)
    if not isinstance(value, dict):
        raise ValueError("AI javobi JSON obyekt bo‘lishi kerak.")
    return value


def validate_outline(payload: dict) -> PresentationOutline:
    return PresentationOutline.model_validate(payload)


def validate_slide_payload(payload: dict) -> StrictModel:
    layout_type = payload.get("layout_type")
    models = {
        "cover": CoverSlide,
        "split_image": SplitImageSlide,
        "bento_3": Bento3Slide,
        "bento_4": Bento4Slide,
        "timeline_steps": TimelineStepsSlide,
        "big_stats": BigStatsSlide,
        "comparison": ComparisonSlide,
        "chart_insight": ChartInsightSlide,
    }
    model = models.get(layout_type)
    if model is None:
        raise ValueError(f"Noma’lum layout_type: {layout_type}")
    return model.model_validate(payload)


class AIArchitect:
    """AI provider-neutral two-stage presentation architect."""

    def __init__(self, provider) -> None:
        self.provider = provider

    async def generate_outline(self, topic: str, slide_count: int) -> PresentationOutline:
        raw = await self.provider.generate_json(
            build_outline_prompt(topic, slide_count),
            max_output_tokens=8192,
        )
        return validate_outline(parse_json_object(raw))

    async def generate_slides_content(self, outline: PresentationOutline) -> list[dict]:
        raw = await self.provider.generate_json(
            build_slides_prompt(outline),
            max_output_tokens=16384,
        )
        payload = parse_json_object(raw)
        slides = payload.get("slides")
        if not isinstance(slides, list) or len(slides) != outline.slide_count:
            raise ValueError("AI slides soni outline slide_count qiymatiga teng emas.")
        validated = []
        for slide in slides:
            if not isinstance(slide, dict):
                raise ValueError("Har bir slayd JSON obyekt bo‘lishi kerak.")
            validated.append(validate_slide_payload(slide).model_dump())
        return prevent_layout_repetition(validated)
