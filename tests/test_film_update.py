"""ffmpeg among the updates: a part like the others, when the app got it itself (12-27)."""
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from core import updates
from core.app import App
from core.video import ffmpeg, jobs
from web import api_updates


class Film(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(d.cleanup)
        self.app, self.got = App(Path(d.name)), []
        for p in (mock.patch("web.api_updates.own_look"), mock.patch.object(ffmpeg, "newest", lambda get=None: {"tag": "8.0.10", "at": "2026-12-01T", "date": "2026-12-01", "files": [{"size": 110_000_000}]}), mock.patch.object(ffmpeg, "install", self.install)):
            p.start()
            self.addCleanup(p.stop)
        updates.store(self.app).update(first=1.0)

    def install(self, base, tell=None, stop=None, get=None):
        self.got.append(1)
        self.here("8.0.10")
        return "8.0.10"

    def here(self, tag):
        top = ffmpeg.home(self.app.base) / "program"
        top.mkdir(parents=True, exist_ok=True)
        (top / "ffmpeg").write_text("x")
        (top / "from.json").write_text(json.dumps({"tag": tag}))

    def row(self):
        return next((p for p in api_updates.status(self.app, {})["parts"] if p["id"] == "ffmpeg"), None)

    def day(self):
        updates.store(self.app).update(looked=0, later={})
        api_updates.tick(self.app)

    def test_not_a_part_when_it_is_not_ours(self):
        self.assertIsNone(self.row())

    def test_by_itself(self):
        self.here("8.0.9")
        with mock.patch.object(jobs, "busy", lambda: True):       # not while a video is worked on
            self.day()
        self.assertEqual((self.got, self.row()["open"]), ([], True))
        self.day()
        self.day()
        self.assertEqual((len(self.got), self.row()["now"], self.row()["open"]), (1, "8.0.10", False))
        self.assertIn("ffmpeg (videos) was updated from 8.0.9 to 8.0.10.", [n["text"] for n in updates.store(self.app).load()["news"]])

    def test_switch_off_and_the_button(self):
        self.here("8.0.9")
        api_updates.post(self.app, {"body": {"alone": {"id": "ffmpeg", "on": False}}})
        self.day()
        self.assertEqual((self.got, self.row()["alone"]), ([], False))
        api_updates.post(self.app, {"body": {"get": "ffmpeg"}})
        end = time.time() + 5
        while (self.row()["now"] != "8.0.10" or api_updates._now["text"]) and time.time() < end:
            time.sleep(.02)
        self.assertEqual(self.row()["now"], "8.0.10")


if __name__ == "__main__":
    unittest.main()
