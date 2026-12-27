"""The checks of the stack: real small projects, real test runs. The most important thing: a job that is done never fails."""
import json
import re
import shutil
import sys
import unittest
from types import SimpleNamespace
from unittest import mock

from core import stack_check
from core.stack_check import Checks, covered, owner, read
from core.stack_check_words import installed, made_files
from tests.test_desk_run import World

SHOP = "def cost(kg):\n    return 3.9 if kg <= 1 else 6.9\n"
CASE = "import unittest\nimport shop\n\n\nclass T(unittest.TestCase):\n    def test_small(self):\n        self.assertEqual(shop.cost(1), 3.9)\n\n    def test_big(self):\n        self.assertEqual(shop.cost(2), 6.9)\n"
RED = "\n    def test_red(self):\n        self.assertEqual(shop.cost(9), 'never')\n"


class Real(World):
    """A project with shop.py and its tests; the worker's calls are played."""
    FILES = {"shop.py": SHOP, "tests/test_shop.py": CASE}

    def setUp(self):
        super().setUp()
        self.root = self.top / "work2"
        self.root.mkdir()
        for name, text in self.FILES.items():
            self.put(name, text)
        self.ran = []
        settings = self.app.settings.load()
        settings["folders"].append(str(self.root))
        self.app.settings.load = lambda: settings
        desk = self.desk(ask=None)

        def run(what, target="", args=()):
            self.ran.append((what, target))
            return desk.run(what, target, args)
        self.c = Checks(self.root, run)

    def put(self, name, text):
        (self.root / name).parent.mkdir(parents=True, exist_ok=True)
        (self.root / name).write_text(text, encoding="utf-8")

    def write(self, name, text, tool="write_file"):
        self.c.before(tool, {"path": name})
        self.put(name, text)
        self.c.call(tool, {"path": name}, "saved", True)

    def delete(self, name):
        self.c.before("delete", {"path": name})
        path = self.root / name
        shutil.rmtree(path) if path.is_dir() else path.unlink()
        self.c.call("delete", {"path": name}, "gone", True)

    def job(self, id_=1, what="change it", by="him", **more):
        node = {"id": id_, "what": what, "opened_by": by, **more}
        self.c.begin(node)
        return node

    def fine(self, node, name=None):
        ok, said, text = self.c.check(node)
        self.assertTrue(ok, f"{said}\n{text}")
        self.assertEqual(text, "")
        if name is not None:
            self.assertRegex(said, name)
        return said

    def bad(self, node, *words):
        ok, said, text = self.c.check(node)
        self.assertFalse(ok, said)
        for w in words:
            self.assertIn(w, text)
        return said, text


