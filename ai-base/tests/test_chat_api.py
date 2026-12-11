"""Tests for the chat API routes (chat-options, prompts)."""
import json
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

from core.app import App
from tests.helpers import FAKE_PREFIX, make_gguf
from web.server import make_server


class ChatApiTests(unittest.TestCase):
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

    def test_chat_options_get(self):
        status, data = self._call("/api/chat-options")
        self.assertEqual(status, 200)
        self.assertEqual(data["chat_mode"], "agent")
        self.assertIn("tools", data)
        self.assertIn("mcp_config", data)
        # Check tool structure
        tool_ids = [t["id"] for t in data["tools"]]
        self.assertIn("get_info", tool_ids)
        self.assertIn("write_file", tool_ids)

    def test_chat_options_post_valid(self):
        status, data = self._call("/api/chat-options", {
            "chat_mode": "llama",
            "tools": ["read_file", "grep_search"],
            "mcp_config": "/path/to/config.json",
        })
        self.assertEqual(status, 200)
        self.assertEqual(data["chat_mode"], "llama")
        self.assertEqual(len(data["tools"]), 7)
        read_tool = next(t for t in data["tools"] if t["id"] == "read_file")
        self.assertTrue(read_tool["on"])
        grep_tool = next(t for t in data["tools"] if t["id"] == "grep_search")
        self.assertTrue(grep_tool["on"])
        self.assertEqual(data["mcp_config"], "/path/to/config.json")

    def test_chat_options_post_bad_mode(self):
        status, data = self._call("/api/chat-options", {"chat_mode": "invalid"})
        self.assertEqual(status, 400)
        self.assertIn("error", data)

    def test_chat_options_post_filter_unknown_tools(self):
        status, data = self._call("/api/chat-options", {
            "tools": ["read_file", "nonexistent_tool"],
        })
        self.assertEqual(status, 200)
        # Only known tools should remain
        on_tools = [t["id"] for t in data["tools"] if t["on"]]
        self.assertIn("read_file", on_tools)
        self.assertNotIn("nonexistent_tool", on_tools)

    def test_prompt_get_default(self):
        status, data = self._call("/api/prompt")
        self.assertEqual(status, 200)
        self.assertIn("text", data)
        self.assertIn("own", data)

    def test_prompt_save_and_read(self):
        quant_key = "unsloth/Demo-7B-GGUF::Q4_K_M"
        # Save a custom prompt
        status, data = self._call("/api/prompt", {
            "quant": quant_key,
            "text": "You are a helpful assistant.",
        })
        self.assertEqual(status, 200)
        self.assertEqual(data["text"], "You are a helpful assistant.")
        self.assertTrue(data["own"])
        # Read it back
        status, data = self._call("/api/prompt?quant=" + quant_key)
        self.assertEqual(status, 200)
        self.assertEqual(data["text"], "You are a helpful assistant.")

    def test_prompt_use_default(self):
        quant_key = "unsloth/Demo-7B-GGUF::Q4_K_M"
        # First save a custom prompt
        self._call("/api/prompt", {"quant": quant_key, "text": "Custom text"})
        # Then use default
        status, data = self._call("/api/prompt", {
            "quant": quant_key,
            "use_default": True,
        })
        self.assertEqual(status, 200)
        self.assertFalse(data["own"])

    def test_prompt_too_long_rejected(self):
        status, data = self._call("/api/prompt", {
            "text": "x" * 100001,
        })
        self.assertEqual(status, 400)

    def test_requests_returns_list(self):
        status, data = self._call("/api/requests")
        self.assertEqual(status, 200)
        self.assertIn("url", data)
        self.assertIsInstance(data["items"], list)
