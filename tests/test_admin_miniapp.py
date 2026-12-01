"""Security and route tests for the Telegram Mini App administrator panel."""

import hashlib
import hmac
import json
import time
import unittest
from types import SimpleNamespace
from urllib.parse import urlencode
from unittest.mock import patch

from src.webhook_app import app


def signed_init_data(bot_token: str, user_id: int) -> str:
    values = {
        "auth_date": str(int(time.time())),
        "user": json.dumps({"id": user_id, "first_name": "Admin"}, separators=(",", ":")),
        "query_id": "AAExample",
    }
    check_string = "\n".join(f"{key}={value}" for key, value in sorted(values.items()))
    secret = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    values["hash"] = hmac.new(secret, check_string.encode(), hashlib.sha256).hexdigest()
    return urlencode(values)


class AdminMiniAppTests(unittest.TestCase):
    def test_builtin_theme_slide_preview_contains_infographic_panel(self):
        response = app.test_client().get(
            "/api/design-catalog/themes/professional/slides/4.svg?count=10"
        )
        assert response.status_code == 200
        assert response.mimetype == "image/svg+xml"
        svg = response.get_data(as_text=True)
        assert "MAVZUNING VIZUAL TAHLILI" in svg
        assert "Asosiy g‘oya" in svg
        assert "Amaliy natija" in svg


    def test_admin_page_loads_but_api_requires_telegram_auth(self):
        client = app.test_client()
        page = client.get("/miniapp/admin")
        assert page.status_code == 200
        assert "TEZ SLAYD" in page.get_data(as_text=True)
        assert "launch_token" in page.get_data(as_text=True) or "telegram-web-app.js" in page.get_data(as_text=True)
        assert client.get("/api/admin/me").status_code == 403
        assert client.get("/api/admin/overview").status_code == 403
        assert client.get("/api/admin/orders").status_code == 403


    def test_admin_api_accepts_valid_signed_init_data_for_configured_admin(self):
        token = "test-bot-token"
        settings_stub = SimpleNamespace(bot_token=token, admin_id=123456)
        init_data = signed_init_data(token, 123456)
        with patch("src.webhook_app.settings", settings_stub), patch(
            "src.webhook_app.is_admin", side_effect=lambda user_id: user_id == 123456
        ):
            response = app.test_client().get(
                "/api/admin/me", headers={"X-Telegram-Init-Data": init_data}
            )
        assert response.status_code == 200
        assert response.get_json() == {"ok": True, "admin": True}


    def test_admin_api_rejects_signed_data_from_non_admin(self):
        token = "test-bot-token"
        settings_stub = SimpleNamespace(bot_token=token, admin_id=123456)
        init_data = signed_init_data(token, 999999)
        with patch("src.webhook_app.settings", settings_stub):
            response = app.test_client().get(
                "/api/admin/me", headers={"X-Telegram-Init-Data": init_data}
            )
        assert response.status_code == 403


    def test_admin_api_rejects_tampered_init_data(self):
        token = "test-bot-token"
        settings_stub = SimpleNamespace(bot_token=token, admin_id=123456)
        init_data = signed_init_data(token, 123456) + "&user=%7B%22id%22%3A999999%7D"
        with patch("src.webhook_app.settings", settings_stub):
            response = app.test_client().get(
                "/api/admin/me", headers={"X-Telegram-Init-Data": init_data}
            )
        assert response.status_code == 403


    def test_admin_api_accepts_valid_signed_reply_keyboard_launch_token(self):
        token = "test-bot-token"
        user_id = 123456
        issued_at = int(time.time())
        message = f"{user_id}:{issued_at}"
        signature = hmac.new(token.encode("utf-8"), message.encode("utf-8"), hashlib.sha256).hexdigest()
        launch_token = f"{user_id}.{issued_at}.{signature}"
        settings_stub = SimpleNamespace(bot_token=token, admin_id=user_id)
        with patch("src.webhook_app.settings", settings_stub), patch("src.webhook_app.is_admin", return_value=True):
            response = app.test_client().get("/api/admin/me", headers={"X-Telegram-Launch-Token": launch_token})
        assert response.status_code == 200
        assert response.get_json() == {"ok": True, "admin": True}


    def test_admin_api_rejects_tampered_reply_keyboard_launch_token(self):
        token = "test-bot-token"
        user_id = 123456
        issued_at = int(time.time())
        settings_stub = SimpleNamespace(bot_token=token, admin_id=user_id)
        with patch("src.webhook_app.settings", settings_stub), patch("src.webhook_app.is_admin", return_value=True):
            response = app.test_client().get(
                "/api/admin/me", headers={"X-Telegram-Launch-Token": f"{user_id}.{issued_at}.invalid"}
            )
        assert response.status_code == 403


    def test_admin_api_rejects_launch_token_when_bot_token_is_missing(self):
        user_id = 123456
        issued_at = int(time.time())
        message = f"{user_id}:{issued_at}"
        signature = hmac.new(b"", message.encode("utf-8"), hashlib.sha256).hexdigest()
        launch_token = f"{user_id}.{issued_at}.{signature}"
        settings_stub = SimpleNamespace(bot_token="", admin_id=user_id)
        with patch("src.webhook_app.settings", settings_stub), patch("src.webhook_app.is_admin", return_value=True):
            response = app.test_client().get(
                "/api/admin/me", headers={"X-Telegram-Launch-Token": launch_token}
            )
        assert response.status_code == 403


    def test_subscription_plan_save_rejects_partial_invalid_payload_atomically(self):
        import tempfile
        from pathlib import Path
        import bot
        from src.webhook_app import _ensure_miniapp_schema

        with tempfile.TemporaryDirectory() as directory:
            with patch.object(bot, "DB_PATH", Path(directory) / "admin-plans.sqlite3"):
                bot.init_db()
                _ensure_miniapp_schema()
                with bot.get_db() as conn:
                    before = {
                        row["id"]: (row["price"], row["discount"])
                        for row in conn.execute(
                            "SELECT id,price,discount FROM miniapp_subscription_plans"
                        ).fetchall()
                    }

                payload = {"plans": [
                    {"id": "standard", "presentations": 10, "maxSlides": 15, "price": 99999, "discount": 5},
                    {"id": "pro", "presentations": 30, "maxSlides": 20, "price": 75000, "discount": 101},
                    {"id": "max", "presentations": 100, "maxSlides": 25, "price": 150000, "discount": 20},
                ]}
                with patch("src.webhook_app._telegram_admin_id", return_value=123456):
                    response = app.test_client().post("/api/admin/miniapp/plans", json=payload)

                with bot.get_db() as conn:
                    after = {
                        row["id"]: (row["price"], row["discount"])
                        for row in conn.execute(
                            "SELECT id,price,discount FROM miniapp_subscription_plans"
                        ).fetchall()
                    }

        assert response.status_code == 400
        assert after == before


    def test_subscription_plan_save_rejects_duplicate_plan_ids(self):
        import tempfile
        from pathlib import Path
        import bot
        from src.webhook_app import _ensure_miniapp_schema

        with tempfile.TemporaryDirectory() as directory:
            with patch.object(bot, "DB_PATH", Path(directory) / "duplicate-plans.sqlite3"):
                bot.init_db()
                _ensure_miniapp_schema()
                with patch("src.webhook_app._telegram_admin_id", return_value=123456):
                    response = app.test_client().post("/api/admin/miniapp/plans", json={"plans": [
                        {"id": "standard", "presentations": 10, "maxSlides": 15, "price": 10000, "discount": 5},
                        {"id": "standard", "presentations": 20, "maxSlides": 20, "price": 20000, "discount": 10},
                        {"id": "max", "presentations": 100, "maxSlides": 25, "price": 150000, "discount": 20},
                    ]})
        assert response.status_code == 400

    def test_admin_panel_inline_javascript_is_valid_and_wires_management_apis(self):
        import re
        import subprocess
        from pathlib import Path

        html = Path("src/templates/admin.html").read_text(encoding="utf-8")
        scripts = re.findall(r"<script>(.*?)</script>", html, flags=re.DOTALL)
        assert scripts
        for script in scripts:
            checked = subprocess.run(
                ["node", "--check", "-"],
                input=script,
                text=True,
                capture_output=True,
                check=False,
            )
            assert checked.returncode == 0, checked.stderr

        for endpoint in (
            "/api/admin/miniapp/pricing",
            "/api/admin/miniapp/plans",
            "/api/admin/miniapp/users/",
        ):
            assert endpoint in html

    def test_admin_users_api_returns_fields_required_for_account_actions(self):
        import tempfile
        from pathlib import Path
        import bot
        from src.webhook_app import _ensure_miniapp_schema

        with tempfile.TemporaryDirectory() as directory:
            with patch.object(bot, "DB_PATH", Path(directory) / "admin-users.sqlite3"):
                bot.init_db()
                _ensure_miniapp_schema()
                with bot.get_db() as conn:
                    conn.execute(
                        "INSERT INTO users(telegram_id,username,full_name,balance_uzs,is_blocked) "
                        "VALUES (7002,'student','Test Student',12500,0)"
                    )
                with patch("src.webhook_app._telegram_admin_id", return_value=123456):
                    response = app.test_client().get("/api/admin/users?page=0")

        assert response.status_code == 200
        user = next(item for item in response.get_json()["items"] if item["telegram_id"] == 7002)
        assert user["miniapp_id"] is not None
        assert user["balance_uzs"] == 12500
        assert user["is_blocked"] == 0
        assert user["subscription_plan"] is None