class Tests(Real):
    def test_good_change_and_no_second_run(self):
        n = self.job()
        self.write("shop.py", SHOP + "\n\ndef more():\n    return 1\n")
        self.fine(n, "^the tests$")
        self.assertEqual(len(self.ran), 2)            # before the first change, and now
        self.fine(n, "^the tests$")
        self.assertEqual(len(self.ran), 2)

    def test_new_red_one_with_its_text(self):
        n = self.job()
        self.write("shop.py", SHOP.replace("6.9", "7.9"))
        name, text = self.bad(n, "FAIL: test_big", "7.9 != 6.9", "Ran 2 tests")
        self.assertNotIn("test_small", text)
        self.assertEqual(self.bad(n)[1], text)        # the same text, so that "three times the same" can be counted
        self.write("shop.py", SHOP)
        self.fine(n, "^the tests$")

    def test_job_opened_by_the_check(self):
        n = self.job()
        self.write("shop.py", SHOP.replace("6.9", "7.9"))
        self.bad(n)
        under = self.job(2, "test_big fails", "check")
        self.bad(under, "7.9 != 6.9")                 # nothing done: still red
        self.write("shop.py", SHOP)
        self.fine(under, "the tests")
        self.c.end(under)
        self.fine(n, "the tests")

    def test_the_way_the_stack_does_it(self):
        """core/stack.py: the job's command is the name of the check, and end() is never called."""
        n = self.job(1, parent=None)
        self.write("notes.md", "x")
        low = self.job(2, "a piece", "steps", parent=1)
        self.write("shop.py", SHOP.replace("6.9", "7.9"))
        self.job(3, "another", "steps", parent=1)
        name, _text = self.bad(n, "test_big")
        mend = self.job(4, "Mend this: 7.9 != 6.9", "check", parent=1, command=name)
        self.bad(mend, "test_big")
        self.write("shop.py", SHOP)
        for one in (mend, low, n):
            self.assertEqual(self.fine(one), "the tests")
        self.assertNotIn("command", [w for w, _t in self.ran])

    def test_red_in_a_job_below_counts_above(self):
        top, low = self.job(1), self.job(2, by="worker")
        self.write("shop.py", SHOP.replace("6.9", "7.9"))
        self.c.end(low)
        self.bad(top, "test_big")

    def test_only_reading_runs_nothing(self):
        n = self.job()
        self.c.before("read_file", {"path": "shop.py"})
        self.c.call("read_file", {"path": "shop.py"}, SHOP, True)
        self.fine(n, "^the worker's word$")
        self.write("notes.md", "x")
        self.fine(n, "^the worker's word$")
        self.assertEqual(self.ran, [])

    def test_a_failed_edit_is_no_change(self):
        n = self.job()
        self.c.before("edit_file", {"path": "shop.py"})
        self.c.call("edit_file", {"path": "shop.py"}, "not found", False)
        self.fine(n, "^the worker's word$")

    def test_whole_file_does_not_load(self):
        n = self.job()
        self.write("shop.py", "def cost(kg:\n")
        self.bad(n, "SyntaxError")

    def test_a_package_that_is_not_there_breaks_good_tests(self):
        n = self.job()
        self.write("shop.py", "import surely_not_there\n" + SHOP)
        self.bad(n, "No module named 'surely_not_there'")

    def test_new_tests_of_the_worker(self):
        n = self.job()
        self.write("shop.py", SHOP + "\n\ndef more():\n    return 1\n")
        self.write("tests/test_more.py", "import unittest, shop\nclass M(unittest.TestCase):\n    def test_more(self):\n        self.assertEqual(shop.more(), 2)\n")
        self.bad(n, "test_more", "1 != 2")
        self.write("shop.py", SHOP + "\n\ndef more():\n    return 2\n")
        self.assertEqual(self.fine(n), "the tests")

    def test_tests_first_then_the_program_in_two_steps(self):
        top = self.job(1)
        a = self.job(2, "write the tests", "steps")
        case = "import unittest\nclass {0}(unittest.TestCase):\n    def test_{1}(self):\n        import {1}\n        self.assertEqual({1}.f(), 1)\n"
        self.write("tests/test_aa.py", case.format("A", "aa"))
        self.write("tests/test_bb.py", case.format("B", "bb"))
        self.fine(a, "do not pass yet: 2")
        self.c.end(a)
        b = self.job(3, "first part", "steps")
        self.write("aa.py", "def f():\n    return 1\n")
        self.fine(b, "the tests")                     # bb is not there yet, and not this job's work
        self.c.end(b)
        self.bad(top, "test_bb")                      # but the whole is not done
        d = self.job(4, "second part", "steps")
        self.write("bb.py", "def f():\n    return 1\n")
        self.fine(d)
        self.c.end(d)
        self.assertEqual(self.fine(top), "the tests")
        e = self.job(5, "later", "worker")
        self.write("aa.py", "def f():\n    return 3\n")
        self.bad(e, "3 != 1")                         # green once, so it counts now everywhere

    def test_a_new_test_file_that_can_not_be_read(self):
        n = self.job()
        self.write("tests/test_more.py", "import unittest\nclass M(:\n")
        self.bad(n, "SyntaxError")

    def test_old_tests_changed_or_deleted_are_named(self):
        n = self.job()
        self.write("shop.py", SHOP.replace("6.9", "7.9"))
        self.write("tests/test_shop.py", CASE.replace("6.9", "7.9"), "edit_file")
        self.fine(n, r"old tests changed: T\.test_big\)")
        self.write("tests/test_shop.py", CASE.split("    def test_big")[0], "edit_file")
        self.fine(n, r"old tests deleted: T\.test_big\)")
        self.write("tests/test_shop.py", CASE.replace("6.9", "7.9") + "\n    def test_three(self):\n        pass\n", "edit_file")
        self.assertNotIn("test_three", self.fine(n))
        self.delete("tests/test_shop.py")
        self.fine(n, "no check.*old tests deleted: tests/test_shop.py")

    def test_deleted_folder_of_tests(self):
        n = self.job()
        self.delete("tests")
        self.fine(n, "old tests deleted: tests/test_shop.py")

    def test_changed_by_a_command(self):
        n = self.job()
        self.write("other.py", "x = 1\n")
        self.fine(n)
        self.c.before("run", {"what": "command", "target": "make it"})
        self.put("shop.py", SHOP.replace("6.9", "7.99"))
        self.c.call("run", {"what": "command", "target": "make it"}, "WORKED: make it", True)
        self.bad(n, "7.99 != 6.9")

    def test_other_folder_of_tests_later(self):
        """The baseline stays with its folder; a new __init__.py changes the names, not the tests."""
        self.put("tests/test_shop.py", CASE + RED)
        n = self.job()
        self.write("tests/__init__.py", "")
        self.write("shop.py", SHOP + "# x\n")
        self.fine(n, "^the tests")

    def test_saving(self):
        n = self.job()
        self.write("shop.py", SHOP.replace("6.9", "7.9"))
        kept = json.loads(json.dumps(self.c.state()))
        again = Checks(self.root, self.c.run)
        again.back(kept)
        self.assertEqual(again.state(), kept)
        self.c = again
        self.bad(n, "7.9 != 6.9")
        self.assertEqual(len(self.ran), 3)            # before, after, and the red one alone
        again = Checks(self.root, self.c.run)
        again.back(self.c.state())
        self.c = again
        self.bad(n, "7.9 != 6.9")
        self.assertEqual(len(self.ran), 3)
        again.back({})
        again.back(None)


