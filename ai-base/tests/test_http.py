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
        self.assertEqual(self.jcall("/api/load", {"model_key": key, "ctx": "lots"})[0], 400)
        status, _ = self.jcall("/api/load", {"model_key": key, "ctx": 4096, "gpu_layers": 20, "use_mmproj": True})
        self.assertEqual(status, 200)
        self.assertTrue(self.wait_state("ready"))
        self.assertEqual(self.jcall("/api/state")[1]["server"]["key"], key)
        status, raw = self.call("/api/chat", {"messages": [{"role": "user", "content": "hi"}]})
        text = raw.decode()
        self.assertEqual(status, 200)
        self.assertIn('"type": "reasoning"', text)
        self.assertIn("Hello", text)
        self.assertEqual(self.jcall("/api/models")[1]["last_loads"][key]["ctx"], 4096)
        self.assertIn("--mmproj", self.jcall("/api/log")[1]["log"])
        self.assertEqual(self.jcall("/api/stop", {})[0], 200)
        self.assertTrue(self.wait_state("idle"))

    def test_settings_validation_and_save(self):
        self.assertEqual(self.jcall("/api/settings", {"models_dir": "/no/such/dir"})[0], 400)
        self.assertEqual(self.jcall("/api/settings", {"server_path": "/no/such/file"})[0], 400)
        self.assertEqual(self.jcall("/api/settings", {"models_dir": str(self.models), "max_tokens": 0})[0], 400)
        status, data = self.jcall("/api/settings", {"models_dir": str(self.models), "max_tokens": 1024})
        self.assertEqual(status, 200)
        self.assertEqual(data["settings"]["max_tokens"], 1024)
        self.assertEqual(data["effective"]["models_dir"], str(self.models))

    def test_unknown_route_and_bad_json(self):
        self.assertEqual(self.jcall("/api/nothing")[0], 404)
        c = http.client.HTTPConnection("127.0.0.1", self.port)
        c.request("POST", "/api/settings", body=b"{oops", headers={"X-Token": self.app.token, "Content-Length": "5"})
        self.assertEqual(c.getresponse().status, 400)


if __name__ == "__main__":
    unittest.main()
