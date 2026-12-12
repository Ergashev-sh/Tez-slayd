"""Stage 5 production storage, cleanup and media optimization tests."""
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path

from PIL import Image

from scripts.cleanup import cleanup_directory
from services.media_optimizer import compress_image_bytes
from services.project_store import load_project, save_project


class Stage5ProductionTests(unittest.TestCase):
    def test_cleanup_removes_old_temp_files_only(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            old_pptx = root / "old.pptx"
            old_pptx.write_bytes(b"old")
            old = time.time() - 7200
            import os
            os.utime(old_pptx, (old, old))
            keep_txt = root / "keep.md"
            keep_txt.write_text("keep", encoding="utf-8")

            removed = cleanup_directory(root, max_age_seconds=3600)
            self.assertEqual(removed, 1)
            self.assertFalse(old_pptx.exists())
            self.assertTrue(keep_txt.exists())

    def test_sqlite_project_store_round_trips_json_payload(self):
        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        saved = save_project(
            conn,
            "project-1",
            "midnight_tech",
            {"slide_count": 10, "slides": [{"title": "AI"}]},
            telegram_id=123,
        )
        loaded = load_project(conn, "project-1")
        self.assertEqual(saved["project_key"], "project-1")
        self.assertEqual(loaded["theme_id"], "midnight_tech")
        self.assertEqual(loaded["payload"]["slide_count"], 10)

    def test_postgres_migration_contains_jsonb_and_index(self):
        migration = (
            Path(__file__).resolve().parents[1]
            / "scripts" / "create_presentation_projects.sql"
        ).read_text(encoding="utf-8")
        self.assertIn("payload JSONB NOT NULL", migration)
        self.assertIn("CREATE INDEX IF NOT EXISTS", migration)

    def test_media_optimizer_returns_small_rgb_jpeg_bytes(self):
        source = Image.new("RGBA", (1920, 1080), (56, 189, 248, 255))
        import io
        buffer = io.BytesIO()
        source.save(buffer, "PNG")

        optimized = compress_image_bytes(buffer.getvalue())
        with Image.open(io.BytesIO(optimized)) as image:
            self.assertLessEqual(image.width, 1280)
            self.assertLessEqual(image.height, 720)
            self.assertEqual(image.format, "JPEG")


if __name__ == "__main__":
    unittest.main()
