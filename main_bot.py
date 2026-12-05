"""
Tez Slayd Bot — bitta faylda to'liq amalga oshirish.

Ishga tushirish:
    pip install aiogram python-dotenv google-genai python-pptx Pillow --break-system-packages
    python main_bot.py

.env fayli (loyiha papkasida):
    BOT_TOKEN=...
    GEMINI_API_KEY=...
    ADMIN_ID=...                           # admin Telegram ID (majburiy — to'lov tasdiqlash uchun)
    CARD_NUMBER=8600123412341234           # to'lov qabul qilinadigan karta raqami
    CARD_HOLDER=Shoxrux E.                # karta egasining ismi
    DATABASE_PATH=data/tez_slayd.sqlite3   # ixtiyoriy
    LOG_LEVEL=INFO                         # ixtiyoriy

To'lov oqimi:
    1. Foydalanuvchi /create → mavzu → slayd soni → tasdiqlash
    2. Bot to'lov ma'lumotlarini yuboradi (karta raqam, summa)
    3. Foydalanuvchi chek (screenshot) yuboradi
    4. Admin chekni ko'rib ✅ yoki ❌ bosmdi
    5. Tasdiqlansa — taqdimot yaratiladi va yuboriladi
"""

from __future__ import annotations

# ============================================================
# Standart kutubxonalar
# ============================================================
import asyncio
import json
import logging
import math
import os
import re
import sqlite3
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from html import escape
from io import BytesIO
from pathlib import Path
from typing import Iterator

# ============================================================
# Uchinchi tomon kutubxonalar
# ============================================================
from dotenv import load_dotenv

from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from google import genai
from google.genai import types as genai_types

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.enum.text import MSO_AUTO_SIZE, PP_ALIGN
from pptx.util import Inches, Pt

from slide_structure import get_slide_structure
from src.billing import wallet

# ============================================================
# SOZLAMALAR
# ============================================================

ROOT_DIR = Path(__file__).resolve().parent
load_dotenv(ROOT_DIR / ".env")


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


@dataclass(frozen=True, slots=True)
class Settings:
    bot_token: str = _env("BOT_TOKEN")
    admin_id: int | None = int(_env("ADMIN_ID")) if _env("ADMIN_ID").isdigit() else None
    gemini_api_key: str = _env("GEMINI_API_KEY")
    card_number: str = _env("CARD_NUMBER", "0000 0000 0000 0000")
    card_holder: str = _env("CARD_HOLDER", "Karta egasi")
    app_env: str = _env("APP_ENV", "production")
    # Independent Telegram webhook secret. Set explicitly in .env so it can be
    # rotated without touching BOT_TOKEN. Left empty here on purpose: webhook_app.py
    # falls back to a deterministic (non-rotatable) value and logs a warning when
    # this is unset, instead of silently hiding a production misconfiguration.
    webhook_secret: str = _env("WEBHOOK_SECRET")
    database_path: Path = Path(_env("DATABASE_PATH", "data/tez_slayd.sqlite3"))
    log_level: str = _env("LOG_LEVEL", "INFO").upper()

    def resolved_database_path(self) -> Path:
        path = self.database_path
        return path if path.is_absolute() else ROOT_DIR / path

    def validate(self) -> None:
        if not self.bot_token:
            raise RuntimeError("BOT_TOKEN .env faylida sozlanmagan.")
        if not self.gemini_api_key:
            raise RuntimeError("GEMINI_API_KEY .env faylida sozlanmagan.")
        if not self.admin_id:
            raise RuntimeError("ADMIN_ID .env faylida sozlanmagan (to'lov tasdiqlash uchun kerak).")
        if self.log_level not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
            raise RuntimeError("LOG_LEVEL noto'g'ri qiymat.")

    def require_polling_allowed(self) -> None:
        """Refuse to start a second, conflicting bot runtime in production.

        The project standardizes on a single Telegram runtime: the webhook
        served through wsgi.py/webhook_app.py. Running main_bot.py's polling
        loop (which registers the full legacy in-chat order/payment routers)
        at the same time as the webhook would mean two processes racing to
        handle the same updates and the same wallet debits. Polling stays
        available for local development only.
        """
        if self.app_env == "production" and _env("ALLOW_POLLING") != "1":
            raise RuntimeError(
                "main_bot.py polling rejimida production (APP_ENV=production) da "
                "ishga tushirilmaydi — production uchun yagona runtime webhook_app.py "
                "/ wsgi.py hisoblanadi (ikkita parallel bot instansi balansni "
                "ikki marta yechib qo'yishi mumkin). Lokal test uchun APP_ENV=development "
                "qiling yoki ongli ravishda ALLOW_POLLING=1 bering."
            )


settings = Settings()


# ============================================================
# LOGGING
# ============================================================

def configure_logging() -> None:
    level = getattr(logging, settings.log_level, logging.INFO)
    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    logging.getLogger("aiogram").setLevel(level)


# ============================================================
# MA'LUMOTLAR BAZASI
# ============================================================

@contextmanager
def _db_connection() -> Iterator[sqlite3.Connection]:
    database_path = settings.resolved_database_path()
    database_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(database_path, timeout=15)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        with conn:
            yield conn
    finally:
        conn.close()


def init_db() -> None:
    with _db_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                telegram_id  INTEGER PRIMARY KEY,
                username     TEXT,
                first_name   TEXT NOT NULL DEFAULT '',
                last_name    TEXT NOT NULL DEFAULT '',
                created_at   TEXT NOT NULL,
                last_seen_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_users_created_at ON users(created_at)"
        )
        # To'lovlar jadvali
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS payments (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                telegram_id  INTEGER NOT NULL,
                topic        TEXT NOT NULL,
                slide_count  INTEGER NOT NULL,
                amount       INTEGER NOT NULL,
                status       TEXT NOT NULL DEFAULT 'pending',
                receipt_file_id TEXT,
                created_at   TEXT NOT NULL,
                updated_at   TEXT NOT NULL,
                FOREIGN KEY(telegram_id) REFERENCES users(telegram_id)
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_payments_status ON payments(status)"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_payments_telegram_id ON payments(telegram_id)"
        )
        wallet.ensure_wallet_schema(conn)
        from src.bot.storage import ensure_fsm_schema
        ensure_fsm_schema(conn)
        from src.templates.builtin import seed_builtin_templates
        template_problems = seed_builtin_templates(conn)
        if template_problems:
            logging.getLogger("tez-slayd.templates").error(
                "Built-in template manifest validation failed: %s", template_problems
            )


