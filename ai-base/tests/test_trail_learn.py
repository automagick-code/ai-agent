"""Lessons: what is proposed and what is not, his word, doubles, contradictions, the two moments, trust, projects apart, a broken store."""
import datetime
import json
import re
import tempfile
import unittest
from pathlib import Path

from agent_memory import db
from core import lessons, memo, projects, trail_chat, trail_learn as tl
from core.trail import Trail
from core.trail_about import about, against, commands, followed, kin, worth
from core.workplan import results

# (lesson, what, why, fault)
YES = [
    ("Tests here start only from the project's folder: py -3 -m unittest discover -s tests", "the tests do not start", "started in the wrong folder", "ModuleNotFoundError: No module named 'core'"),
    ("Tests here start only from the project's folder", "the tests do not start", "started from inside tests", "ImportError"),
    ("bank.csv uses ; as separator and decimal commas", "amounts were wrong", "read as if with commas", "ValueError: could not convert string to float"),
    ("Use `py -3`, plain `python` opens the Microsoft Store here", "python not found", "no python on the PATH", "'python' is not recognized as an internal or external command"),
    ("bank.csv is encoded as cp1252, not utf-8", "umlauts broken", "opened as utf-8", "UnicodeDecodeError"),
    ("orders.csv starts with a BOM: open it with utf-8-sig", "the first column is not found", "a BOM in front of the first name", "KeyError: 'id'"),
    ("Dates in sales.csv are dd.mm.yyyy", "wrong months", "parsed month first", "ValueError: time data"),
    ("Install packages with `py -3 -m pip install --user`, pip alone is not found", "pip missing", "pip is not on the PATH", "pip is not recognized"),
    ("The database data/shop.db must be built with `py tools/make_db.py` before the tests run", "no such table", "the database was empty", "sqlite3.OperationalError: no such table: orders"),
    ("Set PYTHONIOENCODING=utf-8 before printing umlauts in the console", "print fails", "the console is cp1252", "UnicodeEncodeError"),
    ("The server of this project listens on port 8765 (server.py), not 8000", "no connection", "wrong port", "ConnectionRefusedError"),
    ("npm run build must be run in the web folder", "build not found", "run in the wrong folder", "npm ERR! missing script: build"),
    ("report.xlsx has 3 header rows above the names of the columns", "names not found", "titles stand above the table", "KeyError"),
    ("run_tests.py needs Python 3.12; the 3.8 in runtime fails", "syntax not known", "an old Python", "SyntaxError: invalid syntax"),
]
ASK = [
    ("timer.py: start() has to be called before tick()", "tick fails", "the clock was not started", "AttributeError"),
    ("config.json is written anew by the app at every start", "the change was gone", "the app overwrites it", ""),
    ("The tests write into the real log file", "the log was full", "no scratch folder", ""),
    ("In PowerShell use `;` instead of `&&` to chain commands", "chain failed", "an old PowerShell", ""),
    ("run_command starts cmd and not a login shell", "ls missing", "cmd has no ls", "'ls' is not recognized"),
]
NO = [
    ("Be careful when editing files", "a file was broken", "too quick", ""),
    ("Always check the path before running a command", "wrong path", "path guessed", "FileNotFoundError"),
    ("Make sure to read the file first", "old text not found", "file had changed", ""),
    ("Fixed the missing import in timer.py", "import missing", "forgot the import", "NameError: name 'time' is not defined"),
    ("The variable name in bank.py was misspelled", "name unknown", "a typo", "NameError: name 'amuont' is not defined"),
    ("Close every parenthesis in report.py", "syntax error", "missing closing parenthesis", "SyntaxError: '(' was never closed"),
    ("All 12 tests pass now", "tests failed", "a bug", "AssertionError"),
    ("The bug in timer.py is fixed", "beep missing", "wrong condition", "AssertionError"),
    ("Double-check the spelling of function names", "name unknown", "typo", "AttributeError"),
    ("nothing", "x", "y", ""),
    ("", "x", "y", ""),
    ("Test small steps one at a time", "too much at once", "", ""),
    ("The function returned None because the return was missing in calc.py", "None came back", "missing return", "TypeError"),
    ("Think before you write code", "bad code", "", ""),
    ("Never assume that a file exists", "file missing", "assumed", "FileNotFoundError"),
    ("I replaced the old loop in stats.py by a sum", "slow", "a loop", ""),
    ("edit_file needs the exact old text", "edit failed", "old text not exact", ""),
    ("Good practice is to keep functions short", "long function", "", ""),
    ("Indentation in Python matters, so use 4 spaces in main.py", "indentation error", "wrong indentation", "IndentationError: unexpected indent"),
]


