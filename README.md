# Tez Slayd

Telegram bot that generates Uzbek academic PowerPoint presentations using Gemini and editable PPTX templates.

## Features

- Uzbek Telegram interface
- 10- and 15-slide academic presentation formats
- Dedicated conclusion, references, and final thank-you slides
- Gemini-generated content with JSON validation
- Upload PowerPoint templates with at least 10 source slides
- AI-selected slide layouts and ordering for 10- and 15-slide output
- Analysis of text regions, images, tables, geometry and approximate text capacity
- Marker-based replacement, table-cell mapping and AI-assisted mapping for markerless templates
- Lightweight text-fit and slide-boundary quality checks (estimated; no slide rendering)
- Admin template upload, preview, activation and archive
- SQLite request history and Telegram archive storage
- Telegram webhook deployment through Flask WSGI (Alwaysdata)

## Alwaysdata deployment

The production WSGI entry point is `wsgi.py`. In Alwaysdata, create or edit a **Python WSGI** site and set:

- **Application path:** `/home/tez-slayd-bot/app/wsgi.py`
- **Working directory:** `/home/tez-slayd-bot/app`
- **Virtualenv directory:** `/home/tez-slayd-bot/app/.venv`
- **Python version:** 3.13
- **WSGI workers:** one process/worker is recommended because the bot uses in-memory FSM state.

Set these environment variables in the site's environment or the private `.env` file:

```env
BOT_TOKEN=your_telegram_bot_token
GEMINI_API_KEY=your_gemini_api_key
ADMIN_ID=your_telegram_numeric_id
WEBHOOK_URL=https://tez-slayd-bot.alwaysdata.net/telegram/webhook
# Optional: a random 32+ character secret. If omitted, a private derived value is used.
WEBHOOK_SECRET=your_private_webhook_secret
```

Never commit `.env` or share bot/API tokens.

After the WSGI site starts, check:

- `https://tez-slayd-bot.alwaysdata.net/health` — should return `{"status":"ok"}`.
- The webhook is registered automatically during WSGI worker startup.

Do not run `python bot.py` in production alongside the webhook app. That file's polling mode is retained only for local development. A bot token must have only one active update receiver (webhook or polling).

## Install and local development

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

For local polling development:

```bash
python bot.py
```

The SQLite database is created at `data/tez_slayd.sqlite3`. Existing database contents and uploaded template BLOBs are preserved.
