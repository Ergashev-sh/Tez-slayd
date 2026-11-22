"""Flask WSGI adapter for the Tez Slayd Telegram webhook."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import logging
import threading
from concurrent.futures import Future, TimeoutError
from typing import Any

from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.types import Update
from flask import Flask, jsonify, request

from bot import (
    configure_bot_commands,
    dp as legacy_dispatcher,
    init_db as init_legacy_db,
    load_presentation_limit,
    recover_interrupted_requests,
)
from src.config import settings

logger = logging.getLogger("tez_slayd.webhook")

PUBLIC_URL = "https://tez-slayd-bot.alwaysdata.net/telegram/webhook"

WEBHOOK_SECRET = settings.bot_token and hashlib.sha256(
    ("tez-slayd-webhook:" + settings.bot_token).encode("utf-8")
).hexdigest()

app = Flask(__name__)


class TelegramWorker:
    """Run aiogram on a persistent asyncio event loop."""

    def __init__(self) -> None:
        self.loop: asyncio.AbstractEventLoop | None = None
        self.bot: Bot | None = None
        # Reuse the complete legacy dispatcher so all previous commands,
        # FSM steps, keyboards and admin callbacks remain available on webhook.
        self.dispatcher = legacy_dispatcher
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
            self.ready.set_result(True)
            logger.info("Telegram webhook worker ishga tushdi.")
            loop.run_forever()
        except BaseException as exc:
            logger.exception("Telegram worker ishga tushmadi.")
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
        settings.validate()
        init_legacy_db()
        recover_interrupted_requests()
        await load_presentation_limit()

        if not PUBLIC_URL.startswith("https://"):
            raise RuntimeError("Webhook HTTPS manzili noto‘g‘ri.")

        self.bot = Bot(
            token=settings.bot_token,
            default=DefaultBotProperties(parse_mode=ParseMode.HTML),
        )

        await self.bot.delete_my_commands()
        await configure_bot_commands(self.bot)

        await self.bot.set_webhook(
            url=PUBLIC_URL,
            secret_token=WEBHOOK_SECRET,
            allowed_updates=self.dispatcher.resolve_used_update_types(),
            drop_pending_updates=False,
            max_connections=20,
        )

        logger.info("Telegram webhook manzili sozlandi.")

    def submit_update(self, payload: dict[str, Any]) -> None:
        if (
            self.loop is None
            or self.bot is None
            or not self.loop.is_running()
            or not self.thread.is_alive()
        ):
            raise RuntimeError("Telegram worker tayyor emas.")

        update = Update.model_validate(
            payload,
            context={"bot": self.bot},
        )

        task = asyncio.run_coroutine_threadsafe(
            self.dispatcher.feed_update(self.bot, update),
            self.loop,
        )
        task.add_done_callback(self._log_result)

    @staticmethod
    def _log_result(task: Future[Any]) -> None:
        try:
            task.result()
        except Exception:
            logger.exception("Telegram update qayta ishlanmadi.")


worker: TelegramWorker | None = None
worker_error: str | None = None

try:
    worker = TelegramWorker()
except Exception as exc:
    worker_error = str(exc)
    logger.exception("Telegram worker yaratilmadi.")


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

    return jsonify(
        status="ok",
        service="Tez Slayd Telegram webhook",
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