def row(t, name, text, bad=False, run=True):
    t.calls += 1
    t.rows.append({"call": t.calls, "text": f"call {t.calls}: {text}{'  -> FAILED' if bad else ''}", "run": run, "bad": bad})
    return t.calls


def trip(learnt, what="the tests do not start", why="started in the wrong folder", fault="ModuleNotFoundError: No module named 'core'", ran="py -3 -m unittest discover -s tests", **more):
    """A job with one closed side trip."""
    t = Trail(lambda q, s, y: {})
    t.said.append("make the timer beep")
    t.add("make the timer beep", state="works", result="works, shown by call 3: beep ok")
    first = row(t, "run", "ran: python -m unittest\n    it said: exit code 1", bad=True)
    row(t, "edit", "changed timer.py: 'a' -> 'b'", run=False)
    if ran:
        row(t, "run", f"ran: {ran}\n    it said: Ran 5 tests OK {learnt}")
    t.add(what, trip=True, state="closed", learnt=learnt, why=why, result="started it from the right folder", fault=fault, first=first, **more)
    return t


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name) / "app"
        self.roots = [Path(tmp.name) / n for n in ("shop", "game")]
        for r in self.roots:
            r.mkdir()
        self.log, self.asked, self.reply = [], [], "yes"
        memo.open_db(self.base)
        self.shop, self.game = (projects.find_or_make(r.name, str(r)) for r in self.roots)

    def ask(self, question, shape, system):
        self.asked.append(question)
        return {"needed": self.reply}

    def chat(self, name="a", project=None, **more):
        return tl.Lessons(self.base, name, self.ask, self.log.append, project_id=project or self.shop, **more)

    def kept(self, text, chat="old", **more):
        """Proposed in a chat and kept by him."""
        x = self.chat(chat)
        self.assertTrue(x.keep(trip(text, **more), end=True), self.log)
        number = x.proposals()[-1]["id"]
        self.assertTrue(x.answer(number, "keep").startswith("Kept"))
        return number


class WorthTests(unittest.TestCase):
    def check(self, rows, want):
        wrong = [(text, got) for text, what, why, fault in rows for got in [worth(text, what, why, fault)] if got[0] != want]
        self.assertEqual(wrong, [])

    def test_useful(self):
        self.check(YES, "yes")

    def test_doubtful(self):
        self.check(ASK, "ask")

    def test_useless(self):
        self.check(NO, "no")

    def test_what_never_came_up_is_not_believed(self):
        self.assertEqual(worth("Tests start with `py -3 -m pytest -q`", seen="ran: py -3 -m unittest\n Ran 5 tests")[0], "no")
        self.assertEqual(worth("Tests start with `py -3 -m unittest`", seen="ran: py -3 -m unittest\n Ran 5 tests")[0], "yes")

    def test_commands_in_a_sentence(self):
        self.assertEqual(commands("Use `py -3`, plain `python` opens the Store"), (["py -3"], ["python"]))
        self.assertEqual(commands("Run py -3 -m unittest discover -s tests from the top folder, not pytest."), (["py -3 -m unittest discover -s tests"], ["pytest"]))
        self.assertEqual(commands("We make a node go in python"), ([], []))
        self.assertEqual(kin(r"cd x && C:\py\python.exe -m unittest tests.test_a"), {"tests"})
        self.assertTrue(followed("Use `py -3`, not `python`", "py -3 make.py"))
        self.assertFalse(followed("Use `py -3`, not `python`", "python make.py"))
        self.assertIsNone(followed("bank.csv uses ;", "python make.py"))

    def test_two_lessons(self):
        for new, old, want in [
            ("bank.csv uses ; as separator", "bank.csv uses a comma as separator", "other"),
            ("bank.csv uses ; as separator", "bank.csv has 2 header lines", ""),
            ("bank.csv uses ; as separator", "orders.csv uses a tab as separator", ""),
            ("bank.csv uses ; as separator", "bank.csv uses ; as separator", "same"),
            ("The separator in bank.csv is a semicolon", "bank.csv uses ; as separator", "same"),
            ("Tests start with `py -m pytest`", "Tests start with `py -m unittest`", "other"),
            ("One test alone: `py -m unittest tests.test_a`", "Tests start with `py -m unittest`", ""),
            ("Build the db with `py make_db.py`", "Tests start with `py -m unittest`", ""),
            ("Use `python`, `py` is not found", "Use `py`, `python` is not found", "other"),
            ("The server listens on port 9000", "The server listens on port 8765", ""),
            ("server.py listens on port 9000", "server.py listens on port 8765", "other"),
        ]:
            self.assertEqual(against(new, old), want, (new, old, about(new), about(old)))


