"""Backward-compatible SQLite storage schema migration tests."""
import sqlite3
import tempfile
import unittest
from pathlib import Path

from storage import init_storage_schema


class StorageMigrationTests(unittest.TestCase):
    def test_legacy_template_rows_survive_additive_migrations(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "legacy.sqlite3"
            with sqlite3.connect(database) as connection:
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

    def test_migration_creates_missing_storage_tables_and_indexes(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "empty.sqlite3"
            with sqlite3.connect(database) as connection:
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