class RedBefore(Real):
    FILES = {"shop.py": SHOP, "tests/test_shop.py": CASE + RED}

    def test_still_the_same_red_one(self):
        n = self.job()
        self.write("shop.py", SHOP + "\nX = 1\n")
        self.fine(n, "^the tests$")

    def test_other_red_one_same_count(self):
        """Names, not counts."""
        n = self.job()
        self.write("shop.py", "def cost(kg):\n    return 3.9 if kg <= 1 else 'never'\n")
        _name, text = self.bad(n, "test_big")
        self.assertNotIn("test_red", text)

    def test_text_leaves_the_old_one_out(self):
        n = self.job()
        self.write("shop.py", SHOP.replace("6.9", "7.9"))
        _name, text = self.bad(n, "test_big", "1 more failed before")
        self.assertNotIn("test_red", text)

    def test_moved_test(self):
        n = self.job()
        self.write("tests/test_store.py", CASE + RED)
        self.delete("tests/test_shop.py")
        self.write("shop.py", SHOP + "\nX = 1\n")
        self.fine(n)


class NotLoadingBefore(Real):
    FILES = {"shop.py": SHOP, "tests/test_shop.py": "import later\n" + CASE + RED}

    def test_a_file_that_did_not_load(self):
        """Nobody knows which of its tests were red."""
        n = self.job()
        self.write("later.py", "")
        self.fine(n, "the tests")


class Flaky(Real):
    FILES = {"shop.py": SHOP, "tests/test_shop.py": CASE + "\n    def test_moody(self):\n        import os\n        n = int(open('n.log').read()) if os.path.exists('n.log') else 0\n        open('n.log', 'w').write(str(n + 1))\n        self.assertNotEqual(n, 1)\n"}

    def test_it_comes_and_goes(self):
        n = self.job()
        self.write("shop.py", SHOP + "\nX = 1\n")
        self.fine(n, "passed alone: test_moody")
        ran = len(self.ran)
        self.fine(n, "passed alone: test_moody")
        self.assertEqual(len(self.ran), ran)