class WordTests(Base):
    TEXT = YES[0][0]

    def test_nothing_is_kept_without_his_word(self):
        a, t = self.chat("a"), trip(self.TEXT)
        self.assertEqual(len(a.keep(t)), 1)
        self.assertEqual(a.keep(t), [], "looked at once")
        p = a.proposals()[0]
        self.assertEqual((p["went_wrong"], p["why"], p["mended_by"], p["lesson"], p["counts"]), ("the tests do not start", "started in the wrong folder", "started it from the right folder", self.TEXT, "this project"))
        self.assertIn("py -3 -m unittest", p["shown_by"])
        with db.conn() as c:
            self.assertEqual(c.execute("SELECT count(*) FROM memories").fetchone()[0], 0)
        self.assertEqual(self.chat("b").recall("run the tests"), [])
        self.assertEqual(len(a.recall(command="python -m unittest", failed="No module named 'core'")), 1, "in its own job it helps")

    def test_after_the_job_it_waits(self):
        a, t = self.chat("a"), trip(self.TEXT)
        a.keep(t)
        said = a.end(t)
        self.assertIn("Went wrong: the tests do not start", said)
        self.assertIn("Keep, change the words, or drop?", said)
        self.assertEqual(a.recall("run the tests"), [])
        self.assertEqual(a.end(t), "", "told once")
        self.assertEqual(len(a.proposals()), 1, "and it still waits")
        self.assertEqual(a.listing()[0]["state"], "waits for your answer")

    def test_keep(self):
        number = self.kept(self.TEXT)
        b = self.chat("b")
        self.assertIn(self.TEXT, b.recall("run the tests")[0])
        news = b.news()
        self.assertEqual(news, [f"Used what we learnt on {datetime.date.today().isoformat()}: {self.TEXT}"])
        self.assertEqual(b.news(), [])
        self.assertIn("already", b.answer(number, "drop"))

    def test_drop_is_remembered(self):
        a = self.chat("a")
        a.keep(trip(self.TEXT))
        a.answer(a.proposals()[0]["id"], "drop")
        b = self.chat("b")
        self.assertEqual(b.keep(trip(self.TEXT), end=True), [])
        self.assertEqual((b.proposals(), b.recall("run the tests")), ([], []))

    def test_his_words(self):
        a = self.chat("a")
        a.keep(trip(self.TEXT))
        number = a.proposals()[0]["id"]
        self.assertIn("new words", a.answer(number, "change", " "))
        a.answer(number, "change", "Start the tests in the shop folder with py -3 -m unittest")
        self.assertIn("in the shop folder", self.chat("b").recall("run the tests")[0])

    def test_everywhere_only_by_his_answer(self):
        a = self.chat("a")
        a.keep(trip(YES[3][0], fault=YES[3][3], ran="py -3 x.py"))
        p = a.proposals()[0]
        self.assertEqual(p["counts"], "everywhere")
        self.assertEqual(self.chat("g", self.game).recall(command="python x.py"), [])
        a.answer(p["id"], "keep")
        self.assertEqual(len(self.chat("g", self.game).recall(command="python x.py")), 1)
        c = self.chat("c")
        c.keep(trip("bank.csv uses ; as separator", ran="py -3 read.py bank.csv"))
        self.assertEqual(c.proposals()[0]["counts"], "this project")

    def test_doubtful_ones_are_asked_about_only_at_the_end(self):
        t, a = trip(ASK[0][0], what="tick fails", why="clock not started", fault=""), self.chat("a")
        self.assertEqual((a.keep(t), self.asked), ([], []))
        self.reply = "only in this file"
        self.assertEqual(len(a.keep(t, end=True)), 1)
        self.assertEqual(len(self.asked), 1)
        a.answer(a.proposals()[0]["id"], "keep")
        self.assertEqual(self.chat("b").recall("call start before tick in the clock"), [])
        self.assertEqual(len(self.chat("c").recall(files=["src/timer.py"])), 1)

    def test_no_answer_to_the_question(self):
        t = trip(ASK[0][0], why="", what="", fault="")
        x = tl.Lessons(self.base, "a", lambda *a: 1 / 0, self.log.append, project_id=self.shop)
        self.assertEqual(x.keep(t, end=True), [])
        self.assertIn("no answer", self.log[-1])

    def test_a_sum_of_steps_is_not_taken_twice(self):
        t = Trail(lambda *a: {})
        up = t.add("all", state="works", learnt=self.TEXT)
        t.add("step", parent=up["id"], state="works", learnt=self.TEXT)
        row(t, "run", "ran: py -3 -m unittest discover -s tests\n    it said: OK")
        self.assertEqual(len(self.chat("a").keep(t)), 1)


