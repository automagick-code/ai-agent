"""12-27 08:59: the settings of one model onto another (web/api.py), and the entry in the Start menu (core/autostart.py)."""
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

from core import autostart
from core.model_config import ModelConfig
from web import api


class Copy(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.mc = ModelConfig(self.base / "m.json")
        self.mc._save({"app": {}, "quants": {"a": {"temp": 0.7, "spec_draft_model": "x.gguf"}, "b": {"top_k": 9, "spec_draft_model": "mine.gguf"}}, "custom": {"a": "--foo 1"}})
        self.app = NS(model_config=self.mc, find_quant=lambda k: k in ("a", "b", "c"))

    def post(self, **b):
        return api.api_copy_values(self.app, {"body": b})

    def test_copy(self):
        told = self.post(**{"from": "a", "to": "b"})
        self.assertEqual((len(told["set"]), told["custom"], len(told["gone"]), len(told["left_out"])), (1, "--foo 1", 1, 1))
        self.assertEqual(self.mc._data()["quants"]["b"]["top_k"], 9)             # only looked
        self.post(**{"from": "a", "to": "b", "sure": True})
        d = self.mc._data()
        self.assertEqual(d["quants"]["b"], {"temp": 0.7, "spec_draft_model": "mine.gguf"})
        self.assertEqual(d["custom"]["b"], "--foo 1")
        for one, two in (("a", "a"), ("a", "zz"), ("c", "a")):
            with self.assertRaises(ValueError):
                self.post(**{"from": one, "to": two})

    def test_start_menu(self):
        folder = self.base / "Microsoft" / "Windows" / "Start Menu" / "Programs"
        folder.mkdir(parents=True)
        ran = []
        with mock.patch.dict(os.environ, {"APPDATA": str(self.base)}):
            self.assertFalse(autostart.menu(self.base)["on"])
            autostart.menu(self.base, True, lambda cmd, **k: ran.append(cmd[-1]))
            self.assertIn("Symphony.vbs", ran[0])
            file = folder / f"{autostart.menu(self.base)['name']}.lnk"
            file.write_text("x")
            self.assertTrue(autostart.menu(self.base)["on"])
            self.assertFalse(autostart.menu(self.base, False)["on"])
