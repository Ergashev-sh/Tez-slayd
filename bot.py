import asyncio
import html
import hashlib
import hmac
import json
import logging
import os
import sqlite3
import sys
import time
from contextlib import contextmanager
from collections.abc import Iterator
from pathlib import Path

from aiogram import Bot, Dispatcher, F
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from src.storage.fsm import SQLiteFSMStorage
from src.job_limiter import AsyncJobLimiter
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import (
    BotCommand, BotCommandScopeChat, BotCommandScopeDefault, Document, BufferedInputFile,
    CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, WebAppInfo,
    Message, ReplyKeyboardMarkup,
)
from dotenv import load_dotenv

from src.config import settings

from presentation import build_presentation, generate_slide_content, inspect_template, generate_template_mapping, build_builtin_template_mapping, MODEL_NAME, translate_template_to_uzbek
from presentation import build_semantic_slide_sequence
from visual_engine import generate_visual_assets, apply_visual_assets
from src.templates.pptx_themes import THEMES as PPTX_THEMES, build_theme_template
from pptx_validator import validate_pptx_bytes
from quality_engine import finalize_pptx_quality
from src.user_errors import user_facing_generation_error

from storage import (
    get_setting, get_topic, init_storage_schema, register_user,
    set_setting, set_topic, save_archived_file, get_archived_presentation,
)

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

BOT_TOKEN = settings.bot_token
ADMIN_ID = str(settings.admin_id or "")
DB_PATH = settings.resolved_database_path()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("tez-slayd")

# Safe default; administrator can change this limit from the admin panel.
DEFAULT_PRESENTATION_CONCURRENCY = 2
PRESENTATION_LIMITER = AsyncJobLimiter(DEFAULT_PRESENTATION_CONCURRENCY)


async def load_presentation_limit() -> int:
    """Restore the administrator-selected concurrency after every restart."""
    with get_db() as conn:
        raw_value = get_setting(conn, "presentation_concurrency")
    try:
        limit = int(raw_value) if raw_value is not None else DEFAULT_PRESENTATION_CONCURRENCY
    except (TypeError, ValueError):
        limit = DEFAULT_PRESENTATION_CONCURRENCY
    if limit not in (1, 2, 3, 5, 10):
        limit = DEFAULT_PRESENTATION_CONCURRENCY
    await PRESENTATION_LIMITER.set_limit(limit)
    return limit


class AdminAddForm(StatesGroup):
    telegram_id = State()


class TemplateAdminForm(StatesGroup):
    upload_file = State()
    preview_photo = State()


class PresentationForm(StatesGroup):
    slide_count = State()
    template = State()
    theme = State()
    topic = State()
    author = State()
    group = State()


TEMPLATES = {
    "standard": ("🎨 Standart", "Maximalism PowerPoint dizayni"),
}