class NoTests(Real):
    FILES = {"shop.py": SHOP}

    def test_none(self):
        n = self.job()
        self.write("shop.py", "broken(")
        self.fine(n, "^no check$")
        self.assertEqual(self.ran, [])

    def test_first_tests_of_the_worker(self):
        n = self.job()
        self.write("shop.py", SHOP)
        self.write("tests/test_shop.py", CASE + RED)
        self.bad(n, "test_red")
        self.write("tests/test_shop.py", CASE)
        self.assertEqual(self.fine(n), "the tests")

    def test_from_a_whole_new_project(self):
        n = self.job(what="write calc.py with tests")
        self.write("calc.py", "def add(a, b):\n    return a + b\n")
        self.fine(n, "the file is there")
        self.write("test_calc.py", "import unittest, calc\nclass C(unittest.TestCase):\n    def test_add(self):\n        self.assertEqual(calc.add(1, 1), 3)\n")
        self.bad(n, "2 != 3")

    @unittest.skipUnless(shutil.which("node"), "no Node here")
    def test_node(self):
        self.put("a.js", "exports.f = () => 1\n")
        self.put("a.test.js", "const t = require('node:test'), a = require('node:assert'), m = require('./a.js')\nt('one', () => a.equal(m.f(), 1))\nt('old red', () => a.equal(m.f(), 5))\n")
        n = self.job()
        self.write("a.js", "exports.f = () => 1  // x\n")
        self.fine(n, "the tests")
        self.write("a.js", "exports.f = () => 2\n")
        self.bad(n, "one", "2 !== 1") if "2 !== 1" in self.c.check(n)[2] else self.bad(n, "one", "2 == 1")
        self.assertNotIn("old red", self.c.check(n)[2])


class Commands(Real):
    def failed(self, command, id_=2):
        said = self.c.run("command", command)
        self.c.before("run", {"what": "command", "target": command})
        self.c.call("run", {"what": "command", "target": command}, str(said), said.ok)
        self.assertFalse(said.ok)
        return self.job(id_, "it fails", "check", command=command)

    def test_it_must_work(self):
        self.put("go.py", "import shop\nprint(shop.price())\n")
        n = self.failed("python go.py")
        self.bad(n, "python go.py", "AttributeError", "price")
        self.write("shop.py", SHOP + "\n\ndef price():\n    return 1\n")
        self.fine(n, "^the command works, the tests$")

    def test_seen_working_already(self):
        self.put("go.py", "1 / 0\n")
        n = self.failed("python go.py")
        self.write("go.py", "print(1)\n")
        self.c.call("run", {"what": "program", "target": "go.py"}, "WORKED: python go.py\n1", True)
        ran = len(self.ran)
        self.assertEqual(self.c._again(n, self.c._job(2))[1], "the command works")
        self.assertEqual(len(self.ran), ran)

    def test_never_twice_what_is_done_once(self):
        for command in ("git push", "git commit -m x", "mkdir out", "rm a.txt"):
            self.fine(self.job(3, "it fails", "check", command=command))
        self.assertEqual(self.ran, [])

    def test_a_wrong_command_is_not_asked_to_work(self):
        self.fine(self.failed("python nothing_like_it.py"), "no check")

    def test_command_with_old_red_tests(self):
        self.put("tests/test_shop.py", CASE + RED)
        n = self.failed("python -m unittest discover -s tests")
        self.bad(n, "test_red")                       # nothing known from before: it has to work
        self.write("shop.py", SHOP + "\nX = 1\n")
        self.fine(n, "failed before")


