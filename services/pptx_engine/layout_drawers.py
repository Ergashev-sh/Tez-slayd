"""Coordinate-specific native PowerPoint layout drawers."""
from __future__ import annotations

from .primitives import add_card, add_text
from .chart_builder import add_chart


def draw_cover(slide, item: dict, palette: dict) -> None:
    add_card(slide, 0.75, 1.25, 11.85, 4.85, fill=palette["card"], border=palette["border"])
    add_text(slide, item.get("tag", ""), 1.15, 1.65, 11.0, 0.45,
             size=12, color=palette["accent"], bold=True)
    add_text(slide, item.get("title", ""), 1.15, 2.35, 11.0, 1.35,
             size=38, color=palette["text"], bold=True)
    add_text(slide, item.get("subtitle", ""), 1.15, 4.25, 11.0, 1.0,
             size=18, color=palette["muted"])


def draw_split_image(slide, item: dict, palette: dict) -> None:
    add_card(slide, 0.75, 1.85, 5.75, 4.75, fill=palette["card"], border=palette["border"])
    add_card(slide, 6.85, 1.85, 5.75, 4.75, fill=palette["bg"], border=palette["border"])
    add_text(slide, item.get("title", ""), 1.15, 2.15, 4.95, 0.85,
             size=28, color=palette["text"], bold=True)
    add_text(slide, item.get("body", ""), 1.15, 3.25, 4.95, 2.25,
             size=16, color=palette["muted"])


def draw_bento_3(slide, item: dict, palette: dict) -> None:
    add_text(slide, item.get("title", ""), 0.75, 0.55, 11.85, 0.75,
             size=28, color=palette["text"], bold=True)
    cards = item.get("cards", [])[:3]
    for index, card in enumerate(cards):
        x = 0.75 + index * 4.05
        add_card(slide, x, 1.75, 3.65, 4.65, fill=palette["card"], border=palette["border"])
        add_text(slide, card.get("card_title", ""), x + 0.25, 2.15, 3.15, 0.75,
                 size=18, color=palette["accent"], bold=True)
        add_text(slide, card.get("card_text", ""), x + 0.25, 3.15, 3.15, 2.1,
                 size=14, color=palette["text"])


def draw_bento_4(slide, item: dict, palette: dict) -> None:
    add_text(slide, item.get("title", ""), 0.75, 0.55, 11.85, 0.75,
             size=28, color=palette["text"], bold=True)
    cards = item.get("cards", [])[:4]
    for index, card in enumerate(cards):
        x = 0.75 + (index % 2) * 6.05
        y = 1.75 + (index // 2) * 2.45
        add_card(slide, x, y, 5.65, 2.05, fill=palette["card"], border=palette["border"])
        add_text(slide, card.get("card_title", ""), x + 0.25, y + 0.25, 5.15, 0.55,
                 size=17, color=palette["accent"], bold=True)
        add_text(slide, card.get("card_text", ""), x + 0.25, y + 0.9, 5.15, 0.85,
                 size=13, color=palette["text"])


def draw_timeline(slide, item: dict, palette: dict) -> None:
    add_text(slide, item.get("title", ""), 0.75, 0.55, 11.85, 0.75,
             size=28, color=palette["text"], bold=True)
    steps = item.get("steps", [])[:4]
    for index, step in enumerate(steps):
        x = 0.75 + index * 3.05
        add_card(slide, x, 2.05, 2.7, 3.8, fill=palette["card"], border=palette["border"])
        add_text(slide, step.get("step_num", ""), x + 0.25, 2.35, 2.2, 0.5,
                 size=18, color=palette["accent"], bold=True)
        add_text(slide, step.get("step_title", ""), x + 0.25, 3.15, 2.2, 0.85,
                 size=16, color=palette["text"], bold=True)
        add_text(slide, step.get("step_desc", ""), x + 0.25, 4.15, 2.2, 1.25,
                 size=12, color=palette["muted"])


def draw_big_stats(slide, item: dict, palette: dict) -> None:
    add_text(slide, item.get("title", ""), 0.75, 0.55, 11.85, 0.75,
             size=28, color=palette["text"], bold=True)
    metrics = item.get("metrics", [])[:3]
    for index, metric in enumerate(metrics):
        x = 0.75 + index * 4.05
        add_card(slide, x, 1.85, 3.65, 4.55, fill=palette["card"], border=palette["border"])
        add_text(slide, metric.get("value", ""), x + 0.25, 2.25, 3.15, 1.25,
                 size=52, color=palette["accent"], bold=True)
        add_text(slide, metric.get("label", ""), x + 0.25, 3.75, 3.15, 0.55,
                 size=16, color=palette["text"], bold=True)
        add_text(slide, metric.get("subtext", ""), x + 0.25, 4.45, 3.15, 1.25,
                 size=12, color=palette["muted"])


def draw_comparison(slide, item: dict, palette: dict) -> None:
    add_text(slide, item.get("title", ""), 0.75, 0.55, 11.85, 0.75,
             size=28, color=palette["text"], bold=True)
    for index, key in enumerate(("left_col", "right_col")):
        column = item.get(key, {})
        x = 0.75 + index * 6.05
        add_card(slide, x, 1.75, 5.65, 4.65, fill=palette["card"], border=palette["border"])
        add_text(slide, column.get("header", ""), x + 0.25, 2.15, 5.15, 0.55,
                 size=18, color=palette["accent"], bold=True)
        add_text(slide, "\n".join(f"• {point}" for point in column.get("points", [])[:4]),
                 x + 0.25, 3.05, 5.15, 2.5,
                 size=14, color=palette["text"])


def draw_chart(slide, item: dict, palette: dict) -> None:
    add_text(slide, item.get("title", ""), 0.75, 0.55, 11.85, 0.75,
             size=28, color=palette["text"], bold=True)
    add_card(slide, 0.75, 1.75, 3.65, 4.65, fill=palette["card"], border=palette["border"])
    add_text(slide, item.get("insight_text", ""), 1.05, 2.15, 3.05, 3.5,
             size=16, color=palette["text"])
    add_chart(
        slide,
        item.get("labels", [])[:5],
        item.get("values", [])[:5],
        item.get("chart_type", "bar"),
        x=4.75,
        y=1.75,
        w=7.85,
        h=4.65,
    )
