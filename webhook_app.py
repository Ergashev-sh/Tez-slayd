"""Flask WSGI adapter for aiogram 3 Telegram webhook on Alwaysdata."""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import logging
import os
import threading
from concurrent.futures import Future, TimeoutError
from typing import Any

from flask import Flask, jsonify, request
from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import Update

from bot import BOT_TOKEN, dp, configure_bot_commands, init_db

logger = logging.getLogger("tez-slayd.webhook")
logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)

PUBLIC_URL = os.getenv(
    "WEBHOOK_URL",
    "https://tez-slayd-bot.alwaysdata.net/telegram/webhook",
).strip().rstrip("/")
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "").strip()
if not WEBHOOK_SECRET and BOT_TOKEN:
    # Deterministic fallback: the bot token is already a private deployment secret.
    WEBHOOK_SECRET = hashlib.sha256(
        ("tez-slayd-webhook:" + BOT_TOKEN).encode("utf-8")
    ).hexdigest()


class TelegramWorker:
    """Own one persistent asyncio loop and aiogram Bot inside the WSGI process."""

    def __init__(self) -> None:
        self.loop: asyncio.AbstractEventLoop | None = None
        self.bot: Bot | None = None
        self.ready: Future[bool] = Future()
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
            if not self.ready.done():
                self.ready.set_result(True)
            logger.info("Telegram webhook worker tayyor: %s", PUBLIC_URL)
            loop.run_forever()
        except BaseException as exc:
            logger.exception("Telegram webhook worker ishga tushmadi")
            if not self.ready.done():
                self.ready.set_exception(exc)
        finally:
            pending = asyncio.all_tasks(loop)
            for task in pending:
                task.cancel()
            if pending:
                loop.run_until_complete(
                    asyncio.gather(*pending, return_exceptions=True)
                )
            if self.bot is not None:
                loop.run_until_complete(self.bot.session.close())
            loop.close()

    async def _startup(self) -> None:
        if not BOT_TOKEN:
            raise RuntimeError("BOT_TOKEN sozlanmagan.")
        if not PUBLIC_URL.startswith("https://"):
            raise RuntimeError("WEBHOOK_URL HTTPS manzil bo‘lishi shart.")
        if not WEBHOOK_SECRET:
            raise RuntimeError("WEBHOOK_SECRET hosil qilinmadi.")

        init_db()
        self.bot = Bot(
            token=BOT_TOKEN,
            default=DefaultBotProperties(parse_mode=ParseMode.HTML),
        )
        last_error: Exception | None = None
        for attempt in range(1, 6):
            try:
                await configure_bot_commands(self.bot)
                await self.bot.set_webhook(
                    url=PUBLIC_URL,
                    secret_token=WEBHOOK_SECRET,
                    allowed_updates=dp.resolve_used_update_types(),
                    drop_pending_updates=False,
                    max_connections=20,
                )
                return
            except Exception as exc:
                last_error = exc
                logger.exception(
                    "Webhook sozlashda xato (%s/5)", attempt
                )
                if attempt < 5:
                    await asyncio.sleep(min(attempt * 3, 12))
        raise RuntimeError(f"Telegram webhook sozlanmadi: {last_error}")

    def submit_update(self, payload: dict[str, Any]) -> None:
        if self.loop is None or self.bot is None:
            raise RuntimeError("Telegram worker hali tayyor emas.")
        update = Update.model_validate(payload, context={"bot": self.bot})
        task = asyncio.run_coroutine_threadsafe(
            dp.feed_update(self.bot, update),
            self.loop,
        )
        task.add_done_callback(self._log_update_result)

    @staticmethod
    def _log_update_result(task: Future[Any]) -> None:
        try:
            task.result()
        except Exception:
            logger.exception("Telegram update qayta ishlanmadi")


app = Flask(__name__)
worker: TelegramWorker | None = None
worker_error: str | None = None

if BOT_TOKEN:
    try:
        worker = TelegramWorker()
    except Exception as exc:
        worker_error = str(exc)
        logger.exception("Telegram worker yaratilmadi")


@app.get("/")
@app.get("/health")
def health():
    if worker is None:
        return jsonify(
            status="not_configured",
            detail=worker_error or "BOT_TOKEN mavjud emas",
        ), 503
    if not worker.ready.done():
        return jsonify(status="starting"), 503
    try:
        worker.ready.result()
    except Exception as exc:
        return jsonify(status="error", detail=str(exc)[:300]), 503
    return jsonify(status="ok", service="Tez Slayd Telegram webhook"), 200


@app.post("/telegram/webhook")
def telegram_webhook():
    if worker is None:
        return jsonify(ok=False, error="Telegram worker sozlanmagan"), 503

    try:
        worker.ready.result(timeout=20)
    except TimeoutError:
        return jsonify(ok=False, error="Telegram worker ishga tushmoqda"), 503
    except Exception:
        logger.exception("Webhook worker tayyor emas")
        return jsonify(ok=False, error="Telegram worker ishga tushmadi"), 503

    supplied_secret = request.headers.get(
        "X-Telegram-Bot-Api-Secret-Token", ""
    )
    if not hmac.compare_digest(supplied_secret, WEBHOOK_SECRET):
        return jsonify(ok=False, error="Unauthorized"), 403

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify(ok=False, error="JSON update kutilgan"), 400

    try:
        worker.submit_update(payload)
    except (TypeError, ValueError) as exc:
        logger.warning("Noto‘g‘ri Telegram update: %s", exc)
        return jsonify(ok=False, error="Invalid update"), 400
    except Exception:
        logger.exception("Update navbatga qo‘yilmadi")
        return jsonify(ok=False, error="Update qabul qilinmadi"), 503

    # Acknowledge immediately; AI/PPTX generation continues on the worker loop.
    return jsonify(ok=True), 200