class Fake(unittest.TestCase):
    """Answers that need no real run."""

    def setUp(self):
        import tempfile
        from pathlib import Path
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root, self.answers, self.ran = Path(tmp.name).resolve(), [], []
        (self.root / "tests").mkdir()
        (self.root / "tests/test_a.py").write_text("import unittest\nclass T(unittest.TestCase):\n    def test_a(self): pass\n")

        def run(what, target="", args=()):
            self.ran.append(target or what)
            ok, whole = self.answers.pop(0) if self.answers else (True, "Ran 1 test in 0.001s\n\nOK")
            return SimpleNamespace(ok=ok, whole=whole)
        self.c = Checks(self.root, run)

    def change(self, name="a.py", text="x = 1\n"):
        self.c.before("write_file", {"path": name})
        (self.root / name).write_text(text)
        self.c.call("write_file", {"path": name}, "", True)

    def check(self, **node):
        node = {"id": 1, "what": "do it", "opened_by": "him", **node}
        self.c.begin(node)
        return self.c.check(node)

    def test_too_long(self):
        self.answers = [(True, "Ran 1 test in 0.001s\n\nOK"), (False, "Stopped after 120 seconds: ...")]
        self.change()
        self.assertEqual(self.check(), (True, "tests took too long", ""))
        self.check()
        self.assertEqual(len(self.ran), 2)

    def test_too_long_before_is_not_tried_again(self):
        self.answers = [(False, "Stopped after 120 seconds")]
        self.change()
        self.assertEqual(self.check(), (True, "tests took too long", ""))
        self.assertEqual(len(self.ran), 1)

    def test_not_allowed(self):
        self.answers = [(False, "NOT RUN: this needs the user's yes")]
        self.change()
        self.assertEqual(self.check(), (True, "no check", ""))
        self.change(text="x = 2")
        self.check()
        self.assertEqual(len(self.ran), 1)            # he is not asked again and again

    def test_strange_output_and_a_run_that_throws(self):
        self.change()
        self.answers = [(False, "exit code 139\nSegmentation fault")]
        self.assertEqual(self.check(), (True, "no check", ""))
        self.change(text="x = 22")
        with mock.patch.object(self.c, "run", side_effect=OSError("gone")):
            self.assertTrue(self.check()[0])

    def test_no_baseline_no_blame(self):
        """before() was never called: nobody knows what was red."""
        (self.root / "a.py").write_text("x")
        self.c.call("write_file", {"path": "a.py"}, "", True)
        self.answers = [(False, BAD)] * 3
        self.assertTrue(self.check()[0])

    def test_broken_before_red_now(self):
        self.answers = [(False, "exit code 1\nqux"), (False, BAD)]
        self.change()
        self.assertTrue(self.check()[0])

    def test_pytest_that_stopped_early_before(self):
        self.answers = [(False, PYTEST_STOPPED), (False, PYTEST)]
        self.change()
        self.assertTrue(self.check()[0])

    def test_pytest(self):
        self.answers = [(True, "...\n3 passed in 0.02s"), (False, PYTEST), (False, PYTEST)]
        self.change()
        ok, _name, text = self.check()
        self.assertFalse(ok)
        self.assertIn("assert 1 == 2", text)
        self.assertNotIn("0.12s", text)

    def test_files(self):
        for what, wants in (("write report.md", "report.md is not there"), ("Schreibe bitte eine Datei bericht.md", "bericht.md is not there"), ("look at report.md", ""), ("fix the bug in gone.py", "")):
            ok, _name, text = self.check(id=what, what=what)
            self.assertEqual((ok, text), (not wants, wants), what)
        (self.root / "report.md").write_text("")
        self.assertEqual(self.check(id=2, what="write report.md")[2], "report.md is empty")
        self.assertTrue(self.check(id=3, what="write an empty file report.md")[0])
        (self.root / "docs").mkdir()
        (self.root / "docs/Report.md").write_text("x")            # in a folder of its own is there too
        self.assertEqual(self.check(id=2, what="write report.md")[:2], (True, "the file is there"))

    def test_file_job_opened_by_the_check(self):
        self.assertFalse(self.check(what="write report.md")[0])
        self.assertFalse(self.check(id=2, what="It is not there", opened_by="check", command="the file", parent=1)[0])
        (self.root / "report.md").write_text("x")
        self.assertTrue(self.check(id=2, what="It is not there", opened_by="check")[0])

    def test_install(self):
        def install(command, *answers):
            self.c.begin({"id": command})
            self.c.call("run", {"what": "command", "target": command}, "WORKED: " + command, True)
            self.answers = list(answers)
            return self.check(id=command)
        self.assertEqual(install("pip install ruff", (True, "ruff 0.4")), (True, "it answers with its version", ""))
        self.assertEqual(self.ran[-1], "ruff --version")
        self.assertTrue(install("winget install Git.Git", (False, "git : The term 'git' is not recognized as the name of a cmdlet"))[0])
        ran = len(self.ran)
        self.assertTrue(install("pip install requests")[0])
        self.assertEqual(len(self.ran), ran)
        ok, name, text = install("pip install black", (False, "Traceback (most recent call last):\nImportError: no click"))
        self.assertEqual((ok, name), (False, "its version"))
        self.assertIn("no click", text)

    def test_place_jumps_about(self):
        """He may click another job: begin and end need not be nested."""
        c = self.c
        for i in (1, 2, 3, 2):
            c.begin({"id": i})
        c.call("write_file", {"path": "z.txt"}, "", True)
        c.end({"id": 1})
        c.end({"id": 2, "parent": 3})
        self.assertEqual(c._with_below("3")["files"], ["z.txt"])
        c.end({"id": 3})
        c.end({"id": 99})
        self.assertEqual(c.open, [])

    def test_strange_calls(self):
        for args in (None, {}, {"path": None}, {"path": ""}, {"path": 3}, "x"):
            for name in ("write_file", "run", "web_fetch"):
                self.c.before(name, args)
                self.c.call(name, args, None, True)
        self.assertTrue(self.c.check({})[0])


