"""Tests for the pre-deploy production backup utility."""

import sqlite3
import tarfile
import tempfile
import unittest
from pathlib import Path

from scripts.backup_production import _archive_application, _verify_restore, create_backup


class ProductionBackupTests(unittest.TestCase):
    def test_creates_private_verified_database_and_application_backup(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            app = root / "app"
            backup_root = root / "private-backups"
            (app / "data").mkdir(parents=True)
            (app / "uploads").mkdir()
            (app / ".venv").mkdir()
            (app / ".git").mkdir()
            (app / "logs").mkdir()
            (app / ".env").write_text(
                "DATABASE_PATH=data/tez_slayd.sqlite3\nBOT_TOKEN=not-a-real-secret\n",
                encoding="utf-8",
            )
            (app / "uploads" / "receipt.bin").write_bytes(b"receipt")
            (app / ".venv" / "large-file").write_text("exclude", encoding="utf-8")
            (app / ".git" / "config").write_text("exclude", encoding="utf-8")
            (app / "logs" / "runtime.log").write_text("exclude", encoding="utf-8")

            database = app / "data" / "tez_slayd.sqlite3"
            connection = sqlite3.connect(database)
            try:
                connection.execute("CREATE TABLE users (id INTEGER PRIMARY KEY, name TEXT)")
                connection.execute("INSERT INTO users (name) VALUES ('student')")
                connection.commit()
            finally:
                connection.close()
            backup = create_backup(app, backup_root)
            self.assertEqual(backup.parent, backup_root)
            self.assertEqual(backup.stat().st_mode & 0o777, 0o700)
            self.assertEqual((backup / "database.sqlite3").stat().st_mode & 0o777, 0o600)

            connection = sqlite3.connect(backup / "database.sqlite3")
            try:
                self.assertEqual(connection.execute("PRAGMA integrity_check").fetchone()[0], "ok")
                self.assertEqual(connection.execute("SELECT COUNT(*) FROM users").fetchone()[0], 1)
            finally:
                connection.close()

            with tarfile.open(backup / "application-files.tar.gz", "r:gz") as archive:
                names = set(archive.getnames())
            self.assertIn(".env", names)
            self.assertIn("uploads/receipt.bin", names)
            self.assertNotIn("data/tez_slayd.sqlite3", names)
            self.assertFalse(any(name.startswith(".venv/") for name in names))
            self.assertFalse(any(name.startswith(".git/") for name in names))
            self.assertFalse(any(name.startswith("logs/") for name in names))

            manifest = __import__("json").loads((backup / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["database"]["integrity_check"], "ok")
            restore = manifest["restore_test"]
            self.assertEqual(restore["sqlite_integrity_check"], "ok")
            self.assertTrue(restore["sqlite_tables_match"])
            self.assertTrue(restore["application_archive_readable"])
            self.assertTrue(restore["temporary_restore"])
            self.assertEqual(restore["sqlite_table_count"], 1)
            self.assertEqual(restore["sqlite_rows_total"], 1)
            self.assertNotIn("not-a-real-secret", str(manifest))

    def test_application_archive_excludes_live_sqlite_wal_and_shm_files(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            app = root / "app"
            (app / "data").mkdir(parents=True)
            (app / ".env").write_text("DATABASE_PATH=data/tez_slayd.sqlite3\\n", encoding="utf-8")
            database = app / "data" / "tez_slayd.sqlite3"
            database.write_bytes(b"sqlite-placeholder")
            Path(str(database) + "-wal").write_bytes(b"live-wal-placeholder")
            Path(str(database) + "-shm").write_bytes(b"live-shm-placeholder")
            archive_path = root / "app-files.tar.gz"

            _archive_application(app, database, archive_path)

            with tarfile.open(archive_path, "r:gz") as archive:
                names = set(archive.getnames())
            self.assertNotIn("data/tez_slayd.sqlite3", names)
            self.assertNotIn("data/tez_slayd.sqlite3-wal", names)
            self.assertNotIn("data/tez_slayd.sqlite3-shm", names)

    def test_uses_custom_absolute_database_path(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            app = root / "app"
            external_data = root / "external-data"
            app.mkdir()
            external_data.mkdir()
            database = external_data / "production.sqlite3"
            connection = sqlite3.connect(database)
            try:
                connection.execute("CREATE TABLE orders (id INTEGER PRIMARY KEY)")
                connection.commit()
            finally:
                connection.close()
            (app / ".env").write_text(
                f"DATABASE_PATH={database}\n",
                encoding="utf-8",
            )

            backup = create_backup(app, root / "backups")
            connection = sqlite3.connect(backup / "database.sqlite3")
            try:
                self.assertEqual(connection.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            finally:
                connection.close()

    def test_refuses_to_backup_when_production_database_is_missing(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            app = root / "app"
            app.mkdir()
            (app / ".env").write_text("DATABASE_PATH=data/missing.sqlite3\n", encoding="utf-8")
            with self.assertRaisesRegex(FileNotFoundError, "database does not exist"):
                create_backup(app, root / "backups")


    def test_restore_verify_rejects_sqlite_table_or_row_mismatch(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            app = root / "app"
            (app / "data").mkdir(parents=True)
            (app / ".env").write_text("DATABASE_PATH=data/app.sqlite3\n", encoding="utf-8")
            connection = sqlite3.connect(app / "data" / "app.sqlite3")
            try:
                connection.execute("CREATE TABLE entries (id INTEGER PRIMARY KEY)")
                connection.execute("INSERT INTO entries DEFAULT VALUES")
                connection.commit()
            finally:
                connection.close()
            backup = create_backup(app, root / "backups")
            import json
            manifest = json.loads((backup / "manifest.json").read_text(encoding="utf-8"))
            mismatched = dict(manifest["database"])
            mismatched["tables"] = {"entries": 99}
            with self.assertRaisesRegex(RuntimeError, "row counts"):
                _verify_restore(
                    backup / "database.sqlite3",
                    backup / "application-files.tar.gz",
                    mismatched,
                )

    def test_deploy_gate_preserves_sha_rollback_and_css_smoke_contract(self):
        workflow = (Path(".github/workflows/deploy.yml")).read_text(encoding="utf-8")
        self.assertIn('TARGET_SHA" != "$LATEST_SHA"', workflow)
        self.assertIn("rollback_if_needed()", workflow)
        self.assertIn('git -C "$APP" reset --hard "$OLD_SHA"', workflow)
        self.assertIn('"/miniapp/static/css/slide-renderer.css"', workflow)
        self.assertIn('"/miniapp/static/css/slide-themes.css"', workflow)
        self.assertIn('-m pytest -q tests/', workflow)
        self.assertNotIn("unittest discover", workflow)
        self.assertNotIn('echo "$BOT_TOKEN"', workflow)
        self.assertNotIn('echo "$GEMINI_API_KEY"', workflow)
        self.assertNotIn('echo "$WEBHOOK_SECRET"', workflow)

if __name__ == "__main__":
    unittest.main()
