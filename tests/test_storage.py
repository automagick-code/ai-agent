"""Storage and deleting chats, starting with Windows, and what he does not want to be sent."""
import json
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from core import autostart, chatstore, leave_check, options, outside, storage


class Chats(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        now = time.time() * 1000
        chatstore.save(self.base, [{"id": n, "title": f"c{n}", "messages": [{"role": "user", "content": "hi", "time": now - n * 40 * 864e5}]} for n in (1, 2, 11)])
        for name in ("transcripts/1.json", "transcripts/11.json", "thinking/1.jsonl", "stack/1/x.txt", "stack/1.plan.json", "undo/1/5/a", "chats_old/7.json"):
            path = self.base / "config" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"id": "7", "title": "old", "messages": [{"role": "user", "content": "x"}]}) if "old" in name else "12345")
        self.left = lambda: sorted(p.relative_to(self.base / "config").as_posix() for p in (self.base / "config").rglob("*") if p.is_file())

    def test_sizes(self):
        got = storage.view(self.base, self.base / "Models")
        one = next(c for c in got["chats"] if c["id"] == "1")
        self.assertEqual((one["steps"], one["thinking"], one["plan"]), (5, 5, 10))
        self.assertEqual({c["id"] for c in got["chats"]}, {"1", "2", "11", "7"})

    def test_only_its_thinking_then_all_of_it(self):
        self.assertEqual(storage.drop_chats(self.base, ["1"], "thinking"), 1)
        self.assertNotIn("thinking/1.jsonl", self.left())
        self.assertIn("transcripts/1.json", self.left())
        self.assertEqual(storage.drop_chats(self.base, ["1", "7", "nobody", "../x"]), 2)
        self.assertEqual(self.left(), ["chats.json", "transcripts/11.json"])      # 11 is another chat than 1
        self.assertEqual([c["id"] for c in chatstore.load(self.base)], [2, 11])

    def test_one_that_works_stays(self):
        self.assertEqual(storage.drop_chats(self.base, ["2"], busy=["2"]), 0)
        self.assertEqual(set(storage.older(self.base, 60)), {"2", "11", "7"})

    def test_with_windows(self):
        with mock.patch.dict("os.environ", {"APPDATA": str(self.base)}):
            self.assertEqual(autostart.view(self.base), {"can": False, "on": False})
            (self.base / "Microsoft/Windows/Start Menu/Programs/Startup").mkdir(parents=True)
            self.assertTrue(autostart.put(self.base, True)["on"])
            text = next((self.base / "Microsoft").rglob("*.vbs")).read_text()
            self.assertIn("start.py", text)
            self.assertIn("--quiet", text)
            self.assertFalse(autostart.put(self.base, False)["on"])


class Leaves(unittest.TestCase):
    def test_his_lines(self):
        opt = options.Options({"agent": {"send.rules": "nothing about money\n\n not the project "}})
        self.assertEqual(leave_check.rules(opt), ["nothing about money", "not the project"])
        yes = {"breaks": True, "line": "nothing about money", "words": "he paid 80", "reason": "It tells a price."}
        seen = []
        got = leave_check.look(["nothing about money"], "he paid 80 for it", lambda s, t: seen.append(t) or yes)
        self.assertIn("- nothing about money", seen[0])
        self.assertIn("he paid 80", leave_check.say(got))
        self.assertEqual(leave_check.look(["x"], "code", lambda s, t: {**yes, "breaks": False}), {})
        self.assertEqual(leave_check.look([], "code", None), {})
        self.assertIn("could not be checked", leave_check.look(["x"], "code", lambda s, t: 1 / 0)["reason"])

    def test_one_switch_for_all_projects(self):
        with tempfile.TemporaryDirectory() as base:
            put = lambda project, flag, on: outside.change(base, {"op": "project", "project": project, "flag": flag, "on": on})      # noqa: E731
            put("all", "on", True)
            put("all", "files", True)
            self.assertEqual((outside.flags(base, [5])["on"], outside.flags(base, None)["files"]), (True, True))
            put("5", "files", False)
            self.assertEqual((outside.flags(base, [5]), outside.flags(base, [6])["files"]), ({"on": True, "auto": False, "files": False}, True))
            put("5", "on", False)
            self.assertFalse(outside.flags(base, [5, 6])["on"])
            put("5", "own", False)
            self.assertTrue(outside.flags(base, [5])["on"])


if __name__ == "__main__":
    unittest.main()
