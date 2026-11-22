"""Backward-compatible SQLite storage schema migration tests."""
import sqlite3
from contextlib import closing
from unittest.mock import patch

import bot
import tempfile
import unittest
from pathlib import Path

from storage import init_storage_schema


class StorageMigrationTests(unittest.TestCase):
    def test_legacy_template_rows_survive_additive_migrations(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "legacy.sqlite3"
            with closing(sqlite3.connect(database)) as connection, connection:
                connection.execute(
                    """
                    CREATE TABLE presentation_templates (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        name TEXT NOT NULL,
                        description TEXT,
                        telegram_file_id TEXT,
                        original_file_name TEXT NOT NULL,
                        mime_type TEXT,
                        is_active INTEGER NOT NULL DEFAULT 1,
                        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                    )
                    """
                )
                connection.execute(
                    """
                    INSERT INTO presentation_templates
                    (name, description, telegram_file_id, original_file_name, mime_type)
                    VALUES ('Legacy', 'Eski shablon', 'file-legacy', 'legacy.pptx',
                            'application/vnd.openxmlformats-officedocument.presentationml.presentation')
                    """
                )
                init_storage_schema(connection)
                init_storage_schema(connection)
                columns = {
                    row[1] for row in connection.execute(
                        "PRAGMA table_info(presentation_templates)"
                    )
                }
                row = connection.execute(
                    "SELECT name, description, telegram_file_id, original_file_name "
                    "FROM presentation_templates WHERE id=1"
                ).fetchone()

            self.assertTrue({
                "preview_file_id", "file_data", "sha256", "slide_count", "analysis_json"
            }.issubset(columns))
            self.assertEqual(row, (
                "Legacy", "Eski shablon", "file-legacy", "legacy.pptx"
            ))

    def test_legacy_request_rows_gain_delivery_columns_without_data_loss(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "legacy-requests.sqlite3"
            with closing(sqlite3.connect(database)) as connection, connection:
                connection.execute(
                    """
                    CREATE TABLE presentation_requests (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        telegram_id INTEGER NOT NULL,
                        username TEXT,
                        slide_count INTEGER NOT NULL,
                        template_code TEXT NOT NULL,
                        template_name TEXT NOT NULL,
                        topic TEXT NOT NULL,
                        author TEXT,
                        status TEXT NOT NULL DEFAULT 'pending',
                        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                    )
                    """
                )
                connection.execute(
                    """
                    CREATE TABLE archived_files (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        telegram_id INTEGER NOT NULL,
                        request_id INTEGER,
                        file_type TEXT NOT NULL,
                        telegram_file_id TEXT NOT NULL,
                        caption TEXT,
                        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                    )
                    """
                )
                connection.execute(
                    """
                    INSERT INTO presentation_requests
                    (id, telegram_id, slide_count, template_code, template_name, topic, status)
                    VALUES (9, 909, 10, 'standard', 'Standart', 'Eski buyurtma', 'completed')
                    """
                )
                connection.execute(
                    """
                    INSERT INTO archived_files
                    (telegram_id, request_id, file_type, telegram_file_id, caption)
                    VALUES (909, 9, 'presentation', 'legacy-pptx-file', 'Eski fayl')
                    """
                )

            with patch.object(bot, "DB_PATH", database):
                bot.init_db()
                bot.init_db()

            with closing(sqlite3.connect(database)) as connection:
                columns = {
                    row[1] for row in connection.execute(
                        "PRAGMA table_info(presentation_requests)"
                    )
                }
                row = connection.execute(
                    "SELECT telegram_id, topic, status, delivery_status, delivery_attempts "
                    "FROM presentation_requests WHERE id=9"
                ).fetchone()

            self.assertTrue({
                "started_at", "finished_at", "duration_seconds", "error_message",
                "delivery_status", "delivery_attempts", "delivery_last_error",
                "delivery_updated_at",
            }.issubset(columns))
            self.assertEqual(row, (909, "Eski buyurtma", "completed", "pending", 0))

    def test_migration_creates_missing_storage_tables_and_indexes(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "empty.sqlite3"
            with closing(sqlite3.connect(database)) as connection, connection:
                init_storage_schema(connection)
                tables = {
                    row[0] for row in connection.execute(
                        "SELECT name FROM sqlite_master WHERE type='table'"
                    )
                }
                indexes = {
                    row[0] for row in connection.execute(
                        "SELECT name FROM sqlite_master WHERE type='index'"
                    )
                }
            self.assertTrue({
                "users", "app_settings", "storage_topics",
                "presentation_templates", "archived_files",
            }.issubset(tables))
            self.assertIn("idx_archived_user_type", indexes)


if __name__ == "__main__":
    unittest.main()
