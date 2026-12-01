"""Flask WSGI adapter for the Tez Slayd Telegram webhook."""

from __future__ import annotations

import asyncio
import hashlib
import html
import hmac
import logging
import threading
import json
from concurrent.futures import Future, TimeoutError
from datetime import timedelta
from typing import Any

from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import Update, LabeledPrice
from flask import Flask, abort, jsonify, render_template, request, send_file, session
from io import BytesIO

from bot import (
    get_db,
    configure_bot_commands,
    delivery_retry_loop,
    dp as legacy_dispatcher,
    init_db as init_legacy_db,
    load_presentation_limit,
    recover_interrupted_requests,
    retry_pending_deliveries,
    requeue_failed_deliveries,
    PPTX_THEMES,
    DEFAULT_PRESENTATION_CONCURRENCY,
    PRESENTATION_LIMITER,
    get_setting,
    set_setting,
    retry_failed_webhook_updates,
    is_admin,
    notify_recovered_requests,
)
from src.config import settings
from slide_editor import SlideEditorError, apply_presentation_edits, inspect_presentation

logger = logging.getLogger("tez_slayd.webhook")

PUBLIC_URL = "https://tez-slayd-bot.alwaysdata.net/telegram/webhook"

WEBHOOK_SECRET = settings.bot_token and hashlib.sha256(
    ("tez-slayd-webhook:" + settings.bot_token).encode("utf-8")
).hexdigest()

app = Flask(__name__)
# A signed browser session keeps the Mini App authenticated after its short-lived
# Telegram launch token expires. Admin membership is still checked on every request.
app.secret_key = settings.app_secret_key or hashlib.sha256(
    ("tez-slayd-session:" + settings.bot_token).encode("utf-8")
).hexdigest()
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SECURE=True,
    SESSION_COOKIE_SAMESITE="Lax",
    PERMANENT_SESSION_LIFETIME=timedelta(days=30),
)


def _shutdown_worker_loop(loop: asyncio.AbstractEventLoop, bot: Bot | None) -> None:
    """Cancel workers and close every loop resource, even if session cleanup fails."""
    try:
        pending = asyncio.all_tasks(loop)
        for task in pending:
            task.cancel()
        if pending:
            loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
    finally:
        try:
            if bot is not None:
                loop.run_until_complete(bot.session.close())
        except Exception:
            logger.exception("Telegram bot sessiyasini yopishda xato.")
        finally:
            try:
                loop.run_until_complete(loop.shutdown_asyncgens())
            except Exception:
                logger.exception("Async generatorlarni yopishda xato.")
            finally:
                try:
                    loop.run_until_complete(loop.shutdown_default_executor())
                except Exception:
                    logger.exception("SQLite executor vazifalarini tugatishda xato.")
                finally:
                    loop.close()


class TelegramWorker:
    """Run aiogram on a persistent asyncio event loop."""

    def __init__(self) -> None:
        self.loop: asyncio.AbstractEventLoop | None = None
        self.bot: Bot | None = None
        # Reuse the complete legacy dispatcher so all previous commands,
        # FSM steps, keyboards and admin callbacks remain available on webhook.
        self.dispatcher = legacy_dispatcher
        self.ready: Future[bool] = Future()
        self._drain_task: asyncio.Task[None] | None = None
        self._queue_poll_task: asyncio.Task[None] | None = None
        self._delivery_retry_task: asyncio.Task[None] | None = None

        self.thread = threading.Thread(
            target=self._serve,
            name="tez-slayd-telegram",
            daemon=True,
        )
        self.thread.start()

    def _serve(self) -> None:
        loop = asyncio.new_event_loop()
        self.loop = loop
        asyncio.set_event_loop(loop)

        try:
            loop.run_until_complete(self._startup())
            self.ready.set_result(True)
            logger.info("Telegram webhook worker ishga tushdi.")
            loop.run_forever()
        except BaseException as exc:
            logger.exception("Telegram worker ishga tushmadi.")
            if not self.ready.done():
                self.ready.set_exception(exc)
        finally:
            _shutdown_worker_loop(loop, self.bot)

    async def _startup(self) -> None:
        settings.validate()
        init_legacy_db()
        recover_interrupted_requests()
        _initialize_update_queue()
        _recover_interrupted_updates()
        await load_presentation_limit()

        if not PUBLIC_URL.startswith("https://"):
            raise RuntimeError("Webhook HTTPS manzili noto‘g‘ri.")

        self.bot = Bot(
            token=settings.bot_token,
            default=DefaultBotProperties(parse_mode=ParseMode.HTML),
        )

        await notify_recovered_requests(self.bot)
        await self.bot.delete_my_commands()
        await configure_bot_commands(self.bot)
        recovered_deliveries = await retry_pending_deliveries(self.bot)
        logger.info(
            "Webhook ishga tushishida %s ta kutayotgan taqdimot yetkazildi.",
            recovered_deliveries,
        )
        self._delivery_retry_task = asyncio.create_task(delivery_retry_loop(self.bot))

        await self.bot.set_webhook(
            url=PUBLIC_URL,
            secret_token=WEBHOOK_SECRET,
            allowed_updates=self.dispatcher.resolve_used_update_types(),
            drop_pending_updates=False,
            max_connections=20,
        )

        logger.info("Telegram webhook manzili sozlandi.")
        self._ensure_drain()
        self._queue_poll_task = asyncio.create_task(self._poll_pending_updates())

    def submit_update(self, payload: dict[str, Any]) -> None:
        if (
            self.loop is None
            or self.bot is None
            or not self.loop.is_running()
            or not self.thread.is_alive()
        ):
            raise RuntimeError("Telegram worker tayyor emas.")

        update = Update.model_validate(payload, context={"bot": self.bot})
        # Persist before returning HTTP 200: Telegram retries only if this fails.
        _enqueue_update(update.update_id, payload)
        self.loop.call_soon_threadsafe(self._ensure_drain)

    def _ensure_drain(self) -> None:
        if self._drain_task is None or self._drain_task.done():
            self._drain_task = asyncio.create_task(self._drain_updates())

    async def _poll_pending_updates(self) -> None:
        """Wake the durable queue worker for operator-requeued updates."""
        while True:
            self._ensure_drain()
            await asyncio.sleep(5)

    async def _drain_updates(self) -> None:
        while True:
            row = await asyncio.to_thread(_claim_next_update)
            if row is None:
                return
            try:
                update = Update.model_validate(row["payload"], context={"bot": self.bot})
                await self.dispatcher.feed_update(self.bot, update)
                await asyncio.to_thread(_mark_update_processed, row["update_id"])
            except asyncio.CancelledError:
                await asyncio.to_thread(
                    _release_update_claim,
                    row["update_id"],
                    "Worker to‘xtadi; update qayta navbatga qo‘yildi.",
                )
                raise
            except Exception as exc:
                logger.exception("Telegram update bajarilmadi: %s", row["update_id"])
                await asyncio.to_thread(_fail_update_attempt, row["update_id"], row["attempts"], str(exc))
                if row["attempts"] < WEBHOOK_MAX_ATTEMPTS:
                    await asyncio.sleep(min(2 ** row["attempts"], 30))


WEBHOOK_QUEUE_LIMIT = 1000
WEBHOOK_MAX_ATTEMPTS = 5