# --- To'lov narxlari (so'mda) ---
PRICES: dict[int, int] = {
    8: 4000,
    10: 5000,
    12: 5500,
    15: 6500,
    20: 8000,
}


def create_payment(telegram_id: int, topic: str, slide_count: int, amount: int) -> int:
    """Yangi to'lov yaratadi va ID qaytaradi."""
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with _db_connection() as conn:
        cur = conn.execute(
            """
            INSERT INTO payments (telegram_id, topic, slide_count, amount, status, created_at, updated_at)
            VALUES (?, ?, ?, ?, 'pending', ?, ?)
            """,
            (telegram_id, topic, slide_count, amount, now, now),
        )
        return cur.lastrowid


def get_payment(payment_id: int) -> sqlite3.Row | None:
    with _db_connection() as conn:
        return conn.execute(
            "SELECT * FROM payments WHERE id = ?", (payment_id,)
        ).fetchone()


def update_payment_status(payment_id: int, status: str, receipt_file_id: str | None = None) -> None:
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with _db_connection() as conn:
        conn.execute(
            """
            UPDATE payments
            SET status = ?, receipt_file_id = COALESCE(?, receipt_file_id), updated_at = ?
            WHERE id = ?
            """,
            (status, receipt_file_id, now, payment_id),
        )


def upsert_user(
    telegram_id: int,
    username: str | None,
    first_name: str | None,
    last_name: str | None,
) -> None:
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with _db_connection() as conn:
        conn.execute(
            """
            INSERT INTO users (telegram_id, username, first_name, last_name, created_at, last_seen_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(telegram_id) DO UPDATE SET
                username     = excluded.username,
                first_name   = excluded.first_name,
                last_name    = excluded.last_name,
                last_seen_at = excluded.last_seen_at
            """,
            (telegram_id, username, first_name or "", last_name or "", now, now),
        )


def count_users() -> int:
    with _db_connection() as conn:
        row = conn.execute("SELECT COUNT(*) AS total FROM users").fetchone()
        return int(row["total"])


# ============================================================
# GEMINI — TAQDIMOT TARKIBINI YARATISH
# ============================================================

_MAX_RETRIES = 3
_RETRY_DELAYS = [5, 15, 30]
_RETRYABLE_CODES = {429, 500, 502, 503, 504}

_OUTLINE_PROMPT = """\
Sen professional taqdimot yozuvchisisan. Quyidagi mavzu bo'yicha {slide_count} ta slaydli \
PowerPoint taqdimot uchun tarkib yaratib ber.

Mavzu: {topic}

Qoidalar:
- Birinchi slayd — muqova (sarlavha + qisqa tavsif).
- Oxirgi slayd — "E'tiboringiz uchun rahmat" (hech qanday matn yo'q, faqat shu sarlavha).
- Oxiridan oldingi slayd — xulosa.
- Qolgan slaydlar — asosiy kontent, mantiqiy ketma-ketlikda.
- Oddiy kontent slaydida 3–5 ta, vizual tuzilmali slaydda 1–3 ta qisqa va takrorlanmaydigan bullet bo'lsin.
- Faqat bullet ro'yxati bilan cheklanma: mazmunga mos 2–4 slaydda vizual tuzilma tanla.
- visual_type qiymati: content, comparison, process, timeline, table, chart yoki image.
- comparison uchun comparison_sides ichida aynan 2 ta obyekt: title, body, bullets.
- process/timeline uchun steps ichida 2–8 ta obyekt: date (ixtiyoriy), title, body.
- table uchun rows ichida 2–8 qator, har qatorda bir xil 2–5 ustun bo'lsin.
- chart uchun values ichida 2–8 obyekt: label, numeric value, unit (ixtiyoriy). Raqamlarni o'ylab topma; mavzuda ishonchli raqam bo'lmasa chart tanlama.
- image uchun image_alt maydonida slaydga mos rasm mazmunini qisqa tasvirla; URL yaratma.
- Kerak bo'lmagan strukturaviy maydonlarni umuman yuborma. Har bir slayd uchun speaker_note ham yoz.
- Birinchi slayd — muqova. Oxirgi slayd — faqat "E'tiboringiz uchun rahmat". Oxiridan oldingi slayd — xulosa.
- Barcha matn o'zbek tilida bo'lsin. Fakt va statistikani to'qib chiqarmagin.

Faqat JSON qaytarasan, boshqa hech narsa yozma. Format:
{{
  "slides": [
    {{
      "title": "Slayd sarlavhasi",
      "subtitle": "Muqova uchun qisqa izoh",
      "visual_type": "content",
      "bullets": ["birinchi nuqta", "ikkinchi nuqta", "uchinchi nuqta"],
      "comparison_sides": [],
      "steps": [],
      "rows": [],
      "values": [],
      "image_alt": "",
      "speaker_note": "Slayd bo'yicha qisqa izoh"
    }}
  ]
}}
"""


@dataclass
class SlideContent:
    title: str
    bullets: list[str] = field(default_factory=list)
    speaker_note: str = ""
    subtitle: str = ""
    visual_type: str = "content"
    rows: list[list[str]] = field(default_factory=list)
    comparison_sides: list[dict] = field(default_factory=list)
    steps: list[dict] = field(default_factory=list)
    values: list[dict] = field(default_factory=list)
    quote: str = ""
    attribution: str = ""
    image_alt: str = ""


@dataclass
class PresentationOutline:
    topic: str
    slide_count: int
    slides: list[SlideContent] = field(default_factory=list)


def _gemini_client() -> genai.Client:
    return genai.Client(api_key=settings.gemini_api_key)


def _is_retryable(exc: Exception) -> bool:
    err = str(exc)
    for code in _RETRYABLE_CODES:
        if str(code) in err:
            return True
    for kw in ("DEADLINE_EXCEEDED", "RESOURCE_EXHAUSTED", "UNAVAILABLE", "timeout"):
        if kw.lower() in err.lower():
            return True
    return False


