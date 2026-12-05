"""HTTP-level tests for the template catalog admin endpoints and catalog gating."""
from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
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
        manifest = dict(builtin.build_manifest("academic-blue"), version="1.2.0",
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
        self.assertEqual(versions, {builtin._PACKAGE_VERSION, "1.2.0"})

        publish = self.client.post("/api/admin/templates/academic-blue/1.2.0/publish")
        self.assertEqual(publish.status_code, 200)
        listing_after = self.client.get("/api/admin/templates").get_json()
        statuses = {
            row["version"]: row["status"]
            for row in listing_after["templates"] if row["template_id"] == "academic-blue"
        }
        self.assertEqual(statuses, {builtin._PACKAGE_VERSION: "archived", "1.2.0": "active"})

        unpublish = self.client.post("/api/admin/templates/academic-blue/1.2.0/unpublish")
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
                             "template_id": "academic-blue"}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("faol emas", response.get_json()["error"])


if __name__ == "__main__":
    unittest.main()