def _initialize_update_queue() -> None:
    with get_db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS webhook_updates (
                update_id INTEGER PRIMARY KEY,
                payload TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                attempts INTEGER NOT NULL DEFAULT 0,
                last_error TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                processed_at TEXT
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_webhook_updates_status_id ON webhook_updates(status, update_id)")


def _recover_interrupted_updates() -> int:
    with get_db() as conn:
        cursor = conn.execute("UPDATE webhook_updates SET status='pending', updated_at=CURRENT_TIMESTAMP WHERE status='processing'")
        conn.execute("DELETE FROM webhook_updates WHERE (status='processed' AND processed_at < datetime('now','-7 days')) OR (status='failed' AND updated_at < datetime('now','-30 days'))")
        return cursor.rowcount


def _enqueue_update(update_id: int, payload: dict[str, Any]) -> bool:
    encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        existing = conn.execute("SELECT status FROM webhook_updates WHERE update_id=?", (update_id,)).fetchone()
        if existing:
            return False
        pending = conn.execute("SELECT COUNT(*) FROM webhook_updates WHERE status IN ('pending','processing')").fetchone()[0]
        if pending >= WEBHOOK_QUEUE_LIMIT:
            raise OverflowError("Webhook navbati to‘lib qolgan.")
        conn.execute("INSERT INTO webhook_updates(update_id,payload) VALUES (?,?)", (update_id, encoded))
    return True


def _claim_next_update() -> dict[str, Any] | None:
    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT update_id,payload,attempts FROM webhook_updates WHERE status='pending' ORDER BY update_id LIMIT 1").fetchone()
        if row is None:
            return None
        attempts = int(row["attempts"]) + 1
        conn.execute("UPDATE webhook_updates SET status='processing', attempts=?, updated_at=CURRENT_TIMESTAMP WHERE update_id=?", (attempts, row["update_id"]))
        return {"update_id": row["update_id"], "payload": json.loads(row["payload"]), "attempts": attempts}


def _release_update_claim(update_id: int, reason: str) -> None:
    """Return an interrupted update to pending without losing its attempt count."""
    with get_db() as conn:
        conn.execute(
            "UPDATE webhook_updates SET status='pending', last_error=?, "
            "updated_at=CURRENT_TIMESTAMP WHERE update_id=? AND status='processing'",
            (reason[:1000], update_id),
        )


def _fail_update_attempt(update_id: int, attempts: int, error: str) -> None:
    status = "failed" if attempts >= WEBHOOK_MAX_ATTEMPTS else "pending"
    with get_db() as conn:
        conn.execute(
            "UPDATE webhook_updates SET status=?, last_error=?, updated_at=CURRENT_TIMESTAMP "
            "WHERE update_id=? AND status='processing'",
            (status, error[:1000], update_id),
        )


def _mark_update_processed(update_id: int) -> None:
    with get_db() as conn:
        conn.execute(
            "UPDATE webhook_updates SET status='processed', last_error=NULL, "
            "processed_at=CURRENT_TIMESTAMP, updated_at=CURRENT_TIMESTAMP "
            "WHERE update_id=? AND status='processing'",
            (update_id,),
        )


def _get_update_queue_counts() -> dict[str, int]:
    with get_db() as conn:
        rows = conn.execute("SELECT status,COUNT(*) AS amount FROM webhook_updates GROUP BY status").fetchall()
    counts = {"pending": 0, "processing": 0, "failed": 0}
    for row in rows:
        if row["status"] in counts:
            counts[row["status"]] = int(row["amount"])
    return counts


def _get_delivery_queue_counts() -> dict[str, int]:
    """Return durable user-delivery states without failing on legacy schemas."""
    counts = {"pending": 0, "sending": 0, "sent": 0, "failed": 0}
    with get_db() as conn:
        exists = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='presentation_requests'"
        ).fetchone()
        if not exists:
            return counts
        columns = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(presentation_requests)").fetchall()
        }
        if "delivery_status" not in columns:
            return counts
        rows = conn.execute(
            "SELECT delivery_status, COUNT(*) AS amount "
            "FROM presentation_requests GROUP BY delivery_status"
        ).fetchall()
    for row in rows:
        status = row["delivery_status"]
        if status in counts:
            counts[status] = int(row["amount"])
    return counts


worker: TelegramWorker | None = None
worker_error: str | None = None

try:
    worker = TelegramWorker()
except Exception as exc:
    worker_error = str(exc)
    logger.exception("Telegram worker yaratilmadi.")


@app.get("/api/design-catalog")
def design_catalog():
    """Return only real built-in themes and active administrator-uploaded PPTX templates."""
    themes = [
        {
            "code": code,
            "name": details[0],
            "description": f"{code.title()} uslubidagi alohida Maximalism dizayni",
            "colors": ["#" + details[1], "#" + details[2], "#" + details[3], "#" + details[4]],
        }
        for code, details in PPTX_THEMES.items()
    ]
    with get_db() as conn:
        rows = conn.execute(
            "SELECT id, name, description, preview_file_id "
            "FROM presentation_templates WHERE is_active=1 ORDER BY id DESC"
        ).fetchall()
    templates = [
        {
            "id": int(row["id"]),
            "name": row["name"],
            "description": row["description"] or "Administrator yuklagan PowerPoint shabloni",
            "preview_url": f"/api/design-catalog/templates/{int(row['id'])}/preview" if row["preview_file_id"] else None,
        }
        for row in rows
    ]
    return jsonify(themes=themes, templates=templates)


@app.get("/api/design-catalog/themes/<theme_code>/cover.svg")
def design_theme_cover_preview(theme_code: str):
    """Render a lightweight SVG thumbnail using the built-in PPTX cover layout."""
    from xml.sax.saxutils import escape

    details = PPTX_THEMES.get(theme_code)
    if not details:
        abort(404)
    _name, bg, fg, accent, panel, font = details
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="720" viewBox="0 0 1280 720">',
        f'<rect width="1280" height="720" fill="#{bg}"/>',
    ]
    # Keep decoration coordinates aligned with _decorate() in pptx_themes.py.
    parts.extend([
        f'<polygon points="980,0 1280,0 1280,290 1100,220" fill="#{panel}" stroke="#{fg}" stroke-width="8"/>',
        f'<circle cx="1120" cy="590" r="170" fill="#{accent}" stroke="#{fg}" stroke-width="8"/>',
        f'<polygon points="0,620 360,680 330,720 0,720" fill="#{panel}" stroke="#{fg}" stroke-width="7"/>',
        f'<rect x="62" y="42" width="350" height="42" fill="#{fg}"/>',
        f'<text x="78" y="70" fill="#{bg}" font-family="Arial,sans-serif" font-size="20" font-weight="900">TEZ SLAYD / MAXIMALISM</text>',
    ])
    safe_font = escape(font, {'"': '&quot;', "'": '&apos;'})
    parts.extend([
        f'<text x="94.4" y="259.2" fill="#{fg}" font-family="{safe_font},Arial,sans-serif" font-size="45.33" font-weight="700" dominant-baseline="middle">TAQDIMOT MAVZUSI</text>',
        f'<text x="98.4" y="420" fill="#{accent}" font-family="{safe_font},Arial,sans-serif" font-size="22.67" dominant-baseline="middle">ISM FAMILYA</text>',
        f'<text x="98.4" y="465.6" fill="#{fg}" font-family="{safe_font},Arial,sans-serif" font-size="18.67" dominant-baseline="middle">GURUH</text>',
        '</svg>',
    ])
    return send_file(BytesIO("".join(parts).encode("utf-8")), mimetype="image/svg+xml", max_age=3600)


