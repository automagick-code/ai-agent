"""The Terminal command box and the play button must use the same full command and the same port."""
import json
import tempfile
import threading
import time
import unittest
import urllib.request
from pathlib import Path

from core.app import App
from tests.helpers import FAKE_PREFIX, make_gguf
from web.server import make_server


class LaunchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.base, cls.models = Path(cls.tmp.name) / "base", Path(cls.tmp.name) / "Models"
        snap = cls.models / "hub" / "models--unsloth--Demo-7B-GGUF" / "snapshots" / "abc"
        make_gguf(snap / "Demo-7B-Q4_K_M.gguf", arch="qwen3", ctx=32768, pad=100)
        make_gguf(snap / "mmproj-F16.gguf", arch="clip")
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

    def preview(self, extra=""):
        return self.call(f"/api/config/preview?quant={self.key}{extra}")

    def test_command_has_model_mmproj_host_and_port(self):
        p = self.preview()
        self.assertIn("Demo-7B-Q4_K_M.gguf", p["parts"]["base"])
        self.assertIn("--mmproj", p["parts"]["base"])
        self.assertIn("--host 127.0.0.1", p["parts"]["base"])
        self.assertIn(f"--port {p['port']}", p["command"])

    def test_mmproj_can_be_left_out(self):
        self.assertNotIn("--mmproj", self.preview("&mmproj=0")["command"])

    def test_same_port_every_preview(self):
        self.assertEqual(self.preview()["port"], self.preview()["port"])

    def test_settings_and_custom_are_separate_parts(self):
        self.call("/api/config/value", {"scope": "quants", "id": "ctx_size", "value": 8192, "quant": self.key})
        self.call("/api/config/value", {"scope": "custom", "id": "custom_args", "value": "--jinja", "quant": self.key})
        p = self.preview()
        self.assertIn("8192", p["parts"]["settings"])
        self.assertEqual(p["parts"]["custom"], "--jinja")
        self.assertNotIn("--jinja", p["parts"]["settings"])
        self.call("/api/config/clear", {"scope": "quants", "id": "ctx_size", "quant": self.key})
        self.call("/api/config/clear", {"scope": "custom", "id": "custom_args", "quant": self.key})

    def test_load_uses_the_previewed_port_and_command(self):
        shown = self.preview()
        self.call("/api/load", {"model_key": "x", "quant": self.key})
        end = time.time() + 10
        while time.time() < end and self.call("/api/state")["server"]["state"] != "ready":
            time.sleep(0.05)
        st = self.call("/api/state")["server"]
        self.assertEqual(st["port"], shown["port"])
        self.assertIn(shown["command"], self.app.server.tail_log(3))   # the log's first line is the command
        self.call("/api/stop", {})
        end = time.time() + 10
        while time.time() < end and self.call("/api/state")["server"]["state"] != "idle":
            time.sleep(0.05)
        self.assertNotEqual(self.preview()["port"], 0)

    def test_typed_port_wins_and_is_not_doubled(self):
        self.call("/api/config/value", {"scope": "custom", "id": "custom_args", "value": "--port 9123", "quant": self.key})
        p = self.preview()
        self.assertEqual(p["port"], 9123)
        self.assertEqual(p["command"].count("--port"), 1)
        self.call("/api/config/clear", {"scope": "custom", "id": "custom_args", "quant": self.key})

    def test_template_args_appear_before_model_own_in_preview(self):
        self.call("/api/config/value", {"scope": "custom", "id": "custom_args", "value": "--jinja", "quant": "_all"})
        self.call("/api/config/value", {"scope": "custom", "id": "custom_args", "value": "--log-idle", "quant": self.key})
        p = self.preview()
        # Template arg comes before the quant's own custom in the parts.
        self.assertIn("--jinja", p["parts"]["template"])
        self.assertIn("--log-idle", p["parts"]["custom"])
        self.call("/api/config/clear", {"scope": "custom", "id": "custom_args", "quant": "_all"})
        self.call("/api/config/clear", {"scope": "custom", "id": "custom_args", "quant": self.key})

    def test_template_args_in_load_command(self):
        self.call("/api/config/value", {"scope": "custom", "id": "custom_args", "value": "--jinja", "quant": "_all"})
        shown = self.preview()
        self.assertIn("--jinja", shown["command"])
        self.call("/api/load", {"model_key": "x", "quant": self.key})
        end = time.time() + 10
        while time.time() < end and self.call("/api/state")["server"]["state"] != "ready":
            time.sleep(0.05)
        self.assertIn("--jinja", self.app.server.tail_log(3))
        self.call("/api/stop", {})
        self.call("/api/config/clear", {"scope": "custom", "id": "custom_args", "quant": "_all"})

    def test_preview_with_no_quant_returns_placeholder(self):
        p = self.call("/api/config/preview")
        # With no quant param, preview returns placeholder values.
        self.assertIn("<model>", p["command"])
        self.assertEqual(p["port"], "<port>")
        self.assertIn("template", p["parts"])

    def test_preview_with_no_quant_contains_template_args(self):
        self.call("/api/config/value", {"scope": "custom", "id": "custom_args", "value": "--jinja", "quant": "_all"})
        p = self.call("/api/config/preview")
        self.assertIn("--jinja", p["command"])
        self.assertIn("<model>", p["command"])
        self.assertEqual(p["port"], "<port>")
        self.call("/api/config/clear", {"scope": "custom", "id": "custom_args", "quant": "_all"})


if __name__ == "__main__":
    unittest.main()