def _parse_outline(
    raw: str,
    topic: str,
    expected_slide_count: int,
) -> PresentationOutline:
    """Parse and enforce the production AI outline contract before rendering."""
    get_slide_structure(expected_slide_count)
    raw = raw.strip()
    raw = re.sub(r"^```(?:json)?\s*", "", raw)
    raw = re.sub(r"\s*```$", "", raw)
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        logging.getLogger("tez-slayd.gemini").error("Noto'g'ri JSON: %s", raw[:300])
        raise ValueError("Gemini javobini parse qilib bo'lmadi.") from exc

    if not isinstance(data, dict):
        raise ValueError("Gemini javobi JSON obyekt bo‘lishi kerak.")
    raw_slides = data.get("slides")
    if not isinstance(raw_slides, list) or len(raw_slides) != expected_slide_count:
        actual = len(raw_slides) if isinstance(raw_slides, list) else 0
        raise ValueError(
            f"Gemini aynan {expected_slide_count} ta slayd qaytarishi kerak; hozir {actual} ta."
        )

    slides: list[SlideContent] = []
    seen_titles: set[str] = set()
    for index, item in enumerate(raw_slides, start=1):
        if not isinstance(item, dict):
            raise ValueError(f"{index}-slayd JSON obyekt bo‘lishi kerak.")
        title = item.get("title")
        bullets = item.get("bullets")
        note = item.get("speaker_note", "")
        if not isinstance(title, str) or not title.strip():
            raise ValueError(f"{index}-slayd sarlavhasi bo‘sh yoki noto‘g‘ri.")
        normalized_title = " ".join(title.casefold().split())
        if len(title.strip()) > 120:
            raise ValueError(f"{index}-slayd sarlavhasi juda uzun.")
        if normalized_title in seen_titles and index != expected_slide_count:
            raise ValueError(f"{index}-slaydda takrorlangan sarlavha bor.")
        seen_titles.add(normalized_title)
        if not isinstance(bullets, list):
            raise ValueError(f"{index}-slayd bullets ro‘yxati bo‘lishi kerak.")
        if not all(isinstance(value, str) and value.strip() for value in bullets):
            raise ValueError(f"{index}-slaydda bo‘sh yoki noto‘g‘ri bullet bor.")
        if any(len(value.strip()) > 220 for value in bullets):
            raise ValueError(f"{index}-slaydda juda uzun bullet bor.")
        normalized_bullets = [" ".join(value.casefold().split()) for value in bullets]
        if len(normalized_bullets) != len(set(normalized_bullets)):
            raise ValueError(f"{index}-slaydda takrorlangan bullet bor.")
        if not isinstance(note, str):
            raise ValueError(f"{index}-slayd speaker_note matn bo‘lishi kerak.")
        if index == 1:
            if len(bullets) > 3:
                raise ValueError("Muqova slaydida ko‘pi bilan 3 ta qisqa izoh bo‘lishi mumkin.")
        elif index == expected_slide_count:
            if bullets:
                raise ValueError("Yakuniy rahmat slaydida bullet matnlari bo‘lmasligi kerak.")
            normalized_title = re.sub(r"[^a-z]+", " ", title.casefold().replace("‘", "").replace("’", "").replace("'", ""))
            if "etiboringiz uchun rahmat" not in " ".join(normalized_title.split()):
                raise ValueError("Oxirgi slayd sarlavhasi 'E’tiboringiz uchun rahmat' bo‘lishi kerak.")
        raw_visual_type = item.get("visual_type", "content")
        structured_visual = isinstance(raw_visual_type, str) and raw_visual_type in {
            "comparison", "process", "timeline", "table", "chart", "image"
        }
        if index not in (1, expected_slide_count):
            if structured_visual and not 1 <= len(bullets) <= 3:
                raise ValueError(f"{index}-slaydda vizual tuzilma uchun 1–3 ta bullet bo‘lishi kerak.")
            if not structured_visual and not 3 <= len(bullets) <= 5:
                raise ValueError(f"{index}-slaydda 3 tadan 5 tagacha mazmunli bullet bo‘lishi kerak.")
        visual_type = raw_visual_type
        if not isinstance(visual_type, str) or visual_type not in {
            "content", "comparison", "process", "timeline", "table", "chart", "image"
        }:
            visual_type = "content"

        raw_rows = item.get("rows", [])
        rows: list[list[str]] = []
        if isinstance(raw_rows, list) and 2 <= len(raw_rows) <= 8:
            candidate = [[str(cell).strip() for cell in row[:5]] for row in raw_rows
                         if isinstance(row, list)]
            if (len(candidate) == len(raw_rows) and 2 <= len(candidate[0]) <= 5
                    and all(len(row) == len(candidate[0]) for row in candidate)
                    and all(any(cell for cell in row) for row in candidate)):
                rows = candidate

        raw_sides = item.get("comparison_sides", [])
        comparison_sides: list[dict] = []
        if isinstance(raw_sides, list) and len(raw_sides) == 2:
            for side in raw_sides:
                if not isinstance(side, dict):
                    comparison_sides = []
                    break
                side_title = str(side.get("title") or "").strip()
                side_body = str(side.get("body") or side.get("text") or "").strip()
                side_bullets = side.get("bullets", [])
                if not isinstance(side_bullets, list):
                    comparison_sides = []
                    break
                comparison_sides.append({
                    "title": side_title,
                    "body": side_body,
                    "bullets": [str(value).strip() for value in side_bullets[:5]
                                if isinstance(value, str) and value.strip()],
                })
            if len(comparison_sides) != 2 or not all(
                side["title"] or side["body"] or side["bullets"] for side in comparison_sides
            ):
                comparison_sides = []

        raw_steps = item.get("steps", [])
        steps: list[dict] = []
        if isinstance(raw_steps, list) and 2 <= len(raw_steps) <= 8:
            for step in raw_steps:
                if not isinstance(step, dict):
                    steps = []
                    break
                date = str(step.get("date") or step.get("year") or "").strip()
                step_title = str(step.get("title") or step.get("label") or "").strip()
                body = str(step.get("body") or step.get("text") or "").strip()
                if not (date or step_title or body):
                    steps = []
                    break
                steps.append({"date": date, "title": step_title, "body": body})

        raw_values = item.get("values", [])
        values: list[dict] = []
        if isinstance(raw_values, list) and 2 <= len(raw_values) <= 8:
            for value in raw_values:
                if not isinstance(value, dict):
                    values = []
                    break
                number = value.get("value")
                label = str(value.get("label") or "").strip()
                unit = str(value.get("unit") or "").strip()
                if isinstance(number, bool) or not isinstance(number, (int, float)) or not label:
                    values = []
                    break
                values.append({"label": label, "value": number, "unit": unit})

        slides.append(SlideContent(
            title=title.strip(),
            bullets=bullets,
            speaker_note=note.strip(),
            subtitle=str(item.get("subtitle") or "").strip(),
            visual_type=visual_type,
            rows=rows,
            comparison_sides=comparison_sides,
            steps=steps,
            values=values,
            quote=str(item.get("quote") or "").strip(),
            attribution=str(item.get("attribution") or "").strip(),
            image_alt=str(item.get("image_alt") or "").strip(),
        ))

    return PresentationOutline(
        topic=topic,
        slide_count=expected_slide_count,
        slides=slides,
    )


