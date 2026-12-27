"""Tests for the hub API routes."""
import json
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

from core.app import App
from tests.helpers import FAKE_PREFIX, make_gguf
from web.server import make_server


class HubApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.base = Path(cls.tmp.name) / "base"
        cls.models = Path(cls.tmp.name) / "Models"
        snap = cls.models / "hub" / "models--unsloth--Demo-7B-GGUF" / "snapshots" / "abc"
        make_gguf(snap / "Demo-7B-Q4_K_M.gguf", arch="qwen3", ctx=32768, pad=100)
        cls.app = App(cls.base, launcher=lambda: (FAKE_PREFIX, None))
        cls.app.settings.update(models_dir=str(cls.models))
        cls.srv = make_server(cls.app)
        cls.port = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.app.server.stop()
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.tmp.cleanup()

    def _call(self, path, body=None, token=True):
        headers = {"X-Token": self.app.token} if token else {}
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}",
                                     method="POST" if body is not None else "GET",
                                     data=data, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())
        except Exception as e:
            return 500, {"error": str(e)}

    def test_models_dir_get(self):
        status, data = self._call("/api/models-dir")
        self.assertEqual(status, 200)
        self.assertIn("path", data)
        self.assertTrue(Path(data["path"]).is_dir())

    def test_models_dir_post_good_folder(self):
        new_dir = Path(self.tmp.name) / "NewModels"
        new_dir.mkdir()
        status, data = self._call("/api/models-dir", {"path": str(new_dir)})
        self.assertEqual(status, 200)
        self.assertEqual(data["path"], str(new_dir))

    def test_models_dir_post_bad_folder(self):
        status, data = self._call("/api/models-dir", {"path": "/nonexistent/folder/path"})
        self.assertEqual(status, 400)
        self.assertIn("error", data)

    def test_models_dir_post_blank(self):
        status, data = self._call("/api/models-dir", {"path": ""})
        self.assertEqual(status, 400)
        self.assertIn("error", data)

    def test_progress_when_idle(self):
        status, data = self._call("/api/hf/progress")
        self.assertEqual(status, 200)
        self.assertEqual(data["state"], "idle")


if __name__ == "__main__":
    unittest.main()
