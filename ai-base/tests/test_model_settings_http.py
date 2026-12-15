"""Tests for the per-quant model settings API used by model_settings.js."""
import json
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

from core.app import App
from tests.helpers import FAKE_PREFIX, make_gguf
from web.server import make_server


class ModelSettingsHttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.base = Path(cls.tmp.name) / "base"
        cls.models = Path(cls.tmp.name) / "Models"
        snap = cls.models / "hub" / "models--unsloth--Demo-7B-GGUF" / "snapshots" / "abc"
        make_gguf(snap / "Demo-7B-Q4_K_M.gguf", arch="qwen3", ctx=32768, pad=100)
        snap2 = cls.models / "hub" / "models--unsloth--Other-7B-GGUF" / "snapshots" / "def"
        make_gguf(snap2 / "Other-7B-Q4_K_M.gguf", arch="qwen3", ctx=32768, pad=100)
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

    def test_catalog_returns_context_group(self):
        status, data = self._call("/api/config/catalog")
        self.assertEqual(status, 200)
        groups = data.get("catalog", [])
        names = [g["name"] for g in groups]
        self.assertIn("context", names)
        ctx = next(g for g in groups if g["name"] == "context")
        ids = [s["id"] for s in ctx["settings"]]
        self.assertIn("ctx_size", ids)
        self.assertIn("batch_size", ids)
        self.assertIn("kv_cache_type", ids)

    def test_values_endpoint_for_quant(self):
        key = "unsloth/Demo-7B-GGUF::Q4_K_M"
        status, data = self._call(f"/api/config/values?quant={key}")
        self.assertEqual(status, 200)
        values = data.get("values", [])
        ids = [v["id"] for v in values]
        self.assertIn("ctx_size", ids)
        # Each value has id, value, source, app_raw, quant_raw
        ctx_entry = next((v for v in values if v["id"] == "ctx_size"), None)
        self.assertIsNotNone(ctx_entry)
        self.assertIn("value", ctx_entry)
        self.assertIn("source", ctx_entry)

    def test_values_endpoint_for_app(self):
        status, data = self._call("/api/config/values?quant=_all")
        self.assertEqual(status, 200)
        values = data.get("values", [])
        self.assertGreater(len(values), 0)

    def test_set_and_clear_value(self):
        key = "unsloth/Demo-7B-GGUF::Q4_K_M"
        # Set an app-level value
        status, data = self._call("/api/config/value", {"scope": "app", "id": "ctx_size", "value": 8192})
        self.assertEqual(status, 200)
        self.assertTrue(data["ok"])
        # Verify it shows up in values
        status, data = self._call(f"/api/config/values?quant={key}")
        ctx = next(v for v in data["values"] if v["id"] == "ctx_size")
        self.assertEqual(ctx["value"], 8192)
        self.assertEqual(ctx["source"], "app default")
        # Clear it
        status, data = self._call("/api/config/clear", {"scope": "app", "id": "ctx_size"})
        self.assertEqual(status, 200)
        self.assertTrue(data["ok"])
        # Verify cleared — should be None / from model
        status, data = self._call(f"/api/config/values?quant={key}")
        ctx = next(v for v in data["values"] if v["id"] == "ctx_size")
        self.assertIsNone(ctx["value"])

    def test_set_quant_override_value(self):
        key = "unsloth/Demo-7B-GGUF::Q4_K_M"
        # Set a quant-level override (needs quant param)
        status, data = self._call("/api/config/value", {"scope": "quants", "quant": key, "id": "ctx_size", "value": 16384})
        self.assertEqual(status, 200)
        # Verify quant_raw is set and value resolves
        status, data = self._call(f"/api/config/values?quant={key}")
        ctx = next(v for v in data["values"] if v["id"] == "ctx_size")
        self.assertEqual(ctx["value"], 16384)
        self.assertIn(key, ctx.get("source", ""))

    def test_bad_value_is_refused(self):
        # ctx_size is int type with min=0; negative should fail
        status, data = self._call("/api/config/value", {"scope": "app", "id": "ctx_size", "value": -1})
        self.assertEqual(status, 400)
        self.assertIn("error", data)
        # kv_cache_type is choice; invalid value should fail
        status, data = self._call("/api/config/value", {"scope": "app", "id": "kv_cache_type", "value": "invalid_type"})
        self.assertEqual(status, 400)

    def test_preview_for_quant(self):
        key = "unsloth/Demo-7B-GGUF::Q4_K_M"
        # Set a value then preview
        self._call("/api/config/value", {"scope": "app", "id": "ctx_size", "value": 8192})
        status, data = self._call(f"/api/config/preview?quant={key}")
        self.assertEqual(status, 200)
        self.assertIn("command", data)
        self.assertIn("--ctx-size", data["command"])

    def test_clear_value_nonexistent(self):
        # Clearing a non-existent key should succeed silently
        status, data = self._call("/api/config/clear", {"scope": "app", "id": "nonexistent"})
        self.assertEqual(status, 200)
        self.assertTrue(data["ok"])

    def test_custom_text_isolated_between_quants(self):
        """Custom text saved for one quant shows in its preview, not another's."""
        key_a = "unsloth/Demo-7B-GGUF::Q4_K_M"
        key_b = "unsloth/Other-7B-GGUF::Q4_K_M"
        # Save custom text for quant A (custom scope stores per-quant)
        self._call("/api/config/value", {"scope": "custom", "quant": key_a, "id": "ctx_size", "value": "--jinja"})
        # Preview for A should include --jinja from custom text
        status, data = self._call(f"/api/config/preview?quant={key_a}")
        self.assertEqual(status, 200)
        self.assertIn("--jinja", data["command"])
        # Preview for B should NOT include --jinja (custom saved only for A)
        status, data = self._call(f"/api/config/preview?quant={key_b}")
        self.assertEqual(status, 200)
        self.assertNotIn("--jinja", data["command"])


if __name__ == "__main__":
    unittest.main()
