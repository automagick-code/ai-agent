"""Star route: set, clear, unknown key, and MoE expert info."""
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from core.app import App
from tests.helpers import FAKE_PREFIX, make_gguf
from web.server import make_server


class StarTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.base, cls.models = Path(cls.tmp.name) / "base", Path(cls.tmp.name) / "Models"
        snap = cls.models / "hub" / "models--unsloth--Demo-7B-GGUF" / "snapshots" / "abc"
        make_gguf(snap / "Demo-7B-Q4_K_M.gguf", arch="qwen3", ctx=32768, pad=100)
        cls.app = App(cls.base, launcher=lambda: (FAKE_PREFIX, None))
        cls.app.settings.update(models_dir=str(cls.models))
        cls.srv = make_server(cls.app)
        cls.port = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.key = cls.app.get_scan()["models"][0]["quants"][0]["key"]

    @classmethod
    def tearDownClass(cls):
        cls.app.server.stop()
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.tmp.cleanup()

    def call(self, path, body=None):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", method="POST" if body is not None else "GET",
                                     data=json.dumps(body).encode() if body is not None else None,
                                     headers={"X-Token": self.app.token})
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.loads(r.read())

    def call_error(self, path, body=None):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", method="POST" if body is not None else "GET",
                                     data=json.dumps(body).encode() if body is not None else None,
                                     headers={"X-Token": self.app.token})
        try:
            urllib.request.urlopen(req, timeout=10)
        except urllib.error.HTTPError as e:
            return e.code

    def test_star_sets_and_clears(self):
        # Star the quant
        res = self.call("/api/star", {"quant": self.key})
        self.assertEqual(res["starred"], self.key)
        # Verify via GET /api/models
        models = self.call("/api/models")
        self.assertEqual(models["starred"], self.key)
        # Star the same key again → clears
        res = self.call("/api/star", {"quant": self.key})
        self.assertEqual(res["starred"], "")
        models = self.call("/api/models")
        self.assertEqual(models["starred"], "")

    def test_unknown_key_returns_404(self):
        code = self.call_error("/api/star", {"quant": "nonexistent::key"})
        self.assertEqual(code, 404)


class ExpertsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.base, cls.models = Path(cls.tmp.name) / "base", Path(cls.tmp.name) / "Models"
        snap = cls.models / "hub" / "models--test--MoE48-GGUF" / "snapshots" / "abc"
        make_gguf(snap / "MoE48-Q4_K_M.gguf", arch="qwen3", ctx=32768, pad=100, experts=48)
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

    def call(self, path, body=None):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", method="POST" if body is not None else "GET",
                                     data=json.dumps(body).encode() if body is not None else None,
                                     headers={"X-Token": self.app.token})
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.loads(r.read())

    def test_moe_expert_count(self):
        models = self.call("/api/models")
        moe_model = next(m for m in models["models"] if "MoE48" in m["name"])
        self.assertEqual(moe_model["info"]["experts"], 48)


if __name__ == "__main__":
    unittest.main()
