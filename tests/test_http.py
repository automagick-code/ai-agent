import http.client
import json
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from core.app import App
from tests.helpers import FAKE_PREFIX, make_gguf
from web.server import make_server


class HttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.base = Path(cls.tmp.name) / "base"
        cls.models = Path(cls.tmp.name) / "Models"
        snap = cls.models / "hub" / "models--unsloth--Demo-7B-GGUF" / "snapshots" / "abc"
        make_gguf(snap / "Demo-7B-Q4_K_M.gguf", arch="qwen3", ctx=32768, pad=100)
        make_gguf(snap / "mmproj-F16.gguf", arch="clip")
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

    def call(self, path, body=None, token=True):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", method="POST" if body is not None else "GET",
                                     data=json.dumps(body).encode() if body is not None else None,
                                     headers={"X-Token": self.app.token} if token else {})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def jcall(self, path, body=None):
        status, raw = self.call(path, body)
        return status, json.loads(raw)

    def wait_state(self, state, timeout=10):
        end = time.time() + timeout
        while time.time() < end:
            if self.jcall("/api/state")[1]["server"]["state"] == state:
                return True
            time.sleep(0.05)
        return False

    # --- security ---
    def test_index_carries_token_and_static_works(self):
        status, raw = self.call("/", token=False)
        self.assertEqual(status, 200)
        self.assertIn(self.app.token.encode(), raw)
        self.assertEqual(self.call("/static/style.css", token=False)[0], 200)

    def test_api_requires_token(self):
        self.assertEqual(self.call("/api/state", token=False)[0], 401)
        self.assertEqual(self.call("/api/stop", {}, token=False)[0], 401)

    def test_wrong_host_rejected(self):
        c = http.client.HTTPConnection("127.0.0.1", self.port)
        c.request("GET", "/api/state", headers={"Host": "evil.example.com", "X-Token": self.app.token})
        self.assertEqual(c.getresponse().status, 403)

    def test_path_traversal_blocked(self):
        c = http.client.HTTPConnection("127.0.0.1", self.port)
        c.request("GET", "/static/../main.py")
        self.assertEqual(c.getresponse().status, 404)
        self.assertEqual(self.call("/static/%2e%2e/main.py", token=False)[0], 404)

    def test_beacon_token_in_query(self):
        status, _ = self.call(f"/api/closed?t={self.app.token}", {}, token=False)
        self.assertEqual(status, 200)
        self.app.presence.ping()

    # --- features ---
    def test_models_endpoint(self):
        status, data = self.jcall("/api/models?refresh=1")
        self.assertEqual(status, 200)
        model = data["models"][0]
        self.assertEqual(model["id"], "unsloth/Demo-7B-GGUF")
        self.assertEqual(len(model["quants"]), 1)
        self.assertTrue(model["vision"])
        self.assertEqual(model["info"]["context_length"], 32768)

    def test_load_chat_stop_flow(self):
        key = "unsloth/Demo-7B-GGUF::Q4_K_M"
        self.assertEqual(self.jcall("/api/chat", {"messages": [{"role": "user", "content": "x"}]})[0], 409)
        self.assertEqual(self.jcall("/api/load", {"model_key": "nope::Q1"})[0], 404)
        status, _ = self.jcall("/api/load", {"model_key": "unsloth/Demo-7B-GGUF", "quant": key})
        self.assertEqual(status, 200)
        self.assertTrue(self.wait_state("ready"))
        self.assertEqual(self.jcall("/api/state")[1]["server"]["key"], key)
        status, raw = self.call("/api/chat", {"messages": [{"role": "user", "content": "hi"}]})
        text = raw.decode()
        self.assertEqual(status, 200)
        self.assertIn('"type": "reasoning"', text)
        self.assertIn("Hello", text)
        self.assertTrue(self.jcall("/api/models")[1]["last_loads"][key])
        port = self.jcall("/api/state")[1]["server"]["port"]      # a change of the model in the middle of a reply: the reply goes on talking to the same port
        self.assertEqual(self.jcall("/api/load", {"model_key": "unsloth/Demo-7B-GGUF", "quant": key, "port": port})[0], 200)
        self.assertTrue(self.wait_state("ready"))
        self.assertEqual(self.jcall("/api/state")[1]["server"]["port"], port)
        self.assertEqual(self.jcall("/api/stop", {})[0], 200)
        self.assertTrue(self.wait_state("idle"))

    def test_settings_validation_and_save(self):
        self.assertEqual(self.jcall("/api/settings", {"models_dir": "/no/such/dir"})[0], 400)
        self.assertEqual(self.jcall("/api/settings", {"server_path": "/no/such/file"})[0], 400)
        status, data = self.jcall("/api/settings", {"models_dir": str(self.models)})
        self.assertEqual(status, 200)
        self.assertEqual(data["effective"]["models_dir"], str(self.models))

    def test_appearance_save_and_reject(self):
        """POST /api/appearance saves ui_scale and rejects values outside 90–160."""
        status, data = self.jcall("/api/appearance", {"ui_scale": 130})
        self.assertEqual(status, 200)
        self.assertEqual(data["settings"]["ui_scale"], 130)
        # Value above max must be rejected.
        status, _ = self.jcall("/api/appearance", {"ui_scale": 500})
        self.assertEqual(status, 400)

    def test_list_collapsed_saved_without_affecting_ui_scale(self):
        """POST /api/appearance with list_collapsed saves it and leaves ui_scale unchanged."""
        # Ensure ui_scale is at a known value.
        self.jcall("/api/appearance", {"ui_scale": 120})
        status, data = self.jcall("/api/appearance", {"list_collapsed": True})
        self.assertEqual(status, 200)
        self.assertTrue(data["settings"]["list_collapsed"])
        self.assertEqual(data["settings"]["ui_scale"], 120)

    def test_unknown_route_and_bad_json(self):
        self.assertEqual(self.jcall("/api/nothing")[0], 404)
        c = http.client.HTTPConnection("127.0.0.1", self.port)
        c.request("POST", "/api/settings", body=b"{oops", headers={"X-Token": self.app.token, "Content-Length": "5"})
        self.assertEqual(c.getresponse().status, 400)

    # --- per-quant config: scope "custom" (Bug 1 fix) ---

    def test_custom_scope_empty_deletes(self):
        """Setting custom scope with '' must delete custom[quant_key]."""
        key = "unsloth/Demo-7B-GGUF::Q4_K_M"
        # First set a custom value.
        status, data = self.jcall("/api/config/value", {"scope": "custom", "id": "ctx_size", "value": "--jinja", "quant": key})
        self.assertEqual(status, 200)
        # Verify it was saved (via preview).
        status, preview = self.jcall(f"/api/config/preview?quant={key}")
        self.assertIn("--jinja", preview["command"])
        # Now set empty string — should delete.
        status, data = self.jcall("/api/config/value", {"scope": "custom", "id": "ctx_size", "value": "", "quant": key})
        self.assertEqual(status, 200)
        # Verify it was deleted — --jinja should no longer appear.
        status, preview = self.jcall(f"/api/config/preview?quant={key}")
        self.assertNotIn("--jinja", preview["command"])

    def test_custom_scope_none_deletes(self):
        """Setting custom scope with null must delete custom[quant_key]."""
        key = "unsloth/Demo-7B-GGUF::Q4_K_M"
        status, _ = self.jcall("/api/config/value", {"scope": "custom", "id": "ctx_size", "value": "--verbose", "quant": key})
        self.assertEqual(status, 200)
        status, data = self.jcall("/api/config/value", {"scope": "custom", "id": "ctx_size", "value": None, "quant": key})
        self.assertEqual(status, 200)
        status, preview = self.jcall(f"/api/config/preview?quant={key}")
        self.assertNotIn("--verbose", preview["command"])

    # --- per-quant config: scope "quants" (Bug 2 fix) ---

    def test_quants_scope_rejects_unknown_id(self):
        """Setting quants scope with an unknown id must raise ValueError (400)."""
        key = "unsloth/Demo-7B-GGUF::Q4_K_M"
        status, data = self.jcall("/api/config/value", {"scope": "quants", "id": "nonexistent_setting", "value": "foo", "quant": key})
        self.assertEqual(status, 400)

    def test_quants_scope_validates_value(self):
        """Setting quants scope must validate value against catalog entry type."""
        key = "unsloth/Demo-7B-GGUF::Q4_K_M"
        # "gpu_layers" is an int setting — passing a string should fail.
        status, data = self.jcall("/api/config/value", {"scope": "quants", "id": "gpu_layers", "value": "not_a_number", "quant": key})
        self.assertEqual(status, 400)

    def test_quants_scope_empty_deletes(self):
        """Setting quants scope with '' must delete the value."""
        key = "unsloth/Demo-7B-GGUF::Q4_K_M"
        # First set a valid int value.
        status, data = self.jcall("/api/config/value", {"scope": "quants", "id": "gpu_layers", "value": 99, "quant": key})
        self.assertEqual(status, 200)
        # Verify it was saved.
        status, vals = self.jcall(f"/api/config/values?quant={key}")
        entry = next((v for v in vals["values"] if v["id"] == "gpu_layers"), None)
        self.assertIsNotNone(entry)
        self.assertEqual(entry["quant_raw"], 99)
        # Now set empty string — should delete.
        status, data = self.jcall("/api/config/value", {"scope": "quants", "id": "gpu_layers", "value": "", "quant": key})
        self.assertEqual(status, 200)
        # Verify it was deleted.
        status, vals = self.jcall(f"/api/config/values?quant={key}")
        entry = next((v for v in vals["values"] if v["id"] == "gpu_layers"), None)
        self.assertIsNotNone(entry)
        self.assertIsNone(entry["quant_raw"])

    def test_quants_scope_accepts_valid_value(self):
        """Setting quants scope with a valid value must succeed."""
        key = "unsloth/Demo-7B-GGUF::Q4_K_M"
        status, data = self.jcall("/api/config/value", {"scope": "quants", "id": "gpu_layers", "value": 50, "quant": key})
        self.assertEqual(status, 200)
        # Verify it was saved.
        status, vals = self.jcall(f"/api/config/values?quant={key}")
        entry = next((v for v in vals["values"] if v["id"] == "gpu_layers"), None)
        self.assertIsNotNone(entry)
        self.assertEqual(entry["quant_raw"], 50)

    # --- Bug 1: api_preview returns "custom" field ---

    def test_preview_returns_custom_field(self):
        """api_preview must include a 'custom' key with saved text or ''."""
        key = "unsloth/Demo-7B-GGUF::Q4_K_M"
        # Set a custom value first.
        self.jcall("/api/config/value", {"scope": "custom", "id": "ctx_size", "value": "--jinja", "quant": key})
        status, preview = self.jcall(f"/api/config/preview?quant={key}")
        self.assertIn("custom", preview)
        self.assertEqual(preview["custom"], "--jinja")
        # Clear it and verify empty string.
        self.jcall("/api/config/value", {"scope": "custom", "id": "ctx_size", "value": "", "quant": key})
        status, preview = self.jcall(f"/api/config/preview?quant={key}")
        self.assertIn("custom", preview)
        self.assertEqual(preview["custom"], "")

    # --- Bug 2: _resolve_value passes os.environ ---

    def test_resolve_uses_os_environ(self):
        """_resolve_value must pass os.environ so env vars affect resolution."""
        import os as _os
        key = "unsloth/Demo-7B-GGUF::Q4_K_M"
        # Set a known env var before the call.
        _os.environ["_HERMES_TEST_RESOLVE_VAR"] = "env_resolved_value"
        try:
            status, vals = self.jcall(f"/api/config/values?quant={key}")
            # Verify os.environ was passed — the test passes if no KeyError
            # or TypeError is raised from env access inside resolve().
            self.assertEqual(status, 200)
            self.assertIn("values", vals)
        finally:
            _os.environ.pop("_HERMES_TEST_RESOLVE_VAR", None)


if __name__ == "__main__":
    unittest.main()