async def generate_outline(topic: str, slide_count: int) -> PresentationOutline:
    """Gemini orqali taqdimot tarkibini yaratadi (avtomatik retry bilan)."""
    log = logging.getLogger("tez-slayd.gemini")
    get_slide_structure(slide_count)
    client = _gemini_client()
    prompt = _OUTLINE_PROMPT.format(topic=topic, slide_count=slide_count)
    last_exc: Exception | None = None

    for attempt in range(_MAX_RETRIES):
        try:
            log.info("Gemini so'rovi (urinish %d/%d): mavzu=%r", attempt + 1, _MAX_RETRIES, topic)
            response = await asyncio.get_event_loop().run_in_executor(
                None,
                lambda: client.models.generate_content(
                    model="gemini-3.5-flash-lite",
                    contents=prompt,
                    config=genai_types.GenerateContentConfig(
                        max_output_tokens=4096,
                    ),
                ),
            )
            if not response.text:
                raise ValueError("Gemini javob bermadi. Mavzuni o'zgartirib qayta urining.")
            outline = _parse_outline(response.text, topic, slide_count)
            log.info("Outline tayyor: %d ta slayd.", len(outline.slides))
            return outline

        except ValueError:
            raise
        except Exception as exc:
            last_exc = exc
            if _is_retryable(exc) and attempt < _MAX_RETRIES - 1:
                delay = _RETRY_DELAYS[attempt]
                log.warning("Gemini xato (urinish %d/%d): %s. %ds dan so'ng qayta...",
                            attempt + 1, _MAX_RETRIES, exc, delay)
                await asyncio.sleep(delay)
            else:
                break

    raise RuntimeError(
        f"Gemini API {_MAX_RETRIES} ta urinishdan so'ng javob bermadi. Keyinroq urining."
    ) from last_exc


# ============================================================
# QUALITY ENGINE — MATN CHIQIB KETISHINI TEKSHIRISH
# ============================================================

EMU_PER_POINT = 12700
DEFAULT_FONT_PT = 18.0
MIN_FONT_PT = 8.5
CHAR_WIDTH_FACTOR = 0.53
LINE_HEIGHT_FACTOR = 1.2


@dataclass
class QualityReport:
    text_shapes_checked: int = 0
    text_shapes_adjusted: int = 0
    text_shapes_at_minimum: int = 0
    out_of_bounds_shapes: int = 0
    warnings: list[str] | None = None

    def to_dict(self) -> dict:
        result = asdict(self)
        result["warnings"] = result["warnings"] or []
        return result


def _shape_children(shape):
    if getattr(shape, "shape_type", None) == MSO_SHAPE_TYPE.GROUP:
        yield from shape.shapes


def _iter_shapes(shapes):
    for shape in shapes:
        yield shape
        yield from _iter_shapes(_shape_children(shape))


def _frame_text(frame) -> str:
    return "\n".join(p.text for p in frame.paragraphs).strip()


def _font_size_pt(frame) -> float:
    sizes = [
        run.font.size.pt
        for p in frame.paragraphs
        for run in p.runs
        if run.font.size is not None
    ]
    return max(sizes, default=DEFAULT_FONT_PT)


def _wrapped_line_count(text: str, chars_per_line: int) -> int:
    if not text:
        return 0
    total = 0
    for paragraph in text.splitlines() or [text]:
        words = paragraph.split()
        if not words:
            total += 1
            continue
        lines, used = 1, 0
        for word in words:
            length = len(word)
            if used == 0:
                used = length
            elif used + 1 + length <= chars_per_line:
                used += 1 + length
            else:
                lines += max(1, math.ceil(length / chars_per_line))
                used = length % chars_per_line or chars_per_line
        total += lines
    return max(1, total)


def _estimate_required_height_pt(frame, font_size: float, width_emu: int) -> float:
    left = int(frame.margin_left or 0)
    right = int(frame.margin_right or 0)
    width_pt = max(12.0, (width_emu - left - right) / EMU_PER_POINT)
    chars_per_line = max(4, int(width_pt / max(1.0, font_size * CHAR_WIDTH_FACTOR)))
    lines = _wrapped_line_count(_frame_text(frame), chars_per_line)
    spacing_pt = sum(
        s.pt
        for p in frame.paragraphs
        for s in (p.space_before, p.space_after)
        if s is not None
    )
    return lines * font_size * LINE_HEIGHT_FACTOR + spacing_pt


def _scale_frame_font(frame, factor: float) -> None:
    for p in frame.paragraphs:
        for run in p.runs:
            if run.font.size is not None:
                run.font.size = Pt(max(MIN_FONT_PT, run.font.size.pt * factor))