class DoubleTests(Base):
    def test_the_same_again(self):
        self.kept("bank.csv uses ; as separator")
        self.assertEqual(self.chat("b").keep(trip("The separator in bank.csv is a semicolon")), [])
        self.assertEqual(self.chat("b").listing()[0]["seen"], 2)

    def test_the_new_one_replaces_the_old_when_he_says_so(self):
        self.kept("bank.csv uses a comma as separator")
        b = self.chat("b")
        b.keep(trip("bank.csv uses ; as separator"))
        p = b.proposals()[0]
        self.assertEqual(p["replaces"], ["bank.csv uses a comma as separator"])
        self.assertIn("comma", self.chat("c").recall("look into bank.csv")[0], "until then the old one stands")
        b.answer(p["id"], "keep")
        got = self.chat("d").recall("look into bank.csv")
        self.assertEqual((len(got), "; as" in got[0]), (1, True))
        self.assertEqual([(r["state"]) for r in b.listing()], ["kept", "replaced"])

    def test_not_shown_by_the_record(self):
        self.kept("bank.csv uses a comma as separator")
        self.assertEqual(self.chat("b").keep(trip("bank.csv uses ; as separator", ran="")), [])

    def test_two_waiting_ones(self):
        a = self.chat("a")
        a.keep(trip("bank.csv uses a comma as separator"))
        a.keep(trip("bank.csv uses ; as separator"))
        self.assertEqual([p["lesson"] for p in a.proposals()], ["bank.csv uses ; as separator"])


class MomentTests(Base):
    def setUp(self):
        super().setUp()
        self.tests = self.kept(YES[0][0])
        self.bank = self.kept("bank.csv uses ; as separator and decimal commas", ran="py -3 read.py", fault="ValueError: could not convert string to float: '1,5'")

    def test_at_the_start(self):
        b = self.chat("b")
        text = b.start("sum up bank.csv by month")
        self.assertIn("decimal commas", text)
        self.assertNotIn("unittest", text)
        self.assertEqual(b.start("sum up bank.csv by year"), "", "never twice in one chat")
        self.assertEqual(self.chat("c").start("write a poem about the sea"), "")

    def test_when_a_file_is_opened(self):
        b = self.chat("b")
        got = b.call("read_file", {"path": "data\\bank.csv"}, lambda n, a: "1| date;amount")
        self.assertTrue(got.startswith("1| date;amount\n\n[app note"))
        self.assertEqual(b.call("read_file", {"path": "data/bank.csv"}, lambda n, a: "x"), "x")
        self.assertEqual(b.call("read_file", {"path": "data/other.csv"}, lambda n, a: "x"), "x")

    def test_when_a_command_fails(self):
        def fails(name, args):
            raise ValueError("exit code 1\nModuleNotFoundError: No module named 'core'")
        with self.assertRaises(ValueError) as e:
            self.chat("b").call("run_command", {"command": "python -m unittest"}, fails)
        self.assertIn("project's folder", str(e.exception))
        got = self.chat("c").call("run_command", {"command": "py sum.py"}, lambda n, a: "FAILED\nValueError: could not convert string to float: '7,20'")
        self.assertIn("decimal commas", got, "known by what it said")

    def test_a_good_command_is_left_alone(self):
        b = self.chat("b")
        self.assertEqual(b.call("run_command", {"command": "py -3 -m unittest discover -s tests"}, lambda n, a: "OK"), "OK")
        self.assertEqual(b.call("run_command", {"command": "dir"}, lambda n, a: "x"), "x")

    def test_put_away_with_old_turns(self):
        b = self.chat("b")
        line = b.start("sum up bank.csv")
        b.still("..." + line)
        self.assertEqual(b.start("sum up bank.csv"), "")
        b.still("nothing of it left")
        self.assertIn("decimal", b.start("sum up bank.csv"))
        self.assertEqual(len(b.news()), 1, "he is told once")

    def test_at_most_five(self):
        for n in range(8):
            self.kept(f"bank.csv: `py step{n}.py --all` fills column {n}", ran=f"py step{n}.py --all")
        self.assertEqual(len(self.chat("b").recall("work on bank.csv")), 5)

    def test_not_in_the_old_prompt_of_every_project(self):
        self.assertNotIn("bank.csv", lessons.note(self.base, "sum up bank.csv separator decimal", self.game))
        self.assertNotIn("bank.csv", lessons.note(self.base, "sum up bank.csv separator decimal", None))


