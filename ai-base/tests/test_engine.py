"""Which llama.cpp runs which model (core/engine.py): never another one without a reason, never without a word, never one that leaves the card alone."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

from core import engine, llama_builds
from core.model_config import ModelConfig


class Versions(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.base = self.root / "ai-base"
        self.exe = {}
        for n, source in (("llama.cpp", "official"), ("llama.cpp-unsloth-u2", "unsloth")):
            f = self.root / "runtime" / n
            f.mkdir(parents=True)
            (f / "llama-server.exe").write_text(n)
            (f / "build.json").write_text(f'{{"tag": "{n[-2:]}", "source": "{source}"}}')
            self.exe[source] = str(f / "llama-server.exe")
        self.app = NS(base=self.base, server_path=lambda: self.exe["official"], model_config=ModelConfig(self.root / "ms.json"))
        self.takes = {self.exe["official"]: {"--a"}, self.exe["unsloth"]: {"--a", "--new"}}
        self.card = {self.exe["official"], self.exe["unsloth"]}
        for name, fake in (("sees_card", lambda exe: str(exe) in self.card), ("fit", lambda app, exe, args: [f"no {a}" for a in args if a not in self.takes[str(exe)]])):
            p = mock.patch.object(engine, name, fake)
            p.start()
            self.addCleanup(p.stop)

    def test_the_one_in_use_when_it_fits(self):
        self.assertEqual(engine.choose(self.app, "m", ["--a"]), (self.exe["official"], ""))

    def test_another_one_when_a_setting_needs_it_and_it_is_said(self):
        exe, why = engine.choose(self.app, "m", ["--new"])
        self.assertEqual(exe, self.exe["unsloth"])
        self.assertIn("no --new", why)

    def test_never_one_that_leaves_the_card_alone(self):
        self.card.discard(self.exe["unsloth"])
        exe, why = engine.choose(self.app, "m", ["--new"])
        self.assertEqual(exe, self.exe["official"])
        self.assertIn("does not use the graphics card", why)

    def test_nobody_has_it(self):
        exe, why = engine.choose(self.app, "m", ["--x"])
        self.assertEqual(exe, self.exe["official"])
        self.assertIn("No llama.cpp here fits", why)

    def test_his_choice_counts_for_that_model_only(self):
        engine.keep(self.app, "m", self.exe["unsloth"])
        self.assertEqual(engine.choose(self.app, "m", ["--a"])[0], self.exe["unsloth"])
        self.assertEqual(engine.choose(self.app, "other", ["--a"]), (self.exe["official"], ""))
        engine.keep(self.app, "m", "")
        self.assertEqual(engine.choose(self.app, "m", ["--a"])[0], self.exe["official"])
        with self.assertRaises(ValueError):
            engine.keep(self.app, "m", "C:/elsewhere/x.exe")

    def test_a_chosen_one_that_is_gone_is_said(self):
        self.app.model_config.set_value("engine", "m", "C:/gone/x.exe")
        self.assertIn("not here any more", engine.choose(self.app, "m", ["--a"])[1])

    def test_missing_files_of_nvidia_are_taken_from_the_other_version(self):
        a, b = (Path(self.exe[k]).parent for k in ("official", "unsloth"))
        (b / "ggml-cuda.dll").write_bytes(b"..cublas64_12.dll\0..cudart64_12.dll\0")
        self.assertEqual(engine.lacks(b), ["cublas64_12.dll", "cublasLt64_12.dll", "cudart64_12.dll"])
        self.assertIn("missing", engine.mend(self.base, b / "llama-server.exe"))
        for n in engine.lacks(b):
            (a / n).write_text(n)
        self.assertEqual(engine.mend(self.base, b / "llama-server.exe"), "")
        self.assertEqual((b / "cublas64_12.dll").read_text(), "cublas64_12.dll")


if __name__ == "__main__":
    unittest.main()