@app.get("/api/design-catalog/themes/<theme_code>/slides/<int:slide_number>.svg")
def design_theme_slide_preview(theme_code: str, slide_number: int):
    """Render each sample slide with the same layout rules as the editable PPTX theme."""
    from xml.sax.saxutils import escape

    details = PPTX_THEMES.get(theme_code)
    if not details:
        abort(404)
    try:
        slide_count = int(request.args.get("count", "10"))
    except (TypeError, ValueError):
        abort(400)
    if not 10 <= slide_count <= 25 or not 1 <= slide_number <= slide_count:
        abort(404)

    _name, bg, fg, accent, panel, font = details
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="720" viewBox="0 0 1280 720">',
        f'<rect width="1280" height="720" fill="#{bg}"/>',
    ]
    parts.extend([
        f'<polygon points="980,0 1280,0 1280,290 1100,220" fill="#{panel}" stroke="#{fg}" stroke-width="8"/>',
        f'<circle cx="1120" cy="590" r="170" fill="#{accent}" stroke="#{fg}" stroke-width="8"/>',
        f'<polygon points="0,620 360,680 330,720 0,720" fill="#{panel}" stroke="#{fg}" stroke-width="7"/>',
        f'<rect x="62" y="42" width="350" height="42" fill="#{fg}"/>',
        f'<text x="78" y="70" fill="#{bg}" font-family="Arial,sans-serif" font-size="20" font-weight="900">TEZ SLAYD / MAXIMALISM</text>',
    ])

    safe_font = escape(font, {'"': '&quot;', "'": '&apos;'})
    def txt(value, x, y, size, color, bold=False, anchor="start", width=None):
        escaped = escape(value)
        weight = "700" if bold else "400"
        parts.append(
            f'<text x="{x}" y="{y}" fill="#{color}" font-family="{safe_font},Arial,sans-serif" '
            f'font-size="{size}" font-weight="{weight}" text-anchor="{anchor}" '
            f'dominant-baseline="middle">{escaped}</text>'
        )

    def text_lines(lines, x, y, gap, size, color=fg, limit=10):
        for index, line in enumerate(lines[:limit]):
            txt(line, x, y + index * gap, size, color)

    if slide_number == 1:
        txt("TAQDIMOT MAVZUSI", 94.4, 259.2, 45.33, fg, True)
        txt("ISM FAMILYA", 98.4, 420, 22.67, accent)
        txt("GURUH", 98.4, 465.6, 18.67, fg)
    elif slide_number == 2:
        txt("TAQDIMOT REJASI", 94.4, 103.2, 37.33, accent, True)
        text_lines([f"{i}. REJA BO‘LIMI {i}" for i in range(1, 6)], 105.6, 180, 86.4, 25.33)
    elif slide_number == 3:
        txt("KIRISH", 94.4, 103.2, 37.33, accent, True)
        text_lines(["Mavzuning dolzarbligi va ahamiyati", "Asosiy tushunchalar va maqsadlar", "Taqdimotning qisqacha mazmuni"], 99.2, 210, 44, 22.67)
    elif slide_number == slide_count - 2:
        txt("XULOSA", 94.4, 103.2, 37.33, accent, True)
        text_lines(["Asosiy natijalar va muhim fikrlar", "Mavzu bo‘yicha yakuniy xulosalar", "Amaliy tavsiyalar"], 99.2, 210, 52, 22.67)
    elif slide_number == slide_count - 1:
        txt("FOYDALANILGAN ADABIYOTLAR", 94.4, 100, 33.33, accent, True)
        text_lines(["1. Asosiy adabiyot va o‘quv qo‘llanmalar", "2. Ilmiy maqolalar va tadqiqotlar", "3. Elektron manbalar"], 104, 185, 44, 20)
    elif slide_number == slide_count:
        txt("E’tiboringiz uchun rahmat", 640, 302, 50.67, fg, True, "middle")
    else:
        content_count = slide_count - 6
        content_index = slide_number - 4
        plan = min(3, (content_index * 3 // content_count) + 1)
        txt(f"REJA {plan}. ASOSIY BO‘LIM", 94.4, 110, 36, accent, True)
        text_lines(["Mavzu bo‘yicha asosiy ma’lumotlar", "Muhim jihatlar va tahliliy fikrlar", "Misollar, dalillar va izohlar"], 99.2, 210, 55, 20)
        # Catalog preview mirrors the editable infographic panel added to native PPTX.
        parts.append(f'<rect x="690" y="150" width="510" height="430" rx="26" fill="#{panel}"/>')
        txt("MAVZUNING VIZUAL TAHLILI", 745, 205, 18, accent, True)
        for index, label in enumerate(("Asosiy g‘oya", "Tahlil va bog‘liqlik", "Amaliy natija")):
            y = 270 + index * 112
            parts.append(f'<circle cx="735" cy="{y}" r="25" fill="#{accent}"/>')
            txt(str(index + 1), 735, y, 20, "FFFFFF", True, "middle")
            parts.append(f'<rect x="780" y="{y - 34}" width="365" height="68" rx="15" fill="#{bg}" stroke="#{accent}" stroke-opacity=".55"/>')
            txt(label, 810, y, 20, fg, True)
            if index < 2:
                parts.append(f'<rect x="731" y="{y + 25}" width="8" height="62" rx="4" fill="#{accent}"/>')

    if slide_number not in (1, slide_count):
        txt(f"TEZ SLAYD  ·  {slide_number:02d}", 1208, 674, 10.67, accent, True, "end")
    parts.append('</svg>')
    return send_file(BytesIO("".join(parts).encode("utf-8")), mimetype="image/svg+xml", max_age=3600)


@app.get("/api/design-catalog/templates/<int:template_id>/preview")
def design_template_preview(template_id: int):
    """Proxy the actual preview photo stored in Telegram without exposing the bot token."""
    if worker is None or worker.bot is None or worker.loop is None or not worker.loop.is_running():
        abort(503)
    with get_db() as conn:
        row = conn.execute(
            "SELECT preview_file_id FROM presentation_templates WHERE id=? AND is_active=1",
            (template_id,),
        ).fetchone()
    if not row or not row["preview_file_id"]:
        abort(404)

    async def download():
        file = await worker.bot.get_file(row["preview_file_id"])
        stream = await worker.bot.download_file(file.file_path)
        return stream.read()

    try:
        future = asyncio.run_coroutine_threadsafe(download(), worker.loop)
        image_bytes = future.result(timeout=15)
    except Exception:
        logger.exception("Shablon preview rasmini olishda xato: %s", template_id)
        abort(502)
    return send_file(BytesIO(image_bytes), mimetype="image/jpeg", max_age=300)




# Online slide editor. Original archived PPTX files are immutable; every save is
# sent as a new Telegram document and recorded as a separate archive version.
EDITOR_MAX_DOWNLOAD_BYTES = 20 * 1024 * 1024


def _editor_owned_presentation(request_id: int, telegram_id: int):
    with get_db() as conn:
        return conn.execute(
            "SELECT r.id, r.telegram_id, r.topic, r.slide_count, a.telegram_file_id "
            "FROM presentation_requests r "
            "JOIN users u ON u.telegram_id=r.telegram_id "
            "JOIN archived_files a ON a.id=(SELECT a2.id FROM archived_files a2 "
            "WHERE a2.request_id=r.id AND a2.telegram_id=r.telegram_id "
            "AND a2.file_type IN ('presentation','presentation_edited') "
            "ORDER BY a2.id DESC LIMIT 1) "
            "WHERE r.id=? AND r.telegram_id=? AND r.status='completed' "
            "AND COALESCE(u.is_blocked,0)=0 LIMIT 1",
            (request_id, telegram_id),
        ).fetchone()


def _download_editor_source(file_id: str) -> bytes:
    if worker is None or worker.bot is None or worker.loop is None or not worker.loop.is_running():
        raise RuntimeError("Telegram fayl xizmati hozircha tayyor emas.")

    async def download():
        remote = await worker.bot.get_file(file_id)
        if remote.file_size and remote.file_size > EDITOR_MAX_DOWNLOAD_BYTES:
            raise SlideEditorError("Taqdimot 20 MB dan katta. Telegram yuklab olish cheklovi sabab muharrirda ochib bo‘lmaydi.")
        stream = await worker.bot.download_file(remote.file_path)
        content = stream.read(EDITOR_MAX_DOWNLOAD_BYTES + 1)
        if len(content) > EDITOR_MAX_DOWNLOAD_BYTES:
            raise SlideEditorError("Taqdimot 20 MB dan katta.")
        return content

    future = asyncio.run_coroutine_threadsafe(download(), worker.loop)
    return future.result(timeout=45)


@app.get("/miniapp/editor/<int:request_id>")
def mini_app_editor(request_id: int):
    return render_template("slide_editor.html", request_id=request_id)


@app.get("/api/editor/<int:request_id>")
def editor_load(request_id: int):
    user = _telegram_user()
    if not user:
        return jsonify(ok=False, error="Telegram tasdiqlash ma’lumoti yaroqsiz. Muharrirni bot ichidan oching."), 403
    row = _editor_owned_presentation(request_id, user["id"])
    if not row:
        return jsonify(ok=False, error="Taqdimot topilmadi yoki bu fayl sizga tegishli emas."), 404
    try:
        source = _download_editor_source(row["telegram_file_id"])
        deck = inspect_presentation(source)
    except SlideEditorError as exc:
        return jsonify(ok=False, error=str(exc)), 422
    except Exception:
        logger.exception("Muharrir uchun PPTX yuklab olinmadi: request_id=%s", request_id)
        return jsonify(ok=False, error="Taqdimotni yuklab bo‘lmadi. Keyinroq urinib ko‘ring."), 502
    return jsonify(
        ok=True,
        request_id=request_id,
        topic=row["topic"],
        original_slide_count=int(row["slide_count"]),
        deck=deck,
    )


@app.post("/api/editor/<int:request_id>/save")
def editor_save(request_id: int):
    user = _telegram_user()
    if not user:
        return jsonify(ok=False, error="Telegram tasdiqlash ma’lumoti yaroqsiz. Muharrirni bot ichidan oching."), 403
    row = _editor_owned_presentation(request_id, user["id"])
    if not row:
        return jsonify(ok=False, error="Taqdimot topilmadi yoki bu fayl sizga tegishli emas."), 404
    if worker is None or worker.bot is None or worker.loop is None or not worker.loop.is_running():
        return jsonify(ok=False, error="Telegram fayl xizmati hozircha tayyor emas."), 503

    if request.content_length is not None and request.content_length > 3 * 1024 * 1024:
        return jsonify(ok=False, error="Tahrirlash so‘rovi hajmi juda katta."), 413
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify(ok=False, error="Tahrirlash ma’lumotlari noto‘g‘ri."), 400
    try:
        source = _download_editor_source(row["telegram_file_id"])
        edited = apply_presentation_edits(source, payload)
    except SlideEditorError as exc:
        return jsonify(ok=False, error=str(exc)), 422
    except Exception:
        logger.exception("PPTX tahrirlashda xato: request_id=%s", request_id)
        return jsonify(ok=False, error="Taqdimotni tahrirlashda xatolik yuz berdi."), 422

    filename = f"TezSlayd_tahrirlangan_{request_id}.pptx"
    caption = f"✏️ Tahrirlangan taqdimot: {html.escape(row['topic'] or 'Tez Slayd')}"
    async def upload():
        from aiogram.types import BufferedInputFile
        return await worker.bot.send_document(
            chat_id=user["id"],
            document=BufferedInputFile(edited, filename=filename),
            caption=caption[:900],
        )

    try:
        future = asyncio.run_coroutine_threadsafe(upload(), worker.loop)
        sent = future.result(timeout=60)
        document = sent.document
        if document is None or not document.file_id:
            raise RuntimeError("Telegram yuklangan fayl identifikatorini qaytarmadi.")
        with get_db() as conn:
            conn.execute(
                "INSERT INTO archived_files(telegram_id,request_id,file_type,telegram_file_id,caption) "
                "VALUES (?,?,?,?,?)",
                (user["id"], request_id, "presentation_edited", document.file_id, caption),
            )
    except Exception:
        logger.exception("Tahrirlangan PPTX Telegramga yuborilmadi: request_id=%s", request_id)
        return jsonify(ok=False, error="Tahrirlangan faylni Telegramga yuborib bo‘lmadi. O‘zgarishlar asl faylga ta’sir qilmadi."), 502

    return jsonify(ok=True, message="Tahrirlangan fayl Telegram chatga yuborildi.", filename=filename)


@app.get("/miniapp")
def mini_app():
    """Serve the Telegram Mini App design gallery."""
    return render_template("preview.html")


@app.get("/")
@app.get("/health")
def health():
    if worker is None:
        return jsonify(status="error", detail="Worker yaratilmagan"), 503

    if not worker.thread.is_alive():
        return jsonify(status="error", detail="Worker ishlamayapti"), 503

    if not worker.ready.done():
        return jsonify(status="starting"), 503

    try:
        worker.ready.result()
    except Exception:
        logger.exception("Worker tayyor emas.")
        return jsonify(status="error", detail="Telegram worker ishga tushmadi"), 503

    queue = _get_update_queue_counts()
    delivery = _get_delivery_queue_counts()
    return jsonify(
        status="ok",
        service="Tez Slayd Telegram webhook",
        queue=queue,
        delivery=delivery,
    ), 200


@app.post("/telegram/webhook")
def telegram_webhook():
    if worker is None or not worker.thread.is_alive():
        return jsonify(ok=False, error="Worker mavjud emas yoki ishlamayapti"), 503

    try:
        worker.ready.result(timeout=20)
    except TimeoutError:
        return jsonify(ok=False, error="Worker ishga tushmoqda"), 503
    except Exception:
        logger.exception("Webhook worker tayyor emas.")
        return jsonify(ok=False, error="Worker xatosi"), 503

    supplied_secret = request.headers.get(
        "X-Telegram-Bot-Api-Secret-Token", ""
    )

    if not hmac.compare_digest(supplied_secret, WEBHOOK_SECRET):
        return jsonify(ok=False, error="Unauthorized"), 403

    payload = request.get_json(silent=True)

    if not isinstance(payload, dict):
        return jsonify(ok=False, error="Invalid JSON"), 400

    try:
        worker.submit_update(payload)
    except (TypeError, ValueError):
        return jsonify(ok=False, error="Invalid update"), 400
    except Exception:
        logger.exception("Update navbatga qo‘yilmadi.")
        return jsonify(ok=False, error="Update qabul qilinmadi"), 503

    return jsonify(ok=True), 200


# Mini App administrator API. Every endpoint validates Telegram's signed initData.
from functools import wraps
from urllib.parse import parse_qsl


def _telegram_admin_id() -> int | None:
    """Authenticate via a Telegram proof once, then use a signed, revocable browser session."""
    if not settings.bot_token:
        return None

    # The session cookie is signed by Flask and scoped to this browser. Re-check the
    # database role on every request so removing an admin revokes access immediately.
    try:
        cached_id = int(session.get("telegram_admin_id", 0))
    except (TypeError, ValueError):
        cached_id = 0
    if cached_id > 0:
        if is_admin(cached_id):
            session.permanent = True
            return cached_id
        session.pop("telegram_admin_id", None)

    raw = request.headers.get("X-Telegram-Init-Data", "")
    if raw:
        try:
            values = dict(parse_qsl(raw, keep_blank_values=True, strict_parsing=True))
            supplied_hash = values.pop("hash", "")
            auth_date = int(values.get("auth_date", "0"))
            now = int(__import__("time").time())
            if supplied_hash and auth_date <= now + 60 and now - auth_date <= 86400:
                check_string = "\n".join(f"{key}={value}" for key, value in sorted(values.items()))
                secret = hmac.new(b"WebAppData", settings.bot_token.encode("utf-8"), hashlib.sha256).digest()
                expected = hmac.new(secret, check_string.encode("utf-8"), hashlib.sha256).hexdigest()
                if hmac.compare_digest(expected, supplied_hash):
                    user = json.loads(values.get("user", "{}"))
                    user_id = int(user.get("id", 0))
                    if user_id > 0 and is_admin(user_id):
                        session["telegram_admin_id"] = user_id
                        session.permanent = True
                        return user_id
        except (ValueError, TypeError, KeyError, json.JSONDecodeError):
            pass

    token = request.headers.get("X-Telegram-Launch-Token", "")
    try:
        user_raw, issued_raw, supplied_signature = token.split(".", 2)
        user_id, issued_at = int(user_raw), int(issued_raw)
        now = int(__import__("time").time())
        if user_id <= 0 or issued_at > now + 60 or now - issued_at > 3600:
            return None
        message = f"{user_id}:{issued_at}"
        expected_signature = hmac.new(settings.bot_token.encode("utf-8"), message.encode("utf-8"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected_signature, supplied_signature) or not is_admin(user_id):
            return None
        session["telegram_admin_id"] = user_id
        session.permanent = True
        return user_id
    except (ValueError, TypeError):
        return None
def _telegram_user() -> dict | None:
    """Authenticate standard Telegram initData or a signed reply-keyboard launch token."""
    if not settings.bot_token:
        return None
    raw = request.headers.get("X-Telegram-Init-Data", "")
    if raw and settings.bot_token:
        try:
            values = dict(parse_qsl(raw, keep_blank_values=True, strict_parsing=True))
            supplied_hash = values.pop("hash", "")
            auth_date = int(values.get("auth_date", "0"))
            now = int(__import__("time").time())
            if supplied_hash and auth_date <= now + 60 and now - auth_date <= 3600:
                check_string = "\n".join(f"{key}={value}" for key, value in sorted(values.items()))
                secret = hmac.new(b"WebAppData", settings.bot_token.encode("utf-8"), hashlib.sha256).digest()
                expected = hmac.new(secret, check_string.encode("utf-8"), hashlib.sha256).hexdigest()
                if hmac.compare_digest(expected, supplied_hash):
                    user = json.loads(values.get("user", "{}"))
                    user_id = int(user.get("id", 0))
                    if user_id > 0:
                        return {"id": user_id, "username": user.get("username")}
        except (ValueError, TypeError, KeyError, json.JSONDecodeError):
            pass

    # Telegram intentionally leaves initData empty for reply-keyboard Mini Apps.
    token = request.headers.get("X-Telegram-Launch-Token", "")
    try:
        user_raw, issued_raw, supplied_signature = token.split(".", 2)
        user_id, issued_at = int(user_raw), int(issued_raw)
        now = int(__import__("time").time())
        if user_id <= 0 or issued_at > now + 60 or now - issued_at > 3600:
            return None
        message = f"{user_id}:{issued_at}"
        expected_signature = hmac.new(
            settings.bot_token.encode("utf-8"), message.encode("utf-8"), hashlib.sha256
        ).hexdigest()
        if not hmac.compare_digest(expected_signature, supplied_signature):
            return None
        return {"id": user_id, "username": None}
    except (ValueError, TypeError):
        return None

def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if _telegram_admin_id() is None:
            return jsonify(ok=False, error="Admin ruxsati yo‘q. Mini App’ni bot ichidan oching."), 403
        return view(*args, **kwargs)
    return wrapped


@app.get("/miniapp/admin")
def mini_app_admin():
    return render_template("admin.html")


@app.post("/api/payments/create-invoice")
def create_stars_invoice():
    user = _telegram_user()
    if not user:
        return jsonify(ok=False, error="Telegram tasdiqlash ma’lumoti yaroqsiz. Mini App’ni bot ichidan oching."), 403
    payload = request.get_json(silent=True) or {}
    raw_count = payload.get("slide_count")
    if isinstance(raw_count, bool) or not isinstance(raw_count, int):
        return jsonify(ok=False, error="Slaydlar soni butun son bo‘lishi kerak."), 400
    count = raw_count
    if not 10 <= count <= 25:
        return jsonify(ok=False, error="10 tadan 25 tagacha slayd tanlanadi."), 400
    kind = payload.get("design_type")
    if kind not in ("simple", "pptx"):
        return jsonify(ok=False, error="Dizayn turi noto‘g‘ri."), 400
    if kind == "simple":
        theme = payload.get("theme_code")
        if not isinstance(theme, str) or theme not in PPTX_THEMES:
            return jsonify(ok=False, error="Dizayn topilmadi."), 400
    else:
        try:
            template_id = int(payload.get("template_id"))
        except (TypeError, ValueError):
            return jsonify(ok=False, error="PowerPoint shabloni tanlanmagan."), 400
        with get_db() as conn:
            active = conn.execute("SELECT 1 FROM presentation_templates WHERE id=? AND is_active=1", (template_id,)).fetchone()
        if not active:
            return jsonify(ok=False, error="Tanlangan PowerPoint shabloni faol emas."), 400
    prices = {
        ("simple", 10): 15, ("simple", 15): 25, ("simple", 20): 35,
        ("pptx", 10): 20, ("pptx", 15): 30, ("pptx", 20): 40,
    }
    stars = prices[(kind, count)]
    import secrets
    payment_id = secrets.token_urlsafe(18)
    invoice_payload = "tezslayd:" + payment_id
    with get_db() as conn:
        conn.execute(
            "INSERT INTO star_payments(payment_id,telegram_id,amount,currency,status,invoice_payload) "
            "VALUES (?,?,?,'XTR','pending',?)",
            (payment_id, user["id"], stars, invoice_payload),
        )
    if worker is None or worker.bot is None or worker.loop is None or not worker.loop.is_running():
        with get_db() as conn:
            conn.execute("DELETE FROM star_payments WHERE payment_id=? AND status='pending'", (payment_id,))
        return jsonify(ok=False, error="Telegram to‘lov xizmati hozircha tayyor emas."), 503
    try:
        future = asyncio.run_coroutine_threadsafe(
            worker.bot.create_invoice_link(
                title=f"Tez Slayd · {count} slayd",
                description="Taqdimot yaratish xizmati uchun Telegram Stars to‘lovi.",
                payload=invoice_payload, provider_token="", currency="XTR",
                prices=[LabeledPrice(label=f"{count} ta slayd", amount=stars)],
            ),
            worker.loop,
        )
        invoice_url = future.result(timeout=20)
        return jsonify(ok=True, payment_id=payment_id, stars=stars, invoice_url=invoice_url)
    except Exception:
        logger.exception("Telegram Stars invoice yaratilmadi.")
        with get_db() as conn:
            conn.execute("DELETE FROM star_payments WHERE payment_id=? AND status='pending'", (payment_id,))
        return jsonify(ok=False, error="Telegram Stars hisobini yaratib bo‘lmadi. Keyinroq urinib ko‘ring."), 503


@app.get("/api/payments/status/<payment_id>")
def stars_payment_status(payment_id: str):
    user = _telegram_user()
    if not user:
        return jsonify(ok=False, error="Telegram tasdiqlash ma’lumoti yaroqsiz."), 403
    if not payment_id or len(payment_id) > 80:
        return jsonify(ok=False, error="To‘lov identifikatori noto‘g‘ri."), 400
    with get_db() as conn:
        row = conn.execute(
            "SELECT status, telegram_id FROM star_payments WHERE payment_id=?",
            (payment_id,),
        ).fetchone()
    if not row or int(row["telegram_id"]) != user["id"]:
        return jsonify(ok=False, error="To‘lov topilmadi."), 404
    return jsonify(ok=True, paid=row["status"] in ("paid", "used"), status=row["status"])


@app.get("/api/admin/me")
@admin_required
def admin_me():
    return jsonify(ok=True, admin=True)


@app.post("/api/admin/admins")
@admin_required
def admin_add_api():
    payload = request.get_json(silent=True) or {}
    raw_id = str(payload.get("telegram_id", "")).strip()
    if not raw_id.isdigit() or not (5 <= len(raw_id) <= 20):
        return jsonify(ok=False, error="Telegram ID noto‘g‘ri."), 400
    new_id = int(raw_id)
    if settings.admin_id and new_id == settings.admin_id:
        return jsonify(ok=False, error="Bu foydalanuvchi asosiy administrator."), 400
    with get_db() as conn:
        if not conn.execute("SELECT 1 FROM users WHERE telegram_id=?", (new_id,)).fetchone():
            return jsonify(ok=False, error="Foydalanuvchi avval botga /start yuborishi kerak."), 404
        cursor = conn.execute("INSERT OR IGNORE INTO admins(telegram_id, added_by) VALUES (?,?)", (new_id, _telegram_admin_id()))
    if cursor.rowcount and worker and worker.bot and worker.loop and worker.loop.is_running():
        asyncio.run_coroutine_threadsafe(
            worker.bot.send_message(new_id, "🎉 Sizga Tez Slayd administrator huquqi berildi. /admin orqali panelni oching."),
            worker.loop,
        )
    return jsonify(ok=True, message="Administrator qo‘shildi." if cursor.rowcount else "Bu foydalanuvchi allaqachon admin.")


@app.get("/api/admin/overview")
@admin_required
def admin_overview():
    with get_db() as conn:
        users = int(conn.execute("SELECT COUNT(*) FROM users").fetchone()[0])
        total = int(conn.execute("SELECT COUNT(*) FROM presentation_requests").fetchone()[0])
        today = int(conn.execute(
            "SELECT COUNT(*) FROM presentation_requests WHERE date(created_at)=date('now')"
        ).fetchone()[0])
        archived = int(conn.execute("SELECT COUNT(*) FROM archived_files").fetchone()[0])
        statuses = {row["status"]: int(row["amount"]) for row in conn.execute(
            "SELECT status, COUNT(*) AS amount FROM presentation_requests GROUP BY status"
        ).fetchall()}
        average = conn.execute(
            "SELECT AVG(duration_seconds) FROM presentation_requests "
            "WHERE status='completed' AND duration_seconds IS NOT NULL"
        ).fetchone()[0]
        templates = int(conn.execute(
            "SELECT COUNT(*) FROM presentation_templates WHERE is_active=1"
        ).fetchone()[0])
        failed_latest = conn.execute(
            "SELECT id, topic, error_message, created_at FROM presentation_requests "
            "WHERE status='failed' ORDER BY id DESC LIMIT 1"
        ).fetchone()
    try:
        with get_db() as conn:
            setting = get_setting(conn, "presentation_concurrency")
        concurrency = int(setting) if setting else DEFAULT_PRESENTATION_CONCURRENCY
    except Exception:
        concurrency = DEFAULT_PRESENTATION_CONCURRENCY
    return jsonify(
        users=users, requests=total, today=today, archived=archived,
        statuses=statuses, average_seconds=round(float(average), 1) if average is not None else None,
        active_templates=templates, concurrency=concurrency,
        running=PRESENTATION_LIMITER.active, waiting=PRESENTATION_LIMITER.waiting,
        limit=PRESENTATION_LIMITER.limit, webhook=_get_update_queue_counts(),
        delivery=_get_delivery_queue_counts(),
        latest_failure=dict(failed_latest) if failed_latest else None,
    )


@app.get("/api/admin/orders")
@admin_required
def admin_orders_api():
    try:
        page = max(0, min(int(request.args.get("page", "0")), 100000))
    except ValueError:
        return jsonify(ok=False, error="Sahifa noto‘g‘ri"), 400
    with get_db() as conn:
        rows = conn.execute(
            "SELECT id, telegram_id, username, slide_count, template_name, topic, status, "
            "created_at, duration_seconds, error_message, delivery_status "
            "FROM presentation_requests ORDER BY id DESC LIMIT 11 OFFSET ?",
            (page * 10,),
        ).fetchall()
    return jsonify(page=page, has_next=len(rows) > 10, items=[dict(row) for row in rows[:10]])


@app.get("/api/admin/users")
@admin_required
def admin_users_api():
    try:
        page = max(0, min(int(request.args.get("page", "0")), 100000))
    except ValueError:
        return jsonify(ok=False, error="Sahifa noto‘g‘ri"), 400
    with get_db() as conn:
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(users)").fetchall()}
        name_expr = "full_name" if "full_name" in columns else (
            "TRIM(COALESCE(first_name,'') || ' ' || COALESCE(last_name,''))"
            if {"first_name", "last_name"}.issubset(columns) else "''"
        )
        first_expr = "first_seen_at" if "first_seen_at" in columns else (
            "created_at" if "created_at" in columns else "NULL"
        )
        last_expr = "last_seen_at" if "last_seen_at" in columns else first_expr
        count_expr = "presentations_count" if "presentations_count" in columns else "0"
        rows = conn.execute(
            f"SELECT telegram_id, username, {name_expr} AS full_name, "
            f"{first_expr} AS first_seen_at, {last_expr} AS last_seen_at, "
            f"{count_expr} AS presentations_count FROM users "
            f"ORDER BY last_seen_at DESC LIMIT 11 OFFSET ?",
            (page * 10,),
        ).fetchall()
    return jsonify(page=page, has_next=len(rows) > 10, items=[dict(row) for row in rows[:10]])




def _ensure_miniapp_schema() -> None:
    """Additive persistence for the Hozirgi dizayn Mini App account and subscription UI."""
    with get_db() as conn:
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(users)").fetchall()}
        for name, definition in {
            "miniapp_id": "INTEGER",
            "balance_uzs": "INTEGER NOT NULL DEFAULT 0",
            "is_blocked": "INTEGER NOT NULL DEFAULT 0",
            "phone": "TEXT",
        }.items():
            if name not in columns:
                conn.execute(f"ALTER TABLE users ADD COLUMN {name} {definition}")
        conn.execute("UPDATE users SET miniapp_id=rowid WHERE miniapp_id IS NULL")
        conn.executescript("""
            CREATE UNIQUE INDEX IF NOT EXISTS idx_users_miniapp_id ON users(miniapp_id);
            CREATE TABLE IF NOT EXISTS miniapp_settings (
                key TEXT PRIMARY KEY, value TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS miniapp_subscription_plans (
                id TEXT PRIMARY KEY, name TEXT NOT NULL,
                presentations INTEGER NOT NULL, max_slides INTEGER NOT NULL,
                price INTEGER NOT NULL, discount INTEGER NOT NULL DEFAULT 0,
                is_active INTEGER NOT NULL DEFAULT 1
            );
            CREATE TABLE IF NOT EXISTS miniapp_subscriptions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                telegram_id INTEGER NOT NULL UNIQUE,
                plan_id TEXT NOT NULL, started_at TEXT NOT NULL,
                expires_at TEXT NOT NULL, presentation_limit INTEGER NOT NULL,
                used_count INTEGER NOT NULL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'active'
            );
        """)
        conn.execute("UPDATE miniapp_subscriptions SET status='expired' WHERE status='active' AND expires_at<date('now')")
        defaults = {
            "base_slides": "10", "base_price": "4000",
            "increment_price": "500", "max_slides": "25",
        }
        for key, value in defaults.items():
            conn.execute("INSERT OR IGNORE INTO miniapp_settings(key,value) VALUES (?,?)", (key, value))
        plans = [
            ("standard", "Standart", 10, 25, 35000, 10),
            ("pro", "Pro", 30, 25, 75000, 20),
            ("max", "Maksimal", 100, 25, 150000, 30),
        ]
        for plan in plans:
            conn.execute(
                "INSERT OR IGNORE INTO miniapp_subscription_plans"
                "(id,name,presentations,max_slides,price,discount) VALUES (?,?,?,?,?,?)",
                plan,
            )


def _miniapp_user_row(user_id: int):
    _ensure_miniapp_schema()
    with get_db() as conn:
        return conn.execute(
            "SELECT miniapp_id,telegram_id,username,full_name,balance_uzs,is_blocked,phone,"
            "first_seen_at FROM users WHERE telegram_id=?", (user_id,)
        ).fetchone()


@app.get("/api/miniapp/bootstrap")
def miniapp_bootstrap():
    user = _telegram_user()
    if not user:
        return jsonify(ok=False, error="Telegram tasdiqlash ma’lumoti yaroqsiz. Mini App’ni bot ichidan oching."), 403
    row = _miniapp_user_row(user["id"])
    if not row:
        return jsonify(ok=False, error="Foydalanuvchi topilmadi. Avval botga /start yuboring."), 404
    if bool(row["is_blocked"]):
        return jsonify(ok=False, error="Hisobingiz administrator tomonidan vaqtincha bloklangan."), 403
    with get_db() as conn:
        settings_rows = {r["key"]: r["value"] for r in conn.execute("SELECT key,value FROM miniapp_settings")}
        plans = [dict(r) for r in conn.execute(
            "SELECT id,name,presentations,max_slides,price,discount FROM miniapp_subscription_plans "
            "WHERE is_active=1 ORDER BY CASE id WHEN 'standard' THEN 1 WHEN 'pro' THEN 2 ELSE 3 END"
        )]
        subscription = conn.execute(
            "SELECT s.*,p.name AS plan_name,p.discount,p.max_slides AS max_slides FROM miniapp_subscriptions s "
            "JOIN miniapp_subscription_plans p ON p.id=s.plan_id "
            "WHERE s.telegram_id=? AND s.status='active' AND s.expires_at>=date('now')",
            (user["id"],)
        ).fetchone()
    return jsonify(
        ok=True,
        user={
            "id": row["miniapp_id"], "telegram_id": row["telegram_id"],
            "name": row["full_name"] or "", "username": row["username"] or "",
            "phone": row["phone"] or "", "balance": int(row["balance_uzs"] or 0),
            "blocked": bool(row["is_blocked"]), "joined": row["first_seen_at"] or "",
        },
        pricing={
            "baseSlides": int(settings_rows.get("base_slides", 10)),
            "basePrice": int(settings_rows.get("base_price", 4000)),
            "increment": int(settings_rows.get("increment_price", 500)),
            "maxSlides": int(settings_rows.get("max_slides", 25)),
        },
        plans=plans,
        subscription=dict(subscription) if subscription else None,
    )


@app.get("/api/admin/miniapp/overview")
@admin_required
def miniapp_admin_overview():
    _ensure_miniapp_schema()
    with get_db() as conn:
        users = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        month_users = conn.execute("SELECT COUNT(*) FROM users WHERE date(first_seen_at)>=date('now','start of month')").fetchone()[0]
        today_slides = conn.execute("SELECT COALESCE(SUM(slide_count),0) FROM presentation_requests WHERE date(created_at)=date('now')").fetchone()[0]
        today_revenue = conn.execute("SELECT COALESCE(SUM(amount),0) FROM manual_payments WHERE status='approved' AND date(reviewed_at)=date('now')").fetchone()[0]
        active_subs = conn.execute("SELECT COUNT(*) FROM miniapp_subscriptions WHERE status='active' AND expires_at>=date('now')").fetchone()[0]
    return jsonify(ok=True, todaySlides=int(today_slides), todayRevenue=int(today_revenue),
                   monthlyUsers=int(month_users), activeSubs=int(active_subs), totalUsers=int(users))


@app.get("/api/admin/miniapp/pricing")
@admin_required
def miniapp_admin_get_pricing():
    _ensure_miniapp_schema()
    with get_db() as conn:
        settings_rows = {r["key"]: r["value"] for r in conn.execute("SELECT key,value FROM miniapp_settings")}
        plans = [dict(r) for r in conn.execute(
            "SELECT id,name,presentations,max_slides,price,discount FROM miniapp_subscription_plans ORDER BY id"
        )]
    return jsonify(ok=True, pricing={
        "baseSlides": int(settings_rows["base_slides"]), "basePrice": int(settings_rows["base_price"]),
        "increment": int(settings_rows["increment_price"]), "maxSlides": int(settings_rows["max_slides"]),
    }, plans=plans)


@app.post("/api/admin/miniapp/pricing")
@admin_required
def miniapp_admin_save_pricing():
    _ensure_miniapp_schema()
    payload = request.get_json(silent=True) or {}
    try:
        values = {
            "base_slides": int(payload.get("baseSlides", 10)),
            "base_price": int(payload.get("basePrice")),
            "increment_price": int(payload.get("increment")),
            "max_slides": int(payload.get("maxSlides", 25)),
        }
    except (TypeError, ValueError):
        return jsonify(ok=False, error="Narx qiymatlari noto‘g‘ri."), 400
    if not (1 <= values["base_slides"] <= values["max_slides"] <= 25
            and values["base_price"] >= 0 and values["increment_price"] >= 0):
        return jsonify(ok=False, error="Narx yoki slayd chegarasi noto‘g‘ri."), 400
    with get_db() as conn:
        for key, value in values.items():
            conn.execute("INSERT INTO miniapp_settings(key,value) VALUES (?,?) "
                         "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, str(value)))
    return jsonify(ok=True, pricing={
        "baseSlides": values["base_slides"], "basePrice": values["base_price"],
        "increment": values["increment_price"], "maxSlides": values["max_slides"],
    })


@app.post("/api/admin/miniapp/plans")
@admin_required
def miniapp_admin_save_plans():
    _ensure_miniapp_schema()
    payload = request.get_json(silent=True) or {}
    plans = payload.get("plans")
    if not isinstance(plans, list) or len(plans) != 3:
        return jsonify(ok=False, error="Uchta tarif ma’lumoti yuborilishi kerak."), 400
    allowed = {"standard", "pro", "max"}
    with get_db() as conn:
        for item in plans:
            if not isinstance(item, dict) or item.get("id") not in allowed:
                return jsonify(ok=False, error="Tarif identifikatori noto‘g‘ri."), 400
            try:
                presentations = int(item["presentations"])
                max_slides = int(item["maxSlides"])
                price = int(item["price"])
                discount = int(item["discount"])
            except (KeyError, TypeError, ValueError):
                return jsonify(ok=False, error="Tarif qiymatlari noto‘g‘ri."), 400
            if not (1 <= presentations <= 10000 and 1 <= max_slides <= 25 and price >= 0 and 0 <= discount <= 100):
                return jsonify(ok=False, error="Tarif qiymatlari ruxsat etilgan chegaradan tashqarida."), 400
            conn.execute(
                "UPDATE miniapp_subscription_plans SET presentations=?,max_slides=?,price=?,discount=? WHERE id=?",
                (presentations, max_slides, price, discount, item["id"]),
            )
    return jsonify(ok=True)


@app.get("/api/admin/miniapp/users")
@admin_required
def miniapp_admin_users():
    _ensure_miniapp_schema()
    query = request.args.get("q", "").strip()
    with get_db() as conn:
        rows = conn.execute(
            "SELECT u.miniapp_id AS id,u.telegram_id,u.username,u.full_name AS name,u.phone,"
            "u.first_seen_at AS joined,u.balance_uzs AS balance,u.is_blocked AS blocked,"
            "s.plan_id,s.started_at,s.expires_at,s.presentation_limit,s.used_count "
            "FROM users u LEFT JOIN miniapp_subscriptions s ON s.telegram_id=u.telegram_id "
            "WHERE (?='' OR CAST(u.miniapp_id AS TEXT) LIKE ? OR CAST(u.telegram_id AS TEXT) LIKE ? "
            "OR COALESCE(u.full_name,'') LIKE ? OR COALESCE(u.username,'') LIKE ?) "
            "ORDER BY u.last_seen_at DESC LIMIT 200",
            (query, f"%{query}%", f"%{query}%", f"%{query}%", f"%{query}%"),
        ).fetchall()
    items = []
    for row in rows:
        item = dict(row)
        item["blocked"] = bool(item["blocked"])
        item["subscription"] = None
        if item["plan_id"]:
            item["subscription"] = {
                "planId": item["plan_id"], "startedAt": item["started_at"],
                "expiresAt": item["expires_at"], "limit": item["presentation_limit"],
                "used": item["used_count"],
            }
        items.append(item)
    return jsonify(ok=True, items=items, count=len(items))


@app.post("/api/admin/miniapp/users/<int:user_id>/balance")
@admin_required
def miniapp_admin_user_balance(user_id: int):
    _ensure_miniapp_schema()
    payload = request.get_json(silent=True) or {}
    try:
        amount = int(payload.get("amount"))
        direction = payload.get("direction")
    except (TypeError, ValueError):
        return jsonify(ok=False, error="Summa noto‘g‘ri."), 400
    if amount <= 0 or direction not in ("add", "subtract"):
        return jsonify(ok=False, error="Amal yoki summa noto‘g‘ri."), 400
    with get_db() as conn:
        row = conn.execute("SELECT telegram_id,balance_uzs FROM users WHERE miniapp_id=?", (user_id,)).fetchone()
        if not row:
            return jsonify(ok=False, error="Foydalanuvchi topilmadi."), 404
        current = int(row["balance_uzs"] or 0)
        if direction == "subtract" and amount > current:
            return jsonify(ok=False, error="Ayiriladigan summa balansdan katta."), 400
        new_balance = current + amount if direction == "add" else current - amount
        conn.execute("UPDATE users SET balance_uzs=? WHERE telegram_id=?", (new_balance, row["telegram_id"]))
    return jsonify(ok=True, balance=new_balance)


@app.post("/api/admin/miniapp/users/<int:user_id>/block")
@admin_required
def miniapp_admin_user_block(user_id: int):
    _ensure_miniapp_schema()
    payload = request.get_json(silent=True) or {}
    blocked = payload.get("blocked")
    if not isinstance(blocked, bool):
        return jsonify(ok=False, error="Bloklash holati noto‘g‘ri."), 400
    with get_db() as conn:
        cursor = conn.execute("UPDATE users SET is_blocked=? WHERE miniapp_id=?", (int(blocked), user_id))
        if cursor.rowcount != 1:
            return jsonify(ok=False, error="Foydalanuvchi topilmadi."), 404
    return jsonify(ok=True, blocked=blocked)


@app.post("/api/admin/miniapp/users/<int:user_id>/subscription")
@admin_required
def miniapp_admin_user_subscription(user_id: int):
    _ensure_miniapp_schema()
    payload = request.get_json(silent=True) or {}
    plan_id = payload.get("planId")
    with get_db() as conn:
        user = conn.execute("SELECT telegram_id FROM users WHERE miniapp_id=?", (user_id,)).fetchone()
        if not user:
            return jsonify(ok=False, error="Foydalanuvchi topilmadi."), 404
        if not plan_id:
            conn.execute("DELETE FROM miniapp_subscriptions WHERE telegram_id=?", (user["telegram_id"],))
            return jsonify(ok=True, subscription=None)
        plan = conn.execute("SELECT * FROM miniapp_subscription_plans WHERE id=? AND is_active=1", (plan_id,)).fetchone()
        if not plan:
            return jsonify(ok=False, error="Tarif topilmadi."), 404
        conn.execute(
            "INSERT INTO miniapp_subscriptions(telegram_id,plan_id,started_at,expires_at,presentation_limit,used_count,status) "
            "VALUES (?,?,date('now'),date('now','+30 days'),?,0,'active') "
            "ON CONFLICT(telegram_id) DO UPDATE SET plan_id=excluded.plan_id,started_at=excluded.started_at,"
            "expires_at=excluded.expires_at,presentation_limit=excluded.presentation_limit,used_count=0,status='active'",
            (user["telegram_id"], plan_id, plan["presentations"]),
        )
    return jsonify(ok=True, subscription={"planId": plan_id, "limit": plan["presentations"], "used": 0})


@app.get("/api/admin/templates")
@admin_required
def admin_templates_api():
    with get_db() as conn:
        rows = conn.execute(
            "SELECT id, name, description, is_active, created_at "
            "FROM presentation_templates ORDER BY id DESC"
        ).fetchall()
    return jsonify(items=[dict(row) for row in rows])


@app.get("/api/admin/template-uploads")
@admin_required
def admin_template_uploads_api():
    """Show recent PPTX/POTX processing jobs without exposing Telegram file identifiers."""
    with get_db() as conn:
        rows = conn.execute(
            "SELECT j.file_unique_id, j.telegram_id, j.status, j.stage, j.progress, j.template_id, j.error_message, "
            "j.created_at, j.updated_at, u.username, "
            "COALESCE(u.full_name, '') AS full_name "
            "FROM template_upload_jobs j LEFT JOIN users u ON u.telegram_id=j.telegram_id "
            "ORDER BY CASE WHEN j.status='processing' THEN 0 ELSE 1 END, j.updated_at DESC "
            "LIMIT 20"
        ).fetchall()
    return jsonify(items=[dict(row) for row in rows])


@app.post("/api/admin/capacity")
@admin_required
def admin_capacity_api():
    payload = request.get_json(silent=True) or {}
    try:
        value = int(payload.get("limit"))
    except (TypeError, ValueError):
        return jsonify(ok=False, error="Limit noto‘g‘ri"), 400
    if value not in (1, 2, 3, 5, 10):
        return jsonify(ok=False, error="Faqat 1, 2, 3, 5 yoki 10 mumkin"), 400
    with get_db() as conn:
        set_setting(conn, "presentation_concurrency", str(value))
    future = asyncio.run_coroutine_threadsafe(PRESENTATION_LIMITER.set_limit(value), worker.loop)
    try:
        future.result(timeout=5)
    except Exception:
        logger.exception("Mini App orqali parallel limitni yangilashda xato")
        return jsonify(ok=False, error="Limit saqlandi, ammo workerga qo‘llashda xato"), 503
    return jsonify(ok=True, limit=value)


@app.post("/api/admin/webhook/retry")
@admin_required
def admin_webhook_retry_api():
    retried = retry_failed_webhook_updates(limit=100)
    return jsonify(ok=True, retried=retried)


@app.post("/api/admin/delivery/retry")
@admin_required
def admin_delivery_retry_api():
    if worker is None or worker.bot is None or worker.loop is None or not worker.loop.is_running():
        return jsonify(ok=False, error="Telegram worker tayyor emas"), 503
    # Include terminal delivery failures; previously this endpoint retried only
    # pending rows, leaving failed deliveries permanently stuck until manual DB work.
    requeued = requeue_failed_deliveries(limit=100)
    future = asyncio.run_coroutine_threadsafe(
        retry_pending_deliveries(worker.bot, limit=100), worker.loop
    )
    try:
        delivered = future.result(timeout=30)
    except Exception:
        logger.exception("Mini App orqali fayllarni qayta yuborishda xato")
        return jsonify(ok=False, error="Qayta yuborish bajarilmadi", requeued=requeued), 503
    return jsonify(ok=True, requeued=requeued, delivered=delivered)




@app.post("/api/admin/template-uploads/<file_unique_id>/cancel")
@admin_required
def admin_cancel_template_upload_api(file_unique_id: str):
    """Cancel an active template upload without deleting saved templates or rows."""
    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute(
            "SELECT status FROM template_upload_jobs WHERE file_unique_id=?", (file_unique_id,)
        ).fetchone()
        if not row:
            return jsonify(ok=False, error="Yuklash jarayoni topilmadi"), 404
        if row["status"] != "processing":
            return jsonify(ok=False, error="Bu jarayon faol emas"), 409
        conn.execute(
            "UPDATE template_upload_jobs SET status='cancelled', "
            "stage='Administrator tomonidan bekor qilindi', "
            "error_message='Administrator tomonidan bekor qilindi', "
            "updated_at=CURRENT_TIMESTAMP WHERE file_unique_id=? AND status='processing'",
            (file_unique_id,),
        )
    task = __import__("bot").TEMPLATE_UPLOAD_TASKS_BY_FILE.get(file_unique_id)
    if task is not None and worker is not None and worker.loop is not None and worker.loop.is_running():
        worker.loop.call_soon_threadsafe(task.cancel)
    return jsonify(ok=True, status="cancelled")

@app.post("/api/admin/templates/<int:template_id>/toggle")
@admin_required
def admin_template_toggle_api(template_id: int):
    with get_db() as conn:
        row = conn.execute(
            "SELECT is_active FROM presentation_templates WHERE id=?", (template_id,)
        ).fetchone()
        if not row:
            return jsonify(ok=False, error="Shablon topilmadi"), 404
        new_value = 0 if row["is_active"] else 1
        conn.execute(
            "UPDATE presentation_templates SET is_active=? WHERE id=?", (new_value, template_id)
        )
    return jsonify(ok=True, is_active=bool(new_value))