BAD = "exit code 1\nF\n" + "=" * 70 + "\nFAIL: test_a (test_a.T.test_a)\n" + "-" * 70 + "\nTraceback (most recent call last):\nAssertionError: 1 != 2\n\n" + "-" * 70 + "\nRan 1 test in 0.001s\n\nFAILED (failures=1)\n"
PYTEST = "exit code 1\nF.\n=================================== FAILURES ===================================\n____________________________________ T.test_a ____________________________________\n\n    def test_a(self):\n>       assert 1 == 2\nE       assert 1 == 2\n\ntests/test_a.py:4: AssertionError\n=========================== short test summary info ============================\nFAILED tests/test_a.py::T::test_a - assert 1 == 2\n1 failed, 1 passed in 0.12s\n"
PYTEST_STOPPED = "exit code 2\n==================================== ERRORS ====================================\n_____________________ ERROR collecting tests/test_b.py _____________________\nE   ModuleNotFoundError: No module named 'b'\n=========================== short test summary info ============================\nERROR tests/test_b.py\n!!!!!!!!!!!!!!!!!!!! Interrupted: 1 error during collection !!!!!!!!!!!!!!!!!!!!\n1 error in 0.05s\n"


class Reading(unittest.TestCase):
    def test_names(self):
        self.assertEqual(list(read(BAD)["red"]), ["test_a.T.test_a"])
        self.assertEqual(list(read(BAD.replace("test_a.T.test_a", "test_a.T"))["red"]), ["test_a.T.test_a"])      # Python 3.10
        got = read(PYTEST)
        self.assertEqual(list(got["red"]), ["tests.test_a.T.test_a"])
        self.assertIn("assert 1 == 2", got["red"]["tests.test_a.T.test_a"][1])
        self.assertTrue(read(PYTEST_STOPPED)["part"])
        self.assertEqual(list(read(PYTEST_STOPPED)["red"]), ["tests.test_b.*"])
        self.assertEqual(read("..\n2 passed in 0.01s")["red"], {})
        self.assertEqual(list(read("TAP version 13\n# Subtest: one\nnot ok 1 - one\n  ---\n  duration_ms: 1.2\n  error: '2 == 1'\n  ...\n# tests 1\n# pass 0\n# fail 1\n")["red"]), ["js:one"])
        for nothing in ("", "hello", "Ran 0 tests in 0.0s\n\nOK", "Ran 3 tests in 0.1s\n\nFAILED (unexpected successes=1)", "2 failed in 0.1s"):
            self.assertIsNone(read(nothing), nothing)

    def test_covered(self):
        for name, known, want in (("tests.test_x.T.a", ["test_x.T.a"], True), ("test_x.T.a", ["test_x.T.b"], False), ("tests.test_x.T.a", ["test_x.*"], True), ("test_x.*", ["test_x.T.a"], False), ("test_x.T.a", ["test_x.T.*"], True), ("test_xy.T.a", ["test_x.*"], False), ("js:a", ["js:a"], True), ("js:a", ["js:b"], False)):
            self.assertEqual(covered(name, known), want, (name, known))

    def test_owner(self):
        files = ["tests/test_x.py", "tests/deep/test_x.py", "tests/test_y.py"]
        self.assertEqual(owner("tests.test_x.T.a", files), "tests/test_x.py")
        self.assertEqual(owner("test_y.T.a", files), "tests/test_y.py")
        self.assertEqual(owner("test_x.T.a", files), "")          # two can be meant