@contextmanager
def get_db() -> Iterator[sqlite3.Connection]:
    """Open a short-lived SQLite connection and always commit/rollback and close it."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=15000")
    try:
        yield conn
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    with get_db() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS presentation_requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                telegram_id INTEGER NOT NULL,
                username TEXT,
                slide_count INTEGER NOT NULL,
                template_code TEXT NOT NULL,
                template_name TEXT NOT NULL,
                topic TEXT NOT NULL,
                author TEXT,
                status TEXT NOT NULL DEFAULT 'pending',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        init_storage_schema(conn)
        conn.execute("""CREATE TABLE IF NOT EXISTS admins (
            telegram_id INTEGER PRIMARY KEY, added_by INTEGER NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS manual_payments (
            payment_id TEXT PRIMARY KEY, telegram_id INTEGER NOT NULL,
            amount INTEGER NOT NULL, currency TEXT NOT NULL DEFAULT 'UZS',
            status TEXT NOT NULL DEFAULT 'waiting_receipt', order_data TEXT NOT NULL,
            receipt_file_id TEXT, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            reviewed_at TEXT, reviewed_by INTEGER, rejection_reason TEXT, request_id INTEGER
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS subscription_channels (
            id INTEGER PRIMARY KEY AUTOINCREMENT, chat_id TEXT NOT NULL UNIQUE,
            title TEXT NOT NULL, invite_url TEXT NOT NULL,
            is_active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )""")
        user_columns = {row[1] for row in conn.execute("PRAGMA table_info(users)")}
        for name, definition in {
            "balance_uzs": "INTEGER NOT NULL DEFAULT 0",
            "is_blocked": "INTEGER NOT NULL DEFAULT 0",
            "free_trial_eligible": "INTEGER NOT NULL DEFAULT 0",
            "free_trial_used": "INTEGER NOT NULL DEFAULT 0",
            "channel_prompt_skipped": "INTEGER NOT NULL DEFAULT 0",
        }.items():
            if name not in user_columns:
                conn.execute(f"ALTER TABLE users ADD COLUMN {name} {definition}")
        columns = {row[1] for row in conn.execute("PRAGMA table_info(presentation_requests)")}
        if "group_name" not in columns:
            conn.execute("ALTER TABLE presentation_requests ADD COLUMN group_name TEXT")
            columns.add("group_name")
        for name, definition in {
            "started_at": "TEXT",
            "finished_at": "TEXT",
            "duration_seconds": "REAL",
            "error_message": "TEXT",
            "delivery_status": "TEXT NOT NULL DEFAULT 'not_required'",
            "delivery_attempts": "INTEGER NOT NULL DEFAULT 0",
            "delivery_last_error": "TEXT",
            "delivery_updated_at": "TEXT",
            "theme_code": "TEXT",
            "charged_amount": "INTEGER NOT NULL DEFAULT 0",
            "subscription_quota_used": "INTEGER NOT NULL DEFAULT 0",
            "free_trial_used": "INTEGER NOT NULL DEFAULT 0",
            "refund_processed": "INTEGER NOT NULL DEFAULT 0",
            "recovery_notified_at": "TEXT",
        }.items():
            if name not in columns:
                conn.execute(f"ALTER TABLE presentation_requests ADD COLUMN {name} {definition}")
        conn.execute(
            "UPDATE presentation_requests SET delivery_status='pending', "
            "delivery_updated_at=CURRENT_TIMESTAMP "
            "WHERE status='completed' AND delivery_status='not_required' "
            "AND EXISTS (SELECT 1 FROM archived_files a WHERE a.request_id=presentation_requests.id "
            "AND a.file_type='presentation')"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_requests_status_created "
            "ON presentation_requests(status, created_at)"
        )
        conn.execute(
            "UPDATE presentation_requests SET delivery_status='pending', "
            "delivery_updated_at=CURRENT_TIMESTAMP "
            "WHERE delivery_status='sending' AND status='completed' "
            "AND EXISTS (SELECT 1 FROM archived_files a WHERE a.request_id=presentation_requests.id "
            "AND a.file_type='presentation') "
            "AND (delivery_updated_at IS NULL OR delivery_updated_at <= datetime('now','-10 minutes'))"
        )


def create_request_if_idle(
    conn: sqlite3.Connection,
    *,
    telegram_id: int,
    username: str | None,
    slide_count: int,
    template_code: str,
    template_name: str,
    topic: str,
    author: str | None,
    group_name: str | None = None,
    theme_code: str | None = None,
    prepaid: bool = False,
) -> int | None:
    """Atomically prevent duplicate/concurrent active orders for one user."""
    if isinstance(slide_count, bool) or not isinstance(slide_count, int) or not 10 <= slide_count <= 25:
        return -4
    conn.execute("BEGIN IMMEDIATE")
    active = conn.execute(
        "SELECT id FROM presentation_requests "
        "WHERE telegram_id=? AND status IN ('pending','processing') "
        "ORDER BY id DESC LIMIT 1",
        (telegram_id,),
    ).fetchone()
    if active:
        return None

    settings_table = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='miniapp_settings'"
    ).fetchone()
    user_columns = {row["name"] for row in conn.execute("PRAGMA table_info(users)")}
    charge = 0
    quota_used = 0
    free_trial_used = 0
    if settings_table and "balance_uzs" in user_columns:
        user_row = conn.execute(
            "SELECT balance_uzs,free_trial_eligible,free_trial_used FROM users WHERE telegram_id=?",
            (telegram_id,),
        ).fetchone()
        if not user_row:
            return -2
        balance = int(user_row["balance_uzs"] or 0)
        subscription = conn.execute(
            "SELECT s.plan_id,s.presentation_limit,s.used_count,p.discount,p.max_slides "
            "FROM miniapp_subscriptions s JOIN miniapp_subscription_plans p ON p.id=s.plan_id "
            "WHERE s.telegram_id=? AND s.status='active' AND s.expires_at>=date('now') "
            "ORDER BY s.started_at DESC LIMIT 1",
            (telegram_id,),
        ).fetchone()
        if subscription and slide_count > int(subscription["max_slides"] or 25):
            return -4
        if not prepaid:
            free_trial = bool(user_row["free_trial_eligible"]) and not bool(user_row["free_trial_used"])
            if free_trial:
                cursor = conn.execute(
                    "UPDATE users SET free_trial_used=1 "
                    "WHERE telegram_id=? AND free_trial_eligible=1 AND free_trial_used=0",
                    (telegram_id,),
                )
                if cursor.rowcount != 1:
                    return -1
                free_trial_used = 1
            else:
                settings = {row["key"]: row["value"] for row in conn.execute(
                    "SELECT key,value FROM miniapp_settings"
                )}
                try:
                    base_slides = int(settings.get("base_slides", 10))
                    base_price = int(settings.get("base_price", 4000))
                    increment = int(settings.get("increment_price", 500))
                except (TypeError, ValueError):
                    base_slides, base_price, increment = 10, 4000, 500
                gross_price = max(0, base_price + max(0, slide_count - base_slides) * increment)
                if subscription and int(subscription["used_count"] or 0) < int(subscription["presentation_limit"] or 0):
                    quota_used = 1
                else:
                    discount = int(subscription["discount"] or 0) if subscription else 0
                    charge = (gross_price * max(0, 100 - discount) + 50) // 100
                if balance < charge:
                    return -1
                if charge:
                    conn.execute(
                        "UPDATE users SET balance_uzs=COALESCE(balance_uzs,0)-? "
                        "WHERE telegram_id=? AND COALESCE(balance_uzs,0)>=?",
                        (charge, telegram_id, charge),
                    )
                    if conn.execute("SELECT changes()").fetchone()[0] != 1:
                        return -1
                if quota_used:
                    conn.execute(
                        "UPDATE miniapp_subscriptions SET used_count=used_count+1 "
                        "WHERE telegram_id=? AND status='active' AND expires_at>=date('now') "
                        "AND used_count<presentation_limit",
                        (telegram_id,),
                    )
                    if conn.execute("SELECT changes()").fetchone()[0] != 1:
                        return -1

    cursor = conn.execute(
        """INSERT INTO presentation_requests
        (telegram_id, username, slide_count, template_code, template_name, topic, author,
         group_name, theme_code, charged_amount, subscription_quota_used, free_trial_used, status)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'processing')""",
        (telegram_id, username, slide_count, template_code, template_name, topic, author,
         group_name, theme_code, charge, quota_used, free_trial_used),
    )
    return int(cursor.lastrowid)


def get_webhook_queue_monitor(conn: sqlite3.Connection) -> tuple[dict[str, int], sqlite3.Row | None]:
    """Return webhook queue counts and the latest failed update, if the queue exists."""
    exists = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='webhook_updates'"
    ).fetchone()
    counts = {"pending": 0, "processing": 0, "failed": 0}
    if not exists:
        return counts, None
    for row in conn.execute(
        "SELECT status, COUNT(*) AS amount FROM webhook_updates GROUP BY status"
    ).fetchall():
        if row["status"] in counts:
            counts[row["status"]] = int(row["amount"])
    latest = conn.execute(
        "SELECT update_id, last_error, updated_at FROM webhook_updates "
        "WHERE status='failed' ORDER BY updated_at DESC, update_id DESC LIMIT 1"
    ).fetchone()
    return counts, latest


def retry_failed_webhook_updates(limit: int = 100) -> int:
    """Requeue a bounded batch of terminal webhook failures for operator retry."""
    with get_db() as conn:
        exists = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='webhook_updates'"
        ).fetchone()
        if not exists:
            return 0
        conn.execute("BEGIN IMMEDIATE")
        cursor = conn.execute(
            "UPDATE webhook_updates SET status='pending', attempts=0, last_error=NULL, "
            "updated_at=CURRENT_TIMESTAMP WHERE update_id IN ("
            "SELECT update_id FROM webhook_updates WHERE status='failed' "
            "ORDER BY updated_at, update_id LIMIT ?)",
            (max(1, min(int(limit), 1000)),),
        )
        return cursor.rowcount


def mark_request_failed(
    conn: sqlite3.Connection,
    request_id: int,
    duration_seconds: float,
    error: Exception,
    *,
    archived_file_id: str | None = None,
) -> bool:
    """Mark generation failed only when no retrievable archive exists."""
    archive_table = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='archived_files'"
    ).fetchone()
    archived = None
    if archive_table:
        archived = conn.execute(
            "SELECT 1 FROM archived_files WHERE request_id=? AND file_type='presentation' LIMIT 1",
            (request_id,),
        ).fetchone()
    if archived_file_id or archived:
        return False
    conn.execute(
        "UPDATE presentation_requests SET status='failed', "
        "finished_at=CURRENT_TIMESTAMP, duration_seconds=?, error_message=? WHERE id=?",
        (duration_seconds, str(error)[:1000], request_id),
    )
    return True


def refund_failed_request(conn: sqlite3.Connection, request_id: int) -> bool:
    """Refund one failed order exactly once, including free-trial/subscription quota."""
    row = conn.execute(
        "SELECT telegram_id,charged_amount,subscription_quota_used,free_trial_used,status,refund_processed "
        "FROM presentation_requests WHERE id=?",
        (request_id,),
    ).fetchone()
    if not row or row["status"] != "failed" or int(row["refund_processed"] or 0):
        return False

    claimed = conn.execute(
        "UPDATE presentation_requests SET refund_processed=1 "
        "WHERE id=? AND status='failed' AND COALESCE(refund_processed,0)=0",
        (request_id,),
    )
    if claimed.rowcount != 1:
        return False

    amount = int(row["charged_amount"] or 0)
    if amount:
        conn.execute(
            "UPDATE users SET balance_uzs=COALESCE(balance_uzs,0)+? WHERE telegram_id=?",
            (amount, row["telegram_id"]),
        )

    if int(row["subscription_quota_used"] or 0):
        table = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='miniapp_subscriptions'"
        ).fetchone()
        if table:
            conn.execute(
                "UPDATE miniapp_subscriptions SET used_count=MAX(0,used_count-1) "
                "WHERE telegram_id=?",
                (row["telegram_id"],),
            )

    if int(row["free_trial_used"] or 0):
        conn.execute(
            "UPDATE users SET free_trial_used=0 WHERE telegram_id=?",
            (row["telegram_id"],),
        )
    return True


def recover_interrupted_requests() -> int:
    """Fail interrupted jobs and atomically restore their money/quota."""
    recovery_error = (
        "Server qayta ishga tushgani sababli buyurtma jarayoni uzilib qoldi. "
        "To‘lov qaytarildi. Quyidagi tugma orqali qayta urinishingiz mumkin."
    )
    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        archived_cursor = conn.execute(
            """
            UPDATE presentation_requests
            SET status='completed',
                delivery_status='pending',
                delivery_updated_at=CURRENT_TIMESTAMP,
                finished_at=COALESCE(finished_at, CURRENT_TIMESTAMP),
                duration_seconds=COALESCE(duration_seconds,
                    CASE WHEN started_at IS NOT NULL THEN
                        MAX(0, (julianday(CURRENT_TIMESTAMP) - julianday(started_at)) * 86400)
                    ELSE NULL END),
                error_message=NULL
            WHERE status='processing'
              AND EXISTS (
                  SELECT 1 FROM archived_files
                  WHERE archived_files.request_id=presentation_requests.id
                    AND archived_files.file_type='presentation'
              )
            """
        )
        interrupted = conn.execute(
            "SELECT id FROM presentation_requests WHERE status='processing' "
            "AND NOT EXISTS (SELECT 1 FROM archived_files a "
            "WHERE a.request_id=presentation_requests.id AND a.file_type='presentation')"
        ).fetchall()
        recovered = 0
        for item in interrupted:
            cursor = conn.execute(
                """
                UPDATE presentation_requests
                SET status='failed',
                    finished_at=CURRENT_TIMESTAMP,
                    duration_seconds=CASE
                        WHEN started_at IS NOT NULL THEN
                            MAX(0, (julianday(CURRENT_TIMESTAMP) - julianday(started_at)) * 86400)
                        ELSE NULL
                    END,
                    error_message=?
                WHERE id=? AND status='processing'
                """,
                (recovery_error, item["id"]),
            )
            if cursor.rowcount == 1:
                refund_failed_request(conn, int(item["id"]))
                recovered += 1

    with get_db() as conn:
        delivery_cursor = conn.execute(
            "UPDATE presentation_requests SET delivery_status='pending', "
            "delivery_updated_at=CURRENT_TIMESTAMP "
            "WHERE delivery_status='sending' AND status='completed' "
            "AND EXISTS (SELECT 1 FROM archived_files a WHERE a.request_id=presentation_requests.id "
            "AND a.file_type='presentation') "
            "AND (delivery_updated_at IS NULL OR delivery_updated_at <= datetime('now','-10 minutes'))"
        )
    if recovered or delivery_cursor.rowcount:
        logger.warning(
            "Restart recovery: %s buyurtma holati, %s ta yetkazish navbatga qaytarildi.",
            recovered + archived_cursor.rowcount, delivery_cursor.rowcount,
        )
    return recovered + archived_cursor.rowcount


async def notify_recovered_requests(bot: Bot) -> int:
    """Tell users about interrupted orders and provide a safe retry action."""
    with get_db() as conn:
        rows = conn.execute(
            "SELECT id,telegram_id FROM presentation_requests "
            "WHERE status='failed' AND error_message LIKE 'Server qayta ishga tushgani sababli%' "
            "AND recovery_notified_at IS NULL ORDER BY id LIMIT 100"
        ).fetchall()
    notified = 0
    for row in rows:
        request_id = int(row["id"])
        try:
            await bot.send_message(
                chat_id=int(row["telegram_id"]),
                text=(
                    "⚠️ <b>BUYURTMA SERVER QAYTA ISHGA TUSHGANI UCHUN TO‘XTADI</b>\n"
                    f"Buyurtma: <code>#{request_id}</code>\n"
                    "Balans yoki tarif limitingiz qayta tiklandi. Yangi buyurtma uchun quyidagi tugmani bosing."
                ),
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                    InlineKeyboardButton(
                        text="🔄 Qayta urinish",
                        callback_data=f"retry_order:{request_id}",
                    )
                ]]),
            )
            with get_db() as conn:
                conn.execute(
                    "UPDATE presentation_requests SET recovery_notified_at=CURRENT_TIMESTAMP "
                    "WHERE id=? AND recovery_notified_at IS NULL",
                    (request_id,),
                )
            notified += 1
        except Exception:
            logger.exception("Qayta tiklangan buyurtma haqida foydalanuvchiga xabar yuborilmadi: #%s", request_id)
    return notified

async def deliver_archived_presentation(
    bot: Bot, request_id: int, telegram_id: int, file_id: str,
    caption: str | None, *, attempts: int = 1,
    reply_markup: InlineKeyboardMarkup | None = None,
) -> bool:
    """Deliver a persisted archive file with durable, retryable state."""
    if reply_markup is None:
        reply_markup = InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(
                text="✏️ Taqdimotni tahrirlash",
                web_app=WebAppInfo(url=f"https://tez-slayd-bot.alwaysdata.net/miniapp/editor/{request_id}"),
            )
        ]])
    with get_db() as conn:
        cursor = conn.execute(
            "UPDATE presentation_requests SET delivery_status='sending', "
            "delivery_updated_at=CURRENT_TIMESTAMP "
            "WHERE id=? AND status='completed' AND delivery_status='pending'",
            (request_id,),
        )
        claimed = cursor.rowcount == 1
    if not claimed:
        return False

    for attempt in range(max(1, attempts)):
        with get_db() as conn:
            conn.execute(
                "UPDATE presentation_requests SET delivery_attempts=delivery_attempts+1, "
                "delivery_updated_at=CURRENT_TIMESTAMP WHERE id=? AND delivery_status='sending'",
                (request_id,),
            )
        try:
            await bot.send_document(
                chat_id=telegram_id,
                document=file_id,
                caption=(caption or "📄 Taqdimotingiz")[:900],
                reply_markup=reply_markup,
            )
            with get_db() as conn:
                conn.execute(
                    "UPDATE presentation_requests SET delivery_status='sent', "
                    "delivery_last_error=NULL, delivery_updated_at=CURRENT_TIMESTAMP "
                    "WHERE id=? AND delivery_status='sending'",
                    (request_id,),
                )
            return True
        except asyncio.CancelledError:
            # A cancelled worker must release its durable claim immediately.
            # Telegram delivery may be ambiguous, so retries remain at-least-once.
            with get_db() as conn:
                conn.execute(
                    "UPDATE presentation_requests SET delivery_status='pending', "
                    "delivery_last_error=?, delivery_updated_at=CURRENT_TIMESTAMP "
                    "WHERE id=? AND delivery_status='sending'",
                    ("Yetkazish jarayoni to‘xtatildi; qayta uriniladi.", request_id),
                )
            logger.warning("Taqdimot yetkazish vazifasi bekor qilindi: #%s", request_id)
            raise
        except Exception as exc:
            logger.exception("Taqdimotni foydalanuvchiga yuborib bo‘lmadi: #%s", request_id)
            if attempt + 1 >= max(1, attempts):
                with get_db() as conn:
                    conn.execute(
                        "UPDATE presentation_requests SET delivery_status="
                        "CASE WHEN delivery_attempts >= 10 THEN 'failed' ELSE 'pending' END, "
                        "delivery_last_error=?, delivery_updated_at=CURRENT_TIMESTAMP "
                        "WHERE id=? AND delivery_status='sending'",
                        (str(exc)[:1000], request_id),
                    )
            else:
                with get_db() as conn:
                    conn.execute(
                        "UPDATE presentation_requests SET delivery_last_error=?, "
                        "delivery_updated_at=CURRENT_TIMESTAMP WHERE id=? AND delivery_status='sending'",
                        (str(exc)[:1000], request_id),
                    )
                await asyncio.sleep(min(2 ** attempt, 5))
    return False


def requeue_failed_deliveries(limit: int = 100) -> int:
    """Reset a bounded batch of terminal delivery failures for an explicit admin retry."""
    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        cursor = conn.execute(
            "UPDATE presentation_requests SET delivery_status='pending', "
            "delivery_attempts=0, delivery_last_error=NULL, "
            "delivery_updated_at=CURRENT_TIMESTAMP "
            "WHERE id IN (SELECT id FROM presentation_requests "
            "WHERE status='completed' AND delivery_status='failed' "
            "ORDER BY delivery_updated_at, id LIMIT ?)",
            (max(1, min(int(limit), 1000)),),
        )
        return cursor.rowcount


async def retry_pending_deliveries(bot: Bot, limit: int = 50) -> int:
    """Retry a bounded batch of archived presentations awaiting user delivery."""
    with get_db() as conn:
        rows = conn.execute(
            "SELECT r.id, r.telegram_id, a.telegram_file_id, a.caption "
            "FROM presentation_requests r JOIN archived_files a "
            "ON a.request_id=r.id AND a.file_type='presentation' "
            "WHERE r.status='completed' AND r.delivery_status='pending' "
            "ORDER BY r.id LIMIT ?",
            (limit,),
        ).fetchall()
    delivered = 0
    for row in rows:
        if await deliver_archived_presentation(
            bot, row["id"], row["telegram_id"], row["telegram_file_id"], row["caption"]
        ):
            delivered += 1
    return delivered

async def delivery_retry_loop(bot: Bot, interval_seconds: int = 60) -> None:
    """Periodically retry archived files that could not be delivered to users."""
    while True:
        await asyncio.sleep(max(10, interval_seconds))
        try:
            delivered = await retry_pending_deliveries(bot)
            if delivered:
                logger.info("Fon rejimida %s ta kutayotgan taqdimot yetkazildi.", delivered)
        except Exception:
            logger.exception("Kutayotgan taqdimotlarni qayta yetkazish siklida xato.")


def is_admin(user_id: int) -> bool:
    if bool(ADMIN_ID) and str(user_id) == ADMIN_ID:
        return True
    try:
        with get_db() as conn:
            return conn.execute("SELECT 1 FROM admins WHERE telegram_id=?", (int(user_id),)).fetchone() is not None
    except Exception:
        return False


def cancel_button() -> list[InlineKeyboardButton]:
    return [InlineKeyboardButton(text="✖️ Bekor qilish", callback_data="flow:cancel")]


def slide_keyboard() -> InlineKeyboardMarkup:
    buttons = [
        InlineKeyboardButton(text=f"📄 {count} ta", callback_data=f"slides:{count}")
        for count in range(10, 26)
    ]
    rows = [buttons[index:index + 4] for index in range(0, len(buttons), 4)]
    rows.append(cancel_button())
    return InlineKeyboardMarkup(inline_keyboard=rows)


def template_keyboard() -> InlineKeyboardMarkup:
    with get_db() as conn:
        rows = conn.execute(
            "SELECT id, name, description, preview_file_id FROM presentation_templates "
            "WHERE is_active=1 ORDER BY id DESC"
        ).fetchall()
    if rows:
        buttons = [[InlineKeyboardButton(
            text=f"🎨 {row['name'][:45]}",
            callback_data=f"dbtemplate:{row['id']}"
        )] for row in rows]
    else:
        buttons = [[InlineKeyboardButton(
            text=f"{details[0]} — {details[1]}",
            callback_data=f"template:{code}",
        )] for code, details in TEMPLATES.items()]
    buttons.append([
        InlineKeyboardButton(text="⬅️ Orqaga", callback_data="flow:slides"),
        InlineKeyboardButton(text="✖️ Bekor qilish", callback_data="flow:cancel"),
    ])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def theme_keyboard() -> InlineKeyboardMarkup:
    buttons = [[InlineKeyboardButton(
        text="🎨 Maximalism — yagona standart dizayn",
        callback_data="theme:academic",
    )]]
    buttons.append([InlineKeyboardButton(text="⬅️ Orqaga", callback_data="flow:slides"),
                    InlineKeyboardButton(text="✖️ Bekor qilish", callback_data="flow:cancel")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def skip_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⏭ O‘tkazib yuborish", callback_data="author:skip")],
        [InlineKeyboardButton(text="✖️ Bekor qilish", callback_data="flow:cancel")],
    ])


def group_skip_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⏭ Guruhni o‘tkazib yuborish", callback_data="group:skip")],
        [InlineKeyboardButton(text="✖️ Bekor qilish", callback_data="flow:cancel")],
    ])


def main_menu(user_id: int | None = None) -> ReplyKeyboardMarkup:
    # Taqdimot yaratish Mini App ichida; bot menyusida takroriy tugma bo‘lmaydi.
    rows = [
        [KeyboardButton(text="📱 Mini App", web_app=WebAppInfo(url=mini_app_launch_url(user_id) if user_id is not None else settings.mini_app_url))],
    ]
    # Admin kirish tugmasi faqat tasdiqlangan administratorga ko‘rsatiladi.
    if user_id is not None and is_admin(user_id):
        rows.append([KeyboardButton(text="🛠 Admin panel")])
    rows.extend([
        [KeyboardButton(text="📁 Mening taqdimotlarim")],
        [
            KeyboardButton(text="💰 Balansim"),
            KeyboardButton(text="👤 Profilim"),
        ],
        [KeyboardButton(text="ℹ️ Yordam")],
    ])
    return ReplyKeyboardMarkup(
        keyboard=rows,
        resize_keyboard=True,
        is_persistent=True,
        input_field_placeholder="Bo‘limni tanlang...",
    )


def mini_app_launch_url(user_id: int) -> str:
    """Create a short-lived signed identity token for keyboard-launched Mini Apps."""
    issued_at = int(time.time())
    message = f"{int(user_id)}:{issued_at}"
    signature = hmac.new(BOT_TOKEN.encode("utf-8"), message.encode("utf-8"), hashlib.sha256).hexdigest()
    token = f"{int(user_id)}.{issued_at}.{signature}"
    separator = "&" if "?" in settings.mini_app_url else "?"
    return f"{settings.mini_app_url}{separator}launch_token={token}"


def admin_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="📊 Statistika", callback_data="admin:stats"),
            InlineKeyboardButton(text="📝 Buyurtmalar", callback_data="admin:orders"),
        ],
        [
            InlineKeyboardButton(text="🗄 Omborxona", callback_data="admin:storage"),
            InlineKeyboardButton(text="📚 Bo‘limlar", callback_data="admin:topics"),
        ],
        [InlineKeyboardButton(text="🎨 Shablonlar", callback_data="admin:templates")],
        [InlineKeyboardButton(text="💳 To‘lov rekvizitlari", callback_data="paysettings:home")],
        [InlineKeyboardButton(text="📢 Obuna kanallari", callback_data="channelsadmin:home")],
        [InlineKeyboardButton(text="📨 Ommaviy xabar", callback_data="broadcast:start")],
        [InlineKeyboardButton(text="➕ Admin qo‘shish", callback_data="admin:add_admin")],
        [InlineKeyboardButton(text="⚙️ Taqdimot tezligi", callback_data="admin:capacity")],
        [InlineKeyboardButton(text="🖥 Monitoring", callback_data="admin:monitor")],
        [InlineKeyboardButton(text="🔄 Yangilash", callback_data="admin:home")],
    ])


def template_admin_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📤 Yangi shablon yuklash", callback_data="admin:template_upload")],
        [InlineKeyboardButton(text="📚 Shablonlar ro‘yxati", callback_data="admin:template_list")],
        [InlineKeyboardButton(text="📥 Shablon fayllarini olish", callback_data="admin:template_downloads")],
        [InlineKeyboardButton(text="📌 Shablon belgilari qo‘llanmasi", callback_data="admin:template_help")],
        [InlineKeyboardButton(text="⬅️ Admin panelga qaytish", callback_data="admin:home")],
    ])


def template_list_keyboard(rows) -> InlineKeyboardMarkup:
    buttons = []
    for row in rows:
        status = "🟢" if row["is_active"] else "⚪"
        tid = row["id"]
        buttons.append([InlineKeyboardButton(
            text=f"{status} #{tid} {row['name'][:32]}",
            callback_data=f"admin:template_view:{tid}",
        )])
        buttons.append([
            InlineKeyboardButton(text=("🖼 Rasmni almashtirish" if row["preview_file_id"] else "🖼 Rasm qo‘shish"), callback_data=f"admin:template_photo:{tid}"),
            InlineKeyboardButton(text="🗑 O‘chirish", callback_data=f"admin:template_delete:{tid}"),
        ])
        buttons.append([InlineKeyboardButton(
            text=("⏸ Faolsizlantirish" if row["is_active"] else "▶️ Faollashtirish"),
            callback_data=f"admin:template_toggle:{tid}",
        )])
    buttons.append([InlineKeyboardButton(text="⬅️ Shablonlar boshqaruviga qaytish", callback_data="admin:templates")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def admin_back_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⬅️ Admin panelga qaytish", callback_data="admin:home")]
    ])

ADMIN_ORDERS_PAGE_SIZE = 10


def get_admin_orders(page: int = 0):
    offset = page * ADMIN_ORDERS_PAGE_SIZE
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT id, telegram_id, slide_count, template_name, topic, status,
                   created_at, duration_seconds, error_message
            FROM presentation_requests
            ORDER BY id DESC LIMIT ? OFFSET ?
            """,
            (ADMIN_ORDERS_PAGE_SIZE + 1, offset),
        ).fetchall()
    return rows[:ADMIN_ORDERS_PAGE_SIZE], len(rows) > ADMIN_ORDERS_PAGE_SIZE


