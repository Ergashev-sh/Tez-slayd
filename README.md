# Tez-slayd

AI-powered Telegram bot for creating professional PowerPoint and PDF presentations.

## Current status

Initial Telegram bot flow is implemented:
- Choose 10 or 15 slides
- Choose a starter design category
- Submit a presentation topic
- Optionally enter the author's name
- Save requests in a local SQLite database
- Basic administrator request statistics

AI generation and real PowerPoint template filling are not connected yet. Gemini API can be added later.

## Requirements

Python 3.13 recommended.

Install dependencies:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Configuration

Create a private `.env` file in the project root:

```env
BOT_TOKEN=
GEMINI_API_KEY=
ADMIN_ID=
```

Never commit `.env` to GitHub. It is ignored by `.gitignore`.

## Run

```bash
python bot.py
```

The SQLite database is created automatically at `data/tez_slayd.sqlite3`.