class TrustTests(Base):
    def setUp(self):
        super().setUp()
        self.n = self.kept(YES[0][0])
        self.good = {"command": "py -3 -m unittest discover -s tests"}

    def fail(self, chat, command=None, said="ModuleNotFoundError: No module named 'core'"):
        x = self.chat(chat)
        x.recall("run the tests")
        x.call("run_command", command or self.good, lambda n, a: f"FAILED\n{said}")
        return x

    def test_helped(self):
        b = self.chat("b")
        self.assertIn("on trial", b.recall("run the tests")[0])
        b.call("run_command", self.good, lambda n, a: "OK")
        b.call("run_command", self.good, lambda n, a: "OK")
        self.assertEqual(b.listing()[0]["helped"], 1, "once for a chat")
        self.assertNotIn("on trial", self.chat("c").recall("run the tests")[0])

    def test_twice_in_vain(self):
        self.fail("b")
        self.assertEqual(len(self.chat("x").recall("run the tests")), 1)
        y = self.fail("c")
        self.assertIn("Put away", y.news()[-1])
        self.assertEqual(self.chat("d").recall("run the tests"), [])
        self.assertEqual(self.chat("d").listing()[0]["state"], "put away")
        with db.conn() as c:
            memo.restore(c.execute("SELECT memory_id FROM trail_lessons").fetchone()[0])
        self.assertEqual(len(self.chat("e").recall("run the tests")), 1, "put back on the Memory page")

    def test_what_is_not_its_fault(self):
        for n in range(3):
            self.fail(f"f{n}", said="FAIL: test_beep\nAssertionError: 1 != 2")
            self.fail(f"g{n}", {"command": "python -m pytest"})
        self.assertEqual(self.chat("z").listing()[0]["failed"], 0)

    def test_success_takes_the_failure_back(self):
        b = self.fail("b")
        b.call("run_command", self.good, lambda n, a: "OK")
        r = b.listing()[0]
        self.assertEqual((r["helped"], r["failed"]), (1, 0))

    def test_by_the_line(self):
        line = self.chat("b").recall("run the tests")[0]
        self.assertIn("helped", self.chat("b").used(line, True))
        self.assertEqual(self.chat("b").used("no number", True), "")

    def test_what_a_file_is_like(self):
        n = self.kept("bank.csv uses ; as separator", ran="py -3 read.py")
        b = self.chat("b")
        b.call("read_file", {"path": "bank.csv"}, lambda *_: "a;b")
        b.call("run_command", {"command": "py sum.py"}, lambda *_: "OK")
        self.assertEqual(b.listing()[0]["helped"], 0, "nothing shows that it was followed")
        b.call("write_file", {"path": "sum.py", "content": "csv.reader(f, delimiter=';')"}, lambda *_: "written")
        b.call("run_command", {"command": "py sum.py"}, lambda *_: "OK")
        self.assertEqual((b.listing()[0]["id"], b.listing()[0]["helped"]), (n, 1))