def admin_orders_keyboard(page: int, has_next: bool) -> InlineKeyboardMarkup:
    navigation = []
    if page > 0:
        navigation.append(InlineKeyboardButton(
            text="⬅️ Oldingi", callback_data=f"admin:orders:page:{page - 1}"
        ))
    if has_next:
        navigation.append(InlineKeyboardButton(
            text="Keyingi ➡️", callback_data=f"admin:orders:page:{page + 1}"
        ))
    buttons = [navigation] if navigation else []
    buttons.append([InlineKeyboardButton(
        text="⬅️ Admin panelga qaytish", callback_data="admin:home"
    )])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def format_admin_orders(rows, page: int) -> str:
    status_names = {
        "pending": "⏳ Kutilmoqda",
        "processing": "🔄 Jarayonda",
        "completed": "✅ Tayyor",
        "failed": "❌ Xatolik",
    }
    items = []
    for row in rows:
        topic = html.escape((row["topic"] or "")[:65])
        template = html.escape(row["template_name"] or "Noma’lum")
        status = status_names.get(row["status"], html.escape(row["status"] or "Noma’lum"))
        duration = (
            f" · {row['duration_seconds']:.1f} soniya"
            if row["duration_seconds"] is not None else ""
        )
        item = (
            f"• <b>#{row['id']}</b> | {row['slide_count']} slayd | {template}\n"
            f"  {topic}\n"
            f"  {status}{duration}\n"
            f"  <code>{row['telegram_id']}</code> · {row['created_at']}"
        )
        if row["status"] == "failed" and row["error_message"]:
            item += f"\n  Sabab: {html.escape(row['error_message'][:160])}"
        items.append(item)
    body = "\n\n".join(items) if items else "Hozircha buyurtmalar mavjud emas."
    return (
        f"📝 <b>BUYURTMALAR TARIXI</b> · Sahifa <b>{page + 1}</b>\n\n"
        + body
    )


dp = Dispatcher(storage=SQLiteFSMStorage(DB_PATH))


async def archive_text(bot: Bot, key: str, text: str) -> bool:
    with get_db() as conn:
        group_id = get_setting(conn, "storage_chat_id")
        thread_id = get_topic(conn, key)
    if not group_id:
        return False
    try:
        kwargs = {"chat_id": int(group_id), "text": text}
        if thread_id is not None:
            kwargs["message_thread_id"] = thread_id
        await bot.send_message(**kwargs)
        return True
    except Exception:
        logger.exception("Omborxonaga yozib bo‘lmadi: %s", key)
        return False


@dp.message(CommandStart())
async def start_handler(message: Message, state: FSMContext, bot: Bot) -> None:
    await state.clear()
    with get_db() as conn:
        known_user = conn.execute(
            "SELECT 1 FROM users WHERE telegram_id = ?", (message.from_user.id,)
        ).fetchone()
        register_user(conn, message.from_user)
    if not known_user:
        await archive_text(
            bot, "users",
            f"👤 Yangi foydalanuvchi ro‘yxatdan o‘tdi\n"
            f"Telegram ID: {message.from_user.id}\n"
            f"Username: @{message.from_user.username or 'yo‘q'}\n"
            f"Ism: {message.from_user.full_name}",
        )
    payload = message.text.split(maxsplit=1)[1].strip() if message.text and len(message.text.split(maxsplit=1)) > 1 else ""
    if payload == "topup":
        from src.manual_payments import PaymentForm
        await state.set_state(PaymentForm.topup_amount)
        await message.answer(
            "💳 <b>BALANSNI TO‘LDIRISH</b>\n\n"
            "To‘ldirmoqchi bo‘lgan summangizni kiriting.\n"
            "Eng kam summa: <b>5 000 so‘m</b>.\n"
            "Masalan: <code>5000</code> yoki <code>25000</code>.\n"
            "Yuqori summa cheklovi yo‘q."
        )
        return
    if payload.startswith("buy_subscription_"):
        from src.manual_payments import PaymentForm
        plan_id = payload.removeprefix("buy_subscription_")
        with get_db() as conn:
            plan = conn.execute("SELECT * FROM miniapp_subscription_plans WHERE id=? AND is_active=1", (plan_id,)).fetchone()
            cardholder = get_setting(conn, "payment_cardholder")
            card_number = get_setting(conn, "payment_card_number")
        if not plan or int(plan["price"] or 0) <= 0:
            await message.answer("Bu tarif hali admin tomonidan narx bilan sozlanmagan.")
            return
        if not cardholder or not card_number:
            await message.answer("To‘lov rekvizitlari admin tomonidan hali sozlanmagan.")
            return
        payment_id = __import__("secrets").token_urlsafe(10)
        with get_db() as conn:
            conn.execute(
                "INSERT INTO manual_payments(payment_id,telegram_id,amount,order_data,status) "
                "VALUES (?,?,?,?,'waiting_receipt')",
                (payment_id, message.from_user.id, int(plan["price"]),
                 json.dumps({"action":"subscription","plan_id":plan_id}, ensure_ascii=False)),
            )
        await state.set_state(PaymentForm.receipt)
        await state.update_data(payment_id=payment_id)
        await message.answer(
            "💳 <b>OBUNA UCHUN TO‘LOV</b>\n\n"
            f"Tarif: <b>{html.escape(plan['name'])}</b>\n"
            f"To‘lov ID: <code>{payment_id}</code>\n"
            f"Summa: <b>{int(plan['price']):,} so‘m</b>\n"
            f"Karta egasi: <b>{html.escape(cardholder)}</b>\n"
            f"Karta raqami: <code>{html.escape(card_number)}</code>\n\n"
            "To‘lovdan keyin chek rasmini shu chatga yuboring. Admin tasdiqlagach obuna 30 kunga faollashadi."
        )
        return
    if await show_subscription_prompt(message, bot):
        return
    await message.answer(
        "✨ <b>TEZ SLAYD</b>\n"
        "<i>Sun’iy intellekt yordamida PowerPoint taqdimotlari</i>\n\n"
        "10 tadan 25 tagacha slaydli taqdimot yarating. Shablon maketlari AI tomonidan tahlil qilinadi va mavzuga mos joylashtiriladi.\n\n"
        "Boshlash uchun quyidagi «📱 Mini App» tugmasini bosing:",
        reply_markup=main_menu(message.from_user.id),
    )


async def handle_mini_app_data(message: Message, state: FSMContext) -> None:
    """Validate the original Mini App payload and hand it to the existing generator."""
    user = message.from_user
    if user is None or message.web_app_data is None:
        return
    try:
        payload = json.loads(message.web_app_data.data or "{}")
    except (TypeError, ValueError, json.JSONDecodeError):
        await message.answer("Mini App yuborgan ma’lumotni o‘qib bo‘lmadi. Qayta urinib ko‘ring.")
        return
    if not isinstance(payload, dict) or payload.get("action") != "create_presentation":
        await message.answer("Noma’lum amal. Taqdimotni Mini App ichidan qayta yuboring.")
        return
    topic = str(payload.get("topic") or "").strip()
    raw_slide_count = payload.get("slide_count")
    slide_count = (
        raw_slide_count
        if isinstance(raw_slide_count, int) and not isinstance(raw_slide_count, bool)
        else 0
    )
    if len(topic) < 3 or len(topic) > 900:
        await message.answer("Mavzu 3–900 belgi oralig‘ida bo‘lishi kerak.")
        return
    if not 10 <= slide_count <= 25:
        await message.answer("10 tadan 25 tagacha slayd tanlash mumkin.")
        return

    design_type = str(payload.get("design_type") or "simple")
    template_id = None
    theme_code = None
    if design_type == "pptx":
        try:
            template_id = int(payload.get("template_id"))
        except (TypeError, ValueError):
            template_id = 0
        with get_db() as conn:
            template = conn.execute(
                "SELECT id,name FROM presentation_templates WHERE id=? AND is_active=1",
                (template_id,),
            ).fetchone()
        if not template:
            await message.answer("Tanlangan PowerPoint shabloni topilmadi. Katalogni yangilang.")
            return
        template_code = f"uploaded_{template_id}"
        template_name = str(template["name"])
    else:
        theme_code = str(payload.get("theme_code") or "")
        if theme_code not in PPTX_THEMES:
            await message.answer("Tanlangan dizayn topilmadi. Katalogdan boshqa dizayn tanlang.")
            return
        template_code = "standard"
        template_name = f"Standart · {PPTX_THEMES[theme_code][0]}"

    await state.clear()
    await state.update_data(
        submission_source="mini_app",
        slide_count=slide_count,
        template_code=template_code,
        template_name=template_name,
        template_id=template_id,
        theme_code=theme_code,
        topic=topic,
    )
    await save_request(
        message, state, author=None, user_id=user.id,
        username=user.username, bot=message.bot,
    )


@dp.message(F.web_app_data)
async def mini_app_submission(message: Message, state: FSMContext) -> None:
    await handle_mini_app_data(message, state)


@dp.message(F.text == "➕ Yangi taqdimot")
async def menu_new_presentation(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(
        "📱 Taqdimot yaratish faqat Mini App orqali amalga oshiriladi. "
        "Bosh menyudagi «📱 Mini App» tugmasini bosing.",
        reply_markup=main_menu(message.from_user.id),
    )


PRESENTATIONS_PAGE_SIZE = 10


def user_presentations_keyboard(rows, page: int = 0, has_next: bool = False) -> InlineKeyboardMarkup:
    buttons = []
    for row in rows:
        caption = row["caption"] or f"Taqdimot #{row['request_id'] or row['id']}"
        topic = caption.splitlines()[2] if len(caption.splitlines()) > 2 else caption
        topic = topic.replace("Mavzu: ", "")[:32]
        row_buttons = [InlineKeyboardButton(
            text=f"📄 #{row['request_id'] or row['id']} · {topic}",
            callback_data=f"myfile:{row['id']}",
        )]
        if row["request_id"]:
            row_buttons.append(InlineKeyboardButton(
                text="✏️ Tahrirlash",
                web_app=WebAppInfo(
                    url=f"https://tez-slayd-bot.alwaysdata.net/miniapp/editor/{int(row['request_id'])}"
                ),
            ))
        buttons.append(row_buttons)
    navigation = []
    if page > 0:
        navigation.append(InlineKeyboardButton(
            text="⬅️ Oldingi", callback_data=f"myfiles:page:{page - 1}"
        ))
    if has_next:
        navigation.append(InlineKeyboardButton(
            text="Keyingi ➡️", callback_data=f"myfiles:page:{page + 1}"
        ))
    if navigation:
        buttons.append(navigation)
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_user_presentations(telegram_id: int, page: int = 0):
    offset = page * PRESENTATIONS_PAGE_SIZE
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT id, request_id, caption
            FROM archived_files
            WHERE telegram_id=? AND file_type='presentation'
            ORDER BY id DESC LIMIT ? OFFSET ?
            """,
            (telegram_id, PRESENTATIONS_PAGE_SIZE + 1, offset),
        ).fetchall()
    return rows[:PRESENTATIONS_PAGE_SIZE], len(rows) > PRESENTATIONS_PAGE_SIZE


def user_presentations_text(page: int) -> str:
    return (
        "📁 <b>MENING TAQDIMOTLARIM</b>\n\n"
        f"Sahifa: <b>{page + 1}</b>\n"
        "Kerakli taqdimotni tanlang. Fayl Telegram arxiv guruhidan qayta yuboriladi:"
    )


@dp.message(F.text == "📁 Mening taqdimotlarim")
async def my_presentations(message: Message) -> None:
    rows, has_next = get_user_presentations(message.from_user.id, 0)
    if not rows:
        await message.answer(
            "📁 Sizda hali tayyor taqdimot yo‘q.\n"
            "Yangi taqdimot yaratganingizdan keyin fayllaringiz shu yerda paydo bo‘ladi.",
            reply_markup=main_menu(message.from_user.id),
        )
        return
    await message.answer(
        user_presentations_text(0),
        reply_markup=user_presentations_keyboard(rows, 0, has_next),
    )


@dp.callback_query(F.data.startswith("myfiles:page:"))
async def my_presentations_page(callback: CallbackQuery) -> None:
    try:
        page = int(callback.data.rsplit(":", 1)[1])
        if page < 0:
            raise ValueError
    except (ValueError, IndexError):
        await callback.answer("Sahifa raqami noto‘g‘ri.", show_alert=True)
        return
    rows, has_next = get_user_presentations(callback.from_user.id, page)
    if not rows:
        await callback.answer("Bu sahifada taqdimot yo‘q.", show_alert=True)
        return
    await callback.answer()
    await callback.message.edit_text(
        user_presentations_text(page),
        reply_markup=user_presentations_keyboard(rows, page, has_next),
    )


@dp.callback_query(F.data.startswith("myfile:"))
async def resend_user_presentation(callback: CallbackQuery) -> None:
    await callback.answer()
    try:
        archive_id = int(callback.data.split(":", 1)[1])
    except (ValueError, IndexError):
        await callback.message.answer("Taqdimot raqami noto‘g‘ri.")
        return
    with get_db() as conn:
        row = conn.execute(
            "SELECT telegram_file_id, caption FROM archived_files "
            "WHERE id=? AND telegram_id=? AND file_type='presentation'",
            (archive_id, callback.from_user.id),
        ).fetchone()
    if not row:
        await callback.message.answer("Bu taqdimot topilmadi yoki sizga tegishli emas.")
        return
    try:
        await callback.message.answer_document(
            row["telegram_file_id"], caption=(row["caption"] or "📄 Taqdimotingiz")[:900]
        )
    except Exception:
        logger.exception("Foydalanuvchi arxiv faylini qayta chaqira olmadi: %s", archive_id)
        await callback.message.answer("⚠️ Faylni arxivdan olib bo‘lmadi. Administratorga murojaat qiling.")

@dp.message(F.text == "💰 Balansim")
async def balance_handler(message: Message) -> None:
    """Show the user's current UZS balance directly in the Telegram chat."""
    with get_db() as conn:
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(users)")}
        if "balance_uzs" not in columns:
            await message.answer(
                "⚠️ Balans ma’lumotlari hozircha mavjud emas. Keyinroq qayta urinib ko‘ring.",
                reply_markup=main_menu(message.from_user.id),
            )
            return
        row = conn.execute(
            "SELECT balance_uzs FROM users WHERE telegram_id=?",
            (message.from_user.id,),
        ).fetchone()
    balance = int(row["balance_uzs"] or 0) if row else 0
    await message.answer(
        "💰 <b>MENING BALANSIM</b>\n\n"
        f"Joriy balans: <b>{balance:,} so‘m</b>\n\n"
        "Taqdimot yaratish uchun balansingizdan foydalanishingiz mumkin.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(
                text="➕ Balansni to‘ldirish",
                url="https://t.me/TezSlayd_roBot?start=topup",
            )
        ]]),
    )


@dp.message(F.text == "👤 Profilim")
async def profile_handler(message: Message) -> None:
    with get_db() as conn:
        user = conn.execute(
            "SELECT first_seen_at FROM users WHERE telegram_id = ?",
            (message.from_user.id,),
        ).fetchone()
        count = conn.execute(
            "SELECT COUNT(*) FROM presentation_requests WHERE telegram_id = ?",
            (message.from_user.id,),
        ).fetchone()[0]
    username = f"@{html.escape(message.from_user.username)}" if message.from_user.username else "Ko‘rsatilmagan"
    await message.answer(
        "👤 <b>MENING PROFILIM</b>\n\n"
        f"Ism: <b>{html.escape(message.from_user.full_name)}</b>\n"
        f"Username: {username}\n"
        f"Telegram ID: <code>{message.from_user.id}</code>\n"
        f"Buyurtmalar: <b>{count} ta</b>\n"
        f"Ro‘yxatdan o‘tgan: {user['first_seen_at'] if user else 'Noma’lum'}",
        reply_markup=main_menu(message.from_user.id),
    )


