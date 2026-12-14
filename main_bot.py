"""Tez Slayd core services and local development entrypoint.

Production runtime is the single WSGI application:
    wsgi.py -> webhook_app.py -> miniapp_only_router.py

Presentation creation, wallet operations and administration are Mini App-only.
The optional local polling entrypoint mounts only the Mini App chat router; it
never mounts the retired /create/card-payment handlers.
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
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)


from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.enum.text import MSO_AUTO_SIZE, PP_ALIGN
from pptx.util import Inches, Pt

from slide_structure import get_slide_structure
from design_system import build_design_system
from src.billing import wallet
from src.ai.content_contract import ContractError, validate_presentation
from src.ai.provider import GeminiProvider
from quality_engine import (
    assess_slide_content, comparison_heading_from_content,
    is_generic_comparison_heading, repair_prompt,
)

# ============================================================
# SOZLAMALAR
# ============================================================

ROOT_DIR = Path(__file__).resolve().parent
load_dotenv(ROOT_DIR / ".env")


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def _env_int(name: str, default: int) -> int:
    raw = _env(name)
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return -1


@dataclass(frozen=True, slots=True)
class Settings:
    bot_token: str = _env("BOT_TOKEN")
    admin_id: int | None = int(_env("ADMIN_ID")) if _env("ADMIN_ID").isdigit() else None
    gemini_api_key: str = _env("GEMINI_API_KEY")
    pixabay_api_key: str = _env("PIXABAY_API_KEY")
    gemini_model: str = _env("GEMINI_MODEL", "gemini-3.5-flash-lite")
    gemini_max_output_tokens: int = _env_int("GEMINI_MAX_OUTPUT_TOKENS", 8192)
    app_env: str = _env("APP_ENV", "production")
    # Independent Telegram webhook secret. Set explicitly in .env so it can be
    # rotated without touching BOT_TOKEN. Left empty here on purpose: webhook_app.py
    # falls back to a deterministic (non-rotatable) value and logs a warning when
    # this is unset, instead of silently hiding a production misconfiguration.
    webhook_secret: str = _env("WEBHOOK_SECRET")
    database_path: Path = Path(_env("DATABASE_PATH", "data/tez_slayd.sqlite3"))
    log_level: str = _env("LOG_LEVEL", "INFO").upper()
    card_number: str = _env("CARD_NUMBER")
    card_holder: str = _env("CARD_HOLDER")
    miniapp_url: str = _env("MINIAPP_URL", "https://tezkorslayd.alwaysdata.net/miniapp")
    storage_channel_id: str = _env("STORAGE_CHANNEL_ID")
    storage_presentations_thread_id: int | None = (
        int(_env("STORAGE_PRESENTATIONS_THREAD_ID"))
        if _env("STORAGE_PRESENTATIONS_THREAD_ID").isdigit() else None
    )

    def resolved_database_path(self) -> Path:
        path = self.database_path
        return path if path.is_absolute() else ROOT_DIR / path

    def validate(self) -> None:
        if not self.bot_token:
            raise RuntimeError("BOT_TOKEN .env faylida sozlanmagan.")
        if not self.gemini_api_key:
            raise RuntimeError("GEMINI_API_KEY .env faylida sozlanmagan.")
        if not self.gemini_model:
            raise RuntimeError("GEMINI_MODEL bo'sh bo'lmasligi kerak.")
        if not 8192 <= self.gemini_max_output_tokens <= 32768:
            raise RuntimeError("GEMINI_MAX_OUTPUT_TOKENS 8192–32768 oralig'ida bo'lishi kerak.")
        if not self.admin_id:
            raise RuntimeError("ADMIN_ID .env faylida sozlanmagan (to'lov tasdiqlash uchun kerak).")
        if self.log_level not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
            raise RuntimeError("LOG_LEVEL noto'g'ri qiymat.")
        if self.card_number:
            if re.fullmatch(r"[0-9\s-]+", self.card_number) is None:
                raise RuntimeError("CARD_NUMBER faqat raqam, bo‘sh joy yoki tirelardan iborat bo‘lishi kerak.")
            card_digits = re.sub(r"\D", "", self.card_number)
            if not 12 <= len(card_digits) <= 19:
                raise RuntimeError("CARD_NUMBER 12–19 ta raqamdan iborat bo‘lishi kerak.")
            if not 2 <= len(self.card_holder.strip()) <= 100:
                raise RuntimeError("CARD_HOLDER 2–100 belgi oralig‘ida bo‘lishi kerak.")
        elif self.card_holder:
            raise RuntimeError("CARD_HOLDER sozlangan bo‘lsa, CARD_NUMBER ham kiritilishi kerak.")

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
Sen Gamma.app va McKinsey darajasidagi professional taqdimot kontent arxitektori va vizual hikoyachisan. {topic} mavzusida aynan {slide_count} ta slaydli, dalillarga tayangan, vizual jihatdan rang-barang va o‘qilishi oson taqdimot yarat.

ASOSIY MAQSAD
Matn devori va bir xil bullet-listlardan qoch. Har slayd bitta aniq fikrni ochsin; sarlavha 6–8 so‘zdan oshmasin. Mazmunni takrorlama, suvli kirish va umumiy xulosalar yozma. Har bir kartochka/punktda mavzuga mos emoji, 2–4 so‘zli qisqa heading va 15–28 so‘zli mazmunli izoh bo‘lsin. Izohda fakt, mexanizm, sabab-oqibat, aniq misol yoki ishonchli raqam ishlat. Manba tasdiqlamagan raqamni to‘qima.

VIZUAL LAYOUTLAR VA AMALDAGI JSON KONTRAKTI
Renderer bilan moslik uchun quyidagi Gamma layoutlarini eski, qo‘llab-quvvatlanadigan visual_type maydoniga xaritala:
- hero_title → content (1-slayd avtomatik title/cover rolida).
- split_image_text → image; bir tomonda rasm, ikkinchi tomonda aynan 3 ta ixcham fikr bloki bo‘lsin (cards yoki bullets). image_query maydoniga ingliz tilida 2–4 so‘zli aniq fotografik qidiruv iborasini yoz; image_alt esa slayd mazmunini tasvirlasin.
- bento_grid → content; bullets ichida 3 yoki 4 ta kartochka: "⚡ Heading — 15–28 so‘zli izoh".
- big_stats → chart; values ichida 3 ta ishonchli son: label, numeric value, unit. Faqat mavzu uchun tekshiriladigan sonlar bo‘lsa ishlat, aks holda content/bento_grid tanla.
- comparison_columns → comparison; comparison_sides ichida aynan 2 obyekt, har birida mavzuga mos title, body va kerak bo‘lsa bullets.
- timeline_steps → process yoki timeline; steps ichida 3–4 obyekt, har birida date (ixtiyoriy), title va body.
- key_takeaway_quote → content; bitta kuchli, amaliy xulosa fikrini emoji bilan bullets ichida ber. Uydirma iqtibos yoki soxta muallif keltirma.

QURUQ RO‘YXATDAN QOCHISH
- Ketma-ket 3 ta slaydda oddiy content/bullet-list ishlatma. Layoutlarni mazmun oqimiga mos navbatlab tanla.
- Muqova (hero_title), split_image_text va vizual tushuntirish talab qiladigan slaydlarning jami 40–50 foizida image_query maydonini to‘ldir. So‘rov faqat ingliz tilida 2–4 so‘zli aniq fotografik tasvir bo‘lsin, masalan "solar panels power plant". Boshqa slaydlarda null yoki bo‘sh qoldir. URL yoki image_url to‘qima.
- bento_grid uchun 3–4 ta cards obyektini qaytar: icon, 2–4 so‘zli heading, 15–25 so‘zli body va ixtiyoriy metric_or_badge. Cards qo‘llanmasa, bullets ishlat. Muqova va yakuniy rahmat slaydiga kartochka tiqishtirma.
- Taqqoslashda aynan 2 ta mazmunli ustun bo‘lsin; "1-qism", "2-qism", "Part 1" kabi sarlavhalar taqiqlanadi.
- Jarayon/xronologiya 3–4 aniq bosqichdan iborat bo‘lsin. Jadval faqat ustunlar haqiqatan solishtiriladigan bo‘lsa ishlat.
- Grafikda 2–8 ta numeric value bo‘lsin; faqat ishonchli ma’lumotdan foydalan. Raqamni bilmasang grafik o‘rniga bento yoki comparison tanla.

SLAYD TARTIBI — LOYIHA KONTRAKTI
- 1-slayd: kuchli hero_title muqova, qisqa subtitle. Muallif/sana mavjud bo‘lmasa ularni uydirma.
- 2-slayd: "Reja", 3–4 mantiqiy bo‘lim.
- 3-slayd: mavzuga kirish va asosiy tushunchalar.
- Asosiy slaydlar: mavzuni reja bo‘yicha izchil och; vizual formatlarni almashtir.
- Oxiridan 3-slayd: amaliy xulosa va aniq keyingi qadamlar; bento_grid yoki key_takeaway_quote ruhida.
- Oxiridan 2-slayd: "Foydalanilgan manbalar"; faqat haqiqatan mavjud, ishonchli tashkilot/manba nomlari. URL yoki bibliografik ma’lumotni taxmin qilib yozma.
- Oxirgi slayd: "E’tiboringiz uchun rahmat", bullets bo‘sh. Bu Tez Slaydning qat’iy texnik tartibi; amaliy xulosa undan oldingi slaydda bo‘lishi shart.

MAZMUN VA TIL
- Mavzu o‘zbek lotin tilida berilsa, butun kontentni ravon, imloviy to‘g‘ri o‘zbek tilida yoz. Rus/ingliz mavzularida foydalanuvchi tiliga moslash.
- Har bir subtitle 1 gap, aniq va foydali bo‘lsin. Speaker_note har slayd uchun qisqa taqdimotchi izohi bo‘lsin.
- Raqam, sana, formula, statistik da’vo yoki tashkilot nomini faqat ishonchli bo‘lsa ishlat. Shubhali ma’lumot o‘rniga aniq mexanizm yoki misol yoz.
- Har slaydda layout_type ni ham qaytar: hero_title, split_image_text, bento_grid, big_stats, comparison_columns, timeline_steps yoki key_takeaway_quote. visual_type esa mos ravishda content, image, content, chart, comparison, process/timeline yoki content bo‘lsin.
- comparison_sides: aynan 2 obyekt (title, body, bullets).
- steps: 2–8 obyekt (date ixtiyoriy, title, body).
- rows: 3–8 qator, barcha qatorlarda bir xil 2–5 ustun.
- values: 2–8 obyekt (label, numeric value, unit ixtiyoriy).
- image: image_alt inglizcha 2–4 so‘zli fotografik qidiruv so‘rovi.
- Har bir slayd uchun speaker_note yoz.

Har bir taqdimotda slides massivida AYNAN {slide_count} ta obyekt bo‘lishi SHART (na kam, na ko‘p). Taqdimot aynan {slide_count} ta slaydli bo‘lsin.

FAQAT TOZA JSON QAYTAR. Markdown yoki izoh yozma. Amaldagi parser uchun format:
{{
  "slides": [
    {{
      "title": "6–8 so‘zdan oshmaydigan sarlavha",
      "subtitle": "Bir gaplik aniq izoh",
      "layout_type": "bento_grid",
      "visual_type": "content",
      "cards": [{{"icon":"⚡","heading":"Qisqa sarlavha","body":"15–25 so‘zli aniq fakt, mexanizm yoki misol."}}],
      "image_query": null,
      "bullets": ["⚡ Qisqa heading — 15–25 so‘zli aniq izoh"],
      "comparison_sides": [],
      "steps": [],
      "rows": [],
      "values": [],
      "image_alt": "",
      "speaker_note": "Taqdimotchi uchun qisqa izoh"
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
    image_query: str = ""
    layout_type: str = ""
    cards: list[dict] = field(default_factory=list)
    image_url: str = ""
    image_path: str = ""


@dataclass
class PresentationOutline:
    topic: str
    slide_count: int
    slides: list[SlideContent] = field(default_factory=list)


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
        raise ContractError("Gemini javobini parse qilib bo'lmadi.") from exc

    if not isinstance(data, dict):
        data = {"slides": []}
    raw_slides = data.get("slides")
    if not isinstance(raw_slides, list) or len(raw_slides) < expected_slide_count:
        actual = len(raw_slides) if isinstance(raw_slides, list) else 0
        raise ValueError(
            f"Gemini kamida {expected_slide_count} ta slayd qaytarishi kerak; hozir {actual} ta."
        )
    raw_slides = raw_slides[:expected_slide_count]

    slides: list[SlideContent] = []
    seen_titles: set[str] = set()
    for index, item in enumerate(raw_slides, start=1):
        if not isinstance(item, dict):
            item = {}
        is_thanks_slide = index == expected_slide_count
        raw_title = item.get("title")
        if is_thanks_slide:
            title = "E’tiboringiz uchun rahmat"
        elif isinstance(raw_title, str) and raw_title.strip():
            title = raw_title.strip()
        else:
            subject = str(topic or "Mavzu").strip()[:75]
            title = f"{subject} — {index}-slayd" if subject else f"Slayd {index}"

        raw_layout_type = "" if is_thanks_slide else str(item.get("layout_type") or "").strip().casefold()
        layout_visual_map = {
            "hero_title": "content",
            "split_image_text": "image",
            "bento_grid": "content",
            "big_stats": "chart",
            "comparison_columns": "comparison",
            "timeline_steps": "process",
            "key_takeaway_quote": "content",
        }
        allowed_layout_types = set(layout_visual_map)
        if raw_layout_type not in allowed_layout_types:
            raw_layout_type = ""
        raw_cards = [] if is_thanks_slide else item.get("cards", [])
        cards: list[dict] = []
        if isinstance(raw_cards, list):
            for raw_card in raw_cards[:4]:
                if not isinstance(raw_card, dict):
                    continue
                icon = str(raw_card.get("icon") or "•").strip()[:8]
                heading = str(raw_card.get("heading") or "").strip()[:60]
                body = str(raw_card.get("body") or "").strip()[:400]
                metric = str(raw_card.get("metric_or_badge") or "").strip()[:50]
                if not heading or not body:
                    continue
                clean_card = {"icon": icon, "heading": heading, "body": body}
                if metric:
                    clean_card["metric_or_badge"] = metric
                cards.append(clean_card)

        raw_bullets = item.get("bullets")
        if not is_thanks_slide and cards and not (
            isinstance(raw_bullets, list) and any(isinstance(value, str) and value.strip() for value in raw_bullets)
        ):
            bullets = [
                f"{card['icon']} {card['heading']} — {card['body']}"
                for card in cards
            ]

        if is_thanks_slide:
            # Gemini ba'zan rahmat slaydiga ham asosiy matn yuboradi.
            # Bu slaydning yagona vazifasi yakunlash: ortiqcha kontentni tashlaymiz.
            bullets = []
        elif isinstance(raw_bullets, list):
            bullets = [
                value.strip() for value in raw_bullets
                if isinstance(value, str) and value.strip()
            ]
        elif isinstance(raw_bullets, str) and raw_bullets.strip():
            bullets = [raw_bullets.strip()]
        else:
            bullets = []

        raw_visual_type = (
            "content" if is_thanks_slide
            else item.get("visual_type") or layout_visual_map.get(raw_layout_type, "content")
        )
        visual_key = str(raw_visual_type or "").strip().casefold()
        visual_aliases = {"timeline": "process", "roadmap": "process", "steps": "process", "versus": "comparison", "pros_cons": "comparison", "stats": "chart", "numbers": "chart", "kpi": "chart", "metrics": "chart", "grid": "content", "cards": "content", "summary": "content", "conclusion": "content"}
        visual_key = visual_aliases.get(visual_key, visual_key)
        if visual_key not in {"content", "comparison", "process", "table", "chart", "image"}:
            visual_key = "content"
        structural_types = {
            "title", "cover", "hero", "agenda", "introduction", "conclusion",
            "references", "thanks", "comparison", "process", "timeline",
            "table", "chart", "image", "single_focus", "two_column",
            "data_table", "visual_story", "quote",
        }
        structured_visual = visual_key in structural_types
        structural_position = index in {
            1, 2, 3, expected_slide_count - 2,
            expected_slide_count - 1, expected_slide_count,
        }
        # Sarlavhalarni render kontraktiga moslaymiz: bo'sh qiymat yuqorida
        # mavzudan tiklandi, uzun qiymat esa so'z chegarasida qisqartiriladi.
        if len(title) > 120:
            candidate = title[:120]
            boundary = candidate.rfind(" ")
            title = candidate[:boundary].rstrip() if boundary > 0 else candidate.rstrip()
        normalized_title = " ".join(title.casefold().split())
        if normalized_title in seen_titles and not is_thanks_slide:
            suffix = f" ({index})"
            title = title[:120 - len(suffix)].rstrip() + suffix
            normalized_title = " ".join(title.casefold().split())
        seen_titles.add(normalized_title)

        if bullets is None and (structural_position or structured_visual):
            bullets = []
        # Takroriy bulletlar, bo'sh satrlar va noto'g'ri tiplar Gemini javobini
        # yiqitmasin; faqat yaroqli matnlarni qoldiramiz.
        trimmed_bullets = []
        seen_bullets: set[str] = set()
        for value in bullets:
            value = value.strip()
            if len(value) > 280:
                candidate = value[:280]
                boundary = candidate.rfind(" ")
                value = candidate[:boundary].rstrip() if boundary > 0 else candidate.rstrip()
            normalized = " ".join(value.casefold().split())
            if normalized and normalized not in seen_bullets:
                trimmed_bullets.append(value)
                seen_bullets.add(normalized)
        bullets = trimmed_bullets
        note = item.get("speaker_note", "")
        note = note.strip() if isinstance(note, str) else ""

        if index == 1:
            bullets = bullets[:3]
        elif is_thanks_slide:
            bullets = []
        elif not structured_visual and not structural_position:
            bullets = bullets[:5]
        visual_type = visual_key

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
                clean_side = {}
                clean_side_bullets = [
                    value.strip() for value in side_bullets[:5]
                    if isinstance(value, str) and value.strip()
                ]
                # Gemini ba'zan mazmunli ustunlarga ham "1-qism"/"Part 2"
                # kabi qolip sarlavha beradi. Uni ustunning o'z mazmunidan
                # hosil qilingan aniq sarlavha bilan almashtiramiz.
                if re.fullmatch(
                    r"(?:\d+\s*[-.)]?\s*(?:qism|bo[‘']lim|variant)|part\s*\d+|section\s*\d+|column\s*\d+)",
                    side_title.casefold(),
                ):
                    heading_source = side_body or (
                        clean_side_bullets[0] if clean_side_bullets else ""
                    )
                    side_title = heading_source.split(".", 1)[0].strip()
                    if len(side_title) > 80:
                        shortened = side_title[:80]
                        boundary = shortened.rfind(" ")
                        side_title = shortened[:boundary].rstrip() if boundary > 0 else shortened
                if side_title:
                    clean_side["title"] = side_title
                if side_body:
                    clean_side["body"] = side_body
                if clean_side_bullets:
                    clean_side["bullets"] = clean_side_bullets
                comparison_sides.append(clean_side)
            if len(comparison_sides) != 2 or not all(
                side.get("title") or side.get("body") or side.get("bullets")
                for side in comparison_sides
            ):
                comparison_sides = []

        if visual_type == "comparison" and len(comparison_sides) != 2:
            # Yetarli strukturaviy ma'lumot bo'lmasa, slaydni oddiy kontentga aylantiramiz.
            visual_type = "content"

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
                clean_step = {}
                if date:
                    clean_step["date"] = date
                if step_title:
                    clean_step["title"] = step_title
                if body:
                    clean_step["body"] = body
                steps.append(clean_step)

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
                values.append({
                    "label": label,
                    "value": number,
                    **({"unit": unit} if unit else {}),
                })

        subtitle = "" if is_thanks_slide else str(item.get("subtitle") or "").strip()
        image_alt = "" if is_thanks_slide else str(item.get("image_alt") or "").strip()
        raw_image_query = "" if is_thanks_slide else str(item.get("image_query") or "").strip()
        image_query_words = re.sub(r"[^A-Za-z -]", " ", raw_image_query).split()
        image_query = " ".join(image_query_words) if 2 <= len(image_query_words) <= 4 else ""
        if image_query and not image_alt:
            image_alt = title.strip()[:200]
        if not is_thanks_slide and index != 1 and not structural_position and not structured_visual and not bullets:
            content_value = item.get("content")
            if isinstance(content_value, dict):
                content_value = " — ".join(
                    str(value).strip() for value in content_value.values()
                    if isinstance(value, (str, int, float)) and str(value).strip()
                )
            elif isinstance(content_value, list):
                content_value = " ".join(str(value).strip() for value in content_value if str(value).strip())
            candidates = [subtitle, note, str(content_value or "").strip()]
            fallback = next((value for value in candidates if value), title.strip())
            bullets = [fallback[:280] or f"{topic or 'Mavzu'} bo‘yicha asosiy fikr."]
        if visual_type == "image" and not image_alt:
            image_alt = title.strip()[:200]

        if index not in (1, expected_slide_count) and structured_visual:
            # Mazmunli vizual slaydda ham to'liq 4–5 ta tushuntirish bo'lishi mumkin.
            bullets = bullets[:3]
            if not bullets:
                structural_summaries = []
                structural_summaries.extend(
                    str(value).strip()
                    for value in (subtitle, image_alt)
                    if isinstance(value, str) and value.strip()
                )
                for step in steps[:2]:
                    structural_summaries.append(
                        " — ".join(part for part in (
                            str(step.get("date") or "").strip(),
                            str(step.get("title") or "").strip(),
                            str(step.get("body") or "").strip(),
                        ) if part)
                    )
                for side in comparison_sides[:2]:
                    structural_summaries.append(
                        " — ".join(part for part in (
                            str(side.get("title") or "").strip(),
                            str(side.get("body") or "").strip(),
                            "; ".join(side.get("bullets") or []),
                        ) if part)
                    )
                if rows:
                    structural_summaries.append(
                        " / ".join(cell for cell in rows[0] if cell)
                    )
                if values:
                    structural_summaries.append(
                        ", ".join(str(value.get("label") or "").strip() for value in values)
                    )
                summary_bullet = next(
                    (value.strip() for value in structural_summaries if value and value.strip()),
                    title.strip(),
                )[:220]
                bullets = [summary_bullet]

            # If the chosen visual has no usable backing data, prefer a normal
            # content slide when there are enough bullets to render it safely.
            has_visual_data = {
                "comparison": len(comparison_sides) == 2,
                "process": len(steps) >= 2,
                "timeline": len(steps) >= 2,
                "table": len(rows) >= 3,
                "chart": len(values) >= 2,
                "image": bool(image_alt),
            }.get(visual_type, True)
            if not has_visual_data:
                # Yetishmayotgan jadval/grafik/bosqich ma'lumotlari parserni yiqitmasin.
                visual_type = "content"

        slides.append(SlideContent(
            title=title.strip(),
            bullets=bullets,
            speaker_note=note,
            subtitle=subtitle,
            visual_type=visual_type,
            rows=[] if is_thanks_slide else rows,
            comparison_sides=[] if is_thanks_slide else comparison_sides,
            steps=[] if is_thanks_slide else steps,
            values=[] if is_thanks_slide else values,
            quote="" if is_thanks_slide else str(item.get("quote") or "").strip(),
            attribution="" if is_thanks_slide else str(item.get("attribution") or "").strip(),
            image_alt=image_alt,
            image_query=image_query,
            layout_type=raw_layout_type,
            cards=[] if is_thanks_slide else cards,
        ))

    # Validate the complete Gemini result against the shared semantic contract
    # before the renderer can consume it. This catches malformed structured data
    # that the legacy parser previously could silently drop.
    design_profile = build_design_system({"slides": []}, expected_slide_count)
    role_aliases = {"title": "cover"}
    role_by_position = {
        index: role_aliases.get(item["role"], item["role"])
        for index, item in enumerate(design_profile["fixed_sequence"])
        if item.get("role") != "content"
    }
    archetype_by_visual = {
        "content": "single_focus",
        "comparison": "comparison",
        "process": "process",
        "timeline": "timeline",
        "table": "data_table",
        "chart": "chart",
        "image": "visual_story",
    }
    intent_by_visual = {
        "content": "none",
        "comparison": "comparison",
        "process": "diagram",
        "timeline": "timeline",
        "table": "table",
        "chart": "chart",
        "image": "image",
    }
    contract_slides = []
    for index, slide in enumerate(slides):
        role = role_by_position.get(index)
        if role is None:
            role = {
                "comparison": "comparison",
                "process": "process",
                "timeline": "process",
                "chart": "statistic",
                "table": "case_study",
                "image": "concept",
            }.get(slide.visual_type, "concept")
        body_blocks = (
            [{"type": "bullets", "items": slide.bullets}]
            if slide.bullets else []
        )
        visual_data = None
        if slide.visual_type == "image":
            visual_data = {"image_alt": slide.image_alt}
        elif slide.visual_type == "chart":
            visual_data = {"values": slide.values}
        elif slide.visual_type == "table":
            if len(slide.rows) < 3:
                # Yaroqsiz jadvalni kontent slayd sifatida chiqaramiz.
                slide.visual_type = "content"
                visual_data = None
            else:
                visual_data = {"headers": slide.rows[0], "rows": slide.rows[1:]}
        elif slide.visual_type in {"process", "timeline"}:
            visual_data = {
                "steps" if slide.visual_type == "process" else "events": slide.steps
            }
        elif slide.visual_type == "comparison":
            visual_data = {"comparison_sides": slide.comparison_sides}
        gamma_archetypes = {
            "hero_title": "title",
            "split_image_text": "visual_story",
            "bento_grid": "two_column",
            "big_stats": "chart",
            "comparison_columns": "comparison",
            "timeline_steps": "timeline",
            "key_takeaway_quote": "quote",
        }
        archetype = {
            "cover": "title",
            "agenda": "agenda",
            "introduction": "introduction",
            "conclusion": "conclusion",
            "references": "references",
            "thanks": "thanks",
        }.get(role, gamma_archetypes.get(slide.layout_type, archetype_by_visual[slide.visual_type]))
        contract_slides.append({
            "slide_id": f"slide-{index + 1}",
            "role": role,
            "title": slide.title,
            "key_message": slide.bullets[0] if slide.bullets else (slide.subtitle or slide.title),
            "body_blocks": body_blocks,
            "visual_intent": intent_by_visual[slide.visual_type],
            "visual_data": visual_data,
            "layout_intent": {"semantic_archetype": archetype},
            "layout_type": slide.layout_type or None,
            "cards": slide.cards or None,
            "image_query": slide.image_query or None,
            "speaker_notes": slide.speaker_note,
        })
    contract_payload = {
        "schema_version": "1.0",
        "language": "uz-Latn",
        "topic": topic,
        "slide_count": expected_slide_count,
        "title": slides[0].title,
        "audience_level": "Talabalar",
        "slides": contract_slides,
        "sources": [],
    }
    try:
        validate_presentation(contract_payload, expected_slide_count=expected_slide_count)
    except ContractError as exc:
        # Modeldan kelgan strukturaviy payload baribir kontraktga sig'masa,
        # slaydlar soni va majburiy rollarni saqlagan xavfsiz kontent deck tuzamiz.
        log = logging.getLogger("tez-slayd.gemini")
        log.warning("Outline kontrakti avtomatik soddalashtirildi: %s", exc)
        safe_slides = []
        used_titles: set[str] = set()
        for index, slide in enumerate(slides):
            role = role_by_position.get(index) or {
                "comparison": "comparison", "process": "process",
                "timeline": "process", "chart": "statistic",
                "table": "case_study", "image": "concept",
            }.get(slide.visual_type, "concept")
            safe_title = " ".join(str(slide.title or "").split())[:120] or f"Slayd {index + 1}"
            base_title = safe_title
            suffix = 2
            while safe_title.casefold() in used_titles:
                marker = f" ({suffix})"
                safe_title = base_title[:120 - len(marker)].rstrip() + marker
                suffix += 1
            used_titles.add(safe_title.casefold())
            message = next((
                str(value).strip() for value in [*(slide.bullets or []), slide.subtitle, safe_title]
                if isinstance(value, str) and value.strip()
            ), f"{topic or 'Mavzu'} bo‘yicha asosiy fikr")[:500]
            safe_blocks = [{"type": "paragraph", "text": message}]
            safe_slides.append({
                "slide_id": f"slide-{index + 1}",
                "role": role,
                "title": safe_title,
                "key_message": message,
                "body_blocks": safe_blocks,
                "visual_intent": "none",
                "visual_data": None,
                "layout_intent": {"semantic_archetype": "single_focus"},
                "speaker_notes": str(slide.speaker_note or "")[:5000],
            })
        safe_payload = {
            "schema_version": "1.0", "language": "uz-Latn",
            "topic": str(topic or "Mavzu").strip()[:300] or "Mavzu",
            "slide_count": expected_slide_count,
            "title": safe_slides[0]["title"],
            "audience_level": "Talabalar",
            "slides": safe_slides, "sources": [],
        }
        validate_presentation(safe_payload, expected_slide_count=expected_slide_count)

    return PresentationOutline(
        topic=topic,
        slide_count=expected_slide_count,
        slides=slides,
    )


def _build_outline_repair_prompt(base_prompt: str, validation_error: str) -> str:
    """Ask Gemini for one clean regeneration without echoing untrusted JSON."""
    # Keep the useful detail from contract errors, but never echo model JSON/markup.
    raw_reason = str(validation_error).replace("–", "-").replace("—", "-")
    contract_prefix = "AI kontent kontrakti buzildi:"
    if raw_reason.casefold().startswith(contract_prefix.casefold()):
        raw_reason = raw_reason[len(contract_prefix):].strip()
    else:
        raw_reason = raw_reason.split(":", 1)[0]
    # O‘zbekcha harflar, apostroflar va raqamlarni saqlaymiz; faqat JSON/markup
    # belgilarini olib tashlaymiz, shunda validatsiya sababi tushunarli qoladi.
    reason = re.sub(r"[^\w\s‘’'\".,:;!?()/%+\-]", "", " ".join(raw_reason.split()), flags=re.UNICODE)[:160]
    expected_match = (
        re.search(r"aynan\s+(\d+)\s+ta\s+slayd", raw_reason, flags=re.IGNORECASE)
        or re.search(r"(\d+)\s+ta slaydli", base_prompt, flags=re.IGNORECASE)
    )
    exact_count_instruction = (
        f"slides massivida AYNAN {expected_match.group(1)} ta obyekt bo‘lishi SHART (na kam, na ko‘p). "
        if expected_match else
        "slides massivida so‘ralgan miqdordagi obyekt bo‘lishi SHART; sonini o‘zgartirma. "
    )
    return (
        base_prompt
        + "\n\nOldingi JSON natija validatsiyadan o'tmadi: "
        + reason
        + "\n" + exact_count_instruction
        + "Barcha slaydlarni boshidan qayta yarat. Xatoni tuzat, "
          "barcha qat'iy format va slayd tartibi qoidalariga rioya qil. "
          "Faqat to'liq, parse qilinadigan JSON qaytar; izoh yoki markdown qo'shma."
    )


async def _generate_outline_chunks(provider, topic: str, slide_count: int, base_prompt: str, progress_callback=None) -> str:
    """Generate a compact structural outline first, then detailed slide content in chunks."""
    log = logging.getLogger("tez-slayd.gemini")
    structure_prompt = (
        "Sen taqdimot arxitektorisan. Quyidagi mavzu uchun aynan "
        + str(slide_count) + " slaydlik ixcham STRUKTURAVIY OUTLINE yarat.\n"
        + "Mavzu: " + topic + "\n"
        + "Har slayd uchun title, layout_type (hero_title, split_image_text, bento_grid, big_stats, comparison_columns, timeline_steps yoki key_takeaway_quote), "
        + "visual_type (content, comparison, process, timeline, table, chart yoki image) va key_points (2-3 qisqa band) ber. "
        + "Ketma-ket uchta slaydda bir xil oddiy ro‘yxat layoutini tanlama. Image layoutlar umumiy slaydlarning 40–50 foizini tashkil qilsin. "
        + "1-muqova, 2-reja, 3-kirish, oxiridan 3-xulosa, oxiridan 2-manbalar, oxirgi-rahmat bo'lsin. "
        + "Sarlavhalar takrorlanmasin. Faqat JSON: " + '{"slides":[{"title":"...","layout_type":"bento_grid","visual_type":"content","key_points":["..."]}]}'
    )
    structure = None
    structure_error = None
    for attempt in range(_MAX_RETRIES):
        try:
            raw = await provider.generate_json(
                structure_prompt,
                max_output_tokens=min(max(settings.gemini_max_output_tokens, 2048), 4096),
            )
            cleaned = re.sub(r"^\s*\x60{3}(?:json)?\s*", "", str(raw).strip())
            cleaned = re.sub(r"\s*\x60{3}\s*$", "", cleaned)
            parsed = json.loads(cleaned)
            candidate = parsed.get("slides") if isinstance(parsed, dict) else None
            if not isinstance(candidate, list) or len(candidate) != slide_count:
                actual = len(candidate) if isinstance(candidate, list) else 0
                raise ValueError(
                    f"Strukturaviy outline aynan {slide_count} ta slayd bo'lishi kerak; hozir {actual} ta."
                )
            structure = []
            for index, item in enumerate(candidate, start=1):
                if not isinstance(item, dict) or not str(item.get("title") or "").strip():
                    raise ValueError(f"Strukturaviy outline {index}-slaydi sarlavhasiz.")
                points = item.get("key_points")
                if not isinstance(points, list):
                    points = []
                title = str(item["title"]).strip()
                if index == 2:
                    title = "Reja"
                elif index == 3:
                    title = "Kirish"
                elif index == slide_count - 2:
                    title = "Xulosa"
                elif index == slide_count - 1:
                    title = "Foydalanilgan manbalar"
                elif index == slide_count:
                    title = "E’tiboringiz uchun rahmat"
                visual_type = str(item.get("visual_type") or "content").strip().casefold()
                if visual_type not in {"content", "comparison", "process", "timeline", "table", "chart", "image"}:
                    visual_type = "content"
                layout_type = str(item.get("layout_type") or "").strip().casefold()
                if layout_type not in {
                    "hero_title", "split_image_text", "bento_grid", "big_stats",
                    "comparison_columns", "timeline_steps", "key_takeaway_quote",
                }:
                    layout_type = {
                        "image": "split_image_text", "chart": "big_stats",
                        "comparison": "comparison_columns", "process": "timeline_steps",
                        "timeline": "timeline_steps",
                    }.get(visual_type, "bento_grid")
                if index == 1:
                    layout_type, visual_type = "hero_title", "content"
                elif index in {2, 3}:
                    layout_type, visual_type = "bento_grid", "content"
                elif index == slide_count - 2:
                    layout_type, visual_type = "bento_grid", "content"
                elif index == slide_count - 1:
                    layout_type, visual_type = "bento_grid", "content"
                elif index == slide_count:
                    layout_type, visual_type = "hero_title", "content"
                structure.append({
                    "index": index,
                    "title": title,
                    "layout_type": layout_type,
                    "visual_type": visual_type,
                    "key_points": [str(point).strip() for point in points[:3] if str(point).strip()],
                })
            # Avoid three consecutive list-like layouts across chunk boundaries.
            for position in range(2, len(structure)):
                previous_two = [
                    structure[position - 2]["layout_type"],
                    structure[position - 1]["layout_type"],
                ]
                current_layout = structure[position]["layout_type"]
                if previous_two[0] == previous_two[1] == current_layout and position not in {
                    0, 1, 2, slide_count - 3, slide_count - 2, slide_count - 1
                }:
                    structure[position]["layout_type"] = "comparison_columns"
                    structure[position]["visual_type"] = "comparison"
            break
        except Exception as exc:
            structure_error = exc
            log.warning("Gemini structural outline failed attempt=%d/%d: %s", attempt + 1, _MAX_RETRIES, exc)
            if attempt + 1 < _MAX_RETRIES and _is_retryable(exc):
                await asyncio.sleep(_RETRY_DELAYS[min(attempt, len(_RETRY_DELAYS) - 1)])
    if structure is None:
        raise ValueError(f"Strukturaviy outline yaratilmadi: {structure_error}") from structure_error
    if progress_callback:
        progress_callback(15, "Reja tuzilmoqda")
        progress_callback(20, "Matn yozilmoqda")

    # 8–10 slides per chunk where mathematically possible; 13–17 slides
    # necessarily produce a smaller final batch.
    chunk_count = max(2, (slide_count + 9) // 10)
    base_size = min(10, max(8, slide_count // chunk_count))
    sizes = [base_size] * chunk_count
    difference = slide_count - sum(sizes)
    if difference > 0:
        for index in range(difference):
            sizes[index % chunk_count] += 1
    elif difference < 0:
        reduction_left = -difference
        for index in range(chunk_count - 1, -1, -1):
            reduction = min(reduction_left, sizes[index] - 5)
            sizes[index] -= reduction
            reduction_left -= reduction
            if reduction_left == 0:
                break
    generated = []
    global_start = 1
    for chunk_index, chunk_size in enumerate(sizes, start=1):
        global_end = global_start + chunk_size - 1
        chunk_plan = structure[global_start - 1:global_end]
        chunk_prompt = (
            base_prompt
            + "\n\nGLOBAL STRUCTURAL OUTLINE (use these titles and key points; preserve order):\n"
            + json.dumps(chunk_plan, ensure_ascii=False)
            + "\n\nCHUNK MODE: umumiy taqdimot aynan " + str(slide_count) + " slayd. "
            + "Faqat global tartibdagi " + str(global_start) + "–" + str(global_end)
            + "-slaydlar uchun batafsil kontent yarat. JSON slides massivida aynan "
            + str(chunk_size) + " ta obyekt bo'lsin. Har bir title va visual_type strukturaga mos bo'lsin; "
            + "key_points asosida subtitle, 4-5 mazmunli bullet, zarur bo'lsa steps/rows/values/"
            + "comparison_sides va speaker_note yoz. Boshqa slaydlarni qaytarma. "
            + "Slayd raqamlari global taqdimotdagi o'rnini anglatadi. "
            + "1-slayd muqova, 2-slayd Reja, 3-slayd Kirish; umumiy taqdimotning "
            + str(slide_count - 2) + "-slaydi Xulosa, " + str(slide_count - 1)
            + "-slaydi Foydalanilgan manbalar, " + str(slide_count)
            + "-slaydi E'tiboringiz uchun rahmat bo'lishi shart. "
            + "Partiya ichidagi birinchi yoki oxirgi slaydni butun taqdimotning muqovasi/rahmati deb talqin qilma. "
            + 'Faqat JSON qaytar: {"slides":[...]}'
        )
        last_error = None
        for attempt in range(_MAX_RETRIES):
            try:
                log.info("Gemini content chunk %d/%d: global_slides=%d-%d count=%d",
                         chunk_index, len(sizes), global_start, global_end, chunk_size)
                raw = await provider.generate_json(
                    chunk_prompt, max_output_tokens=settings.gemini_max_output_tokens,
                )
                cleaned = re.sub(r"^\s*\x60{3}(?:json)?\s*", "", str(raw).strip())
                cleaned = re.sub(r"\s*\x60{3}\s*$", "", cleaned)
                parsed = json.loads(cleaned)
                chunk_slides = parsed.get("slides") if isinstance(parsed, dict) else None
                if not isinstance(chunk_slides, list) or len(chunk_slides) != chunk_size:
                    actual = len(chunk_slides) if isinstance(chunk_slides, list) else 0
                    raise ValueError(
                        f"Gemini chunk {chunk_index} {chunk_size} ta slayd qaytarishi kerak; hozir {actual} ta."
                    )
                if not all(isinstance(item, dict) for item in chunk_slides):
                    raise ValueError(f"Gemini chunk {chunk_index} ichida noto'g'ri slayd obyekt bor.")
                for offset, slide in enumerate(chunk_slides):
                    expected = chunk_plan[offset]
                    slide["title"] = expected["title"]
                    slide["layout_type"] = expected["layout_type"]
                    slide["visual_type"] = expected["visual_type"]
                generated.extend(chunk_slides)
                last_error = None
                break
            except Exception as exc:
                last_error = exc
                if attempt + 1 < _MAX_RETRIES and _is_retryable(exc):
                    await asyncio.sleep(_RETRY_DELAYS[min(attempt, len(_RETRY_DELAYS) - 1)])
        if last_error is not None:
            raise ValueError(f"Gemini chunk {chunk_index} yaratilmadi: {last_error}") from last_error
        if progress_callback:
            progress_callback(20 + int(50 * chunk_index / len(sizes)), "Matn yozilmoqda")
        global_start = global_end + 1
    if len(generated) != slide_count:
        raise ValueError(f"Chunk yig'indisi xato: {len(generated)} / {slide_count} slayd.")
    return json.dumps({"slides": generated}, ensure_ascii=False)


async def generate_outline(topic: str, slide_count: int, progress_callback=None) -> PresentationOutline:
    """Gemini orqali taqdimot tarkibini yaratadi (avtomatik retry bilan)."""
    log = logging.getLogger("tez-slayd.gemini")
    get_slide_structure(slide_count)
    provider = GeminiProvider(api_key=settings.gemini_api_key, model=settings.gemini_model)
    base_prompt = _OUTLINE_PROMPT.format(topic=topic, slide_count=slide_count)
    prompt = base_prompt
    repair_used = False
    first_valid_outline: PresentationOutline | None = None
    last_exc: Exception | None = None

    for attempt in range(_MAX_RETRIES):
        try:
            log.info("Gemini so'rovi (urinish %d/%d): mavzu=%r", attempt + 1, _MAX_RETRIES, topic)
            if slide_count > 12:
                response_text = await _generate_outline_chunks(
                    provider, topic, slide_count, prompt, progress_callback=progress_callback,
                )
            else:
                if progress_callback:
                    progress_callback(15, "Reja tuzilmoqda")
                    progress_callback(20, "Matn yozilmoqda")
                response_text = await provider.generate_json(
                    prompt, max_output_tokens=settings.gemini_max_output_tokens
                )
            outline = _parse_outline(response_text, topic, slide_count)
            if progress_callback:
                progress_callback(70, "Matn yozilmoqda")
            if first_valid_outline is None:
                first_valid_outline = outline
            from src.templates.builtin import _LAYOUT_CAPACITY
            visual_layouts = {
                "content": "single_focus", "comparison": "comparison",
                "process": "process", "timeline": "timeline", "table": "data_table",
                "chart": "chart", "image": "visual_story",
            }
            quality_slides = []
            for slide_index, slide in enumerate(outline.slides):
                archetype = (
                    "title" if slide_index == 0 else
                    "thanks" if slide_index == slide_count - 1 else
                    "conclusion" if slide_index == slide_count - 3 else
                    "references" if slide_index == slide_count - 2 else
                    "agenda" if slide_index == 1 else
                    "introduction" if slide_index == 2 else
                    visual_layouts.get(slide.visual_type, "single_focus")
                )
                quality_slides.append({
                    "title": slide.title,
                    "subtitle": slide.subtitle,
                    "bullets": slide.bullets,
                    "steps": slide.steps,
                    "events": slide.steps if slide.visual_type == "timeline" else [],
                    "layout": archetype,
                    "max_words": _LAYOUT_CAPACITY.get(archetype),
                    "overflow_policy": "reject",
                })
            quality_report = assess_slide_content(quality_slides)
            if quality_report["needs_repair"] and not repair_used and attempt < _MAX_RETRIES - 1:
                repair_used = True
                prompt = (
                    base_prompt
                    + "\n\nSIFAT TUZATISH BUYRUG'I:\n"
                    + repair_prompt(topic, issues=quality_report["issues"])
                )
                log.warning(
                    "Gemini kontenti sifati yetarli emas; boyitish uchun bitta tuzatish so'rovi yuboriladi: %s",
                    " | ".join(quality_report["issues"])[:300],
                )
                continue
            log.info("Outline tayyor: %d ta slayd.", len(outline.slides))
            return outline

        except ValueError as exc:
            if repair_used and first_valid_outline is not None:
                log.warning(
                    "Gemini sifatni tuzatish urinishi xato berdi; birinchi valid outline qaytariladi: %s",
                    str(exc)[:300],
                )
                return first_valid_outline
            if not repair_used and attempt < _MAX_RETRIES - 1:
                repair_used = True
                prompt = _build_outline_repair_prompt(base_prompt, str(exc))
                log.warning(
                    "Gemini outline validatsiyadan o'tmadi; bitta tuzatish so'rovi yuboriladi: %s",
                    str(exc)[:300],
                )
                continue
            raise
        except Exception as exc:
            if repair_used and first_valid_outline is not None:
                log.warning(
                    "Gemini sifatni tuzatish urinishi muvaffaqiyatsiz; birinchi valid outline qaytariladi: %s",
                    str(exc)[:300],
                )
                return first_valid_outline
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
# QUALITY ENGINE — SHARED IMPLEMENTATION
# ============================================================


def apply_quality_pass(presentation: Presentation, *, strict: bool = False) -> dict:
    """Delegate legacy PPTX builds to the shared root quality engine."""
    from quality_engine import apply_quality_pass as shared_quality_pass

    return shared_quality_pass(presentation, strict=strict)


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


# ============================================================
# CANONICAL DISPATCHER FACTORY
# ============================================================

def create_dispatcher() -> Dispatcher:
    """Build the one supported Telegram dispatcher for every runtime.

    Both production webhook and local development must register the same
    Mini App-only router and use the same restart-safe SQLite FSM storage.
    Keep the router import lazy because miniapp_only_router imports this module
    for database/settings helpers.
    """
    from src.bot.storage import SQLiteStorage
    import miniapp_only_router

    dispatcher = Dispatcher(storage=SQLiteStorage(_db_connection))
    dispatcher.include_router(miniapp_only_router.router)
    return dispatcher


# ============================================================
# LOCAL DEVELOPMENT ENTRYPOINT — MINI APP ONLY
# ============================================================

async def run_bot() -> None:
    """Run the Mini App-only chat router for local development.

    Production must use the WSGI webhook runtime. This polling entrypoint is
    guarded by Settings.require_polling_allowed() to prevent Telegram update
    conflicts and duplicate wallet/order processing.
    """
    settings.validate()
    settings.require_polling_allowed()
    init_db()

    bot = Bot(
        token=settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = create_dispatcher()

    log = logging.getLogger(__name__)
    try:
        bot_info = await bot.get_me()
        log.info("Mini App-only local bot started: @%s (id=%s)", bot_info.username, bot_info.id)
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        await bot.session.close()
        log.info("Bot session closed.")


def main() -> None:
    configure_logging()
    try:
        asyncio.run(run_bot())
    except KeyboardInterrupt:
        logging.getLogger(__name__).info("Bot stopped.")


if __name__ == "__main__":
    main()
