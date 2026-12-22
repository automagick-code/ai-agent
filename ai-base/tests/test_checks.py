"""After a change: the project's tests, what is reported back, and Undo."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import agent_loop, checks, undo, usage
from core.app import App
from web import api_agent

GOOD, BAD = "def add(a, b):\n    return a + b\n", "def add(a, b):\n    return a - b\n"
TEST = ("import unittest\nfrom calc import add\n\nclass T(unittest.TestCase):\n    def test_add(self):\n"
        "        self.assertEqual(add(1, 2), 3)\n\n    def test_old_trouble(self):\n        self.fail('was like this')\n")


class InTheApp(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        top = Path(self.tmp.name).resolve()
        self.base, self.root = top / "app", top / "proj"
        self.base.mkdir()
        (self.root / "tests").mkdir(parents=True)
        (self.root / "calc.py").write_text(GOOD, encoding="utf-8")
        (self.root / "tests" / "test_calc.py").write_text(TEST, encoding="utf-8")
        self.app = App(self.base)
        self.app.settings.update(folders=[str(self.root)], agent={"plan.rails": True})   # tests the edit checker, not the driver

    def reply(self, steps, message="change it", before=(), **settings):
        self.app.settings.update(**settings)
        sent = []

        def turn(port, body, calls):
            sent.append(json.loads(json.dumps(body["messages"])))
            step = steps[len(sent) - 1] if len(sent) <= len(steps) else None
            if step:
                calls[0] = {"id": str(len(sent)), "name": step[0], "arguments": json.dumps(step[1])}
            else:
                yield {"type": "content", "text": "I am done."}

        with mock.patch.object(agent_loop, "_turn", turn), mock.patch.object(usage, "context_size", lambda p: 100000):
            events = list(api_agent.run(self.app, 1, [*before, {"role": "user", "content": message}], None, "c"))
        return sent, events

    def write(self, text):
        return "write_file", {"path": "calc.py", "content": text}

    def test_broken_test_goes_back_to_the_model_and_the_old_failure_does_not(self):
        for long_task in (False, True):
            (self.root / "calc.py").write_text(GOOD, encoding="utf-8")
            sent, events = self.reply([self.write(BAD), None, self.write(GOOD), None], long_task=long_task)
            told = [m["content"] for m in sent[2] if m["role"] == "user" and "It checked your changes" in m["content"]]
            self.assertEqual(len(told), 1)
            self.assertIn("1 test(s)", told[0])
            self.assertIn("test_add", told[0])
            self.assertNotIn("test_old_trouble", told[0])
            seen = [e for e in events if e["type"] == "checked"]
            self.assertEqual([e["ok"] for e in seen], [False, True])
            self.assertIn("1 of 2 tests pass; 1 failed before the changes too", seen[1]["detail"])
            self.assertEqual(len(sent), 4)

    def test_gives_up_after_three_rounds_and_says_so(self):
        sent, events = self.reply([self.write(BAD)])
        self.assertEqual(len(sent), 2 + checks.ROUNDS)
        self.assertIn("NOT finished", "".join(e.get("text", "") for e in events if e["type"] == "content"))

    def test_off_and_permission(self):
        _sent, events = self.reply([self.write(BAD)], check_edits=False)
        self.assertFalse([e for e in events if e["type"] == "checked"])
        _sent, events = self.reply([self.write(BAD)], check_edits=True, permissions={"run": "off"})
        self.assertFalse([e for e in events if e["type"] == "checked"])

    def test_no_tests_still_catches_broken_code(self):
        (self.root / "tests" / "test_calc.py").unlink()
        sent, _events = self.reply([self.write("def add(:\n"), None, self.write(GOOD)])
        self.assertIn("no longer valid", sent[2][-1]["content"])
        self.assertEqual(len(sent), 4)

    def test_plain_text_runs_nothing(self):
        _sent, events = self.reply([("write_file", {"path": "note.txt", "content": "hi"})])
        self.assertFalse([e for e in events if e["type"] == "checked"])

    def test_the_first_run_is_remembered(self):
        with mock.patch.object(checks, "run_tests", wraps=checks.run_tests) as ran:
            self.reply([self.write(GOOD + "# one\n")])
            self.assertEqual(ran.call_count, 2)
            self.reply([self.write(GOOD + "# two\n")])
            self.assertEqual(ran.call_count, 3)

    def test_tests_that_hang_are_stopped(self):
        (self.root / "tests" / "test_calc.py").write_text("import unittest, time\nclass T(unittest.TestCase):\n"
                                                          "    def test_a(self): time.sleep(60)\n")
        out = checks.run_tests(self.root, self.root / "tests", seconds=2)
        self.assertIn("still running", out["none"])

    def test_which_tests_belong_to_a_file(self):
        (self.root / "pkg" / "tests").mkdir(parents=True)
        (self.root / "pkg" / "runtests.py").write_text("")
        (self.root / "pkg" / "__init__.py").write_text("")
        self.assertEqual(checks.find_tests(self.root / "pkg" / "a.py", self.root)[0], self.root)
        (self.root / "pkg" / "tests" / "__init__.py").write_text("")
        (self.root / "pkg" / "tests" / "test_p.py").write_text(
            "import unittest\nimport pkg\nclass T(unittest.TestCase):\n    def test_a(self): pass\n")
        home, start = checks.find_tests(self.root / "pkg" / "a.py", self.root)
        self.assertEqual(home, self.root / "pkg")
        self.assertEqual(checks.run_tests(home, start), {"ran": 1, "failed": {}})

    def test_undo_and_put_back(self):
        _sent, events = self.reply([self.write(BAD), ("write_file", {"path": "new.txt", "content": "n"})], check_edits=False)
        changed = [e for e in events if e["type"] == "changed"][-1]
        self.assertEqual([Path(f).name for f in changed["files"]], ["calc.py", "new.txt"])

        def press(back):
            return api_agent.undo_post(self.app, {"body": {"chat": "c", "id": changed["id"], "back": back}})

        with mock.patch.object(undo.recycle, "recycle", lambda p: p.unlink()):
            out = press(True)
            self.assertEqual((len(out["done"]), out["left"], out["undone"]), (2, [], True))
            self.assertEqual((self.root / "calc.py").read_text(), GOOD)
            self.assertFalse((self.root / "new.txt").exists())
            out = press(False)
            self.assertEqual(out["undone"], False)
            self.assertEqual((self.root / "calc.py").read_text(), BAD)
            self.assertEqual((self.root / "new.txt").read_text(), "n")
            press(True)
        before = [{"role": "user", "content": "change it"}, {"role": "assistant", "content": "I am done."}]
        sent, _events = self.reply([], "go on", before=before)
        self.assertIn("pressed Undo", json.dumps(sent[0]))
        self.assertEqual(undo.news(self.base, "c"), "")

    def test_undo_leaves_later_work_alone(self):
        _sent, events = self.reply([self.write(BAD)], check_edits=False)
        changed = [e for e in events if e["type"] == "changed"][-1]
        (self.root / "calc.py").write_text("mine\n", encoding="utf-8")
        out = undo.switch(self.base, "c", changed["id"])
        self.assertEqual(out["done"], [])
        self.assertIn("changed again since", out["left"][0])
        self.assertEqual((self.root / "calc.py").read_text(), "mine\n")

    def test_several_changes_to_one_file_go_back_to_the_start(self):
        _sent, events = self.reply([self.write("a = 1\n"), self.write("a = 2\n"),
                                    ("edit_file", {"path": "calc.py", "old_text": "nope", "new_text": "x"})], check_edits=False)
        changed = [e for e in events if e["type"] == "changed"][-1]
        self.assertEqual(len(changed["files"]), 1)
        undo.switch(self.base, "c", changed["id"])
        self.assertEqual((self.root / "calc.py").read_text(), GOOD)


if __name__ == "__main__":
    unittest.main()