def _fit_frame(shape, frame, report: QualityReport) -> None:
    text = _frame_text(frame)
    if not text or shape.width <= 0 or shape.height <= 0:
        return
    report.text_shapes_checked += 1
    explicit_sizes = [
        run.font.size.pt
        for p in frame.paragraphs
        for run in p.runs
        if run.font.size is not None
    ]
    original_size = max(explicit_sizes, default=DEFAULT_FONT_PT)
    top = int(frame.margin_top or 0)
    bottom = int(frame.margin_bottom or 0)
    height_pt = max(8.0, (shape.height - top - bottom) / EMU_PER_POINT)
    required = _estimate_required_height_pt(frame, original_size, shape.width)

    if explicit_sizes and required > height_pt * 0.94:
        factor = max(MIN_FONT_PT / original_size, height_pt * 0.94 / required)
        if factor < 0.99:
            _scale_frame_font(frame, factor)
            report.text_shapes_adjusted += 1
            min_size = min(
                run.font.size.pt
                for p in frame.paragraphs
                for run in p.runs
                if run.font.size is not None
            )
            if min_size <= MIN_FONT_PT + 0.05:
                report.text_shapes_at_minimum += 1

    try:
        frame.word_wrap = True
        frame.auto_size = MSO_AUTO_SIZE.TEXT_TO_FIT_SHAPE
    except (AttributeError, ValueError):
        pass

    final_size = min(original_size, _font_size_pt(frame))
    final_required = _estimate_required_height_pt(frame, final_size, shape.width)
    if final_required > height_pt:
        report.warnings = report.warnings or []
        report.warnings.append(
            f"{shape.name}: matn sig'imdan katta ({final_required:.0f}pt / {height_pt:.0f}pt)."
        )


def _check_bounds(shape, slide_width: int, slide_height: int, report: QualityReport, slide_no: int) -> None:
    if shape.width <= 0 or shape.height <= 0:
        return
    if (
        shape.left < 0 or shape.top < 0
        or shape.left + shape.width > slide_width
        or shape.top + shape.height > slide_height
    ):
        report.out_of_bounds_shapes += 1
        report.warnings = report.warnings or []
        report.warnings.append(f"{slide_no}-slayd, {shape.name}: slayd chegarasidan chiqib ketgan.")


def apply_quality_pass(presentation: Presentation, *, strict: bool = False) -> dict:
    """Matn sig'imi va chegara tekshiruvi."""
    log = logging.getLogger("tez-slayd.quality")
    report = QualityReport(warnings=[])
    slide_width = presentation.slide_width
    slide_height = presentation.slide_height

    for slide_no, slide in enumerate(presentation.slides, start=1):
        for shape in slide.shapes:
            _check_bounds(shape, slide_width, slide_height, report, slide_no)
        for shape in _iter_shapes(slide.shapes):
            if getattr(shape, "has_text_frame", False):
                _fit_frame(shape, shape.text_frame, report)
            if getattr(shape, "has_table", False):
                for row in shape.table.rows:
                    for cell in row.cells:
                        class _CellGeo:
                            name = f"{shape.name} cell"
                            width = max(1, int(shape.width / max(1, len(row.cells))))
                            height = max(1, int(shape.height / max(1, len(shape.table.rows))))
                        _fit_frame(_CellGeo(), cell.text_frame, report)

    result = report.to_dict()
    if strict and (report.out_of_bounds_shapes or report.warnings):
        raise ValueError("Sifat tekshiruvi ogohlantirish berdi: " + " | ".join(report.warnings or []))
    log.info(
        "Quality pass: checked=%s adjusted=%s bounds=%s warnings=%s",
        report.text_shapes_checked, report.text_shapes_adjusted,
        report.out_of_bounds_shapes, len(report.warnings or []),
    )
    return result


# ============================================================
# PPTX BUILDER — TAQDIMOT QURISH
# ============================================================

# Rang palitrasi
C_BG_DARK      = RGBColor(0x1A, 0x1A, 0x2E)
C_ACCENT       = RGBColor(0xE9, 0x4F, 0x37)
C_TITLE        = RGBColor(0xFF, 0xFF, 0xFF)
C_BODY         = RGBColor(0xD0, 0xD0, 0xD0)

# Slayd o'lchami (16:9)
SLIDE_W = Inches(13.333)
SLIDE_H = Inches(7.5)


def _set_slide_bg(slide, color: RGBColor) -> None:
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = color


def _add_textbox(
    slide, text: str,
    left, top, width, height,
    font_size: int = 18,
    bold: bool = False,
    color: RGBColor = C_BODY,
    align: PP_ALIGN = PP_ALIGN.LEFT,
    italic: bool = False,
) -> None:
    txb = slide.shapes.add_textbox(left, top, width, height)
    tf = txb.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.alignment = align
    run = p.add_run()
    run.text = text
    run.font.size = Pt(font_size)
    run.font.bold = bold
    run.font.italic = italic
    run.font.color.rgb = color


def _add_accent_line(slide, top, width_ratio: float = 0.12, accent: RGBColor = C_ACCENT) -> None:
    line_w = int(SLIDE_W * width_ratio)
    line = slide.shapes.add_shape(1, Inches(0.6), top, line_w, Pt(4))
    line.fill.solid()
    line.fill.fore_color.rgb = accent
    line.line.fill.background()


