"""Regression checks for the Mini App browser-to-API and billing contracts."""
from __future__ import annotations

import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

import main_bot
import miniapp_routes
import wsgi
from src.billing.wallet import post_wallet_entry


ROOT = Path(__file__).resolve().parents[1]
HTML = ROOT / "New dizayn" / "src" / "templates" / "preview.html"
BRIDGE = ROOT / "New dizayn" / "src" / "static" / "js" / "miniapp-bridge.js"
SLIDE_JS = ROOT / "New dizayn" / "src" / "static" / "js" / "slide-preview.js"


class MiniAppFrontendContractTests(unittest.TestCase):
    def test_preview_html_loads_the_authenticated_order_bridge(self) -> None:
        source = HTML.read_text(encoding="utf-8")
        self.assertIn('/miniapp/static/js/miniapp-bridge.js', source)
        self.assertIn('../static/css/slide-renderer.css', source)
        self.assertIn('../static/css/slide-themes.css', source)
        self.assertLess(source.index("slide-preview.js"), source.index("miniapp-bridge.js"))
        self.assertEqual(source.count("miniapp-bridge.js"), 1)

    def test_production_generation_uses_native_exporter_not_browser_adapter(self) -> None:
        source = (ROOT / "miniapp_routes.py").read_text(encoding="utf-8")
        self.assertIn("from src.export.pptx_native import export_outline", source)
        self.assertNotIn("from src.export.browser import export_deck", source)

    def test_presentation_create_sends_required_idempotency_key(self) -> None:
        source = BRIDGE.read_text(encoding="utf-8")
        self.assertIn('idempotency_key: pendingOrderRequest.key', source)
        self.assertIn('key: makeIdempotencyKey()', source)
        self.assertIn('api("/api/presentation/create"', source)

    def test_ambiguous_network_failure_reuses_same_order_key(self) -> None:
        source = BRIDGE.read_text(encoding="utf-8")
        self.assertIn('if (error.status && error.status >= 400 && error.status < 500)', source)
        self.assertIn('pendingOrderRequest = null;', source)

    def test_order_key_changes_when_payload_changes(self) -> None:
        source = BRIDGE.read_text(encoding="utf-8")
        self.assertIn('pendingOrderRequest.fingerprint !== requestFingerprint', source)

    def test_admin_retry_ui_includes_failed_and_abandoned_processing_jobs(self) -> None:
        source = SLIDE_JS.read_text(encoding="utf-8")
        self.assertIn('order.status === "failed"', source)
        self.assertIn('order.job_status === "failed"', source)
        self.assertIn('order.job_status === "processing"', source)
        self.assertIn('order.job_locked_at', source)

    def test_bridge_polls_real_order_status_and_frontend_is_pptx_only(self) -> None:
        bridge = BRIDGE.read_text(encoding="utf-8")
        slide_js = SLIDE_JS.read_text(encoding="utf-8")
        self.assertIn('/api/presentation/status/', bridge)
        for status in ('queued', 'processing', 'sent', 'failed'):
            self.assertIn(f'status === "{status}"', bridge)
        self.assertNotIn("PPTX va PDF", bridge)
        self.assertNotIn("PPTX va PDF", slide_js)
        self.assertNotIn("(+ PDF)", slide_js)

    def test_start_button_is_intercepted_by_real_order_bridge_not_demo_debit(self) -> None:
        bridge = BRIDGE.read_text(encoding="utf-8")
        slide_js = SLIDE_JS.read_text(encoding="utf-8")
        self.assertIn('event.target.closest("#startGenerateBtn")', bridge)
        self.assertIn("event.stopImmediatePropagation()", bridge)
        self.assertNotIn('addEventListener("click", createDemoOrder)', slide_js)
        self.assertNotIn("balance -= ", slide_js)


class MiniAppBackendRegressionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.original_database_path = main_bot.settings.database_path
        object.__setattr__(
            main_bot.settings, "database_path", Path(self.temp_dir.name) / "miniapp-test.sqlite3"
        )
        main_bot.init_db()
        self.client = wsgi.application.test_client()
        self.auth_patch = patch.object(
            miniapp_routes, "_authenticated_user",
            return_value={"id": 777, "username": "contract-test", "first_name": "Test", "last_name": "User"},
        )
        self.auth_patch.start()
        self.addCleanup(self.auth_patch.stop)
        with main_bot._db_connection() as conn:
            conn.execute(
                "INSERT INTO admins(telegram_id, role, created_at) VALUES (777,'admin',datetime('now'))"
            )

    def tearDown(self) -> None:
        object.__setattr__(main_bot.settings, "database_path", self.original_database_path)

    def test_served_miniapp_contains_exactly_one_order_bridge_script(self) -> None:
        response = self.client.get("/miniapp")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data.count(b"miniapp-bridge.js"), 1)
        self.assertIn(b"/miniapp/static/css/slide-renderer.css", response.data)
        css = self.client.get("/miniapp/static/css/slide-renderer.css")
        self.assertEqual(css.status_code, 200)
        self.assertIn(b".slide", css.data)

    def test_settings_expose_topup_card_fields(self) -> None:
        settings_fields = main_bot.Settings.__dataclass_fields__
        self.assertIn("card_number", settings_fields)
        self.assertIn("card_holder", settings_fields)

    def test_topup_endpoint_returns_payment_id_when_card_is_configured(self) -> None:
        original_number = main_bot.settings.card_number
        original_holder = main_bot.settings.card_holder
        object.__setattr__(main_bot.settings, "card_number", "8600 1234-5678 9012")
        object.__setattr__(main_bot.settings, "card_holder", "TEST CARD HOLDER")
        self.addCleanup(lambda: object.__setattr__(main_bot.settings, "card_number", original_number))
        self.addCleanup(lambda: object.__setattr__(main_bot.settings, "card_holder", original_holder))
        response = self.client.post(
            "/api/wallet/topups", data=json.dumps({"amount_uzs": 5000}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 201, response.get_json())
        payment = response.get_json()["payment"]
        self.assertTrue(payment["payment_id"])
        self.assertEqual(response.get_json()["card_number"], "8600123456789012")
        self.assertEqual(response.get_json()["card_holder"], "TEST CARD HOLDER")

    def test_admin_pricing_update_is_immediately_visible_in_miniapp_config(self) -> None:
        response = self.client.put(
            "/api/admin/pricing",
            data=json.dumps({"base_price_uzs": 7000, "extra_slide_uzs": 500}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200, response.get_json())
        config = self.client.get("/api/miniapp/config")
        self.assertEqual(config.status_code, 200)
        pricing = config.get_json()["pricing"]
        self.assertTrue(pricing["configured"])
        self.assertEqual(pricing["base_price_uzs"], 7000)
        self.assertEqual(pricing["extra_slide_uzs"], 500)

    def test_presentation_creation_debits_once_and_enqueues_generation(self) -> None:
        pricing = self.client.put(
            "/api/admin/pricing",
            data=json.dumps({"base_price_uzs": 5000, "extra_slide_uzs": 500}),
            content_type="application/json",
        )
        self.assertEqual(pricing.status_code, 200, pricing.get_json())
        main_bot.upsert_user(777, "contract-test", "Test", "User")
        with main_bot._db_connection() as conn:
            post_wallet_entry(
                conn, 777, 15000, "credit", "test_funding", "test", "release",
                "frontend-contract-funding:777",
            )
        payload = {
            "topic": "Mini App integration regression",
            "slide_count": 10,
            "template_id": "academic-blue",
            "idempotency_key": "frontend-contract-order-0001",
        }
        response = self.client.post(
            "/api/presentation/create", data=json.dumps(payload),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 202, response.get_json())
        body = response.get_json()
        self.assertEqual(body["status"], "queued")
        with main_bot._db_connection() as conn:
            balance = conn.execute(
                "SELECT balance_uzs FROM users WHERE telegram_id=777"
            ).fetchone()["balance_uzs"]
            debits = conn.execute(
                "SELECT COUNT(*) FROM wallet_ledger WHERE telegram_id=777 AND direction='debit'"
            ).fetchone()[0]
            jobs = conn.execute(
                "SELECT COUNT(*) FROM generation_jobs"
            ).fetchone()[0]
        self.assertEqual(balance, 10000)
        self.assertEqual(debits, 1)
        self.assertEqual(jobs, 1)


    def test_queue_failed_order_is_refunded_exactly_once(self) -> None:
        main_bot.upsert_user(777, "contract-test", "Test", "User")
        with main_bot._db_connection() as conn:
            miniapp_routes._ensure_orders_table(conn)
            cursor = conn.execute(
                """INSERT INTO miniapp_orders
                   (telegram_id,topic,slide_count,template_id,template_name,amount_uzs,status,error_message)
                   VALUES(777,'Failed queue refund',10,'academic-blue','Akademik Ko‘k',5000,'failed',
                          'RuntimeError: full provider error')"""
            )
            order_id = int(cursor.lastrowid)

        miniapp_routes._fail_and_refund(order_id, "Taqdimot yaratilmadi.")
        miniapp_routes._fail_and_refund(order_id, "Taqdimot yaratilmadi.")

        with main_bot._db_connection() as conn:
            balance = conn.execute(
                "SELECT balance_uzs FROM users WHERE telegram_id=777"
            ).fetchone()["balance_uzs"]
            refunds = conn.execute(
                "SELECT COUNT(*) FROM wallet_ledger WHERE idempotency_key=?",
                (f"order-refund:{order_id}",),
            ).fetchone()[0]
            error = conn.execute(
                "SELECT error_message FROM miniapp_orders WHERE id=?", (order_id,)
            ).fetchone()["error_message"]
        self.assertEqual(balance, 5000)
        self.assertEqual(refunds, 1)
        self.assertEqual(error, "RuntimeError: full provider error")

    def test_admin_retry_accepts_failed_job_and_unlocked_processing_job(self) -> None:
        from src.jobs import queue as generation_queue

        def seed_order(status: str, job_status: str, locked_at=None) -> int:
            with main_bot._db_connection() as conn:
                miniapp_routes._ensure_orders_table(conn)
                generation_queue.ensure_generation_jobs(conn)
                cursor = conn.execute(
                    """INSERT INTO miniapp_orders
                       (telegram_id,topic,slide_count,template_id,template_name,amount_uzs,status)
                       VALUES(777,'Retry contract',10,'academic-blue','Akademik Ko‘k',5000,?)""",
                    (status,),
                )
                order_id = int(cursor.lastrowid)
                generation_queue.enqueue_generation_job(conn, order_id, {"order_id": order_id})
                conn.execute(
                    "UPDATE generation_jobs SET status=?,attempts=1,locked_at=? WHERE order_id=?",
                    (job_status, locked_at, order_id),
                )
            return order_id

        failed_job_order = seed_order("queued", "failed")
        response = self.client.post(f"/api/admin/orders/{failed_job_order}/retry")
        self.assertEqual(response.status_code, 202, response.get_json())

        stuck_job_order = seed_order("processing", "processing", None)
        response = self.client.post(f"/api/admin/orders/{stuck_job_order}/retry")
        self.assertEqual(response.status_code, 202, response.get_json())

        active_failed_order = seed_order("failed", "processing", time.time())
        response = self.client.post(f"/api/admin/orders/{active_failed_order}/retry")
        self.assertEqual(response.status_code, 409, response.get_json())
        self.assertEqual(response.get_json()["message"], "Buyurtma allaqachon navbatda yoki qayta ishlanmoqda")

        with main_bot._db_connection() as conn:
            rows = conn.execute(
                """SELECT o.status,g.status,g.attempts
                   FROM miniapp_orders o JOIN generation_jobs g ON g.order_id=o.id
                   WHERE o.id IN (?,?) ORDER BY o.id""",
                (failed_job_order, stuck_job_order),
            ).fetchall()
        self.assertEqual([(r[0], r[1]) for r in rows], [
            ("queued", "queued"), ("queued", "queued"), ("queued", "queued")
        ])
        self.assertEqual(rows[1][2], 2)  # stale worker attempt is fenced before the next claim
        with main_bot._db_connection() as conn:
            active_job = conn.execute("SELECT status,attempts FROM generation_jobs WHERE order_id=?", (active_failed_order,)).fetchone()
        self.assertEqual(active_job["status"], "processing")
        self.assertEqual(active_job["attempts"], 1)

    def _seed_editor_order(self) -> int:
        with main_bot._db_connection() as conn:
            miniapp_routes._ensure_orders_table(conn)
            cursor = conn.execute(
                """INSERT INTO miniapp_orders
                   (telegram_id,topic,slide_count,template_id,template_name,amount_uzs,status)
                   VALUES(777,'Editor contract',10,'academic-blue','Akademik Ko‘k',5000,'sent')"""
            )
            order_id = int(cursor.lastrowid)
        from src.templates.builtin import build_manifest
        ids = {item["archetype"]: item["layout_id"] for item in build_manifest("academic-blue")["layout_catalog"]}
        slides = [
            {"role":"title","title":"Muqova","subtitle":"Qisqa izoh","bullets":[],"selected_archetype":"title"},
            {"role":"agenda","title":"Reja","bullets":["Kirish","Asosiy qism"],"selected_archetype":"agenda"},
            {"role":"introduction","title":"Kirish","body":"Kirish matni","bullets":[],"selected_archetype":"introduction"},
            {"role":"content","title":"Oddiy slayd","body":"Asosiy matn","bullets":["Birinchi fikr"],"selected_archetype":"single_focus"},
            {"role":"content","title":"Taqqoslash","comparison_sides":[{"title":"A","body":"Birinchi"},{"title":"B","body":"Ikkinchi"}],"bullets":[],"selected_archetype":"comparison"},
            {"role":"content","title":"Diagramma","values":[{"label":"A","value":10},{"label":"B","value":20}],"bullets":[],"selected_archetype":"chart"},
            {"role":"content","title":"Vizual","image_alt":"Oddiy sxema","bullets":[],"selected_archetype":"visual_story"},
            {"role":"conclusion","title":"Xulosa","bullets":["Natija"],"selected_archetype":"conclusion"},
            {"role":"references","title":"Manbalar","bullets":["Manba"],"selected_archetype":"references"},
            {"role":"thanks","title":"Rahmat","bullets":[],"selected_archetype":"thanks"},
        ]
        for slide in slides:
            slide["layout_id"] = ids[slide["selected_archetype"]]
            slide["layout_type"] = slide["selected_archetype"]
        miniapp_routes._ORDER_EDITOR_CACHE[order_id] = {
            "owner":777,"topic":"Editor contract","theme_id":"academic-blue",
            "slides":slides,"base_revision":"base-revision-test",
        }
        self.addCleanup(miniapp_routes._ORDER_EDITOR_CACHE.pop, order_id, None)
        return order_id

    def _editor_state(self, order_id: int) -> dict:
        response = self.client.get(f"/api/presentation/preview/{order_id}")
        self.assertEqual(response.status_code, 200, response.get_json())
        return response.get_json()["state"]

    def test_editor_preview_sanitizes_html_and_xss_payloads(self) -> None:
        order_id = self._seed_editor_order()
        state = self._editor_state(order_id)
        state["revision"] = 2
        state["slides"][3]["title"] = "Safe <img src=x onerror=alert(1)> title"
        state["slides"][3]["body"] = "<script>alert(1)</script>Plain text"
        response = self.client.post(
            f"/api/presentation/preview/{order_id}", data=json.dumps(state),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200, response.get_json())
        rendered = response.get_json()["html"]
        self.assertNotIn("<script>", rendered)
        self.assertNotIn("onerror=", rendered)
        self.assertIn("Safe", rendered)
        self.assertIn("Plain text", rendered)

    def test_editor_preview_and_native_export_use_same_revision(self) -> None:
        order_id = self._seed_editor_order()
        state = self._editor_state(order_id)
        state["theme_id"] = "royal-indigo"
        state["revision"] = 7
        for slide in state["slides"]:
            slide["layout_id"] = "royal-indigo:" + slide["selected_archetype"] + ":v1"
        state["slides"][4]["selected_archetype"] = "comparison"
        state["slides"][4]["layout_id"] = "royal-indigo:comparison:v1"
        state["slides"][4]["title"] = "Revision yetti"
        preview = self.client.post(
            f"/api/presentation/preview/{order_id}", data=json.dumps(state),
            content_type="application/json",
        )
        self.assertEqual(preview.status_code, 200, preview.get_json())
        self.assertEqual(preview.get_json()["revision"], 7)
        self.assertIn("theme-royal-indigo", preview.get_json()["html"])
        self.assertIn('data-layout="comparison"', preview.get_json()["html"])
        captured = {}
        def fake_native_export(slides, theme, topic):
            captured.update(slides=slides, theme=theme, topic=topic)
            return b"editable-pptx-test"
        with patch("src.export.pptx_native.build_editable_pptx", side_effect=fake_native_export):
            exported = self.client.post(
                f"/api/presentation/export/{order_id}", data=json.dumps(state),
                content_type="application/json",
            )
        self.assertEqual(exported.status_code, 200, exported.get_data(as_text=True))
        self.assertEqual(exported.data, b"editable-pptx-test")
        self.assertEqual(exported.headers["X-Deck-Revision"], "7")
        self.assertEqual(captured["theme"], "royal-indigo")
        self.assertEqual(captured["slides"][4]["title"], "Revision yetti")
        self.assertEqual(captured["slides"][4]["layout_plan"]["selected_archetype"], "comparison")

    def test_editor_preview_and_export_reject_unauthenticated_requests(self) -> None:
        order_id = self._seed_editor_order()
        with patch.object(miniapp_routes, "_authenticated_user", side_effect=ValueError("invalid initData")):
            preview = self.client.get(f"/api/presentation/preview/{order_id}")
            export = self.client.post(f"/api/presentation/export/{order_id}", json={})
        self.assertEqual(preview.status_code, 401)
        self.assertEqual(export.status_code, 401)

    def test_editor_preview_and_export_hide_orders_from_other_telegram_users(self) -> None:
        order_id = self._seed_editor_order()
        with patch.object(miniapp_routes, "_authenticated_user", return_value={"id":999}):
            preview = self.client.get(f"/api/presentation/preview/{order_id}")
            export = self.client.post(f"/api/presentation/export/{order_id}", json={})
        self.assertEqual(preview.status_code, 404)
        self.assertEqual(export.status_code, 404)

    def test_editor_rejects_stale_revision_and_unknown_layout(self) -> None:
        order_id = self._seed_editor_order()
        state = self._editor_state(order_id)
        state["base_revision"] = "stale"
        stale = self.client.post(
            f"/api/presentation/preview/{order_id}", data=json.dumps(state),
            content_type="application/json",
        )
        self.assertEqual(stale.status_code, 400)
        state["base_revision"] = "base-revision-test"
        state["slides"][3]["selected_archetype"] = "unknown-layout"
        invalid = self.client.post(
            f"/api/presentation/export/{order_id}", data=json.dumps(state),
            content_type="application/json",
        )
        self.assertEqual(invalid.status_code, 400)

    def test_editor_state_is_volatile_and_does_not_add_project_history_tables(self) -> None:
        order_id = self._seed_editor_order()
        with main_bot._db_connection() as conn:
            names = {row["name"] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertNotIn("user_projects", names)
        self.assertNotIn("project_history", names)
        self.assertEqual(miniapp_routes._ORDER_EDITOR_CACHE[order_id]["owner"], 777)

    def test_frontend_keeps_existing_idempotency_and_uses_text_inputs_not_contenteditable(self) -> None:
        bridge = BRIDGE.read_text(encoding="utf-8")
        slide_js = SLIDE_JS.read_text(encoding="utf-8")
        self.assertIn("pendingOrderRequest.fingerprint !== requestFingerprint", bridge)
        self.assertIn("pendingOrderRequest.key", bridge)
        self.assertIn("window.TezSlaydDeckState", slide_js)
        self.assertIn('editorTitleInput', bridge)
        self.assertNotIn("contenteditable", bridge)


if __name__ == "__main__":
    unittest.main()