class ProjectTests(Base):
    def test_nothing_leaks(self):
        self.kept(YES[0][0])
        a = self.chat("a")
        a.job(trip("x"))
        g = self.chat("g", self.game)
        self.assertEqual((g.recall("run the tests, make the timer beep"), g.recall(command="python -m unittest", failed="No module named 'core'"), g.jobs(), g.listing()), ([], [], [], []))
        self.assertEqual(g.start("what did we do yesterday?"), "")

    def test_which_project(self):
        inner = self.roots[0] / "src"
        inner.mkdir()
        x = tl.Lessons(self.base, "a", root=str(inner))
        self.assertEqual(x.project(), self.shop)
        other = self.roots[1] / "x" / "shop"
        other.mkdir(parents=True)
        with db.conn() as c:
            c.execute("UPDATE projects SET root_path=NULL WHERE id=?", (self.game,))
        y = tl.Lessons(self.base, "a", root=str(other))
        self.assertIsNone(y.project())
        self.assertNotIn(y.project(make=True), (self.shop, self.game, None))
        self.assertEqual(projects.get(self.shop)["root_path"], str(self.roots[0]), "the other shop keeps its folder")
        self.assertEqual(tl.Lessons(self.base, "a").recall("run the tests"), [])


class JobTests(Base):
    def test_card_and_yesterday(self):
        a, t = self.chat("a"), trip("x")
        self.assertTrue(a.job(t))
        self.assertEqual(a.job(t), 0, "once")
        line = a.jobs()[0]
        for x in ("make the timer beep", "beep ok", "timer.py", datetime.date.today().isoformat()):
            self.assertIn(x, line)
        with db.conn() as c:
            c.execute("UPDATE wp_results SET created_at=?", ((datetime.date.today() - datetime.timedelta(days=1)).isoformat(),))
        results.save("built", "a login page", "What came out: login works", ["login.py"], self.shop)
        got = self.chat("b").recall("what did we do yesterday?")
        self.assertEqual((len(got), "timer beep" in got[0]), (1, True))
        self.assertIn("timer beep", self.chat("c").start("the timer should beep twice, change timer.py"))
        self.assertEqual(self.chat("d").start("paint the logo blue"), "")

    def test_open_work_is_no_finished_job(self):
        t = Trail(lambda *a: {})
        t.add("a")
        self.assertEqual(self.chat("a").job(t), 0)

    def test_the_next_job_of_the_same_chat(self):
        a, t = self.chat("a"), trip("x")
        a.job(t)
        t.said.append("add a stop button")
        t.add("add a stop button", state="works", result="works, shown by call 5: stop ok")
        row(t, "edit", "wrote stop.py: 'x'", run=False)
        a.job(t)
        self.assertIn("stop.py", a.jobs()[0])
        self.assertNotIn("timer", a.jobs()[0])


class ListTests(Base):
    def test_delete_and_change(self):
        n = self.kept(YES[0][0])
        a = self.chat("a")
        self.assertIn("unittest", a.text())
        self.assertTrue(a.change(n, "Tests: `py -3 run_tests.py`"))
        self.assertIn("run_tests.py", self.chat("b").recall("run the tests")[0])
        self.assertTrue(a.delete(n))
        self.assertFalse(a.delete(999))
        self.assertEqual(self.chat("c").recall("run the tests"), [])
        self.assertEqual(self.chat("d").keep(trip("Tests: `py -3 run_tests.py`", ran="py -3 run_tests.py")), [], "what he dropped does not come back")


class Hooked(trail_chat.Fit):
    """core/trail_chat.py with the calls where the report puts them."""

    def __init__(self, base, chat, ask, project):
        super().__init__(base, chat, ask, 32000)
        self.learn = tl.Lessons(base, chat, ask, self.t.event, project_id=project)
        heard, note = self.t.heard, self.t.note
        self.t.note = lambda call, got, root="": note(call, tl.bare(got), root)

        def hear(text):
            got = heard(text)
            self.learn.still(" ".join(str(m.get("content")) for m in self.chat))
            self.more = self.learn.start(text)
            return got
        self.t.heard = hear

    def take(self, messages):
        self.more = ""
        super().take(messages)
        if self.more:
            self.chat[-1]["content"] += self.more
        self.learn.keep(self.t)

    def execute(self, inner):
        return super().execute(lambda n, a: self.learn.call(n, a, inner))

    def ending(self, text):
        more, last = super().ending(text)
        return more, last if more else last + self.learn.end(self.t)