def _build_cover_slide(prs: Presentation, title: str, topic: str, accent: RGBColor = C_ACCENT) -> None:
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    _set_slide_bg(slide, C_BG_DARK)
    _add_textbox(
        slide, title, left=Inches(0.6), top=Inches(2.4),
        width=Inches(12.0), height=Inches(1.6),
        font_size=40, bold=True, color=C_TITLE, align=PP_ALIGN.CENTER,
    )
    line_w = Inches(2.0)
    line = slide.shapes.add_shape(1, (SLIDE_W - line_w) // 2, Inches(4.1), line_w, Pt(4))
    line.fill.solid()
    line.fill.fore_color.rgb = accent
    line.line.fill.background()
    _add_textbox(
        slide, topic, left=Inches(0.6), top=Inches(4.3),
        width=Inches(12.0), height=Inches(0.8),
        font_size=18, color=C_BODY, align=PP_ALIGN.CENTER, italic=True,
    )


def _build_content_slide(prs: Presentation, title: str, bullets: list[str], accent: RGBColor = C_ACCENT) -> None:
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    _set_slide_bg(slide, C_BG_DARK)
    _add_textbox(
        slide, title, left=Inches(0.6), top=Inches(0.35),
        width=Inches(12.0), height=Inches(0.9),
        font_size=28, bold=True, color=C_TITLE,
    )
    _add_accent_line(slide, top=Inches(1.3), accent=accent)
    bullet_top, bullet_h = Inches(1.55), Inches(0.55)
    for i, bullet in enumerate(bullets[:6]):
        top = bullet_top + i * bullet_h
        dot = slide.shapes.add_shape(1, Inches(0.6), top + Inches(0.14), Pt(8), Pt(8))
        dot.fill.solid()
        dot.fill.fore_color.rgb = accent
        dot.line.fill.background()
        _add_textbox(
            slide, bullet, left=Inches(0.95), top=top,
            width=Inches(11.6), height=bullet_h,
            font_size=18, color=C_BODY,
        )


def _build_summary_slide(prs: Presentation, title: str, bullets: list[str], accent: RGBColor = C_ACCENT) -> None:
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    _set_slide_bg(slide, C_BG_DARK)
    _add_textbox(
        slide, title, left=Inches(0.6), top=Inches(0.35),
        width=Inches(12.0), height=Inches(0.9),
        font_size=28, bold=True, color=accent,
    )
    _add_accent_line(slide, top=Inches(1.3), width_ratio=0.18, accent=accent)
    bullet_top, bullet_h = Inches(1.55), Inches(0.55)
    for i, bullet in enumerate(bullets[:6]):
        top = bullet_top + i * bullet_h
        dot = slide.shapes.add_shape(1, Inches(0.6), top + Inches(0.14), Pt(8), Pt(8))
        dot.fill.solid()
        dot.fill.fore_color.rgb = accent
        dot.line.fill.background()
        _add_textbox(
            slide, bullet, left=Inches(0.95), top=top,
            width=Inches(11.6), height=bullet_h,
            font_size=18, color=C_BODY,
        )


def _build_thankyou_slide(prs: Presentation, accent: RGBColor = C_ACCENT) -> None:
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    _set_slide_bg(slide, C_BG_DARK)
    _add_textbox(
        slide, "E'tiboringiz uchun rahmat!",
        left=Inches(0.6), top=Inches(2.8),
        width=Inches(12.0), height=Inches(1.2),
        font_size=36, bold=True, color=C_TITLE, align=PP_ALIGN.CENTER,
    )
    line_w = Inches(3.0)
    line = slide.shapes.add_shape(1, (SLIDE_W - line_w) // 2, Inches(4.1), line_w, Pt(4))
    line.fill.solid()
    line.fill.fore_color.rgb = accent
    line.line.fill.background()


def build_presentation(outline: PresentationOutline, accent_hex: str | None = None) -> BytesIO:
    """PresentationOutline dan .pptx yasaydi va BytesIO qaytaradi."""
    log = logging.getLogger("tez-slayd.builder")
    accent = RGBColor(*bytes.fromhex(accent_hex)) if accent_hex else C_ACCENT
    prs = Presentation()
    prs.slide_width = SLIDE_W
    prs.slide_height = SLIDE_H
    slides = outline.slides
    total = len(slides)
    for idx, slide_data in enumerate(slides):
        is_first = idx == 0
        is_last = idx == total - 1
        is_summary = (not is_last) and (idx == total - 2)
        if is_first:
            _build_cover_slide(prs, slide_data.title, outline.topic, accent)
        elif is_last:
            _build_thankyou_slide(prs, accent)
        elif is_summary:
            _build_summary_slide(prs, slide_data.title, slide_data.bullets, accent)
        else:
            _build_content_slide(prs, slide_data.title, slide_data.bullets, accent)
    try:
        apply_quality_pass(prs)
    except Exception as exc:
        log.warning("Quality pass xatosi (o'tkazib yuborildi): %s", exc)
    buf = BytesIO()
    prs.save(buf)
    buf.seek(0)
    log.info("PPTX tayyor: mavzu=%r slaydlar=%d", outline.topic, total)
    return buf


# ============================================================
# BOT HANDLERLARI
# ============================================================

SLIDE_OPTIONS = [8, 10, 12, 15, 20]


def _slide_count_keyboard() -> InlineKeyboardMarkup:
    buttons = [
        InlineKeyboardButton(
            text=f"{n} ta slayd ({PRICES[n]:,} so'm)",
            callback_data=f"slides:{n}",
        )
        for n in SLIDE_OPTIONS
    ]
    rows = [buttons[i:i + 2] for i in range(0, len(buttons), 2)]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _payment_confirm_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="💳 To'lovga o'tish", callback_data="payment:go"),
        InlineKeyboardButton(text="❌ Bekor qilish",   callback_data="payment:cancel"),
    ]])


def _admin_confirm_keyboard(payment_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="✅ Tasdiqlash",    callback_data=f"admin:approve:{payment_id}"),
        InlineKeyboardButton(text="❌ Rad etish",     callback_data=f"admin:reject:{payment_id}"),
    ]])


class OrderStates(StatesGroup):
    waiting_topic       = State()
    waiting_slide_count = State()
    waiting_payment     = State()   # chek kutilmoqda
    confirming          = State()   # (eski — hozir ishlatilmaydi, qoldirish xavfsiz)


# --- Asosiy buyruqlar routeri ---
basic_router = Router(name="basic_commands")


@basic_router.message(CommandStart())
async def start_handler(message: Message) -> None:
    user = message.from_user
    if user is None:
        await message.answer("Foydalanuvchi ma'lumotini aniqlab bo'lmadi.")
        return
    upsert_user(
        telegram_id=user.id,
        username=user.username,
        first_name=user.first_name,
        last_name=user.last_name,
    )
    first_name = escape(user.first_name or "foydalanuvchi")
    await message.answer(
        f"Assalomu alaykum, <b>{first_name}!</b>\n\n"
        "🎓 <b>Tez Slayd Bot</b>ga xush kelibsiz!\n\n"
        "Bu bot sun'iy intellekt yordamida professional PowerPoint "
        "taqdimotlar tayyorlaydi.\n\n"
        "📌 Mavzuni kiriting, slayd sonini tanlang — tayyor <b>.pptx</b> faylingiz yuboriladi.\n\n"
        "▶️ Boshlash uchun: /create\n"
        "❓ Yordam: /help"
    )


@basic_router.message(Command("help"))
async def help_handler(message: Message) -> None:
    await message.answer(
        "<b>Tez Slayd Bot — yordam</b>\n\n"
        "/start  — botni boshlash\n"
        "/create — yangi taqdimot yaratish\n"
        "/help   — yordam ma'lumoti\n\n"
        "<b>Qanday ishlaydi?</b>\n"
        "1. /create buyrug'ini yuboring\n"
        "2. Taqdimot mavzusini yozing\n"
        "3. Slaydlar sonini tanlang\n"
        "4. Tasdiqlang — bot .pptx faylni yuboradi ✅"
    )