@dp.message(F.text == "ℹ️ Yordam")
async def menu_help_handler(message: Message) -> None:
    await message.answer(
        "ℹ️ <b>TEZ SLAYD — QO‘LLANMA</b>\n\n"        "Taqdimot yaratish uchun bosh menyudagi «📱 Mini App» tugmasini bosing.\n"
        "Slaydlar soni, dizayn, mavzu va muallif ma’lumotlarini Mini App ichida tanlang.\n\n"




        "5. Muallif ism-familiyasi va guruhni kiriting (ikkalasi ham ixtiyoriy).\n\n"
        "Bot matnlarni tayyorlaydi, shablon maketlarini tahlil qiladi va PowerPoint faylini yuboradi.\n"
        "Jarayonni istalgan vaqtda /cancel buyrug‘i bilan bekor qilishingiz mumkin.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="🆘 Supportga yozish", callback_data="support:general")
        ]]),
    )


@dp.message(Command("help"))
async def command_help_handler(message: Message) -> None:
    await message.answer(
        "ℹ️ <b>TEZ SLAYD — YORDAM</b>\n\n"
        "📱 Mini App — yangi taqdimot yaratish.\n"
        "📁 Mening taqdimotlarim — avvalgi fayllarni qayta olish.\n"
        "👤 Profilim — akkaunt va buyurtmalar haqida ma’lumot.\n\n"
        "/cancel — joriy jarayonni bekor qilish.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="🆘 Supportga yozish", callback_data="support:general")
        ]]),
    )


@dp.message(F.text == "🛠 Admin panel")
async def menu_admin_handler(message: Message) -> None:
    if not is_admin(message.from_user.id):
        await message.answer("⛔ Bu bo‘lim faqat administrator uchun.")
        return
    await message.answer(
        "🛠 <b>TEZ SLAYD | ADMINISTRATOR PANELI</b>\n\n"
        "Kerakli bo‘limni tanlang:",
        reply_markup=admin_keyboard(),
    )


@dp.callback_query(F.data == "menu:help")
async def help_handler(callback: CallbackQuery) -> None:
    await callback.answer()
    await callback.message.answer(
        "ℹ️ <b>TEZ SLAYD — QO‘LLANMA</b>\n\n"
        "1. «➕ Yangi taqdimot» tugmasini bosing.\n"
        "2. 10 tadan 25 tagacha slayd sonini tanlang.\n"
        "3. Mavjud shablonlardan birini tanlang.\n"
        "4. Taqdimot mavzusini yuboring.\n"

        "Bot taqdimot matnlarini tayyorlaydi va tanlangan shablon maketlariga joylashtiradi.\n"
        "Jarayonni «✖️ Bekor qilish» tugmasi yoki /cancel buyrug‘i bilan to‘xtatishingiz mumkin.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="🆘 Supportga yozish", callback_data="support:general")
        ]]),
    )


@dp.callback_query(F.data == "new:presentation")
async def new_presentation(callback: CallbackQuery, state: FSMContext) -> None:
    await callback.answer("Mini App orqali yarating.", show_alert=True)
    await state.clear()
    await callback.message.answer(
        "📱 Taqdimot yaratish faqat Mini App orqali amalga oshiriladi.",
        reply_markup=main_menu(callback.from_user.id),
    )


@dp.callback_query(F.data == "flow:slides")
async def back_to_slides(callback: CallbackQuery, state: FSMContext) -> None:
    await callback.answer()
    await state.set_state(PresentationForm.slide_count)
    await callback.message.answer(
        "📐 <b>1/5 — Slaydlar soni</b>",
        reply_markup=slide_keyboard(),
    )


@dp.callback_query(F.data == "flow:cancel")
async def cancel_callback(callback: CallbackQuery, state: FSMContext) -> None:
    await callback.answer("Jarayon bekor qilindi.")
    await state.clear()
    await callback.message.answer(
        "❎ Joriy taqdimot yaratish jarayoni bekor qilindi.",
        reply_markup=main_menu(callback.from_user.id),
    )


@dp.callback_query(PresentationForm.slide_count, F.data.startswith("slides:"))
async def choose_slide_count(callback: CallbackQuery, state: FSMContext) -> None:
    await callback.answer()
    try:
        slide_count = int(callback.data.split(":", 1)[1])
    except (ValueError, IndexError):
        await callback.message.answer("Slayd soni noto‘g‘ri. Qaytadan tanlang.", reply_markup=slide_keyboard())
        return
    if not 10 <= slide_count <= 25:
        await callback.message.answer("10 tadan 25 tagacha slayd tanlash mumkin.", reply_markup=slide_keyboard())
        return
    await state.update_data(slide_count=slide_count)
    await state.set_state(PresentationForm.template)
    await callback.message.answer(
        f"✅ {slide_count} ta slayd tanlandi.\n\n"
        "🎨 <b>2/5 — Shablon tanlash</b>\n"
        "Quyidagi faol PowerPoint shablonlaridan birini tanlang:",
        reply_markup=template_keyboard(),
    )


@dp.callback_query(PresentationForm.template, F.data.startswith("dbtemplate:"))
async def choose_uploaded_template(callback: CallbackQuery, state: FSMContext) -> None:
    await callback.answer()
    try:
        template_id = int(callback.data.split(":", 1)[1])
    except (ValueError, IndexError):
        await callback.message.answer("Shablon raqami noto‘g‘ri.")
        return
    with get_db() as conn:
        row = conn.execute(
            "SELECT id, name, description, preview_file_id FROM presentation_templates "
            "WHERE id=? AND is_active=1", (template_id,)
        ).fetchone()
    if not row:
        await callback.message.answer("Bu shablon faol emas yoki topilmadi.", reply_markup=template_keyboard())
        return
    await state.update_data(
        template_code=f"uploaded_{template_id}",
        template_name=row["name"],
        template_id=template_id,
    )
    markup = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Shu shablonni tanlash", callback_data=f"dbtemplate_select:{template_id}")],
        [InlineKeyboardButton(text="⬅️ Boshqa shablon", callback_data="dbtemplate_back")],
    ])
    caption = f"🎨 <b>{html.escape(row['name'])}</b>\n{html.escape(row['description'] or 'Tayyor PowerPoint shabloni')}"
    if row["preview_file_id"]:
        await callback.message.answer_photo(row["preview_file_id"], caption=caption, reply_markup=markup)
    else:
        await callback.message.answer(caption + "\n\n<i>Hozircha oldindan ko‘rish rasmi yo‘q.</i>", reply_markup=markup)


@dp.callback_query(PresentationForm.template, F.data.startswith("dbtemplate_select:"))
async def confirm_uploaded_template(callback: CallbackQuery, state: FSMContext) -> None:
    await callback.answer()
    try:
        template_id = int(callback.data.split(":", 1)[1])
    except (ValueError, IndexError):
        await callback.message.answer("Shablon raqami noto‘g‘ri.")
        return
    with get_db() as conn:
        row = conn.execute(
            "SELECT id, name FROM presentation_templates WHERE id=? AND is_active=1",
            (template_id,)
        ).fetchone()
    if not row:
        await callback.message.answer("Shablon topilmadi yoki faol emas.")
        return
    await state.update_data(
        template_code=f"uploaded_{template_id}",
        template_name=row["name"],
        template_id=template_id,
    )
    await state.set_state(PresentationForm.topic)
    await callback.message.answer(
        f"✅ Tanlangan shablon: <b>{html.escape(row['name'])}</b>\n\n"
        "📝 <b>3/5 — Taqdimot mavzusi</b>\n"
        "Taqdimot mavzusini yuboring."
    )


@dp.callback_query(PresentationForm.template, F.data == "dbtemplate_back")
async def uploaded_template_back(callback: CallbackQuery) -> None:
    await callback.answer()
    await callback.message.answer("🎨 Shablonni tanlang:", reply_markup=template_keyboard())


@dp.callback_query(PresentationForm.template, F.data.startswith("template:"))
async def choose_template(callback: CallbackQuery, state: FSMContext) -> None:
    await callback.answer()
    code = callback.data.split(":", 1)[1]
    if code not in TEMPLATES:
        await callback.message.answer("Dizayn topilmadi. Qaytadan tanlang.", reply_markup=template_keyboard())
        return
    if code == "standard":
        await state.set_state(PresentationForm.theme)
        await callback.message.answer(
            "🎨 <b>PowerPoint dizaynini tanlang</b>\n\n"
            "Barcha taqdimotlar yagona Maximalism uslubida tayyorlanadi. 10 tadan 25 tagacha slayd tanlashingiz mumkin:",
            reply_markup=theme_keyboard(),
        )
        return
    template_name = TEMPLATES[code][0]
    await state.update_data(template_code=code, template_name=template_name)
    await state.set_state(PresentationForm.topic)
    await callback.message.answer(
        f"✅ Tanlangan shablon: <b>{template_name}</b>\n\n"
        "📝 <b>3/5 — Mavzuni kiriting</b>\n"
        "Taqdimot mavzusini matn ko‘rinishida yuboring.\n\n"
        "Masalan: <i>Sun’iy intellektning ta’limdagi o‘rni</i>\n\n"
        "Bekor qilish uchun /cancel buyrug‘ini yuboring."
    )


@dp.callback_query(PresentationForm.theme, F.data.startswith("theme:"))
async def choose_builtin_theme(callback: CallbackQuery, state: FSMContext) -> None:
    await callback.answer()
    code = callback.data.split(":", 1)[1]
    if code not in PPTX_THEMES:
        await callback.message.answer("Dizayn topilmadi. Qaytadan tanlang.", reply_markup=theme_keyboard())
        return
    theme_name = PPTX_THEMES[code][0]
    await state.update_data(template_code="standard", template_name=f"Standart · {theme_name}",
                            theme_code=code, template_id=None)
    await state.set_state(PresentationForm.topic)
    await callback.message.answer(
        f"✅ Tanlangan dizayn: <b>{theme_name}</b>\n\n"
        "📝 <b>3/5 — Taqdimot mavzusi</b>\nMavzuni yuboring."
    )


@dp.message(PresentationForm.topic, F.text)
async def receive_topic(message: Message, state: FSMContext) -> None:
    topic = message.text.strip()
    if len(topic) < 3:
        await message.answer("Mavzuni kamida 3 ta belgi bilan kiriting.")
        return
    if len(topic) > 1000:
        await message.answer("Mavzu 1000 belgidan oshmasin. Qisqartirib yuboring.")
        return
    await state.update_data(topic=topic)
    await state.set_state(PresentationForm.author)
    await message.answer(
        "👤 <b>4/5 — Muallif ma’lumoti (ixtiyoriy)</b>\n\n"
        "Taqdimot muallifining ism-familiyasini yuboring.\n"
        "Agar muallif ko‘rsatilmasin desangiz, o‘tkazib yuboring:",
        reply_markup=skip_keyboard(),
    )


@dp.message(PresentationForm.topic)
async def topic_not_text(message: Message) -> None:
    await message.answer("Iltimos, mavzuni matn ko‘rinishida yuboring.")