class Words(unittest.TestCase):
    def test_to_be_made(self):
        for text, want in (("write report.md", ["report.md"]), ("Create a.txt and b.csv with the numbers", ["a.txt", "b.csv"]), ("save the results to out/car.csv", ["out/car.csv"]), ("Look at x.md and write report.md", ["report.md"]), ("Lege eine neue Datei notiz.txt an", ["notiz.txt"]),
                           ("Speichere die Liste in autos.csv", ["autos.csv"]), ("Zusammenfassung in bericht.md schreiben", ["bericht.md"]), ("bericht.md erstellen", ["bericht.md"]), ("Can you make me a file called todo.txt?", ["todo.txt"]), ("write main.py, a program that creates report.md", ["main.py"]), ("export the table as `t.xlsx`", ["t.xlsx"])):
            self.assertEqual(made_files(text), want, text)

    def test_only_mentioned(self):
        for text in ("look at report.md", "read report.md and tell me", "write a summary of report.md", "write a program that creates report.md", "write a parser for car.csv", "make main.py faster", "create a Node.js server", "how do I write report.md?", "don't write report.md", "write a.md or b.md", "write a link to report.md",
                     "Lies report.md", "Schau dir bericht.md an", "Schreibe eine Zusammenfassung von report.md", "create report.txt, then delete it", "write a function in utils.py", "write a script to write out.csv", "das Programm soll report.md erstellen", "fix the bug in main.py", "save https://x.org/a.html", "aus daten.csv erstellen",
                     "add a line to report.md", "make sure report.md is right", "write tests for shop.py", "write car.csv if it is needed", "Schreibe ein Skript, das report.md erstellen kann", "write to me about report.md", "create *.md files", "", None, "Mach main.py schneller", "write down what is in report.md", "write everything you find in a.csv", "save the numbers found in data.csv", "Schreibe auf, was in report.md steht", "write a reply to mail.txt", "write the answer to mail.txt", "put it next to logo.png", "Schreibe, was in report.md steht", "Schreibe report.md nicht"):
            self.assertEqual(made_files(text), [], text)

    def test_installs(self):
        for text, want in (("pip install ruff==0.4", ["ruff --version"]), ("python -m pip install -U black", ["black --version"]), ("winget install --id Git.Git -e", ["git --version"]), ("winget install Gyan.FFmpeg", ["ffmpeg -version"]), ("npm install -g typescript@5", ["tsc --version"]), ("npm install vite", []), ("npm install", []), ("pip install -r r.txt", []), ("pip install requests", []), ("echo ruff", [])):
            self.assertEqual(installed(text), want, text)


if __name__ == "__main__":
    unittest.main()