# --- Taqdimot yaratish routeri ---
presentation_router = Router(name="presentation")


@presentation_router.message(Command("create"))
async def cmd_create(message: Message, state: FSMContext) -> None:
    await state.set_state(OrderStates.waiting_topic)
    await message.answer(
        "🎓 <b>Taqdimot yaratish</b>\n\n"
        "Taqdimot mavzusini yozing:\n"
        "<i>Masalan: Sun'iy intellekt va uning kelajagi</i>",
    )


@presentation_router.message(OrderStates.waiting_topic)
async def got_topic(message: Message, state: FSMContext) -> None:
    topic = (message.text or "").strip()
    if len(topic) < 3:
        await message.answer("⚠️ Mavzu juda qisqa. Iltimos, to'liqroq yozing.")
        return
    if len(topic) > 200:
        await message.answer("⚠️ Mavzu juda uzun (200 belgidan oshmasin).")
        return
    await state.update_data(topic=topic)
    await state.set_state(OrderStates.waiting_slide_count)
    await message.answer(
        f"📋 Mavzu: <b>{escape(topic)}</b>\n\n"
        "Nechta slayd bo'lsin?",
        reply_markup=_slide_count_keyboard(),
    )


@presentation_router.callback_query(OrderStates.waiting_slide_count, F.data.startswith("slides:"))
async def got_slide_count(callback: CallbackQuery, state: FSMContext) -> None:
    if not callback.data or callback.message is None:
        await callback.answer("Noto'g'ri so'rov.")
        return
    slide_count = int(callback.data.split(":")[1])
    amount = PRICES.get(slide_count, 5000)
    data = await state.get_data()
    topic = data["topic"]

    await state.update_data(slide_count=slide_count, amount=amount)
    await state.set_state(OrderStates.waiting_payment)

    # Karta raqamni chiroyli formatlash (har 4 raqamda bo'sh joy)
    raw_card = settings.card_number.replace(" ", "")
    formatted_card = " ".join(raw_card[i:i+4] for i in range(0, len(raw_card), 4))

    await callback.message.edit_text(
        f"📋 <b>Buyurtma tafsilotlari</b>\n\n"
        f"📌 Mavzu: <b>{escape(topic)}</b>\n"
        f"📊 Slaydlar: <b>{slide_count} ta</b>\n"
        f"💰 Narxi: <b>{amount:,} so'm</b>\n\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "💳 <b>To'lov ma'lumotlari:</b>\n\n"
        f"🏦 Karta raqami:\n<code>{formatted_card}</code>\n\n"
        f"👤 Karta egasi: <b>{escape(settings.card_holder)}</b>\n"
        f"💵 O'tkazma summasi: <b>{amount:,} so'm</b>\n\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "✅ To'lovni amalga oshirgach, <b>to'lov chekini (screenshot)</b> "
        "shu yerga yuboring.\n\n"
        "⏱ Admin 5–10 daqiqa ichida tasdiqlaydi.",
        reply_markup=_payment_confirm_keyboard(),
    )
    await callback.answer()


