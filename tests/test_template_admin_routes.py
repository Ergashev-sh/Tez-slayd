"""HTTP-level tests for the template catalog admin endpoints and catalog gating."""
from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from pathlib import Path
from unittest.mock import patch

import main_bot
import miniapp_routes
import wsgi
from src.templates import builtin, catalog


class TemplateAdminRoutesTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self._original_database_path = main_bot.settings.database_path
        object.__setattr__(
            main_bot.settings, "database_path", Path(self._tmp.name) / "test.sqlite3"
        )
        main_bot.init_db()
        self.client = wsgi.application.test_client()
        self.admin_patch = patch.object(
            miniapp_routes, "_authenticated_user", return_value={"id": 777}
        )
        self.admin_patch.start()
        self.addCleanup(self.admin_patch.stop)
        with main_bot._db_connection() as conn:
            conn.execute(
                "INSERT INTO admins(telegram_id, role, created_at) VALUES (777,'admin',datetime('now'))"
            )

    def tearDown(self):
        object.__setattr__(main_bot.settings, "database_path", self._original_database_path)

    def test_miniapp_database_context_closes_connection(self):
        with miniapp_routes._db_connection() as conn:
            conn.execute("SELECT 1")
        with self.assertRaises(sqlite3.ProgrammingError):
            conn.execute("SELECT 1")

    def test_design_catalog_lists_only_active_builtin_templates(self):
        response = self.client.get("/api/design-catalog")
        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        ids = {item["id"] for item in body["templates"]}
        self.assertEqual(ids, set(miniapp_routes.TEMPLATES))

    def test_miniapp_config_only_returns_active_templates(self):
        config = self.client.get("/api/miniapp/config")
        self.assertEqual(config.status_code, 200)
        self.assertEqual(
            {item["id"] for item in config.get_json()["templates"]},
            set(miniapp_routes.TEMPLATES),
        )

        with main_bot._db_connection() as conn:
            catalog.unpublish_package(conn, "academic-blue", builtin._PACKAGE_VERSION, admin_id=777)

        config_after = self.client.get("/api/miniapp/config")
        self.assertEqual(config_after.status_code, 200)
        self.assertNotIn(
            "academic-blue",
            {item["id"] for item in config_after.get_json()["templates"]},
        )

    def test_presenton_catalog_exposes_optimized_thumbnail_and_lazy_preview(self):
        response = self.client.get("/api/design-catalog")
        self.assertEqual(response.status_code, 200)
        civic = next(item for item in response.get_json()["templates"] if item["id"] == "civic")
        self.assertEqual(civic["category"], "presenton")
        self.assertEqual(civic["thumbnail_url"], "/api/design-catalog/civic/thumbnail")

        thumbnail = self.client.get(civic["thumbnail_url"])
        self.assertEqual(thumbnail.status_code, 200)
        self.assertEqual(thumbnail.mimetype, "image/webp")
        self.assertLessEqual(len(thumbnail.data), 50 * 1024)

        preview = self.client.get(civic["preview_url"])
        self.assertEqual(preview.status_code, 200)
        self.assertIn(b"<article", preview.data)
        self.assertEqual(preview.data.count(b"<article"), 10)
        self.assertIn(b"theme-civic", preview.data)
        self.assertIn(b"Civic", preview.data)

    def test_preview_uses_final_renderer_and_rejects_unpublished(self):
        response = self.client.get("/api/design-catalog/academic-blue/preview")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"theme-academic-blue", response.data)
        self.assertEqual(response.data.count(b"<article"), 10)

        with main_bot._db_connection() as conn:
            catalog.unpublish_package(conn, "academic-blue", builtin._PACKAGE_VERSION, admin_id=777)
        unpublished = self.client.get("/api/design-catalog/academic-blue/preview")
        self.assertEqual(unpublished.status_code, 404)
        design_catalog = self.client.get("/api/design-catalog").get_json()
        self.assertNotIn("academic-blue", {t["id"] for t in design_catalog["templates"]})

    def test_admin_can_register_publish_and_unpublish_a_new_version(self):
        manifest = dict(builtin.build_manifest("academic-blue"), version="1.3.0",
                        display_name="Akademik Ko‘k (yangilangan)")
        register = self.client.post(
            "/api/admin/templates", data=json.dumps(manifest),
            content_type="application/json",
        )
        self.assertEqual(register.status_code, 201, register.get_json())

        listing = self.client.get("/api/admin/templates").get_json()
        versions = {
            row["version"] for row in listing["templates"] if row["template_id"] == "academic-blue"
        }
        self.assertEqual(versions, {builtin._PACKAGE_VERSION, "1.3.0"})

        publish = self.client.post("/api/admin/templates/academic-blue/1.3.0/publish")
        self.assertEqual(publish.status_code, 200)
        listing_after = self.client.get("/api/admin/templates").get_json()
        statuses = {
            row["version"]: row["status"]
            for row in listing_after["templates"] if row["template_id"] == "academic-blue"
        }
        self.assertEqual(statuses, {builtin._PACKAGE_VERSION: "archived", "1.3.0": "active"})

        unpublish = self.client.post("/api/admin/templates/academic-blue/1.3.0/unpublish")
        self.assertEqual(unpublish.status_code, 200)

    def test_invalid_package_is_rejected_with_errors(self):
        manifest = dict(builtin.build_manifest("academic-blue"), version="9.9.9")
        manifest["assets"]["evil"] = "../../../etc/passwd"
        response = self.client.post(
            "/api/admin/templates", data=json.dumps(manifest),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 422)
        self.assertTrue(response.get_json()["errors"])

    def test_non_admin_is_forbidden(self):
        with patch.object(miniapp_routes, "_authenticated_user", return_value={"id": 1}):
            response = self.client.get("/api/admin/templates")
        self.assertEqual(response.status_code, 403)

    def _configure_price(self, base=5000, extra=500):
        with main_bot._db_connection() as conn:
            conn.execute(
                """INSERT INTO app_settings(setting_key,setting_value,updated_at)
                   VALUES ('base_price_uzs',?,datetime('now'))
                   ON CONFLICT(setting_key) DO UPDATE SET setting_value=excluded.setting_value""",
                (str(base),),
            )
            conn.execute(
                """INSERT INTO app_settings(setting_key,setting_value,updated_at)
                   VALUES ('extra_slide_uzs',?,datetime('now'))
                   ON CONFLICT(setting_key) DO UPDATE SET setting_value=excluded.setting_value""",
                (str(extra),),
            )

    def _credit_user(self, amount=20000):
        from src.billing.wallet import post_wallet_entry
        main_bot.upsert_user(
            telegram_id=777, username=None, first_name="Test", last_name="User"
        )
        with main_bot._db_connection() as conn:
            post_wallet_entry(
                conn, 777, amount, "credit", "test_funding", "test", "funding",
                "test-funding:777",
            )

    def _create_payload(self, key="stage2b-order-request-0001", topic="Test mavzu"):
        return {
            "topic": topic,
            "slide_count": 10,
            "template_id": "academic-blue",
            "idempotency_key": key,
        }

    def test_admin_can_retry_failed_order_without_charging_twice(self):
        from src.jobs import queue as generation_queue

        with main_bot._db_connection() as conn:
            miniapp_routes._ensure_orders_table(conn)
            cur = conn.execute(
                """INSERT INTO miniapp_orders
                   (telegram_id,topic,slide_count,template_id,template_name,amount_uzs,status,error_message)
                   VALUES (777,'Retry mavzu',10,'academic-blue','Academic',5000,'failed','ValueError: old failure')"""
            )
            order_id = int(cur.lastrowid)
            generation_queue.enqueue_generation_job(conn, order_id, {"order_id": order_id})
            conn.execute(
                """UPDATE generation_jobs SET status='failed',attempts=3,last_error='ValueError: retry me',
                   refund_done=1 WHERE order_id=?""",
                (order_id,),
            )

        listing = self.client.get("/api/admin/orders").get_json()
        order = next(row for row in listing["orders"] if row["id"] == order_id)
        self.assertEqual(order["last_error"], "ValueError: retry me")

        response = self.client.post(f"/api/admin/orders/{order_id}/retry")
        self.assertEqual(response.status_code, 202, response.get_json())
        with main_bot._db_connection() as conn:
            order = conn.execute(
                "SELECT status,error_message FROM miniapp_orders WHERE id=?", (order_id,)
            ).fetchone()
            job = conn.execute(
                "SELECT status,attempts,refund_done,last_error FROM generation_jobs WHERE order_id=?",
                (order_id,),
            ).fetchone()
            debit_count = conn.execute(
                "SELECT COUNT(*) FROM wallet_ledger WHERE reference_type='order' AND reference_id=? AND direction='debit'",
                (str(order_id),),
            ).fetchone()[0]
        self.assertEqual(tuple(order), ("queued", None))
        self.assertEqual(tuple(job), ("queued", 0, 1, None))
        self.assertEqual(debit_count, 0)

    def test_admin_retry_returns_clear_message_for_queued_or_active_jobs(self):
        import time
        from src.jobs import queue as generation_queue

        order_ids = {}
        with main_bot._db_connection() as conn:
            miniapp_routes._ensure_orders_table(conn)
            for state in ("queued", "processing"):
                cur = conn.execute(
                    """INSERT INTO miniapp_orders
                       (telegram_id,topic,slide_count,template_id,template_name,amount_uzs,status)
                       VALUES (777,?,10,'academic-blue','Academic',5000,?)""",
                    (f"{state} retry guard", state),
                )
                order_id = int(cur.lastrowid)
                generation_queue.enqueue_generation_job(conn, order_id, {"order_id": order_id})
                if state == "processing":
                    conn.execute(
                        """UPDATE generation_jobs
                           SET status='processing',attempts=2,locked_at=?
                           WHERE order_id=?""",
                        (time.time(), order_id),
                    )
                order_ids[state] = order_id

        for state, order_id in order_ids.items():
            with self.subTest(job_state=state):
                response = self.client.post(f"/api/admin/orders/{order_id}/retry")
                self.assertEqual(response.status_code, 409, response.get_json())
                body = response.get_json()
                self.assertEqual(body["error"], "generation_job_already_running")
                self.assertEqual(
                    body["message"],
                    "Buyurtma allaqachon navbatda yoki qayta urinish jarayonida",
                )
                with main_bot._db_connection() as conn:
                    job = conn.execute(
                        "SELECT status,attempts FROM generation_jobs WHERE order_id=?",
                        (order_id,),
                    ).fetchone()
                self.assertEqual(job["status"], state)
                if state == "processing":
                    self.assertEqual(job["attempts"], 2)

    def test_insufficient_balance_does_not_leave_an_unpaid_order(self):
        self._configure_price()
        response = self.client.post(
            "/api/presentation/create", data=json.dumps(self._create_payload()),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 402, response.get_json())
        with main_bot._db_connection() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM miniapp_orders").fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM wallet_ledger").fetchone()[0], 0)
            self.assertEqual(
                conn.execute(
                    "SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name='generation_jobs'"
                ).fetchone()[0],
                0,
            )

    def test_order_creation_is_idempotent_and_debits_once(self):
        self._configure_price()
        self._credit_user()
        payload = self._create_payload()
        first = self.client.post(
            "/api/presentation/create", data=json.dumps(payload),
            content_type="application/json",
        )
        second = self.client.post(
            "/api/presentation/create", data=json.dumps(payload),
            content_type="application/json",
        )
        self.assertEqual(first.status_code, 202, first.get_json())
        self.assertEqual(second.status_code, 202, second.get_json())
        self.assertEqual(first.get_json()["order_id"], second.get_json()["order_id"])
        self.assertFalse(first.get_json()["idempotent_replay"])
        self.assertTrue(second.get_json()["idempotent_replay"])
        with main_bot._db_connection() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM miniapp_orders").fetchone()[0], 1)
            self.assertEqual(
                conn.execute(
                    "SELECT COUNT(*) FROM wallet_ledger WHERE direction='debit'"
                ).fetchone()[0],
                1,
            )
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM generation_jobs").fetchone()[0], 1)

    def test_idempotency_key_cannot_be_reused_for_different_payload(self):
        self._configure_price()
        self._credit_user()
        first_payload = self._create_payload()
        first = self.client.post(
            "/api/presentation/create", data=json.dumps(first_payload),
            content_type="application/json",
        )
        changed_payload = self._create_payload(topic="Boshqa mavzu")
        second = self.client.post(
            "/api/presentation/create", data=json.dumps(changed_payload),
            content_type="application/json",
        )
        self.assertEqual(first.status_code, 202, first.get_json())
        self.assertEqual(second.status_code, 409, second.get_json())
        self.assertEqual(second.get_json()["error"], "idempotency_key_reused")

    def test_user_order_and_wallet_histories_are_scoped_to_authenticated_user(self):
        self._configure_price()
        self._credit_user()
        response = self.client.get("/api/wallet/history")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.get_json()["entries"]), 1)
        self.assertEqual(response.get_json()["entries"][0]["reason"], "test_funding")
        main_bot.upsert_user(
            telegram_id=888, username=None, first_name="Other", last_name="User"
        )
        from src.billing.wallet import post_wallet_entry
        with main_bot._db_connection() as conn:
            miniapp_routes._ensure_orders_table(conn)
            post_wallet_entry(
                conn, 888, 7000, "credit", "other_funding", "test", "other",
                "test-funding:888",
            )
            conn.execute(
                """INSERT INTO miniapp_orders
                   (telegram_id,topic,slide_count,template_id,template_name,amount_uzs,status)
                   VALUES(888,'Private topic',10,'academic-blue','Academic',5000,'queued')"""
            )
        response_after_other_user = self.client.get("/api/wallet/history")
        self.assertEqual(
            [entry["reason"] for entry in response_after_other_user.get_json()["entries"]],
            ["test_funding"],
        )
        orders = self.client.get("/api/presentation/orders")
        self.assertEqual(orders.status_code, 200)
        self.assertEqual(orders.get_json()["orders"], [])

    def test_order_failure_refunds_exactly_once_and_closes_order(self):
        from src.billing.wallet import post_wallet_entry

        main_bot.upsert_user(
            telegram_id=777, username=None, first_name="Test", last_name="User"
        )
        with main_bot._db_connection() as conn:
            miniapp_routes._ensure_orders_table(conn)
            post_wallet_entry(
                conn, 777, 7000, "credit", "test_funding", "test", "refund",
                "test-refund-funding:777",
            )
            cur = conn.execute(
                """INSERT INTO miniapp_orders
                   (telegram_id,topic,slide_count,template_id,template_name,amount_uzs,status)
                   VALUES(777,'Refund test',10,'academic-blue','Academic',5000,'queued')"""
            )
            order_id = int(cur.lastrowid)
            miniapp_routes._record_order_event(
                conn, order_id, None, "queued", actor_telegram_id=777,
                details="order_created_and_debited",
            )
            post_wallet_entry(
                conn, 777, 5000, "debit", "presentation_order", "order",
                str(order_id), f"order-debit:{order_id}",
            )
            self.assertEqual(
                miniapp_routes._transition_order(conn, order_id, "processing"),
                "updated",
            )

        miniapp_routes._fail_and_refund(order_id, "Test failure")
        miniapp_routes._fail_and_refund(order_id, "Repeated test failure")

        with main_bot._db_connection() as conn:
            balance = conn.execute(
                "SELECT balance_uzs FROM users WHERE telegram_id=777"
            ).fetchone()["balance_uzs"]
            refunds = conn.execute(
                """SELECT COUNT(*) FROM wallet_ledger
                   WHERE telegram_id=777 AND idempotency_key=?""",
                (f"order-refund:{order_id}",),
            ).fetchone()[0]
            status = conn.execute(
                "SELECT status FROM miniapp_orders WHERE id=?", (order_id,)
            ).fetchone()["status"]
        self.assertEqual(balance, 7000)
        self.assertEqual(refunds, 1)
        self.assertEqual(status, "failed")

    def test_parallel_order_requests_create_only_one_active_order_and_debit(self):
        self._configure_price()
        self._credit_user()
        barrier = Barrier(2)
        payloads = [
            self._create_payload("parallel-order-request-key-0001"),
            self._create_payload("parallel-order-request-key-0002"),
        ]

        def submit(payload):
            client = wsgi.application.test_client()
            barrier.wait(timeout=5)
            return client.post(
                "/api/presentation/create", data=json.dumps(payload),
                content_type="application/json",
            )

        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = list(pool.map(submit, payloads))

        self.assertEqual(sorted(response.status_code for response in responses), [202, 409])
        with main_bot._db_connection() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM miniapp_orders").fetchone()[0], 1)
            self.assertEqual(
                conn.execute(
                    "SELECT COUNT(*) FROM wallet_ledger WHERE direction='debit'"
                ).fetchone()[0],
                1,
            )
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM generation_jobs").fetchone()[0], 1)

    def test_parallel_payment_approval_credits_wallet_once(self):
        from src.billing.wallet import attach_receipt, create_topup, review_topup

        main_bot.upsert_user(
            telegram_id=777, username=None, first_name="Test", last_name="User"
        )
        with main_bot._db_connection() as conn:
            payment = create_topup(conn, 777, 9000)
            self.assertEqual(
                attach_receipt(conn, payment["payment_id"], 777, "parallel-receipt"),
                "submitted",
            )
        barrier = Barrier(2)

        def approve():
            barrier.wait(timeout=5)
            with main_bot._db_connection() as conn:
                return review_topup(conn, payment["payment_id"], 777, True)["result"]

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: approve(), range(2)))

        self.assertEqual(sorted(results), ["already_reviewed", "approved"])
        with main_bot._db_connection() as conn:
            balance = conn.execute(
                "SELECT balance_uzs FROM users WHERE telegram_id=777"
            ).fetchone()["balance_uzs"]
            credits = conn.execute(
                """SELECT COUNT(*) FROM wallet_ledger
                   WHERE telegram_id=777 AND idempotency_key=?""",
                (f"topup:{payment['payment_id']}",),
            ).fetchone()[0]
        self.assertEqual(balance, 9000)
        self.assertEqual(credits, 1)

    def test_admin_wallet_reconciliation_reports_drift_without_auto_repair(self):
        self._credit_user(7000)
        with main_bot._db_connection() as conn:
            conn.execute(
                "UPDATE users SET balance_uzs=balance_uzs+5 WHERE telegram_id=777"
            )

        response = self.client.get("/api/admin/wallet/reconciliation")
        self.assertEqual(response.status_code, 200, response.get_json())
        body = response.get_json()
        self.assertEqual(body["count"], 1)
        self.assertEqual(body["mismatches"][0]["difference"], 5)
        self.assertEqual(body["action"], "manual_review_required")

        dashboard = self.client.get("/api/admin/dashboard")
        self.assertEqual(dashboard.status_code, 200)
        self.assertEqual(dashboard.get_json()["stats"]["wallet_reconciliation_issues"], 1)

        with main_bot._db_connection() as conn:
            unchanged_balance = conn.execute(
                "SELECT balance_uzs FROM users WHERE telegram_id=777"
            ).fetchone()["balance_uzs"]
        self.assertEqual(unchanged_balance, 7005)

    def test_order_creation_rejects_unpublished_template(self):
        with main_bot._db_connection() as conn:
            conn.execute(
                "INSERT INTO app_settings(setting_key,setting_value,updated_at) "
                "VALUES ('base_price_uzs','5000',datetime('now')) "
                "ON CONFLICT(setting_key) DO UPDATE SET setting_value=excluded.setting_value"
            )
            catalog.unpublish_package(conn, "academic-blue", builtin._PACKAGE_VERSION, admin_id=777)
        response = self.client.post(
            "/api/presentation/create",
            data=json.dumps({"topic": "Test mavzu", "slide_count": 10,
                             "template_id": "academic-blue",
                             "idempotency_key": "test-unpublished-template-01"}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("faol emas", response.get_json()["error"])


if __name__ == "__main__":
    unittest.main()