async def save_request(
    message: Message, state: FSMContext, author: str | None,
    user_id: int, username: str | None, bot: Bot, group: str | None = None,
    prepaid: bool = False,
) -> None:
    data = await state.get_data()
    if data.get("submission_source") != "mini_app":
        await state.clear()
        await message.answer(
            "📱 Taqdimot yaratish endi faqat Mini App orqali amalga oshiriladi. "
            "Bosh menyudagi «📱 Mini App» tugmasini bosing.",
            reply_markup=main_menu(user_id),
        )
        return
    with get_db() as conn:
        request_id = create_request_if_idle(
            conn,
            telegram_id=user_id,
            username=username,
            slide_count=int(data["slide_count"]),
            template_code=data["template_code"],
            template_name=data["template_name"],
            topic=data["topic"],
            author=author,
            group_name=group,
            theme_code=data.get("theme_code"),
            prepaid=prepaid,
        )
    if request_id == -1:
        with get_db() as conn:
            balance_row = conn.execute("SELECT balance_uzs FROM users WHERE telegram_id=?", (user_id,)).fetchone()
            current_balance = int(balance_row["balance_uzs"] or 0) if balance_row else 0
        await state.clear()
        await message.answer(
            f"💳 Balansingiz yetarli emas. Joriy balans: <b>{current_balance:,} so‘m</b>.\n"
            "Balansni to‘ldirib, taqdimotni qayta yuboring.",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(
                text="💳 Balansni to‘ldirish", url="https://t.me/TezSlayd_roBot?start=topup"
            )]]),
        )
        return
    if request_id == -2:
        await state.clear()
        await message.answer("Foydalanuvchi hisobi topilmadi. Botga /start yuboring.")
        return
    if request_id == -4:
        with get_db() as conn:
            has_subscription_table = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='miniapp_subscriptions'"
            ).fetchone()
            subscription = conn.execute(
                "SELECT p.max_slides FROM miniapp_subscriptions s "
                "JOIN miniapp_subscription_plans p ON p.id=s.plan_id "
                "WHERE s.telegram_id=? AND s.status='active' AND s.expires_at>=date('now') "
                "ORDER BY s.started_at DESC LIMIT 1",
                (user_id,),
            ).fetchone() if has_subscription_table else None
        limit = int(subscription["max_slides"]) if subscription else 25
        await state.clear()
        await message.answer(
            f"Tanlangan tarifingizda ko‘pi bilan {limit} ta slayd yaratish mumkin. "
            "Slayd sonini tarif chegarasiga moslang yoki boshqa tarif tanlang."
        )
        return
    if request_id is None:
        await state.clear()
        await message.answer(
            "⏳ Sizda hali yakunlanmagan taqdimot buyurtmasi bor. "
            "Avval uning tugashini kuting."
        )
        return
    await state.clear()
    order_details = [
        f"📝 Yangi buyurtma #{request_id}",
        f"Foydalanuvchi: {user_id}",
        f"Slayd: {data['slide_count']}",
        f"Dizayn: {data['template_name']}",
        f"Mavzu: {data['topic']}",
    ]
    if author:
        order_details.append(f"Muallif: {author}")
    if group:
        order_details.append(f"Guruh: {group}")
    started_clock = time.monotonic()
    archived_file_id = None
    status_message = None

    async def progress(percent: int, label: str) -> None:
        if status_message is None:
            return
        bar = "▰" * (percent // 10) + "▱" * (10 - percent // 10)
        try:
            await status_message.edit_text(
                "⚙️ <b>TAQDIMOT TAYYORLANMOQDA</b>\n"
                f"🆔 Buyurtma: <code>#{request_id}</code>\n<code>{bar}</code> <b>{percent}%</b>\n{html.escape(label)}"
            )
        except TelegramBadRequest:
            pass

    try:
        await archive_text(bot, "orders", "\n".join(order_details))
        status_message = await message.answer(
            "⚙️ <b>TAQDIMOT TAYYORLANMOQDA</b>\n"
            f"🆔 Buyurtma: <code>#{request_id}</code>\n<code>▰▱▱▱▱▱▱▱▱▱</code> 5%\nBuyurtma qabul qilindi..."
        )
        await status_message.edit_text(
            "⏳ <b>Navbatga qo‘yildi.</b>\n"
            "Server yuklamasini boshqarish uchun bir vaqtda ko‘pi bilan 2 ta taqdimot tayyorlanadi."
        )
        async with PRESENTATION_LIMITER:
            with get_db() as conn:
                conn.execute(
                    "UPDATE presentation_requests SET started_at=CURRENT_TIMESTAMP WHERE id=?",
                    (request_id,),
                )
            api_key = os.getenv("GEMINI_API_KEY", "").strip()
            template_id = data.get("template_id")
            if template_id:
                with get_db() as conn:
                    template_row = conn.execute(
                        "SELECT file_data, telegram_file_id FROM presentation_templates WHERE id=? AND is_active=1",
                        (template_id,),
                    ).fetchone()
                if not template_row:
                    raise RuntimeError("Tanlangan shablon topilmadi yoki faol emas.")
                if template_row["file_data"]:
                    template_bytes = bytes(template_row["file_data"])
                elif template_row["telegram_file_id"]:
                    tg_file = await bot.get_file(template_row["telegram_file_id"])
                    downloaded = await bot.download_file(tg_file.file_path)
                    template_bytes = downloaded.read()
                    with get_db() as conn:
                        conn.execute("UPDATE presentation_templates SET file_data=? WHERE id=?", (template_bytes, template_id))
                else:
                    raise RuntimeError("Shablon fayli topilmadi. Admin uni qayta yuklashi kerak.")
            else:
                theme_code = data.get("theme_code", "academic")
                template_bytes = await asyncio.to_thread(
                    build_theme_template, theme_code, int(data["slide_count"])
                )

            is_builtin_theme = not template_id
            # Inspect both built-in and uploaded PPTX files through one geometry contract.
            template_info = await asyncio.to_thread(inspect_template, template_bytes)
            await progress(20, "PowerPoint dizayn shabloni tayyorlandi.")
            if template_info is not None:
                if template_info["slide_count"] < int(data["slide_count"]):
                    raise RuntimeError(
                        f"Tanlangan shablonda {template_info['slide_count']} ta slayd bor. "
                        f"{data['slide_count']} slaydli taqdimot uchun kamida {data['slide_count']} ta maket kerak."
                    )
                await progress(30, "Yuklangan shablonning maketlari tahlil qilindi.")
            else:
                await progress(30, "Tanlangan dizayn PowerPoint slaydlariga qo‘llandi.")
    
            await progress(35, "Gemini AI slaydlar matnini yaratmoqda. Bu bosqich biroz vaqt olishi mumkin.")
            replacements = await asyncio.to_thread(
                generate_slide_content, api_key, data["topic"], author or "", group or "", int(data["slide_count"])
            )
            await progress(45, "Gemini taqdimot matnlarini tayyorladi.")
    
            if is_builtin_theme:
                template_mapping = await asyncio.to_thread(
                    build_builtin_template_mapping, int(data["slide_count"]), replacements, template_info
                )
                await progress(70, "Universal Layout Engine ichki dizayn maketlarini tekshirdi.")
            else:
                await progress(55, "AI mavzuga mos slayd maketlarini tanlamoqda.")
                template_mapping = await asyncio.to_thread(
                    generate_template_mapping, api_key, data["topic"], int(data["slide_count"]), replacements, template_info
                )
                await progress(70, "Slaydlar tartibi va matn joylashuvlari tayyorlandi.")
            shape_replacements = template_mapping["placements"]
    
            visual_assets = {}
            semantic_slides = build_semantic_slide_sequence(
                replacements, int(data["slide_count"]), data["topic"]
            )
            if not is_builtin_theme and isinstance(template_mapping.get("layout_plan"), dict):
                template_mapping["layout_plan"]["renderer"] = "uploaded_pptx"
            await progress(72, "Mavzuga mos vizual materiallar tayyorlanmoqda.")
            visual_assets = await asyncio.to_thread(
                generate_visual_assets,
                api_key,
                data["topic"],
                template_mapping.get("layout_plan"),
                semantic_slides,
                template_bytes=None if is_builtin_theme else template_bytes,
                slide_order=None if is_builtin_theme else template_mapping.get("slide_order"),
            )

            pptx_bytes = await asyncio.to_thread(
                build_presentation, template_bytes, replacements, int(data["slide_count"]),
                shape_replacements, template_mapping["slide_order"],
                theme_code=data.get("theme_code", "academic") if is_builtin_theme else None,
                layout_plan=template_mapping.get("layout_plan"),
            )
            if visual_assets:
                pptx_bytes = await asyncio.to_thread(
                    apply_visual_assets, pptx_bytes, visual_assets,
                    template_mapping.get("layout_plan"),
                )
            pptx_bytes, quality_report = await asyncio.to_thread(
                finalize_pptx_quality,
                pptx_bytes,
                expected_slide_count=int(data["slide_count"]),
                layout_plan=template_mapping.get("layout_plan"),
            )
            validation_report = await asyncio.to_thread(
                validate_pptx_bytes, pptx_bytes, expected_slide_count=int(data["slide_count"])
            )
            logger.info("PPTX yakuniy sifat auditi: %s", quality_report)
            logger.info("PPTX strukturaviy tekshiruvdan o‘tdi: %s", validation_report)
            if not quality_report.get("ready_for_delivery"):
                logger.warning(
                    "PPTX quality audit requires review: %s",
                    quality_report.get("audit", {}).get("issues", []),
                )
            await progress(84, "Slaydlar matn sig‘imi, joylashuvi va PowerPoint yaxlitligi tekshirildi.")
    
            with get_db() as conn:
                storage_group = get_setting(conn, "storage_chat_id")
                presentations_topic = get_topic(conn, "presentations")
            if not storage_group:
                raise RuntimeError("Arxiv guruhi ulanmagan. Admin /ombor buyrug‘ini bajarsin.")
            filename = f"TezSlayd_{request_id}.pptx"
            caption = (
                f"📄 Taqdimot #{request_id}\nFoydalanuvchi: {user_id}\n"
                f"Mavzu: {data['topic']}\nSlayd: {data['slide_count']}\nShablon: {data['template_name']}"
            )
            with get_db() as conn:
                existing_archive = get_archived_presentation(conn, request_id)
            archive_created = False
            if existing_archive:
                archived_file_id = existing_archive["telegram_file_id"]
            else:
                archived = await bot.send_document(
                    chat_id=int(storage_group), message_thread_id=presentations_topic,
                    document=BufferedInputFile(pptx_bytes, filename=filename), caption=caption[:1000],
                )
                with get_db() as conn:
                    archived_file_id, archive_created = save_archived_file(
                        conn, user_id, request_id, "presentation",
                        archived.document.file_id, caption,
                    )
            with get_db() as conn:
                conn.execute(
                    "UPDATE presentation_requests SET status='completed', delivery_status='pending', "
                    "delivery_last_error=NULL, delivery_updated_at=CURRENT_TIMESTAMP, "
                    "finished_at=CURRENT_TIMESTAMP, duration_seconds=?, error_message=NULL WHERE id=?",
                    (round(time.monotonic() - started_clock, 2), request_id),
                )
                if archive_created:
                    conn.execute("UPDATE users SET presentations_count=presentations_count+1 WHERE telegram_id=?", (user_id,))

            await progress(95, "Fayl arxivda saqlandi. Sizga yuborilmoqda.")
            delivery_caption = (
                f"✅ <b>TAQDIMOT TAYYOR!</b>\n📝 {html.escape(data['topic'])}\n"
                f"📄 {data['slide_count']} ta slayd\n🎨 {html.escape(data['template_name'])}\n"
                "📁 Nusxasi arxivda saqlandi."
            )
            editor_keyboard = InlineKeyboardMarkup(inline_keyboard=[[
                InlineKeyboardButton(
                    text="✏️ Taqdimotni tahrirlash",
                    web_app=WebAppInfo(url=f"https://tez-slayd-bot.alwaysdata.net/miniapp/editor/{request_id}"),
                )
            ]])
            delivered = await deliver_archived_presentation(
                bot, request_id, user_id, archived_file_id, delivery_caption,
                attempts=2, reply_markup=editor_keyboard,
            )
            if delivered:
                await progress(100, "Tayyor! Fayl yuborildi.")
            else:
                await progress(
                    100,
                    "Fayl arxivda saqlandi. Telegramga yuborish navbatga qo‘yildi; "
                    "«📁 Mening taqdimotlarim» bo‘limidan ham olishingiz mumkin.",
                )
            await archive_text(bot, "reports", f"✅ Taqdimot tayyor #{request_id}\nFoydalanuvchi: {user_id}")
    except Exception as exc:
        logger.exception("Taqdimot yaratishda xato, buyurtma #%s", request_id)
        with get_db() as conn:
            failure_recorded = mark_request_failed(
                conn, request_id, round(time.monotonic() - started_clock, 2),
                exc, archived_file_id=archived_file_id,
            )
            if failure_recorded:
                refund_failed_request(conn, request_id)
        if failure_recorded:
            safe_message = user_facing_generation_error(exc)
            # Send the administrator the real exception immediately; keep the
            # user-facing message generic and never expose internal details.
            if ADMIN_ID.isdigit():
                try:
                    raw_error = str(exc)
                    normalized_error = raw_error.casefold()
                    if "503" in normalized_error and any(
                        token in normalized_error for token in ("unavailable", "high demand", "overloaded")
                    ):
                        admin_diagnosis = (
                            "Gemini serveri hozir yuqori yuklama ostida. "
                            "Bu vaqtinchalik xizmat bandligi xatosi."
                        )
                        admin_action = "1–2 daqiqadan keyin qayta urinib ko‘ring. Takrorlansa, model/API holatini tekshiring."
                    elif any(token in normalized_error for token in ("429", "resource_exhausted", "quota", "rate limit")):
                        admin_diagnosis = "Gemini API kvotasi yoki so‘rov tezligi limiti yuzaga kelgan."
                        admin_action = "Gemini API kvotasi va billing/limit sozlamalarini tekshiring."
                    elif any(token in normalized_error for token in ("api key", "api_key", "gemini_api_key")):
                        admin_diagnosis = "Gemini API kaliti topilmadi yoki noto‘g‘ri."
                        admin_action = ".env dagi GEMINI_API_KEY sozlamasini tekshiring."
                    elif any(token in normalized_error for token in ("timeout", "timed out", "504")):
                        admin_diagnosis = "Gemini so‘rovi belgilangan vaqt ichida javob bermadi."
                        admin_action = "Tarmoq va Gemini xizmat holatini tekshirib, keyin qayta urinib ko‘ring."
                    else:
                        admin_diagnosis = "Taqdimot yaratish jarayonida ichki xatolik yuz berdi."
                        admin_action = "Texnik xato tafsilotini tekshiring; traceback server jurnalida mavjud."
                    admin_error = (
                        f"🚨 <b>TAQDIMOT XATOSI</b>\n"
                        f"Buyurtma: <code>#{request_id}</code>\n"
                        f"Foydalanuvchi ID: <code>{user_id}</code>\n"
                        f"Slaydlar: <b>{data.get('slide_count', '?')}</b>\n"
                        f"Mavzu: {html.escape(str(data.get('topic', ''))[:180])}\n\n"
                        f"🔎 <b>Muammo:</b> {html.escape(admin_diagnosis)}\n"
                        f"🛠 <b>Tavsiya:</b> {html.escape(admin_action)}\n"
                        f"🤖 <b>Model:</b> <code>{html.escape(MODEL_NAME)}</code>\n"
                        f"⚙️ <b>Xato turi:</b> <code>{html.escape(type(exc).__name__)}</code>\n"
                        f"📋 <b>Texnik tafsilot:</b> <code>{html.escape(raw_error[:700])}</code>\n\n"
                        "To‘liq traceback server jurnalida."
                    )
                    await bot.send_message(chat_id=int(ADMIN_ID), text=admin_error)
                except Exception:
                    logger.exception("Buyurtma xatosi haqida adminga xabar yuborilmadi: #%s", request_id)
            response = (
                "❌ <b>TAQDIMOT YARATILMADI</b>\n"
                f"Buyurtma: <code>#{request_id}</code>\n"
                f"Sabab: {html.escape(safe_message)}\n\n"
                "Quyidagi tugma orqali shu buyurtmani qayta yuborishingiz mumkin."
            )
            retry_markup = InlineKeyboardMarkup(inline_keyboard=[[
                InlineKeyboardButton(text="🔄 Qayta urinish", callback_data=f"retry_order:{request_id}")
            ]])
        else:
            response = (
                "⚠️ <b>TAQDIMOT ARXIVGA SAQLANDI</b>\n"
                f"Buyurtma: <code>#{request_id}</code>\n"
                "Fayl arxivda saqlangan, ammo chatga yuborishda xatolik yuz berdi. "
                "Uni «📁 Mening taqdimotlarim» bo‘limidan qayta olishingiz mumkin."
            )
        try:
            if status_message is not None:
                await status_message.edit_text(
                    response,
                    reply_markup=retry_markup if failure_recorded else None,
                )
            else:
                await message.answer(
                    response,
                    reply_markup=retry_markup if failure_recorded else None,
                )
        except Exception:
            logger.exception("Buyurtma holati xabarini yangilab bo‘lmadi: #%s", request_id)
    await message.answer("Bosh menyu:", reply_markup=main_menu(user_id))


@dp.callback_query(F.data.startswith("retry_order:"))
async def retry_failed_order(callback: CallbackQuery, state: FSMContext, bot: Bot) -> None:
    """Create a fresh attempt from the user's own failed order, preserving its inputs."""
    try:
        request_id = int(callback.data.split(":", 1)[1])
    except (ValueError, IndexError):
        await callback.answer("Buyurtma raqami noto‘g‘ri.", show_alert=True)
        return
    with get_db() as conn:
        row = conn.execute(
            "SELECT id, telegram_id, slide_count, template_code, template_name, topic, author, group_name, theme_code, status "
            "FROM presentation_requests WHERE id=? AND telegram_id=?",
            (request_id, callback.from_user.id),
        ).fetchone()
    if not row:
        await callback.answer("Buyurtma topilmadi yoki sizga tegishli emas.", show_alert=True)
        return
    if row["status"] != "failed":
        await callback.answer("Faqat xatolik bilan tugagan buyurtmani qayta urinish mumkin.", show_alert=True)
        return
    await callback.answer("Qayta urinish boshlandi.")
    try:
        await callback.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass
    template_id = None
    if str(row["template_code"]).startswith("uploaded_"):
        try:
            template_id = int(str(row["template_code"]).split("_", 1)[1])
        except (ValueError, IndexError):
            template_id = None
    await state.clear()
    await state.update_data(
        submission_source="mini_app",
        slide_count=int(row["slide_count"]),
        template_code=row["template_code"],
        template_name=row["template_name"],
        theme_code=row["theme_code"],
        topic=row["topic"],
        template_id=template_id,
    )
    await save_request(
        callback.message, state, row["author"], callback.from_user.id,
        callback.from_user.username, bot, row["group_name"],
    )


async def ask_group(message: Message, state: FSMContext) -> None:
    await state.set_state(PresentationForm.group)
    await message.answer(
        "🏷 <b>5/5 — Guruh ma’lumoti (ixtiyoriy)</b>\n\n"
        "Guruhingizni kiriting. Masalan: 105-guruh\n"
        "Agar kerak bo‘lmasa, o‘tkazib yuboring.",
        reply_markup=group_skip_keyboard(),
    )


@dp.message(PresentationForm.author, F.text)
async def receive_author(message: Message, state: FSMContext) -> None:
    author = message.text.strip()
    if len(author) > 120:
        await message.answer("Ism-familiya 120 belgidan oshmasin.")
        return
    await state.update_data(author=author or None)
    await ask_group(message, state)


@dp.callback_query(PresentationForm.author, F.data == "author:skip")
async def skip_author(callback: CallbackQuery, state: FSMContext) -> None:
    await callback.answer()
    await state.update_data(author=None)
    await ask_group(callback.message, state)


@dp.message(PresentationForm.author)
async def author_not_text(message: Message) -> None:
    await message.answer("Ism-familiyani matn ko‘rinishida yuboring yoki «O‘tkazib yuborish» tugmasini bosing.")


@dp.message(PresentationForm.group, F.text)
async def receive_group(message: Message, state: FSMContext, bot: Bot) -> None:
    group = message.text.strip()
    if len(group) > 60:
        await message.answer("Guruh nomi 60 belgidan oshmasin.")
        return
    data = await state.get_data()
    await save_request(
        message, state, data.get("author"), message.from_user.id,
        message.from_user.username, bot, group or None,
    )


@dp.callback_query(PresentationForm.group, F.data == "group:skip")
async def skip_group(callback: CallbackQuery, state: FSMContext, bot: Bot) -> None:
    await callback.answer()
    data = await state.get_data()
    await save_request(
        callback.message, state, data.get("author"), callback.from_user.id,
        callback.from_user.username, bot, None,
    )


@dp.message(PresentationForm.group)
async def group_not_text(message: Message) -> None:
    await message.answer("Guruh raqamini matn ko‘rinishida yuboring yoki o‘tkazib yuboring.")


@dp.message(AdminAddForm.telegram_id, F.text)
async def add_admin_by_id(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        await state.clear()
        await message.answer("⛔ Ruxsat yo‘q.")
        return
    raw_id = message.text.strip()
    if raw_id.lower() == "/cancel":
        await state.clear()
        await message.answer("❎ Admin qo‘shish bekor qilindi.", reply_markup=admin_keyboard())
        return
    if not raw_id.isdigit() or not (5 <= len(raw_id) <= 20):
        await message.answer("Telegram ID faqat raqamlardan iborat bo‘lishi kerak. Qayta yuboring.")
        return
    new_id = int(raw_id)
    if ADMIN_ID and str(new_id) == ADMIN_ID:
        await state.clear()
        await message.answer("Bu foydalanuvchi allaqachon asosiy administrator.")
        return
    with get_db() as conn:
        exists = conn.execute("SELECT 1 FROM users WHERE telegram_id=?", (new_id,)).fetchone()
        if not exists:
            await message.answer("Bu ID bot foydalanuvchilari orasida topilmadi. Avval u botga /start yuborsin.")
            return
        cursor = conn.execute("INSERT OR IGNORE INTO admins(telegram_id, added_by) VALUES (?,?)", (new_id, message.from_user.id))
    await state.clear()
    if cursor.rowcount:
        try:
            await message.bot.send_message(new_id, "🎉 Sizga Tez Slayd administrator huquqi berildi. /admin orqali panelni oching.")
        except Exception:
            pass
        await message.answer(f"✅ <code>{new_id}</code> administrator sifatida qo‘shildi.", reply_markup=admin_keyboard())
    else:
        await message.answer("ℹ️ Bu foydalanuvchi allaqachon administrator.", reply_markup=admin_keyboard())


@dp.message(Command("cancel"))
async def cancel_handler(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer("❎ Jarayon bekor qilindi.", reply_markup=main_menu(message.from_user.id))


@dp.message(Command("admin"))
async def admin_handler(message: Message) -> None:
    if not is_admin(message.from_user.id):
        await message.answer("⛔ Bu bo‘lim faqat administrator uchun.")
        return
    await message.answer(
        "🛠 <b>TEZ SLAYD | ADMINISTRATOR PANELI</b>\n"
        "<i>Boshqaruv va monitoring markazi</i>\n\n"
        "Kerakli bo‘limni tanlang:",
        reply_markup=admin_keyboard(),
    )


@dp.callback_query(F.data.startswith("admin:"))
async def admin_callbacks(callback: CallbackQuery, state: FSMContext, bot: Bot) -> None:
    if not is_admin(callback.from_user.id):
        await callback.answer("Ruxsat yo‘q.", show_alert=True)
        return
    await callback.answer()
    action = callback.data

    if action == "admin:add_admin":
        await state.set_state(AdminAddForm.telegram_id)
        await callback.message.answer(
            "➕ <b>YANGI ADMIN QO‘SHISH</b>\n\n"
            "Yangi administratorning Telegram ID raqamini yuboring. "
            "U botga avval /start yuborgan bo‘lishi kerak. Bekor qilish: /cancel"
        )
        return

    if action == "admin:home":
        await callback.message.answer(
            "🛠 <b>TEZ SLAYD | ADMINISTRATOR PANELI</b>\n\n"
            "📌 Tizim bo‘limlari va boshqaruv:",
            reply_markup=admin_keyboard(),
        )
        return

    if action == "admin:capacity":
        with get_db() as conn:
            current = get_setting(conn, "presentation_concurrency") or str(DEFAULT_PRESENTATION_CONCURRENCY)
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(text=("✅ " if str(value) == str(current) else "") + f"{value} ta", callback_data=f"admin:capacity:set:{value}")
                for value in (1, 2, 3, 5, 10)
            ],
            [InlineKeyboardButton(text="⬅️ Admin panelga qaytish", callback_data="admin:home")],        ])
        await callback.message.answer(
            "⚙️ <b>TAQDIMOT YARATISH TEZLIGI</b>\n\n"
            f"Hozirgi limit: <b>{current} ta</b> parallel jarayon.\n"
            "Bu qiymat serverda saqlanadi va qayta ishga tushganda ham tiklanadi. "
            "Yuqori qiymat server xotirasi va Gemini limitiga ko‘proq yuk beradi.",
            reply_markup=keyboard,
        )
        return

    if action.startswith("admin:capacity:set:"):
        try:
            new_limit = int(action.rsplit(":", 1)[1])
        except (ValueError, IndexError):
            await callback.message.answer("Noto‘g‘ri limit.")
            return
        if new_limit not in (1, 2, 3, 5, 10):
            await callback.message.answer("Faqat 1, 2, 3, 5 yoki 10 qiymatini tanlang.")
            return
        with get_db() as conn:
            set_setting(conn, "presentation_concurrency", str(new_limit))
        await PRESENTATION_LIMITER.set_limit(new_limit)
        await callback.message.answer(
            f"✅ Parallel taqdimotlar limiti <b>{new_limit} ta</b> qilib saqlandi.\n"
            "Yangi limit darhol qo‘llanadi. Ishlayotgan taqdimotlar to‘xtatilmaydi.",
            reply_markup=admin_back_keyboard(),
        )
        return

    if action == "admin:monitor":
        active = PRESENTATION_LIMITER.active
        waiting = PRESENTATION_LIMITER.waiting
        limit = PRESENTATION_LIMITER.limit
        with get_db() as conn:
            counts = {
                row["status"]: row["amount"]
                for row in conn.execute(
                    "SELECT status, COUNT(*) AS amount FROM presentation_requests GROUP BY status"
                ).fetchall()
            }
            avg = conn.execute(
                "SELECT AVG(duration_seconds) FROM presentation_requests "
                "WHERE status='completed' AND duration_seconds IS NOT NULL"
            ).fetchone()[0]
            failures = conn.execute(
                "SELECT id, topic, error_message, created_at FROM presentation_requests "
                "WHERE status='failed' ORDER BY id DESC LIMIT 5"
            ).fetchall()
            recent = conn.execute(
                "SELECT id, topic, status, duration_seconds FROM presentation_requests "
                "ORDER BY id DESC LIMIT 5"
            ).fetchall()
            webhook_counts, webhook_failure = get_webhook_queue_monitor(conn)
            delivery_counts = {
                row["delivery_status"]: row["amount"]
                for row in conn.execute(
                    "SELECT delivery_status, COUNT(*) AS amount FROM presentation_requests "
                    "WHERE status='completed' GROUP BY delivery_status"
                ).fetchall()
            }
        lines = [
            "🖥 <b>TEZ SLAYD — MONITORING</b>",
            "",
            f"⚙️ Parallel limit: <b>{limit}</b>",
            f"🟢 Hozir ishlayapti: <b>{active}</b>",
            f"⏳ Navbatda: <b>{waiting}</b>",
            "",
            f"📝 Jami: <b>{sum(counts.values())}</b>",
            f"✅ Tayyor: <b>{counts.get('completed', 0)}</b>",
            f"❌ Xatolik: <b>{counts.get('failed', 0)}</b>",
            f"🔄 Jarayonda/boshqa: <b>{counts.get('processing', 0) + counts.get('pending', 0)}</b>",
            f"⏱ O‘rtacha yaratish vaqti: <b>{f'{avg:.1f} soniya' if avg is not None else 'hali ma’lumot yo‘q'}</b>",
            "",
            "📨 <b>Telegram webhook navbati</b>",
            f"⏳ Kutilmoqda: <b>{webhook_counts['pending']}</b> · 🔄 Jarayonda: <b>{webhook_counts['processing']}</b>",
            f"❌ Muvaffaqiyatsiz: <b>{webhook_counts['failed']}</b>",
            "",
            "📦 <b>Foydalanuvchiga fayl yetkazish</b>",
            f"⏳ Kutilmoqda: <b>{delivery_counts.get('pending', 0)}</b> · 🔄 Yuborilmoqda: <b>{delivery_counts.get('sending', 0)}</b>",
            f"✅ Yetkazildi: <b>{delivery_counts.get('sent', 0)}</b> · ❌ To‘xtatilgan: <b>{delivery_counts.get('failed', 0)}</b>",
            "",
            "📌 <b>So‘nggi buyurtmalar</b>",
        ]
        for row in recent:
            topic = html.escape((row["topic"] or "")[:42])
            duration = f" · {row['duration_seconds']:.1f}s" if row["duration_seconds"] is not None else ""
            lines.append(f"#{row['id']} · {row['status']} · {topic}{duration}")
        if webhook_failure:
            webhook_error = html.escape((webhook_failure["last_error"] or "Sabab saqlanmagan")[:160])
            lines.extend([
                "",
                "⚠️ <b>Webhookdagi oxirgi xato</b>",
                f"Update <code>{webhook_failure['update_id']}</code> · {webhook_failure['updated_at']}",
                webhook_error,
            ])
        if failures:
            lines.extend(["", "⚠️ <b>Oxirgi buyurtma xatolari</b>"])
            for row in failures:
                topic = html.escape((row["topic"] or "")[:35])
                error = html.escape((row["error_message"] or "Sabab saqlanmagan")[:120])
                lines.append(f"#{row['id']} · {topic} — {error}")
        await callback.message.answer(
            "\n".join(lines),
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="📤 Kutayotgan fayllarni qayta yuborish", callback_data="admin:delivery_retry")],
                [InlineKeyboardButton(text="⚠️ Muvaffaqiyatsiz fayllarni qayta urinish", callback_data="admin:delivery_failed_retry")],
                [InlineKeyboardButton(text="🔁 Webhook xatolarini qayta navbatga qo‘yish", callback_data="admin:webhook_retry")],
                [InlineKeyboardButton(text="🔄 Yangilash", callback_data="admin:monitor")],
                [InlineKeyboardButton(text="⬅️ Admin panelga qaytish", callback_data="admin:home")],
            ]),
        )
        return

    if action == "admin:delivery_retry":
        delivered = await retry_pending_deliveries(bot, limit=100)
        with get_db() as conn:
            remaining = conn.execute(
                "SELECT COUNT(*) FROM presentation_requests "
                "WHERE status='completed' AND delivery_status='pending'"
            ).fetchone()[0]
        await callback.message.answer(
            "📤 <b>Fayllarni qayta yetkazish yakunlandi.</b>\n"
            f"✅ Shu urinishda yuborildi: <b>{delivered}</b>\n"
            f"⏳ Navbatda qoldi: <b>{remaining}</b>",
            reply_markup=admin_back_keyboard(),
        )
        return

    if action == "admin:delivery_failed_retry":
        requeued = requeue_failed_deliveries(limit=100)
        delivered = await retry_pending_deliveries(bot, limit=100)
        with get_db() as conn:
            remaining = conn.execute(
                "SELECT COUNT(*) FROM presentation_requests "
                "WHERE status='completed' AND delivery_status='failed'"
            ).fetchone()[0]
        await callback.message.answer(
            "⚠️ <b>Muvaffaqiyatsiz yetkazishlar qayta ishga tushirildi.</b>\n"
            f"🔁 Qayta urinishga qo‘yildi: <b>{requeued}</b>\n"
            f"✅ Hozir yetkazildi: <b>{delivered}</b>\n"
            f"❌ Hali muvaffaqiyatsiz: <b>{remaining}</b>",
            reply_markup=admin_back_keyboard(),
        )
        return

    if action == "admin:webhook_retry":
        retried = retry_failed_webhook_updates(limit=100)
        await callback.message.answer(
            "🔁 <b>Webhook navbati yangilandi.</b>\n"
            f"Qayta navbatga qo‘yildi: <b>{retried}</b> ta update.\n"
            "Worker navbatni avtomatik tekshirib bajaradi.",
            reply_markup=admin_back_keyboard(),
        )
        return

    if action == "admin:stats":
        with get_db() as conn:
            users = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
            requests = conn.execute("SELECT COUNT(*) FROM presentation_requests").fetchone()[0]
            archived = conn.execute("SELECT COUNT(*) FROM archived_files").fetchone()[0]
            today = conn.execute(
                "SELECT COUNT(*) FROM presentation_requests WHERE date(created_at) = date('now')"
            ).fetchone()[0]
            top_users = conn.execute(
                "SELECT telegram_id, presentations_count FROM users "
                "ORDER BY presentations_count DESC, last_seen_at DESC LIMIT 5"
            ).fetchall()
        lines = [
            "📊 <b>UMUMIY STATISTIKA</b>",
            "",
            f"👥 Foydalanuvchilar: <b>{users}</b>",
            f"📝 Jami so‘rovlar: <b>{requests}</b>",
            f"📅 Bugungi so‘rovlar: <b>{today}</b>",
            f"📦 Arxivlangan fayllar: <b>{archived}</b>",
            "",
            "🏆 <b>Faol foydalanuvchilar</b>",
        ]
        lines.extend(
            f"{i}. <code>{row['telegram_id']}</code> — {row['presentations_count']} ta"
            for i, row in enumerate(top_users, 1)
        )
        await callback.message.answer("\n".join(lines), reply_markup=admin_back_keyboard())
        return

    if action == "admin:orders" or action.startswith("admin:orders:page:"):
        page = 0
        if action != "admin:orders":
            try:
                page = int(action.rsplit(":", 1)[1])
                if page < 0:
                    raise ValueError
            except (ValueError, IndexError):
                await callback.message.answer("Sahifa raqami noto‘g‘ri.")
                return
        rows, has_next = get_admin_orders(page)
        if not rows and page > 0:
            await callback.message.answer("Bu sahifada buyurtma yo‘q.")
            return
        await callback.message.answer(
            format_admin_orders(rows, page),
            reply_markup=admin_orders_keyboard(page, has_next),
        )
        return

    if action == "admin:templates":
        await callback.message.answer(
            "🎨 <b>SHABLONLAR BOSHQARUVI</b>\n\n"
            "Bu bo‘limda PowerPoint shablonlarini yuklash, ko‘rish, faollashtirish va boshqarish mumkin.\n\n"
            "• Format: .pptx yoki .potx\n• Fayl hajmi: 20 MB gacha\n• Eng kamida 10 ta manba slayd\n"
            "• Natija uchun tanlangan slaydlar soniga teng yoki undan ko‘p manba slayd kerak (10–25).\n\n"
            "Bot shablon maketlarini AI yordamida tahlil qiladi. Maxsus markerlar bilan ishlash ham, belgilarsiz avtomatik joy tanlash ham qo‘llab-quvvatlanadi.\n"
            "Asl fayl ma’lumotlar bazasida saqlanadi, nusxasi esa omborxonaning «Shablonlar» bo‘limiga yuboriladi.",
            reply_markup=template_admin_keyboard(),
        )
        return

    if action == "admin:template_help":
        await callback.message.answer(
            "🧠 <b>SHABLON TAYYORLASH QO‘LLANMASI</b>\n\n"
            "<b>1. Maxsus belgilar bilan:</b> PowerPoint matn maydonlariga {{MAVZU}}, {{ISM_FAMILYA}}, {{GURUH}}, "
            "{{KIRISH_MATNI}}, {{XULOSA}}, {{ADABIYOTLAR}}, {{REJA_1_SARLAVHA}} kabi markerlarni yozing. "
            "Bot markerlarni tayyorlangan matn bilan almashtiradi.\n\n"
            "<b>2. Belgilarsiz:</b> bot Gemini yordamida slayd matnlari, shakllar va joylashuvlarni tahlil qilib, "
            "mavzuga mos matn maydonlarini tanlaydi. Bu usulda natija shablon tuzilishiga bog‘liq.\n\n"
            "<b>Talablar:</b> .pptx yoki .potx, 20 MB gacha, kamida 10 ta slayd. 15 slaydli natija uchun "
            "kamida 15 ta manba slayd bo‘lishi kerak.\n\n"
            "Tavsiya: sarlavha va matn maydonlarini aniq, sodda tuzing. Murakkab guruhlangan obyektlar yoki rasm ichidagi matn avtomatik almashtirilmasligi mumkin.",
            reply_markup=template_admin_keyboard(),
        )
        return

    if action == "admin:template_upload":
        await state.set_state(TemplateAdminForm.upload_file)
        await callback.message.answer(
            "📤 <b>Yangi shablon yuklash</b>\n\n"
            ".pptx yoki .potx formatidagi PowerPoint faylni yuboring (20 MB gacha, kamida 10 ta slayd).\n"
            "10 slaydli natija uchun kamida 10 ta, 15 slaydli natija uchun kamida 15 ta manba slayd talab qilinadi.\n\n"
            "Maxsus markerlar ixtiyoriy. Masalan: {{MAVZU}}, {{MUALLIF}}, {{GURUH}}, {{XULOSA}}, {{ADABIYOTLAR}}. "
            "Marker bo‘lmasa, AI mavjud matn maydonlarini tahlil qilib, mos joylarni tanlaydi.\n\n"
            "Fayl izohida shablon nomini yozing. Izoh bo‘lmasa, fayl nomi olinadi."
        )
        return

    if action == "admin:template_downloads":
        await send_templates_to_admin(bot, callback.from_user.id)
        return

    if action == "admin:template_list":
        with get_db() as conn:
            rows = conn.execute(
                "SELECT id, name, is_active, preview_file_id FROM presentation_templates ORDER BY id DESC"
            ).fetchall()
        if not rows:
            await callback.message.answer(
                "Hozircha shablon yuklanmagan.",
                reply_markup=template_admin_keyboard(),
            )
        else:
            await callback.message.answer(
                "📚 <b>SAQLANGAN SHABLONLAR</b>\n\n"
                "🟢 — faol, ⚪ — faolsiz. Har bir shablon ostidagi tugmalar orqali holatini o‘zgartiring, rasmini yangilang yoki o‘chiring.",
                reply_markup=template_list_keyboard(rows),
            )
        return

    if action.startswith("admin:template_photo:"):
        try:
            template_id = int(action.rsplit(":", 1)[1])
        except ValueError:
            await callback.message.answer("Shablon raqami noto‘g‘ri.")
            return
        with get_db() as conn:
            row = conn.execute("SELECT id, name FROM presentation_templates WHERE id=?", (template_id,)).fetchone()
        if not row:
            await callback.message.answer("Shablon topilmadi.")
            return
        await state.set_state(TemplateAdminForm.preview_photo)
        await state.update_data(preview_template_id=template_id)
        await callback.message.answer(
            f"🖼 <b>{html.escape(row['name'])}</b> uchun taxminiy ko‘rinish rasmini yuboring.\n\n"
            "Rasmni oddiy foto sifatida yuboring. Bekor qilish uchun /cancel."
        )
        return

    if action.startswith("admin:template_view:"):
        try:
            template_id = int(action.rsplit(":", 1)[1])
        except ValueError:
            await callback.message.answer("Shablon raqami noto‘g‘ri.")
            return
        with get_db() as conn:
            row = conn.execute(
                "SELECT name, description, original_file_name, preview_file_id, is_active "
                "FROM presentation_templates WHERE id=?", (template_id,)
            ).fetchone()
        if not row:
            await callback.message.answer("Shablon topilmadi.")
        elif row["preview_file_id"]:
            await callback.message.answer_photo(
                row["preview_file_id"],                caption=f"🎨 <b>{html.escape(row['name'])}</b>\n"
                        f"📁 {html.escape(row['original_file_name'])}\n"
                        f"Holati: {'Faol' if row['is_active'] else 'Faol emas'}",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                    InlineKeyboardButton(text="🖼 Rasmni almashtirish", callback_data=f"admin:template_photo:{template_id}"),
                    InlineKeyboardButton(text="🗑 O‘chirish", callback_data=f"admin:template_delete:{template_id}")
                ]])
            )
        else:
            await callback.message.answer(
                f"🎨 <b>{html.escape(row['name'])}</b>\nRasm hali qo‘shilmagan.",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                    InlineKeyboardButton(text="🖼 Rasm qo‘shish", callback_data=f"admin:template_photo:{template_id}")
                ]])
            )
        return

    if action.startswith("admin:template_delete:"):
        try:
            template_id = int(action.rsplit(":", 1)[1])
        except ValueError:
            await callback.message.answer("Shablon raqami noto‘g‘ri.")
            return
        with get_db() as conn:
            row = conn.execute("SELECT name FROM presentation_templates WHERE id=?", (template_id,)).fetchone()
        if not row:
            await callback.message.answer("Shablon topilmadi.")
            return
        keyboard = InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="✅ Ha, o‘chir", callback_data=f"admin:template_delete_confirm:{template_id}"),
            InlineKeyboardButton(text="Bekor qilish", callback_data="admin:template_list")
        ]])
        await callback.message.answer(
            f"⚠️ <b>{html.escape(row['name'])}</b> shablonini ro‘yxatdan butunlay o‘chirishni tasdiqlaysizmi? "
            "Ombor guruhidagi nusxasi saqlanib qoladi.",
            reply_markup=keyboard
        )
        return

    if action.startswith("admin:template_delete_confirm:"):
        try:
            template_id = int(action.rsplit(":", 1)[1])
        except ValueError:
            await callback.message.answer("Shablon raqami noto‘g‘ri.")
            return
        with get_db() as conn:
            row = conn.execute("SELECT name FROM presentation_templates WHERE id=?", (template_id,)).fetchone()
            if row:
                conn.execute("DELETE FROM presentation_templates WHERE id=?", (template_id,))
        if row:
            await callback.message.answer(
                f"🗑 <b>{html.escape(row['name'])}</b> ro‘yxatdan o‘chirildi.",
                reply_markup=template_admin_keyboard()
            )
        else:
            await callback.message.answer("Shablon topilmadi.")
        return

    if action.startswith("admin:template_toggle:"):
        try:
            template_id = int(action.rsplit(":", 1)[1])
        except ValueError:
            await callback.message.answer("Shablon raqami noto‘g‘ri.")
            return
        with get_db() as conn:
            conn.execute(
                "UPDATE presentation_templates SET is_active = CASE WHEN is_active=1 THEN 0 ELSE 1 END WHERE id=?",
                (template_id,),
            )
            row = conn.execute(
                "SELECT name, is_active FROM presentation_templates WHERE id=?", (template_id,)
            ).fetchone()
        if not row:
            await callback.message.answer("Shablon topilmadi.")
        else:
            await callback.message.answer(
                f"{'🟢 Faol qilindi' if row['is_active'] else '⚪ O‘chirildi'}: <b>{html.escape(row['name'])}</b>",
                reply_markup=template_admin_keyboard(),
            )
        return

    if action == "admin:storage":
        with get_db() as conn:
            group_id = get_setting(conn, "storage_chat_id")
            count = conn.execute("SELECT COUNT(*) FROM archived_files").fetchone()[0]
        status = f"✅ Ulangan: <code>{group_id}</code>" if group_id else "⚠️ Hali ulanmagan"
        await callback.message.answer(
            "🗄 <b>OMBORXONA BOSHQARUVI</b>\n\n"
            f"Guruh holati: {status}\n"
            f"Arxivlangan fayllar: <b>{count}</b>\n\n"
            "<b>Ulash tartibi:</b>\n"
            "1. Yopiq superguruh yarating va Topics funksiyasini yoqing.\n"
            "2. Botni administrator qilib qo‘shing.\n"
            "3. Guruhda /ombor buyrug‘ini yuboring.\n"
            "4. Har bir mavzuda /ombor_mavzu users kabi buyruq yuboring.\n\n"
            "<b>Kalitlar:</b> users, orders, presentations, templates, reports.",
            reply_markup=admin_back_keyboard(),
        )
        return

    if action == "admin:topics":
        with get_db() as conn:
            group_id = get_setting(conn, "storage_chat_id")
            rows = conn.execute(
                "SELECT topic_key, topic_name, message_thread_id FROM storage_topics ORDER BY topic_key"
            ).fetchall()
        if rows:
            details = "\n".join(
                f"• {row['topic_name']} — <code>{row['message_thread_id']}</code> "
                f"(<code>{row['topic_key']}</code>)"
                for row in rows
            )
        else:
            details = "Hali bo‘limlar ulanmagan."
        await callback.message.answer(
            "📚 <b>OMBORXONA BO‘LIMLARI</b>\n\n"
            f"Guruh: <code>{group_id or 'ulanmagan'}</code>\n\n{details}\n\n"
            "Ulash uchun kerakli forum mavzusida /ombor_mavzu kalit buyrug‘ini yuboring.",
            reply_markup=admin_back_keyboard(),
        )


