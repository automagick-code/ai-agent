import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from core import chat, server
from core.command import build_args
from tests.helpers import FAKE_PREFIX, make_gguf
from web import api


def wait_for(srv, state, timeout=10):
    end = time.time() + timeout
    while time.time() < end:
        if srv.status()["state"] == state:
            return True
        time.sleep(0.05)
    return False


class BuildCommandTests(unittest.TestCase):
    def test_command_shape(self):
        cmd = server.build_command(["llama-server.exe"], "m.gguf", 8080,
                                   ["--mmproj", "p.gguf", "--jinja", "--ctx-size", "8192"])
        self.assertEqual(cmd[0], "llama-server.exe")
        for pair in (("--model", "m.gguf"), ("--port", "8080")):
            self.assertEqual(cmd[cmd.index(pair[0]) + 1], pair[1])
        self.assertIn("--jinja", cmd)
        self.assertIn("--ctx-size", cmd)
        # host is added by default
        idx = cmd.index("--host")
        self.assertEqual(cmd[idx + 1], "127.0.0.1")

    def test_args_dedup(self):
        # If --port and --ctx-size are already in args, don't add them again
        cmd = server.build_command(["x"], "m", 8080,
                                   ["--port", "9999", "--ctx-size", "16384"])
        self.assertEqual(cmd[cmd.index("--port") + 1], "9999")
        self.assertEqual(cmd[cmd.index("--ctx-size") + 1], "16384")

    def test_no_args(self):
        cmd = server.build_command(["x"], "m", 8080, [])
        self.assertNotIn("--ctx-size", cmd)

    def test_mmproj_in_command_exactly_once(self):
        """Loading a quant with an mmproj file puts --mmproj in the command exactly once."""
        cmd = server.build_command(
            ["llama-server.exe"], "m.gguf", 8080,
            ["--mmproj", "models/mmproj.gguf", "--ctx-size", "4096"]
        )
        self.assertEqual(cmd.count("--mmproj"), 1)
        idx = cmd.index("--mmproj")
        self.assertEqual(cmd[idx + 1], "models/mmproj.gguf")


class ServerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.dir = Path(self.tmp.name)
        self.model = make_gguf(self.dir / "M-Q4_K_M.gguf")
        self.srv = server.ModelServer(lambda: (FAKE_PREFIX, None), self.dir / "logs" / "s.log", ready_timeout=15)

    def tearDown(self):
        self.srv.stop()
        self.tmp.cleanup()

    def test_start_chat_stop(self):
        self.srv.start(str(self.model), args=["--ctx-size", "4096", "--gpu-layers", "10"])
        self.assertEqual(self.srv.status()["state"], "starting")
        self.assertTrue(wait_for(self.srv, "ready"))
        st = self.srv.status()
        self.assertEqual((st["ctx"], st["gpu_layers"]), (4096, 10))
        self.assertTrue(st["pid"])
        events = list(chat.stream_chat(st["port"], [{"role": "user", "content": "hi"}]))
        kinds = [e["type"] for e in events]
        self.assertEqual(kinds[0], "reasoning")
        self.assertEqual("".join(e["text"] for e in events if e["type"] == "content"), "Hello world [1 msgs]")
        self.assertIn("--ctx-size", self.srv.log_path.read_text())
        self.srv.stop()
        self.assertEqual(self.srv.status()["state"], "idle")

    def test_loading_state_lasts_until_health_is_ok(self):
        with mock.patch.dict(os.environ, {"FAKE_DELAY": "1.0"}):
            self.srv.start(str(self.model), args=["--ctx-size", "2048"])
        time.sleep(0.4)
        self.assertEqual(self.srv.status()["state"], "starting")
        self.assertTrue(wait_for(self.srv, "ready"))

    def test_crash_reports_error_with_log(self):
        with mock.patch.dict(os.environ, {"FAKE_CRASH": "1"}):
            self.srv.start(str(self.model), args=["--ctx-size", "2048"])
        self.assertTrue(wait_for(self.srv, "error"))
        st = self.srv.status()
        self.assertIn("exited", st["message"])
        self.assertIn("failed to load model", st["error"])

    def test_cannot_start_twice_and_bad_inputs(self):
        self.srv.start(str(self.model), args=["--ctx-size", "2048"])
        with self.assertRaises(ValueError):
            self.srv.start(str(self.model), args=["--ctx-size", "2048"])
        self.srv.stop()
        with self.assertRaises(ValueError):
            self.srv.start(str(self.dir / "missing.gguf"), args=["--ctx-size", "2048"])

    def test_missing_server_executable_is_a_clear_error(self):
        def no_server():
            raise ValueError("llama-server was not found. Set its path in Settings.")
        srv = server.ModelServer(no_server, self.dir / "l.log")
        with self.assertRaisesRegex(ValueError, "not found"):
            srv.start(str(self.model), args=["--ctx-size", "2048"])

    def test_chat_to_dead_port_is_a_clear_error(self):
        with self.assertRaisesRegex(ValueError, "Could not reach"):
            list(chat.stream_chat(server.free_port(), [{"role": "user", "content": "x"}], timeout=2))

    def test_start_with_args_list(self):
        # Verify the args-based API works correctly.
        self.srv.start(str(self.model), args=["--ctx-size", "5120", "--gpu-layers", "15"])
        self.assertTrue(wait_for(self.srv, "ready"))
        st = self.srv.status()
        self.assertEqual(st["ctx"], 5120)
        self.assertEqual(st["gpu_layers"], 15)
        self.srv.stop()

    def test_message_validation(self):
        for bad in (None, [], [{"role": "tool", "content": "x"}], [{"role": "user", "content": 5}]):
            with self.assertRaises(ValueError):
                chat.validate_messages(bad)
        self.assertEqual(chat.validate_messages([{"role": "user", "content": "x", "extra": 1}]),
                         [{"role": "user", "content": "x"}])

    def test_all_saved_settings_in_launched_command(self):
        """Quant's settings beat all-models; each flag once."""
        from core.app import App
        app = App(Path(tempfile.mkdtemp()), launcher=lambda: (FAKE_PREFIX, None))
        # Save ctx_size at app level and override at quant level.
        mc = app.model_config
        mc.set_value("app", "ctx_size", 4096)
        mc.set_value("quants", "test/model::Q4", {"ctx_size": 8192, "gpu_layers": 35})
        # Simulate build_args output (same as preview/load).
        layers = mc.layers("test/model::Q4")
        args, _ = build_args(api.ALL_CATALOG, layers, custom="--jinja")
        self.assertIn("--ctx-size", args)
        # ctx_size should be 8192 (quant beats app).
        idx = args.index("--ctx-size")
        self.assertEqual(args[idx + 1], "8192")
        self.assertIn("--gpu-layers", args)
        self.assertEqual(args[args.index("--gpu-layers") + 1], "35")
        self.assertIn("--jinja", args)
        # Each flag appears exactly once.
        self.assertEqual(args.count("--ctx-size"), 1)
        self.assertEqual(args.count("--gpu-layers"), 1)
        self.assertEqual(args.count("--jinja"), 1)


if __name__ == "__main__":
    unittest.main()
