"""Authenticated Flask route tests for the online slide editor."""
import tempfile
import unittest
from concurrent.futures import Future
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
from io import BytesIO

from pptx import Presentation
from pptx.util import Inches

import bot
from src import webhook_app
from slide_editor import inspect_presentation


def make_deck():
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    for index in range(10):
        slide = prs.slides.add_slide(prs.slide_layouts[5])
        slide.shapes.title.text = "Asl sarlavha" if index == 0 else f"{index + 1}-slayd"
        box = slide.shapes.add_textbox(Inches(1), Inches(2), Inches(8), Inches(1))
        box.text_frame.text = "Asl matn" if index == 0 else f"Matn {index + 1}"
    out = BytesIO()
    prs.save(out)
    return out.getvalue()


class SlideEditorRouteTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db_patch = patch.object(bot, "DB_PATH", Path(self.temp.name) / "editor.sqlite3")
        self.db_patch.start()
        self.addCleanup(self.db_patch.stop)
        bot.init_db()
        self.client = webhook_app.app.test_client()
        self.source = make_deck()

    def test_editor_api_rejects_missing_telegram_authentication(self):
        with patch.object(webhook_app, "_telegram_user", return_value=None):
            response = self.client.get("/api/editor/41")
        self.assertEqual(response.status_code, 403)

    def test_editor_api_does_not_expose_another_users_presentation(self):
        with patch.object(webhook_app, "_telegram_user", return_value={"id": 42}), patch.object(
            webhook_app, "_editor_owned_presentation", return_value=None
        ):
            response = self.client.get("/api/editor/41")
        self.assertEqual(response.status_code, 404)

    def test_editor_api_returns_owned_deck_structure(self):
        row = {"id": 41, "telegram_id": 42, "topic": "Sinov mavzusi", "slide_count": 10, "telegram_file_id": "source-id"}
        with patch.object(webhook_app, "_telegram_user", return_value={"id": 42}), patch.object(
            webhook_app, "_editor_owned_presentation", return_value=row
        ), patch.object(webhook_app, "_download_editor_source", return_value=self.source):
            response = self.client.get("/api/editor/41")
        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        self.assertEqual(payload["topic"], "Sinov mavzusi")
        self.assertEqual(payload["deck"]["slide_count"], 10)

    def test_save_sends_new_version_and_keeps_it_separate_in_archive(self):
        row = {"id": 41, "telegram_id": 42, "topic": "Sinov mavzusi", "slide_count": 1, "telegram_file_id": "source-id"}
        deck = inspect_presentation(self.source)
        target = next(shape for shape in deck["slides"][0]["shapes"] if shape["text"] == "Asl matn")
        worker = SimpleNamespace(bot=Mock(), loop=Mock())
        worker.loop.is_running.return_value = True
        sent = SimpleNamespace(document=SimpleNamespace(file_id="edited-file-id"))
        future = Future()
        future.set_result(sent)

        def fake_submit(coro, loop):
            coro.close()
            return future

        with patch.object(webhook_app, "_telegram_user", return_value={"id": 42}), patch.object(
            webhook_app, "_editor_owned_presentation", return_value=row
        ), patch.object(webhook_app, "_download_editor_source", return_value=self.source), patch.object(
            webhook_app, "worker", worker
        ), patch.object(webhook_app.asyncio, "run_coroutine_threadsafe", side_effect=fake_submit):
            response = self.client.post("/api/editor/41/save", json={
                "text_updates": [{
                    "slide_index": 0,
                    "shape_id": target["id"],
                    "text": "Tahrirlangan matn",
                }]
            })

        self.assertEqual(response.status_code, 200)
        with bot.get_db() as conn:
            versions = conn.execute(
                "SELECT file_type,telegram_file_id FROM archived_files WHERE request_id=41"
            ).fetchall()
        self.assertEqual(len(versions), 1)
        self.assertEqual(versions[0]["file_type"], "presentation_edited")
        self.assertEqual(versions[0]["telegram_file_id"], "edited-file-id")


if __name__ == "__main__":
    unittest.main()
