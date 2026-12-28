"""The routes behind the Speed part and "Read the model's page" (web/api_speed.py, web/api_modelpage.py)."""
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from core import hf, research
from core.app import App
from tests.helpers import make_gguf
from tests.test_modelpage import card
from tests.test_speed import FAKE, HELP
from web import api, api_bench, api_speed

KEY = "unsloth/Qwen3.5-35B-A3B-GGUF::Q4_K_M"


class Routes(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        root = Path(self.tmp.name)
        (root / "card.json").write_text('{"idle": 700, "total": 12288, "used": 700}')
        make_gguf(root / "Models" / "hub" / "models--unsloth--Qwen3.5-35B-A3B-GGUF" / "snapshots" / "a" / "Qwen3.5-35B-A3B-Q4_K_M.gguf", arch="qwen35moe", experts=64)
        self.env = mock.patch.dict(os.environ, {"FAKE_CARD": str(root / "card.json"), "FAKE_HELP": str(HELP), "FAKE_SLOW": "0.05"})
        self.env.start()
        self.app = App(root / "base", launcher=lambda: (FAKE, None))
        self.app.settings.update(models_dir=str(root / "Models"))

    def tearDown(self):
        if getattr(self.app, "speed_tuner", None):
            self.app.speed_tuner.cancel()
            self.app.speed_tuner.wait(20)
        self.app.server.stop()
        self.env.stop()
        self.tmp.cleanup()

    def call(self, method, path, **data):
        return api.ROUTES[method, path](self.app, {"query": data, "body": data})

    def ready(self):
        end = time.time() + 20
        while self.app.server.status()["state"] != "ready" and time.time() < end:
            time.sleep(0.05)
        return self.app.server.status()

    def test_quick_blocks_loading_and_chat_and_brings_the_model_back(self):
        self.call("POST", "/api/load", quant=KEY)
        self.ready()
        sid = api_speed.start_quick(self.app)                  # no name given: the loaded model
        self.assertTrue(api_speed.busy(self.app))
        with self.assertRaisesRegex(ValueError, "speed test is running"):
            self.call("POST", "/api/load", quant=KEY)
        with self.assertRaisesRegex(ValueError, "speed test is running"):
            self.call("POST", "/api/chat", messages=[{"role": "user", "content": "hi"}])
        with self.assertRaisesRegex(ValueError, "already running"):
            self.call("POST", "/api/speed/start", quant=KEY)
        self.assertEqual(self.call("GET", "/api/speed", quant=KEY)["sid"], sid)
        self.call("POST", "/api/speed/cancel")
        self.app.speed_tuner.wait(30)
        self.assertEqual(self.call("GET", "/api/speed/view", id=sid)["state"], "paused")
        self.assertEqual(self.ready()["key"], KEY)
        self.assertTrue((Path(self.app.base) / "logs" / "speed" / f"speed_{sid}.md").is_file())

    def test_not_while_the_bench_runs(self):
        with mock.patch.dict(api_bench._state, running=True), self.assertRaisesRegex(ValueError, "bench"):
            self.call("POST", "/api/speed/start", quant=KEY)

    def test_flags_route(self):
        self.app.model_config.set_value("custom", KEY, "--mlock")
        got = self.call("GET", "/api/speed/flags")
        self.assertEqual(len(got["saved"]), 1)
        self.assertIn("--load-mode mlock", got["saved"][0])

    def test_model_page_picked_by_the_model_then_applied(self):
        with mock.patch.object(hf, "readme", card), mock.patch.object(hf, "bases", side_effect=ValueError("HTTP 404")), mock.patch("core.modelpage.pages.__defaults__", (card,)), mock.patch("core.modelpage.read.__defaults__", (card,)):
            got = self.call("POST", "/api/modelpage", quant=KEY)
            self.assertFalse([p for c in got["configs"] for p in c["proposals"] if p["tick"]], "nothing is ticked unasked")
            coding = next(c for c in got["configs"] if "precise coding" in c["title"])
            self.call("POST", "/api/load", quant=KEY)
            self.ready()
            with mock.patch.object(research, "ask_model", lambda port, user, system: f'{{"pick": [{coding["id"]}], "why": "it writes code"}}'):
                got = self.call("POST", "/api/modelpage", quant=KEY, ask=True)
        ticked = [p for c in got["configs"] for p in c["proposals"] if p["tick"]]
        self.assertEqual({p["key"]: p["value"] for p in ticked}, {"temp": 0.6, "top_k": 20, "min_p": 0.0})     # the rest is the default already
        self.assertTrue(all("precise coding" in p["source"] and "precise coding" in p["why"] for p in ticked))
        self.call("POST", "/api/configure/apply", quant=KEY, items=ticked)
        self.assertEqual(self.app.model_config._data()["quants"][KEY]["temp"], 0.6)


if __name__ == "__main__":
    unittest.main()
