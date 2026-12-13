"""Production WSGI webhook adapter for Tez Slayd.

Alwaysdata site type: Python WSGI
Application path: /home/tezkorslayd/Tezkor-Slayd/wsgi.py
Callable: application
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import os
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import MenuButtonWebApp, Update, WebAppInfo
from flask import Flask, jsonify, request

import main_bot
from src.jobs import queue as generation_queue

log = logging.getLogger("tez-slayd.webhook")


def _safe_generation_error(exc: Exception) -> str:
    """Return bounded exception detail for actionable generation diagnostics."""
    name = type(exc).__name__
    if not name.isidentifier():
        name = "GenerationError"
    return f"{name}: {exc}"[:500]

WEBHOOK_PATH = "/telegram/webhook"
WEBHOOK_URL = os.getenv(
    "WEBHOOK_URL",
    "https://tezkorslayd.alwaysdata.net" + WEBHOOK_PATH,
).strip()


def _resolve_webhook_secret() -> str:
    """Prefer an independent, rotatable WEBHOOK_SECRET from .env.

    Falls back to a value deterministically derived from BOT_TOKEN only for
    backward compatibility with deployments that have not set WEBHOOK_SECRET
    yet. The fallback cannot be rotated without also rotating BOT_TOKEN, so a
    warning is logged to make the gap visible in production logs instead of
    passing silently.
    """
    configured = main_bot.settings.webhook_secret
    if configured:
        return configured
    log.warning(
        "WEBHOOK_SECRET .env da sozlanmagan; BOT_TOKEN'dan hosil qilingan "
        "zaxira qiymat ishlatilmoqda. Bu qiymat BOT_TOKEN'ni almashtirmasdan "
        "rotatsiya qilinmaydi — iloji boricha tezroq mustaqil WEBHOOK_SECRET qo'ying."
    )
    return hashlib.sha256(
        ("tez-slayd-webhook-v1:" + main_bot.settings.bot_token).encode("utf-8")
    ).hexdigest()


# Never exposed in logs.
WEBHOOK_SECRET = _resolve_webhook_secret()

app = Flask(__name__)
_runtime_lock = threading.Lock()
_runtime_ready = threading.Event()
_runtime_error: str | None = None
_runtime_pid: int | None = None
_loop: asyncio.AbstractEventLoop | None = None
_bot: Bot | None = None
_dispatcher: Dispatcher | None = None


def _database_path() -> Path:
    return main_bot.settings.resolved_database_path()


@contextmanager
def _queue_connection():
    connection = sqlite3.connect(_database_path(), timeout=20)
    connection.row_factory = sqlite3.Row
    try:
        connection.execute("PRAGMA journal_mode=WAL")
        with connection:
            yield connection
    finally:
        connection.close()


def _init_webhook_queue() -> None:
    """Create the queue and safely migrate the earlier queue schema if present.

    The legacy table is retained as webhook_updates_legacy so no stored updates
    or legacy timestamps are discarded during the migration.
    """
    with _queue_connection() as connection:
        connection.execute("BEGIN IMMEDIATE")
        table = connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='webhook_updates'"
        ).fetchone()

        if table is None:
            connection.execute(
                """
                CREATE TABLE webhook_updates (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    update_id INTEGER NOT NULL UNIQUE,
                    payload TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    attempts INTEGER NOT NULL DEFAULT 0,
                    last_error TEXT,
                    received_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    processed_at TEXT
                )
                """
            )
        else:
            columns = {
                row["name"]
                for row in connection.execute("PRAGMA table_info(webhook_updates)")
            }
            if "id" not in columns:
                legacy = connection.execute(
                    "SELECT name FROM sqlite_master "
                    "WHERE type='table' AND name='webhook_updates_legacy'"
                ).fetchone()
                if legacy is not None:
                    raise RuntimeError(
                        "Legacy webhook queue backup already exists; refusing an unsafe migration."
                    )
                required = {"update_id", "payload"}
                if not required.issubset(columns):
                    raise RuntimeError(
                        "Unrecognized webhook_updates schema; refusing to modify existing data."
                    )

                connection.execute(
                    "ALTER TABLE webhook_updates RENAME TO webhook_updates_legacy"
                )
                connection.execute(
                    """
                    CREATE TABLE webhook_updates (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        update_id INTEGER NOT NULL UNIQUE,
                        payload TEXT NOT NULL,
                        status TEXT NOT NULL DEFAULT 'pending',
                        attempts INTEGER NOT NULL DEFAULT 0,
                        last_error TEXT,
                        received_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                        processed_at TEXT
                    )
                    """
                )
                status_expr = "status" if "status" in columns else "'pending'"
                attempts_expr = "attempts" if "attempts" in columns else "0"
                error_expr = "last_error" if "last_error" in columns else "NULL"
                received_expr = (
                    "created_at" if "created_at" in columns
                    else "received_at" if "received_at" in columns
                    else "CURRENT_TIMESTAMP"
                )
                processed_expr = "processed_at" if "processed_at" in columns else "NULL"
                connection.execute(
                    f"""
                    INSERT INTO webhook_updates
                        (id, update_id, payload, status, attempts, last_error,
                         received_at, processed_at)
                    SELECT rowid, update_id, payload, {status_expr}, {attempts_expr},
                           {error_expr}, {received_expr}, {processed_expr}
                    FROM webhook_updates_legacy
                    """
                )

        # Use a new index name so an index retained by the legacy backup cannot
        # prevent the active queue from receiving its own index.
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_webhook_updates_status_id_v2 "
            "ON webhook_updates(status, id)"
        )
        # Recover updates interrupted by a process restart.
        connection.execute(
            "UPDATE webhook_updates SET status='pending' WHERE status='processing'"
        )


def _enqueue_update(update_id: int, payload: dict[str, Any]) -> None:
    serialized = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    with _queue_connection() as connection:
        connection.execute(
            """
            INSERT OR IGNORE INTO webhook_updates(update_id, payload, status)
            VALUES (?, ?, 'pending')
            """,
            (update_id, serialized),
        )


def _next_pending_update() -> sqlite3.Row | None:
    with _queue_connection() as connection:
        row = connection.execute(
            """
            SELECT id, update_id, payload, attempts
            FROM webhook_updates
            WHERE status='pending'
            ORDER BY id
            LIMIT 1
            """
        ).fetchone()
        if row is not None:
            connection.execute(
                "UPDATE webhook_updates SET status='processing' WHERE id=?",
                (row["id"],),
            )
        return row


def _mark_processed(row_id: int) -> None:
    with _queue_connection() as connection:
        connection.execute(
            """
            UPDATE webhook_updates
            SET status='processed', processed_at=CURRENT_TIMESTAMP, last_error=NULL
            WHERE id=?
            """,
            (row_id,),
        )


def _mark_failed(row_id: int, attempts: int, error: Exception) -> None:
    # Keep the payload for retry and diagnostics; do not log tokens or payload contents.
    with _queue_connection() as connection:
        next_attempt = attempts + 1
        next_status = "failed" if next_attempt >= 10 else "pending"
        connection.execute(
            """
            UPDATE webhook_updates
            SET status=?, attempts=?, last_error=?
            WHERE id=?
            """,
            (next_status, next_attempt, type(error).__name__, row_id),
        )


def _pending_count() -> int:
    with _queue_connection() as connection:
        row = connection.execute(
            "SELECT COUNT(*) AS total FROM webhook_updates WHERE status IN ('pending','processing')"
        ).fetchone()
        return int(row["total"])

def _claim_generation_job():
    with _queue_connection() as connection:
        job = generation_queue.claim_next_job(connection)
        if job is not None:
            diagnostics = generation_queue.queue_diagnostics(connection)
            log.info(
                "generation_queue_state %s",
                json.dumps({"event": "generation_queue_state", **diagnostics}, sort_keys=True),
            )
        return job


def _complete_generation_job(job_id: int, attempt: int) -> bool:
    with _queue_connection() as connection:
        return generation_queue.complete_job(connection, job_id, attempt)


def _renew_generation_job_lease(job_id: int, attempt: int) -> bool:
    with _queue_connection() as connection:
        return generation_queue.renew_lease(connection, job_id, attempt)


def _persist_generation_order_error(order_id: int, error_text: str, terminal: bool) -> None:
    with main_bot._db_connection() as connection:
        connection.execute(
            """UPDATE miniapp_orders
               SET status=CASE WHEN ? THEN 'failed' ELSE 'queued' END,
                   error_message=?, finished_at=CASE WHEN ? THEN CURRENT_TIMESTAMP ELSE NULL END,
                   updated_at=CURRENT_TIMESTAMP
               WHERE id=? AND status != 'sent'""",
            (int(terminal), error_text[:500], int(terminal), order_id),
        )


def _fail_generation_job(job_id: int, attempt: int, error_name: str) -> bool | None:
    with _queue_connection() as connection:
        return generation_queue.fail_job(connection, job_id, attempt, error_name)


async def _generation_job_lease_heartbeat(job_id: int, attempt: int) -> None:
    """Renew a long-running generation lease and stop stale workers."""
    while True:
        await asyncio.sleep(45)
        renewed = await asyncio.to_thread(_renew_generation_job_lease, job_id, attempt)
        if not renewed:
            raise RuntimeError("generation_job_lease_lost")

def _pending_failed_generation_jobs():
    with _queue_connection() as connection:
        return generation_queue.pending_failed_jobs(connection)


def _mark_generation_refund_done(job_id: int) -> None:
    with _queue_connection() as connection:
        generation_queue.mark_refund_done(connection, job_id)


async def _generation_queue_worker() -> None:
    """Durable Mini App generation worker with bounded retries and refunds."""
    import miniapp_routes

    while True:
        try:
            failed_jobs = await asyncio.to_thread(_pending_failed_generation_jobs)
        except Exception as exc:
            log.error("Could not read failed generation jobs: %s", _safe_generation_error(exc))
            await asyncio.sleep(2)
            continue
        for failed in failed_jobs:
            try:
                await asyncio.to_thread(
                    miniapp_routes._fail_and_refund,
                    int(failed["order_id"]),
                    "Taqdimot yaratish bir necha urinishdan keyin ham bajarilmadi. Mablag‘ balansga qaytarildi.",
                )
                await asyncio.to_thread(_mark_generation_refund_done, int(failed["id"]))
            except Exception as exc:
                log.error("Generation refund recovery failed: %s", _safe_generation_error(exc))
        try:
            job = await asyncio.to_thread(_claim_generation_job)
        except Exception as exc:
            log.error("Could not claim generation job: %s", _safe_generation_error(exc))
            await asyncio.sleep(2)
            continue
        if job is None:
            await asyncio.sleep(0.5)
            continue
        order_id = int(job["order_id"])
        try:
            with main_bot._db_connection() as conn:
                order = conn.execute(
                    """SELECT telegram_id, topic, slide_count, template_id, status
                       FROM miniapp_orders WHERE id=?""",
                    (order_id,),
                ).fetchone()
            if order is None:
                raise RuntimeError("order_not_found")
            if order["status"] in {"sent", "failed"}:
                await asyncio.to_thread(
                    _complete_generation_job, int(job["id"]), int(job["attempt"])
                )
                continue
            coroutine = miniapp_routes._create_generation_task(
                order_id,
                int(order["telegram_id"]),
                str(order["topic"]),
                int(order["slide_count"]),
                str(order["template_id"]),
            )
            generation_task = asyncio.create_task(coroutine)
            heartbeat_task = asyncio.create_task(
                _generation_job_lease_heartbeat(int(job["id"]), int(job["attempt"]))
            )
            try:
                done, _ = await asyncio.wait(
                    {generation_task, heartbeat_task},
                    return_when=asyncio.FIRST_COMPLETED,
                )
                if heartbeat_task in done:
                    await heartbeat_task
                await generation_task
            finally:
                heartbeat_task.cancel()
                if not generation_task.done():
                    generation_task.cancel()
                await asyncio.gather(
                    heartbeat_task, generation_task, return_exceptions=True
                )
            completed = await asyncio.to_thread(
                _complete_generation_job, int(job["id"]), int(job["attempt"])
            )
            if not completed:
                log.warning(
                    "Generation completion ignored for stale attempt: attempt=%s",
                    job["attempt"],
                )
        except Exception as exc:
            safe_error = _safe_generation_error(exc)
            log.error(
                "Generation job failed: error_class=%s attempt=%s",
                safe_error, job["attempt"],
            )
            try:
                final = await asyncio.to_thread(
                    _fail_generation_job, int(job["id"]), int(job["attempt"]),
                    safe_error,
                )
                if final is not None:
                    await asyncio.to_thread(_persist_generation_order_error, order_id, safe_error, bool(final))
                if final is False:
                    await asyncio.to_thread(miniapp_routes._update_order, order_id, "queued")
                elif final is None:
                    log.warning(
                        "Ignoring stale generation failure: attempt=%s",
                        job["attempt"],
                    )
            except Exception as persist_exc:
                log.error("Could not persist generation retry: %s", _safe_generation_error(persist_exc))
                await asyncio.sleep(2)


async def _queue_worker(bot: Bot, dispatcher: Dispatcher) -> None:
    while True:
        row = await asyncio.to_thread(_next_pending_update)
        if row is None:
            await asyncio.sleep(0.35)
            continue
        try:
            payload = json.loads(row["payload"])
            update = Update.model_validate(payload, context={"bot": bot})
            await dispatcher.feed_update(bot, update)
            await asyncio.to_thread(_mark_processed, int(row["id"]))
            log.info("Webhook update processed: update_id=%s", row["update_id"])
        except Exception as exc:
            attempts = int(row["attempts"])
            log.error(
                "Webhook update failed: error_class=%s attempt=%s",
                _safe_generation_error(exc),
                attempts + 1,
            )
            await asyncio.to_thread(_mark_failed, int(row["id"]), attempts, exc)
            await asyncio.sleep(min(60, 2 ** min(attempts, 5)))


async def _initialize_runtime() -> None:
    global _bot, _dispatcher
    main_bot.configure_logging()
    main_bot.settings.validate()
    main_bot.init_db()
    _init_webhook_queue()
    with _queue_connection() as connection:
        generation_queue.ensure_generation_jobs(connection)

    _bot = Bot(
        token=main_bot.settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    # Both production and local development use the same dispatcher factory,
    # Mini App-only router and restart-safe SQLite FSM storage.
    _dispatcher = main_bot.create_dispatcher()

    identity = await _bot.get_me()
    await _bot.set_chat_menu_button(
        menu_button=MenuButtonWebApp(
            text="Tez Slayd",
            web_app=WebAppInfo(url="https://tezkorslayd.alwaysdata.net/miniapp"),
        )
    )
    await _bot.set_webhook(
        url=WEBHOOK_URL,
        secret_token=WEBHOOK_SECRET,
        allowed_updates=_dispatcher.resolve_used_update_types(),
        drop_pending_updates=False,
    )
    info = await _bot.get_webhook_info()
    if info.url != WEBHOOK_URL:
        raise RuntimeError("Telegram webhook URL kutilgan manzilga o'rnatilmadi.")
    log.info("Webhook runtime ready: @%s; pending=%s", identity.username, info.pending_update_count)
    asyncio.create_task(_queue_worker(_bot, _dispatcher))
    asyncio.create_task(_generation_queue_worker())


def _runtime_thread() -> None:
    global _loop, _runtime_error
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    _loop = loop
    try:
        loop.run_until_complete(_initialize_runtime())
        _runtime_ready.set()
        loop.run_forever()
    except Exception as exc:
        _runtime_error = _safe_generation_error(exc)
        log.error("Webhook runtime initialization failed: %s", _runtime_error)
        _runtime_ready.set()
    finally:
        if _bot is not None:
            loop.run_until_complete(_bot.session.close())
        loop.close()


def _ensure_runtime() -> bool:
    global _runtime_pid, _runtime_error
    current_pid = os.getpid()
    with _runtime_lock:
        if _runtime_pid != current_pid:
            # WSGI workers may be forked; start the loop inside the serving worker.
            _runtime_pid = current_pid
            _runtime_error = None
            _runtime_ready.clear()
            thread = threading.Thread(
                target=_runtime_thread,
                name="tez-slayd-webhook-loop",
                daemon=True,
            )
            thread.start()
    if not _runtime_ready.wait(timeout=25):
        _runtime_error = "Webhook runtime startup timed out."
        return False
    return _runtime_error is None


@app.get("/health")
def health():
    # Health checks are an intentional runtime entrypoint. Ordinary requests
    # and rejected webhook calls must not start the Telegram worker.
    if not _ensure_runtime():
        return jsonify({
            "ok": False,
            "runtime": "not_ready",
            "error": _runtime_error or "runtime_not_ready",
        }), 503
    try:
        pending = _pending_count()
    except Exception as exc:
        log.error("Health check database query failed: %s", _safe_generation_error(exc))
        return jsonify({"ok": False, "runtime": "ready", "database": "error"}), 503
    return jsonify(
        {
            "ok": True,
            "runtime": "ready",
            "webhook": WEBHOOK_URL,
            "queue_pending": pending,
        }
    ), 200


@app.post(WEBHOOK_PATH)
def telegram_webhook():
    supplied_secret = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
    if not supplied_secret or not hmac.compare_digest(supplied_secret, WEBHOOK_SECRET):
        return jsonify({"ok": False, "error": "unauthorized"}), 403

    if not request.is_json:
        return jsonify({"ok": False, "error": "json_required"}), 415

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict) or not isinstance(payload.get("update_id"), int):
        return jsonify({"ok": False, "error": "invalid_update"}), 400

    # Start the long-lived bot runtime only after the Telegram secret and
    # payload have been validated. Invalid traffic cannot trigger startup.
    if not _ensure_runtime():
        return jsonify({
            "ok": False,
            "error": _runtime_error or "runtime_not_ready",
        }), 503

    try:
        _enqueue_update(payload["update_id"], payload)
    except Exception as exc:
        log.error("Could not persist incoming Telegram update: %s", _safe_generation_error(exc))
        return jsonify({"ok": False, "error": "queue_unavailable"}), 503

    # Acknowledge only after the update is durably stored in SQLite.
    return jsonify({"ok": True}), 200