@dp.message(TemplateAdminForm.preview_photo, F.photo)
async def receive_template_preview(message: Message, state: FSMContext) -> None:
    if not is_admin(message.from_user.id):
        await state.clear()
        return
    data = await state.get_data()
    template_id = data.get("preview_template_id")
    photo_id = message.photo[-1].file_id
    with get_db() as conn:
        row = conn.execute("SELECT name FROM presentation_templates WHERE id=?", (template_id,)).fetchone()
        if row:
            conn.execute(
                "UPDATE presentation_templates SET preview_file_id=? WHERE id=?",
                (photo_id, template_id)
            )
    await state.clear()
    if not row:
        await message.answer("Shablon topilmadi. Rasm biriktirilmadi.")
        return
    await message.answer(
        f"✅ <b>{html.escape(row['name'])}</b> uchun taxminiy ko‘rinish rasmi saqlandi!",
        reply_markup=template_admin_keyboard()
    )


@dp.message(TemplateAdminForm.preview_photo)
async def preview_photo_not_photo(message: Message) -> None:
    await message.answer("Iltimos, rasmni Telegram foto sifatida yuboring. Bekor qilish uchun /cancel.")


TEMPLATE_UPLOAD_TASKS: set[asyncio.Task] = set()
TEMPLATE_UPLOAD_TASKS_BY_FILE: dict[str, asyncio.Task] = {}