class HookTests(Base):
    LESSON = "bank.csv uses ; as separator and decimal commas"

    def model(self, question, shape, system):
        need = shape.get("required", [])
        if "kind" in need:
            return {"kind": "new work"}
        if "wishes" in need:
            return {"wishes": [{"words": question.split('"')[1], "short": "sum", "done_when": "a sum"}]}
        if "is" in need:
            return {"what": "amounts can not be read", "is": "a new problem in the project"}
        if "learnt" in need:
            return {"cause": "decimal commas", "mended_by": "sum.py reads them", "learnt": self.LESSON}
        return {k: {"changed_by": 2, "line": "total 12", "call": max(map(int, re.findall(r"call (\d+): ran", question)), default=0), "state": "works"} for k in need}

    def work(self, chat, calls):
        fit, talk = Hooked(self.base, chat, self.model, self.shop), [{"role": "user", "content": "sum up bank.csv"}]
        fit.t.trip_calls = 1                          # else a side trip opens only after 6 calls
        fit(talk, [])
        for n, (name, args, said) in enumerate(calls):
            def inner(*_):
                if said.startswith("exit"):
                    raise ValueError(said)
                return said
            try:
                got = fit.execute(inner)(name, dict(args))
            except ValueError as exc:
                got = f"[{name}, call {n + 1}: FAILED]\n{exc}"
            talk += [{"role": "assistant", "content": "", "tool_calls": [{"id": str(n), "function": {"name": name, "arguments": json.dumps(args)}}]}, {"role": "tool", "tool_call_id": str(n), "content": got}]
            fit(talk, [])
        return fit, fit.ending("ready")

    def test_two_chats(self):
        bad = "exit code 1\nValueError: could not convert string to float: '7,20'"
        fit, (more, last) = self.work("a", [("run_command", {"command": "py sum.py bank.csv"}, bad), ("edit_file", {"path": "sum.py", "old_text": "a", "new_text": "b"}, "changed"),
                                            ("run_command", {"command": "py sum.py bank.csv"}, bad), ("run_command", {"command": "py sum.py bank.csv"}, "total 12")])
        self.assertEqual(more, "")
        self.assertIn("Went wrong: amounts can not be read", last)
        self.assertIn("Lesson: " + self.LESSON, last)
        self.assertNotIn(self.LESSON, json.dumps(self.work("b", [])[0].chat))
        fit.learn.answer(fit.learn.proposals()[0]["id"], "keep")
        fit, (more, last) = self.work("c", [("run_command", {"command": "py sum.py bank.csv"}, "total 12")])
        self.assertIn(self.LESSON, fit.chat[0]["content"])
        self.assertIn("Used what we learnt on", last)
        self.assertNotIn(self.LESSON, json.dumps([r["text"] for r in fit.t.rows]))


class BrokenTests(Base):
    def test_the_work_goes_on(self):
        self.kept(YES[0][0])
        x = self.chat("a")
        (self.base / "config" / "memory.db").write_bytes(b"this is no database" * 100)
        t = trip(YES[2][0])
        self.assertEqual(x.keep(t), [])
        self.assertFalse(t.items[-1].get("sorted"), "taken up later")
        x.quiet = 0
        self.assertEqual(x.call("read_file", {"path": "bank.csv"}, lambda n, a: "text"), "text")
        with self.assertRaises(KeyError):
            x.call("run_command", {"command": "x"}, lambda n, a: {}["no"])
        for f in (lambda: x.start("run the tests"), lambda: x.end(t), lambda: x.recall("a"), x.jobs, x.listing, x.proposals, lambda: x.delete(1), lambda: x.answer(1, "keep"), lambda: x.used("[lesson 1]", True), lambda: x.still("")):
            x.quiet = 0
            f()
        self.assertTrue(any("lessons:" in s for s in self.log))


if __name__ == "__main__":
    unittest.main()
