"""Settings that are gone (core/options_fixed.py, his answers of 01-01 11:49): saved values go once, the old answers become the new ones, and what took their place works."""
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

from core import agent_tools, manner, options, options_fixed, plan_text, search_chain, shell, typist, watch
from core.store import JsonStore


class Gone(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)

    def test_cleaned_once(self):
        store = JsonStore(self.base / "config" / "settings.json", {"agent": {}})
        store.change(lambda _n: {"agent": {"run.seconds": 30, "models.switch": "ask", "typist.paste": "listed", "keep.free": 60, "input.type": "range", "input.pace": "slow", "input.least": 5, "input.speed": 12}})
        manner.change(self.base, "program putty", {"type": "natural"})
        app = NS(base=self.base, settings=store)
        self.assertEqual(options_fixed.clean(app), ["input.least", "input.pace", "run.seconds", "models.switch", "input.type", "typist.paste"])
        self.assertEqual(store.load()["agent"], {"models.switch": "auto", "typist.paste": "off", "keep.free": 60, "input.type": "natural", "input.speed": 12})
        self.assertEqual(manner.of(self.base, "putty.exe")["clip"], "on")
        self.assertEqual(options_fixed.clean(app), [])

    def test_every_gone_one_is_known_and_off_the_page(self):
        there = {s["id"] for g in options.page({})["groups"] for s in g["items"]}
        for id_ in options_fixed.GONE | options_fixed.FIXED | options_fixed.HIDDEN:
            self.assertIn(id_, options.SETTINGS)
            self.assertNotIn(id_, there)
        for id_ in options_fixed.REMOVED:
            self.assertNotIn(id_, options.SETTINGS)
        opt = options.Options({})
        self.assertEqual([opt(i) for i in ("plan.begin", "plan.added", "plan.where", "plan.chat_folder", "run.shell", "idle.rest", "keep.free", "keep.copy")], ["go", "go", "always", True, "auto", 10, 50, 500])

    def test_hold_on(self):
        for text in ("Build me a shop, but show me the plan first", "make a tracker. wait for my go", "Write it all down and don't start yet", "hold on before you start with the files"):
            self.assertTrue(plan_text.hold(text), text)
        for text in ("Build me a shop", "don't stop until it works", "the plan is to sell shoes", "wait for the file, then sort it", "stop the server and delete the log"):
            self.assertFalse(plan_text.hold(text), text)

    def test_a_long_command_is_not_killed(self):
        with mock.patch.object(shell, "LONG", 1):
            said = shell.run("sleep 30", self.base, 1, options.Options({}))
        self.assertEqual(said.state, "running")
        self.assertIn("nothing was stopped", said)
        number = max(shell._jobs)
        shell.program("stop", number)

    def test_new_lines_and_the_clipboard(self):
        desk = lambda name: NS(program=lambda w: name, active=lambda: 1)      # noqa: E731
        self.assertEqual([manner.new_line(self.base, desk(n)) for n in ("brave.exe", "WINWORD.EXE", "excel.exe", "notepad.exe")], ["shift", "enter", "enter", "shift"])
        manner.change(self.base, "program notepad", {"enter": "enter"})
        self.assertEqual(manner.new_line(self.base, desk("notepad.exe")), "enter")
        self.assertFalse(manner.clips(self.base))
        manner.change(self.base, "program notepad", {"clip": "on"})
        self.assertTrue(manner.clips(self.base))
        self.assertEqual(typist.usual(options.Options({}), {})[1], "shift")

    def test_the_pause_learns(self):
        state = {}
        search_chain._slower(state, "x", 8)
        self.assertEqual(state["pace"]["x"], 12.8)
        for _ in range(3):
            search_chain._slower(state, "x", state["pace"]["x"], .95)
        self.assertLess(state["pace"]["x"], 12)

    def test_models_are_not_copied(self):
        self.assertTrue("qwen.GGUF".lower().endswith(watch.MODELS))

    def test_edit_without_the_old_text(self):
        file = self.base / "a.py"
        file.write_text("a = 1\n")
        access = NS(resolve=lambda p, *a: file, writable=lambda p, *a: file, opt=options.Options({}), roots=[self.base], base=self.base, chat_id="1")
        for more in ({"old_text": ""}, {"old_string": "a = 1"}, {"search": "a = 1"}):
            with self.assertRaisesRegex(ValueError, "Nothing was changed"):
                agent_tools.run(access, "edit_file", {"path": str(file), "new_text": "b = 2", **more})
        self.assertEqual(file.read_text(), "a = 1\n")


if __name__ == "__main__":
    unittest.main()