def _claim_template_upload(file_unique_id: str, telegram_id: int) -> str:
    """Atomically claim a template file across all WSGI worker processes."""
    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(
            "UPDATE template_upload_jobs SET status='failed', "
            "error_message='Jarayon 30 daqiqadan ortiq yangilanmadi; qayta urinish mumkin.', "
            "updated_at=CURRENT_TIMESTAMP "
            "WHERE status='processing' AND updated_at < datetime('now','-30 minutes')"
        )
        row = conn.execute(
            "SELECT status FROM template_upload_jobs WHERE file_unique_id=?",
            (file_unique_id,),
        ).fetchone()
        if row and row["status"] in ("processing", "completed"):
            return str(row["status"])
        if row:
            conn.execute(
                "UPDATE template_upload_jobs SET telegram_id=?, status='processing', "
                "template_id=NULL, error_message=NULL, stage='1/4 · Fayl qabul qilindi', progress=2, updated_at=CURRENT_TIMESTAMP "
                "WHERE file_unique_id=?",
                (telegram_id, file_unique_id),
            )
        else:
            conn.execute(
                "INSERT INTO template_upload_jobs(file_unique_id, telegram_id, status, stage, progress) "
                "VALUES (?, ?, 'processing', '1/4 · Fayl qabul qilindi', 2)",
                (file_unique_id, telegram_id),
            )
        return "claimed"


def _finish_template_upload(
    file_unique_id: str, status: str, *, template_id: int | None = None,
    error_message: str | None = None,
) -> None:
    with get_db() as conn:
        conn.execute(
            "UPDATE template_upload_jobs SET status=?, template_id=?, error_message=?, "
            "progress=CASE WHEN ?='completed' THEN 100 ELSE progress END, "
            "updated_at=CURRENT_TIMESTAMP WHERE file_unique_id=?",
            (status, template_id, error_message[:1000] if error_message else None, status, file_unique_id),
        )


def _set_template_upload_stage(file_unique_id: str, stage: str, progress: int) -> None:
    """Persist a bounded progress estimate and visible stage for the Mini App."""
    with get_db() as conn:
        conn.execute(
            "UPDATE template_upload_jobs SET stage=?, progress=MAX(progress, ?), "
            "updated_at=CURRENT_TIMESTAMP WHERE file_unique_id=? AND status='processing'",
            (stage[:120], max(0, min(99, int(progress))), file_unique_id),
        )


def _template_upload_cancelled(file_unique_id: str) -> bool:
    with get_db() as conn:
        row = conn.execute(
            "SELECT status FROM template_upload_jobs WHERE file_unique_id=?", (file_unique_id,)
        ).fetchone()
    return not row or row["status"] != "processing"


class _ProgressBuffer(__import__("io").BytesIO):
    def __init__(self, file_unique_id: str, total_bytes: int | None):
        super().__init__()
        self.file_unique_id = file_unique_id
        self.total_bytes = max(1, int(total_bytes or 0))
        self.last_written = 0

    def write(self, data):
        written = super().write(data)
        current = self.tell()
        if current - self.last_written >= 256 * 1024 or current >= self.total_bytes:
            pct = min(25, 5 + int(current * 20 / self.total_bytes))
            _set_template_upload_stage(self.file_unique_id, f"1/4 · Fayl yuklanmoqda ({min(100, int(current * 100 / self.total_bytes))}%)", pct)
            self.last_written = current
        return written


def _touch_template_upload(file_unique_id: str) -> None:
    """Refresh the lease while a live background task is still processing a file."""
    with get_db() as conn:
        conn.execute(
            "UPDATE template_upload_jobs SET updated_at=CURRENT_TIMESTAMP "
            "WHERE file_unique_id=? AND status='processing'",
            (file_unique_id,),
        )


async def _template_upload_heartbeat(file_unique_id: str, interval_seconds: int = 60) -> None:
    """Keep long but active Gemini/template jobs from being mistaken for abandoned work."""
    while True:
        await asyncio.sleep(max(15, interval_seconds))
        await asyncio.to_thread(_touch_template_upload, file_unique_id)