@presentation_router.callback_query(OrderStates.waiting_payment, F.data == "payment:cancel")
async def payment_cancel(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    if callback.message:
        await callback.message.edit_text(
            "❌ Buyurtma bekor qilindi.\n\nQaytadan boshlash uchun /create yozing."
        )
    await callback.answer()


@presentation_router.callback_query(OrderStates.waiting_payment, F.data == "payment:go")
async def payment_go(callback: CallbackQuery, state: FSMContext) -> None:
    """Foydalanuvchi "To'lovga o'tish" bosdi — chek kutish rejimiga o'tamiz."""
    await callback.answer("Chekni yuboring ✅")
    if callback.message:
        await callback.message.edit_reply_markup(reply_markup=None)


@presentation_router.message(OrderStates.waiting_payment, F.photo)
async def got_receipt(message: Message, state: FSMContext, bot: Bot) -> None:
    """Foydalanuvchi chek (screenshot) yubordi."""
    if not message.photo:
        return

    data = await state.get_data()
    topic: str = data["topic"]
    slide_count: int = data["slide_count"]
    amount: int = data["amount"]
    user = message.from_user

    if user is None:
        await message.answer("Foydalanuvchi aniqlanmadi.")
        return

    # To'lovni DB ga yozamiz
    receipt_file_id = message.photo[-1].file_id
    payment_id = create_payment(
        telegram_id=user.id,
        topic=topic,
        slide_count=slide_count,
        amount=amount,
    )
    update_payment_status(payment_id, "receipt_received", receipt_file_id)

    await state.clear()

    # Foydalanuvchiga xabar
    await message.answer(
        "📨 <b>Chekingiz qabul qilindi!</b>\n\n"
        f"📌 Mavzu: <b>{escape(topic)}</b>\n"
        f"📊 Slaydlar: <b>{slide_count} ta</b>\n"
        f"💰 Summa: <b>{amount:,} so'm</b>\n\n"
        "⏳ Admin tasdiqlashi bilanoq taqdimot avtomatik yuboriladi.\n"
        "Odatda 5–15 daqiqa ichida."
    )

    # Adminga bildirishnoma + chek
    if settings.admin_id:
        username_str = f"@{escape(user.username)}" if user.username else "username yo'q"
        full_name = escape(f"{user.first_name or ''} {user.last_name or ''}".strip())
        caption = (
            f"💳 <b>Yangi to'lov tasdiqlash kutilmoqda</b>\n\n"
            f"👤 Foydalanuvchi: <b>{full_name}</b> ({username_str})\n"
            f"🆔 ID: <code>{user.id}</code>\n\n"
            f"📌 Mavzu: <b>{escape(topic)}</b>\n"
            f"📊 Slaydlar: <b>{slide_count} ta</b>\n"
            f"💰 Summa: <b>{amount:,} so'm</b>\n\n"
            f"🔑 To'lov ID: <code>{payment_id}</code>"
        )
        await bot.send_photo(
            chat_id=settings.admin_id,
            photo=receipt_file_id,
            caption=caption,
            reply_markup=_admin_confirm_keyboard(payment_id),
        )

    log = logging.getLogger("tez-slayd.payment")
    log.info("Chek qabul qilindi: payment_id=%d user=%d mavzu=%r", payment_id, user.id, topic)


# ---------------------------------------------------------------------------
# Admin handlerlari
# ---------------------------------------------------------------------------

admin_router = Router(name="admin")


@admin_router.callback_query(F.data.startswith("admin:approve:"))
async def admin_approve(callback: CallbackQuery, bot: Bot) -> None:
    """Admin to'lovni tasdiqladi — taqdimot yaratiladi."""
    if callback.from_user is None or callback.from_user.id != settings.admin_id:
        await callback.answer("Ruxsat yo'q.", show_alert=True)
        return

    payment_id = int(callback.data.split(":")[2])  # type: ignore[union-attr]
    payment = get_payment(payment_id)

    if payment is None:
        await callback.answer("To'lov topilmadi.", show_alert=True)
        return
    if payment["status"] == "approved":
        await callback.answer("Bu to'lov allaqachon tasdiqlangan.", show_alert=True)
        return

    update_payment_status(payment_id, "approved")

    # Adminga javob
    if callback.message:
        await callback.message.edit_caption(
            caption=(callback.message.caption or "") + "\n\n✅ <b>TASDIQLANDI</b>",
            reply_markup=None,
        )
    await callback.answer("✅ Tasdiqlandi! Taqdimot yaratilmoqda...")

    topic: str = payment["topic"]
    slide_count: int = payment["slide_count"]
    user_id: int = payment["telegram_id"]
    log = logging.getLogger("tez-slayd.admin")

    # Foydalanuvchiga xabar
    await bot.send_message(
        chat_id=user_id,
        text=(
            "✅ <b>To'lovingiz tasdiqlandi!</b>\n\n"
            f"📌 Mavzu: <b>{escape(topic)}</b>\n"
            f"📊 Slaydlar: <b>{slide_count} ta</b>\n\n"
            "⏳ Taqdimot tayyorlanmoqda... (15–30 soniya)"
        ),
    )

    # Taqdimot yaratish
    try:
        outline = await generate_outline(topic, slide_count)
        loop = asyncio.get_event_loop()
        pptx_buf: BytesIO = await loop.run_in_executor(None, build_presentation, outline)
        update_payment_status(payment_id, "delivered")

    except RuntimeError as exc:
        log.exception("Taqdimot yaratishda xato (RuntimeError): payment=%d", payment_id)
        await bot.send_message(
            chat_id=user_id,
            text=(
                "⚠️ <b>Vaqtinchalik texnik nosozlik.</b>\n\n"
                "AI serveri hozir band. Tez orada qayta yuboriladi.\n\n"
                f"<i>{escape(str(exc)[:200])}</i>"
            ),
        )
        update_payment_status(payment_id, "error")
        return

    except Exception:
        log.exception("Kutilmagan xato: payment=%d", payment_id)
        await bot.send_message(
            chat_id=user_id,
            text="⚠️ <b>Kutilmagan xatolik.</b> Iltimos, adminga murojaat qiling.",
        )
        update_payment_status(payment_id, "error")
        return

    safe_name = "".join(c if c.isalnum() or c in " _-" else "_" for c in topic)[:60]
    filename = f"{safe_name}.pptx"

    await bot.send_document(
        chat_id=user_id,
        document=BufferedInputFile(pptx_buf.read(), filename=filename),
        caption=(
            f"🎉 <b>{escape(topic)}</b>\n"
            f"📊 {len(outline.slides)} ta slayd tayyor!\n\n"
            "Faylni Microsoft PowerPoint yoki Google Slides da ochishingiz mumkin."
        ),
    )
    log.info("Taqdimot yuborildi: payment=%d user=%d fayl=%s", payment_id, user_id, filename)


@admin_router.callback_query(F.data.startswith("admin:reject:"))
async def admin_reject(callback: CallbackQuery, bot: Bot) -> None:
    """Admin to'lovni rad etdi."""
    if callback.from_user is None or callback.from_user.id != settings.admin_id:
        await callback.answer("Ruxsat yo'q.", show_alert=True)
        return

    payment_id = int(callback.data.split(":")[2])  # type: ignore[union-attr]
    payment = get_payment(payment_id)

    if payment is None:
        await callback.answer("To'lov topilmadi.", show_alert=True)
        return

    update_payment_status(payment_id, "rejected")

    if callback.message:
        await callback.message.edit_caption(
            caption=(callback.message.caption or "") + "\n\n❌ <b>RAD ETILDI</b>",
            reply_markup=None,
        )
    await callback.answer("❌ Rad etildi.")

    user_id: int = payment["telegram_id"]
    amount: int = payment["amount"]
    raw_card = settings.card_number.replace(" ", "")
    formatted_card = " ".join(raw_card[i:i+4] for i in range(0, len(raw_card), 4))

    await bot.send_message(
        chat_id=user_id,
        text=(
            "❌ <b>To'lovingiz tasdiqlanmadi.</b>\n\n"
            "Chek aniq o'qilmagan yoki summa noto'g'ri bo'lishi mumkin.\n\n"
            f"💳 To'g'ri karta: <code>{formatted_card}</code>\n"
            f"💰 To'g'ri summa: <b>{amount:,} so'm</b>\n\n"
            "To'g'ri chekni yuborish uchun /create buyrug'ini qayta yuboring."
        ),
    )


# ============================================================
# ISHGA TUSHIRISH
# ============================================================

async def run_bot() -> None:
    settings.validate()
    settings.require_polling_allowed()
    init_db()

    bot = Bot(
        token=settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(basic_router)
    dp.include_router(presentation_router)
    dp.include_router(admin_router)

    log = logging.getLogger(__name__)
    try:
        bot_info = await bot.get_me()
        log.info("Bot ishga tushdi: @%s (id=%s)", bot_info.username, bot_info.id)
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        await bot.session.close()
        log.info("Bot sessiyasi yopildi.")


def main() -> None:
    configure_logging()
    try:
        asyncio.run(run_bot())
    except KeyboardInterrupt:
        logging.getLogger(__name__).info("Bot to'xtatildi.")


if __name__ == "__main__":
    main()
