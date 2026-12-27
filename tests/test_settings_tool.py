"""Changing a setting by saying it in the chat: only with his click (core/settings_tool.py)."""
import tempfile
import unittest
from pathlib import Path

from core import agent_tools, options, permissions, settings_tool
from core.app import App
from core.policy import NotRun
from core.runner import Runner
from tests.helpers import FAKE_PREFIX


class Setting(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.app = App(Path(tmp.name) / "b", launcher=lambda: (FAKE_PREFIX, None))
        self.app.settings.update(agent={"answers.smart": True})

    def access(self):
        return permissions.Access(self.app, "c1")

    def test_find(self):
        said = settings_tool.run(self.access(), {"op": "find", "words": "git push send out"})
        self.assertIn("do.send", said.splitlines()[0])
        self.assertIn("Now: later", said)
        self.assertIn("answers.wait", settings_tool.run(self.access(), {"op": "find", "words": "wait for my answer"}))
        everything = settings_tool.rows({})
        self.assertFalse({"web.tavily", "web.brave"} & set(everything))      # no keys
        self.assertGreater(len(everything), 80)

    def test_only_with_his_click(self):
        for id_, value, new in (("do.send", "ask", "ask"), ("answers.wait", "30 seconds", 30), ("voice.barge", "off", False), ("send.rules", "nothing about money", "nothing about money")):
            args = {"op": "set", "id": id_, "value": value}
            card = agent_tools.gate(self.access(), "setting", args)
            self.assertIn("New: ", card["detail"])
            self.assertFalse(any(callable(v) for v in card.values()))      # the security bot is never asked for it
            settings_tool.run(self.access(), args)
            self.assertEqual(options.Options(self.app.settings.load())(id_), new)
        self.assertIsNone(agent_tools.gate(self.access(), "setting", {"op": "find", "words": "x"}))
        with self.assertRaises(NotRun):
            agent_tools.gate(self.access(), "setting", {"op": "set", "id": "do.send", "value": "ask"})      # stands like that already
        for bad in ({"id": "do.send", "value": "maybe"}, {"id": "nothing.here", "value": "on"}, {"id": "answers.wait", "value": "long"}, {"id": "web.brave", "value": "x"}):
            with self.assertRaises(ValueError, msg=bad):
                agent_tools.gate(self.access(), "setting", {"op": "set", **bad})
        self.assertTrue(Runner)


if __name__ == "__main__":
    unittest.main()