async def _process_template_upload(
    message: Message, bot: Bot, status_message: Message, document: Document,
    filename: str, name: str, caption: str, file_unique_id: str,
) -> None:
    """Run PowerPoint analysis and archiving in the background; edit one status message."""
    heartbeat_task = asyncio.create_task(_template_upload_heartbeat(file_unique_id))
    try:
        _set_template_upload_stage(file_unique_id, "1/4 · Fayl yuklab olinmoqda", 5)
        if _template_upload_cancelled(file_unique_id):
            raise asyncio.CancelledError
        with get_db() as conn:
            group_id = get_setting(conn, "storage_chat_id")
            thread_id = get_topic(conn, "templates")
        if not group_id:
            raise RuntimeError(
                "Omborxona guruhi ulanmagan. Avval omborxona guruhida /ombor buyrug‘i bilan ulang."
            )

        download_buffer = _ProgressBuffer(file_unique_id, document.file_size)
        await bot.download(document, destination=download_buffer)
        if _template_upload_cancelled(file_unique_id):
            raise asyncio.CancelledError
        template_bytes = download_buffer.getvalue()
        if not template_bytes:
            raise RuntimeError("Yuklangan PowerPoint fayli bo‘sh.")

        digest = hashlib.sha256(template_bytes).hexdigest()
        with get_db() as conn:
            existing = conn.execute(
                "SELECT id, name FROM presentation_templates WHERE sha256=? LIMIT 1",
                (digest,),
            ).fetchone()
        if existing:
            _finish_template_upload(file_unique_id, "completed", template_id=int(existing["id"]))
            await status_message.edit_text(
                "ℹ️ <b>Bu shablon avval saqlangan.</b>\n\n"
                f"🆔 Mavjud ID: <code>#{existing['id']}</code>\n"
                f"🎨 Nomi: <b>{html.escape(existing['name'])}</b>\n"
                "Takroriy nusxa omborga qayta yuborilmadi.",
                reply_markup=template_admin_keyboard(),
            )
            return

        _set_template_upload_stage(file_unique_id, "2/4 · Slaydlar tahlili va o‘zbekchalashtirish", 30)
        await status_message.edit_text(
            "⏳ <b>Fayl yuklandi.</b>\n"
            "2/4 — Slaydlar tahlil qilinib, o‘zbekcha versiyasi tayyorlanmoqda..."
        )
        localized_bytes = await asyncio.to_thread(
            translate_template_to_uzbek, os.getenv("GEMINI_API_KEY", ""), template_bytes
        )
        if _template_upload_cancelled(file_unique_id):
            raise asyncio.CancelledError
        _set_template_upload_stage(file_unique_id, "2/4 · Slaydlar tekshirilmoqda", 68)
        template_info = await asyncio.to_thread(inspect_template, localized_bytes)
        if template_info["slide_count"] < 10:
            raise ValueError("Shablonda kamida 10 ta slayd bo‘lishi kerak.")

        localized_filename = f"{Path(filename).stem}_UZ.pptx"
        localized_mime_type = "application/vnd.openxmlformats-officedocument.presentationml.presentation"
        if _template_upload_cancelled(file_unique_id):
            raise asyncio.CancelledError
        _set_template_upload_stage(file_unique_id, "3/4 · Omborxonaga yuborish", 82)
        await status_message.edit_text(
            "⏳ <b>O‘zbekcha shablon tayyorlandi.</b>\n"
            "3/4 — Shablon omborxonaga yuborilmoqda..."
        )
        if _template_upload_cancelled(file_unique_id):
            raise asyncio.CancelledError
        sent = await bot.send_document(
            chat_id=int(group_id),
            message_thread_id=thread_id,
            document=BufferedInputFile(localized_bytes, filename=localized_filename),
            caption=f"🎨 Shablon: {html.escape(name)}\n🇺🇿 O‘zbekcha fayl: {html.escape(localized_filename)}",
        )

        if _template_upload_cancelled(file_unique_id):
            raise asyncio.CancelledError
        _set_template_upload_stage(file_unique_id, "4/4 · Ma’lumotlar bazasiga saqlash", 95)
        await status_message.edit_text(
            "⏳ <b>Omborxonaga yuborildi.</b>\n"
            "4/4 — Shablon ma’lumotlar bazasiga saqlanmoqda..."
        )
        with get_db() as conn:
            conn.execute(
                """
                INSERT INTO presentation_templates
                (name, description, telegram_file_id, original_file_name, mime_type,
                 is_active, file_data, sha256, slide_count, analysis_json)
                VALUES (?, ?, ?, ?, ?, 1, ?, ?, ?, ?)
                """,
                (name, caption or "AI tomonidan o‘zbekchalashtirilgan shablon", sent.document.file_id, localized_filename, localized_mime_type,
                 localized_bytes, digest, template_info["slide_count"],
                 json.dumps(template_info, ensure_ascii=False)),
            )
            template_id = int(conn.execute("SELECT last_insert_rowid()").fetchone()[0])

        _finish_template_upload(file_unique_id, "completed", template_id=template_id)
        await status_message.edit_text(
            "✅ <b>Shablon muvaffaqiyatli saqlandi!</b>\n\n"
            f"🆔 ID: <code>#{template_id}</code>\n"
            f"🎨 Nomi: <b>{html.escape(name)}</b>\n"
            f"📁 Fayl: <code>{html.escape(localized_filename)}</code>\n"
            f"🧩 Tahlil qilingan slaydlar: <b>{template_info['slide_count']} ta</b>\n"
            "🇺🇿 O‘zbekcha PowerPoint nusxasi omborga yuborildi va bazaga saqlandi.",
            reply_markup=template_admin_keyboard(),
        )
    except asyncio.CancelledError:
        if not _template_upload_cancelled(file_unique_id):
            _finish_template_upload(file_unique_id, "cancelled", error_message="Administrator tomonidan bekor qilindi.")
        raise
    except Exception as exc:
        logger.exception(
            "Shablon fon vazifasida xato: admin=%s file_unique_id=%s",
            message.from_user.id if message.from_user else 0, file_unique_id,
        )
        _finish_template_upload(file_unique_id, "failed", error_message=str(exc))
        error_text = (
            "❌ <b>Shablonni tahlil qilish yoki saqlashda xatolik.</b>\n"
            f"<code>{html.escape(str(exc)[:500])}</code>\n\n"
            "Faylni tuzatib yoki ombor sozlamasini tekshirib, qayta yuborishingiz mumkin."
        )
        try:
            await status_message.edit_text(error_text, reply_markup=template_admin_keyboard())
        except Exception:
            logger.exception("Shablon xatosi haqidagi status xabarini yangilab bo‘lmadi.")
    finally:
        heartbeat_task.cancel()
        await asyncio.gather(heartbeat_task, return_exceptions=True)
        current_task = asyncio.current_task()
        if TEMPLATE_UPLOAD_TASKS_BY_FILE.get(file_unique_id) is current_task:
            TEMPLATE_UPLOAD_TASKS_BY_FILE.pop(file_unique_id, None)


@dp.message(F.document)
async def receive_template_file(message: Message, bot: Bot, state: FSMContext) -> None:
    if not message.from_user or not is_admin(message.from_user.id):
        await state.clear()
        return

    current_state = await state.get_state()
    if current_state != TemplateAdminForm.upload_file.state:
        if current_state == TemplateAdminForm.preview_photo.state:
            await message.answer("Iltimos, shablon uchun rasmni foto sifatida yuboring. Bekor qilish uchun /cancel.")
        else:
            await message.answer(
                "Shablon faylini yuklash uchun avval Admin panel → Shablonlar → "
                "Yangi shablon yuklash bo‘limini tanlang."
            )
        return

    document = message.document
    if not document:
        return
    filename = document.file_name or "template.pptx"
    suffix = Path(filename).suffix.lower()
    if suffix not in (".pptx", ".potx"):
        await message.answer("⛔ Faqat .pptx yoki .potx formatidagi PowerPoint shablonlarini yuboring.")
        return
    if document.file_size and document.file_size > 20 * 1024 * 1024:
        await state.clear()
        await message.answer("⛔ Fayl hajmi 20 MB dan oshmasligi kerak.")
        return

    # Telegram file_unique_id + SQLite UNIQUE primary key prevents repeated processing
    # even when Alwaysdata runs more than one WSGI worker.
    file_unique_id = document.file_unique_id or document.file_id
    claim = _claim_template_upload(file_unique_id, message.from_user.id)
    if claim == "completed":
        await state.clear()
        await message.answer("ℹ️ Bu PowerPoint fayli avval tahlil qilinib, shablonlar omboriga saqlangan.")
        return
    if claim == "processing":
        await state.clear()
        await message.answer("⏳ Bu fayl allaqachon tahlil qilinmoqda. Takroriy vazifa ochilmadi.")
        return

    caption = (message.caption or "").strip()
    name = caption[:100] if caption else Path(filename).stem[:100]
    try:
        status_message = await message.answer(
            "⏳ <b>Fayl qabul qilindi.</b>\n"
            "1/4 — Fayl serverga yuklanmoqda..."
        )
    except Exception as exc:
        _finish_template_upload(file_unique_id, "failed", error_message=str(exc))
        raise

    await state.clear()
    task = asyncio.create_task(
        _process_template_upload(
            message, bot, status_message, document, filename, name, caption, file_unique_id
        ),
        name=f"template-upload-{message.from_user.id}",
    )
    TEMPLATE_UPLOAD_TASKS.add(task)
    TEMPLATE_UPLOAD_TASKS_BY_FILE[file_unique_id] = task
    task.add_done_callback(TEMPLATE_UPLOAD_TASKS.discard)


@dp.message(TemplateAdminForm.upload_file)
async def template_upload_not_document(message: Message) -> None:
    await message.answer(
        "⚠️ Iltimos, PowerPoint faylini Telegram’da «Fayl» (Document) ko‘rinishida yuboring. "
        "Rasm yoki oddiy matn yubormang. Qabul qilinadigan formatlar: .pptx va .potx. "
        "Bekor qilish uchun /cancel buyrug‘ini yuboring."
    )


async def send_templates_to_admin(bot: Bot, admin_id: int) -> None:
    with get_db() as conn:
        rows = conn.execute(
            "SELECT id,name,original_file_name,file_data,telegram_file_id FROM presentation_templates ORDER BY id DESC"
        ).fetchall()
    if not rows:
        await bot.send_message(admin_id, "Hozircha shablonlar yo‘q.")
        return
    await bot.send_message(admin_id, f"📥 <b>{len(rows)} ta shablon fayli</b>")
    for row in rows:
        try:
            if row["file_data"]:
                await bot.send_document(
                    admin_id, BufferedInputFile(bytes(row["file_data"]), filename=row["original_file_name"]),
                    caption=f"🎨 #{row['id']} · {html.escape(row['name'])}",
                )
            elif row["telegram_file_id"]:
                await bot.send_document(admin_id, row["telegram_file_id"],
                    caption=f"🎨 #{row['id']} · {html.escape(row['name'])}")
        except Exception:            logger.exception("Admin uchun shablon yuborilmadi: %s", row["id"])


@dp.message(Command("shablonlar"))
async def admin_templates_command(message: Message, bot: Bot) -> None:
    if not is_admin(message.from_user.id):
        await message.answer("⛔ Bu buyruq faqat administrator uchun.")
        return
    await send_templates_to_admin(bot, message.from_user.id)


@dp.message(Command("shablon_tozalash"))
async def cleanup_stale_template_uploads(message: Message) -> None:
    """Release only abandoned template-upload locks; never delete saved templates."""
    if not message.from_user or not is_admin(message.from_user.id):
        await message.answer("⛔ Bu buyruq faqat administrator uchun.")
        return
    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        stale = conn.execute(
            "SELECT COUNT(*) FROM template_upload_jobs "
            "WHERE status='processing' AND updated_at < datetime('now','-30 minutes')"
        ).fetchone()[0]
        conn.execute(
            "UPDATE template_upload_jobs SET status='failed', "
            "error_message='Administrator eskirgan jarayonni tozaladi; faylni qayta yuborish mumkin.', "
            "updated_at=CURRENT_TIMESTAMP "
            "WHERE status='processing' AND updated_at < datetime('now','-30 minutes')"
        )
        remaining = conn.execute(
            "SELECT COUNT(*) FROM template_upload_jobs WHERE status='processing'"
        ).fetchone()[0]
    await message.answer(
        "🧹 <b>Shablon jarayonlari tekshirildi.</b>\n"
        f"Tozalangan eskirgan jarayonlar: <b>{stale} ta</b>\n"
        f"Hali faol deb turgan jarayonlar: <b>{remaining} ta</b>\n\n"
        "Saqlangan shablonlar o‘chirilmagan. Tozalangan faylni qayta yuborishingiz mumkin."
    )


@dp.message(Command("ombor"))
async def bind_storage_group(message: Message) -> None:
    if not is_admin(message.from_user.id):
        return
    if message.chat.type not in ("group", "supergroup"):
        await message.answer("Bu buyruqni omborxona superguruhi ichida yuboring.")
        return
    with get_db() as conn:
        set_setting(conn, "storage_chat_id", str(message.chat.id))
    await message.answer(
        "✅ <b>Omborxona guruhi ulandi.</b>\n"
        "Endi forum mavzularida /ombor_mavzu users (yoki orders, presentations, templates, reports) buyrug‘ini yuboring."
    )


@dp.message(Command("ombor_mavzu"))
async def bind_storage_topic(message: Message) -> None:
    if not is_admin(message.from_user.id):
        return
    if message.chat.type not in ("group", "supergroup") or not message.message_thread_id:
        await message.answer("Bu buyruqni forum guruhidagi kerakli mavzu ichida yuboring.")
        return
    parts = (message.text or "").split(maxsplit=1)
    key = parts[1].strip().lower() if len(parts) > 1 else ""
    names = {
        "users": "Foydalanuvchilar",
        "orders": "Buyurtmalar",
        "presentations": "Taqdimotlar",
        "templates": "Shablonlar",
        "reports": "Hisobotlar",
    }
    if key not in names:
        await message.answer("Kalitlardan birini kiriting: users, orders, presentations, templates, reports")
        return
    with get_db() as conn:
        group_id = get_setting(conn, "storage_chat_id")
        if group_id != str(message.chat.id):
            await message.answer("Avval shu guruhda /ombor buyrug‘i bilan guruhni ulang.")
            return
        set_topic(conn, key, names[key], message.message_thread_id)
    await message.answer(f"✅ <b>{names[key]}</b> bo‘limi ulandi.")


@dp.message(Command("ombor_holat"))
async def storage_status(message: Message) -> None:
    if not is_admin(message.from_user.id):
        return
    with get_db() as conn:
        group_id = get_setting(conn, "storage_chat_id")
        rows = conn.execute("SELECT topic_key FROM storage_topics ORDER BY topic_key").fetchall()
    await message.answer(
        f"🗄 Ombor guruhi: <code>{group_id or 'ulanmagan'}</code>\n"
        f"Bo‘limlar: {', '.join(row['topic_key'] for row in rows) or 'hali ulanmagan'}"
    )


async def configure_bot_commands(bot: Bot) -> None:
    # Oddiy foydalanuvchilar faqat umumiy buyruqlarni ko‘radi.
    user_commands = [
        BotCommand(command="start", description="Botni ishga tushirish"),
        BotCommand(command="help", description="Yordam va qo‘llanma"),
        BotCommand(command="cancel", description="Joriy jarayonni bekor qilish"),
    ]
    await bot.set_my_commands(
        commands=user_commands,
        scope=BotCommandScopeDefault(),
    )

    # Admin buyruqlari faqat ADMIN_ID egasining shaxsiy chatida ko‘rinadi.
    if ADMIN_ID.isdigit():
        admin_commands = user_commands + [
            BotCommand(command="admin", description="Admin panelini ochish"),
            BotCommand(command="ombor", description="Omborxona guruhini ulash"),
            BotCommand(command="ombor_mavzu", description="Omborxona bo‘limini ulash"),
            BotCommand(command="ombor_holat", description="Omborxona holatini ko‘rish"),
            BotCommand(command="shablonlar", description="Shablon PPTX fayllarini olish"),
            BotCommand(command="shablon_tozalash", description="Eskirgan PPTX tahlil jarayonlarini tozalash"),
        ]
        await bot.set_my_commands(
            commands=admin_commands,
            scope=BotCommandScopeChat(chat_id=int(ADMIN_ID)),
        )
    logger.info("Telegram buyruqlari foydalanuvchi va admin uchun sozlandi.")


# Register the UZS payment, channel subscription and broadcast workflows.
from src.manual_payments import install as install_manual_payment_workflows
install_manual_payment_workflows(sys.modules[__name__])


async def main() -> None:
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN .env faylida ko‘rsatilmagan.")
    init_db()
    recover_interrupted_requests()
    await load_presentation_limit()
    bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    await configure_bot_commands(bot)
    await notify_recovered_requests(bot)
    recovered_deliveries = await retry_pending_deliveries(bot)
    logger.info("Ishga tushishda %s ta kutayotgan taqdimot yetkazildi.", recovered_deliveries)
    logger.info("Tez Slayd bot ishga tushmoqda...")
    delivery_task = asyncio.create_task(delivery_retry_loop(bot))
    try:
        await dp.start_polling(bot)
    finally:
        delivery_task.cancel()
        await asyncio.gather(delivery_task, return_exceptions=True)
        await bot.session.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        logger.info("Bot to‘xtatildi.")