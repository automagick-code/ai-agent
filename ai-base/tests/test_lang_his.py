"""His own design of 12-23: USE A TOOL v2, FIX IT, FIND OUT v5. The app holds the steps and does the work; the model answers one question at a time."""
import random
import re
import unittest
from pathlib import Path

from core.lang import engine as e
from core.lang import finders, places, tables, tools
from tests.test_lang import World

FIND, USE = "find_out@v5", "use_tool@v2"


class Net:
    """A web of two pages."""
    class Rest(Exception):
        pass
    asked: list = []

    def ready(self):
        return ""

    def search(self, words):
        self.asked.append(words)
        return [{"at": "https://a.org/x", "title": "How to fix it", "text": "use the switch --in"}, {"at": "https://b.org/y", "title": "Other", "text": "nothing"}]

    def open(self, at, about, most=3):
        return {"title": "How to fix it", "parts": ["The switch is called --in since version 2.\nIt costs 12 euros."], "date": ""}


class Shut(Net):
    def ready(self):
        return "the web is switched off"


def says(**rules):
    """A model that answers by what is asked: the one question of each step."""
    keys = {"fill": "what are all inputs for this one call", "plan": "how do we get this", "count": "what exactly shall it do", "answer": "is that enough to answer", "judge": "what is the problem, and what is the way", "inputs": "what are all inputs", "tool": "which tool does that, in one single call", "pages": "which pages", "where": "where can the answer be",
            "which": "which of them are needed", "calc": "which formulas", "pick": "which tool does this step"}

    def ask(question, shape, system="", think=False, tokens=0):
        for name, words in keys.items():
            if words in question:
                ask.asked.append((name, question))
                a = rules.get(name)
                a = a.pop(0) if isinstance(a, list) and len(a) > 1 else a[0] if isinstance(a, list) else a
                if a is None:
                    raise ValueError(f"nobody expected the question {name}")
                return a(question) if callable(a) else a
        raise ValueError(f"an unknown question: {question[-300:]}")
    ask.asked = []
    return ask


def answered(text, source=1, line=1):
    return {"way": "answer", "answer": text, "proof": [{"source": source, "line": line}]}


class His(World):
    def setUp(self):
        super().setUp()
        Net.asked = []

    def job(self, model=None, web=None, **more):
        return super().job(model, sources={"web": web or Shut}, **more)

    def find(self, model, question="q", web=None, user=None, **args):
        job = self.job(model, web=web, user=user)
        job.d["wish"] = question
        out = e.run(job, FIND, {"question": question, "about": "files", **args})
        self.steps = [t["step"] for t in job.d["root"]["trace"]]
        self.last = job
        return out

    def run_tool(self, tool, inputs, model=None, web=None, user=lambda q, c: "stop", **args):
        job = self.job(model or says(), web=web, user=user)
        out = e.run(job, USE, {"tool": tool, "inputs": inputs, "why": "w", **args})
        self.steps = [t["step"] for t in job.d["root"]["trace"]]
        self.last = job
        return out


class FindOut(His):
    def test_the_app_counts(self):
        (self.root / "bank.csv").write_text("Date;Shop;Amount\n03.12.2026;REWE Markt;-23,40\n05.12.2026;Rewe City;-31,05\n06.11.2026;Aldi;-1.200,00\n", encoding="utf-8")
        m = says(plan={"calls": [{"tool": "count_in", "files": ["bank.csv"], "what": "all of rewe"}]},
                 count={"over": ["bank.csv"], "what": "sum", "column": "Amount", "times": "", "where": [{"column": "Shop", "test": "contains", "value": "rewe"}], "group": "", "part": ""},
                 answer=lambda q: answered("You spent 54.45 at Rewe.", 1, 2) if "-54.45" in q else answered("no"))
        out = self.find(m, "how much did i spend at rewe")
        self.assertIn("54.45", out["text"])
        self.assertIn("counted by the app in bank.csv", out["text"])
        self.assertEqual([n for n, _q in m.asked], ["plan", "count", "answer"])
        self.assertFalse(list(self.top.rglob("*.py")) and any("count" in p.name for p in self.top.rglob("*.py")))      # no program was written

    def test_nothing_counted_is_said_with_what_is_there(self):
        (self.root / "bank.csv").write_text("Date;Shop;Amount\n03.12.2026;REWE Markt;-23,40\n05.12.2026;Aldi;-31,05\n", encoding="utf-8")
        form = {"over": ["bank.csv"], "what": "sum", "column": "Amount", "times": "", "group": "", "part": ""}
        m = says(plan={"calls": [{"tool": "count_in", "files": ["bank"], "what": "rewe"}]}, count=[{**form, "where": [{"column": "Shop", "test": "is", "value": "rewe"}]}, {**form, "where": [{"column": "Shop", "test": "contains", "value": "rewe"}]}],
                 answer=answered("23.40", 1, 2))
        self.assertIn("23.40", self.find(m, "how much at rewe")["text"])
        self.assertIn("REWE Markt", m.asked[2][1])

    def test_a_place_that_is_not_known_first(self):
        """His own example: search in a file, but where is the file? The listing stays in the notebook, the model never gets the results it does not need."""
        (self.root / "config").mkdir()
        (self.root / "config" / "settings.json").write_text('{\n "color": "red",\n "invoice": "monthly"\n}')
        m = says(plan={"calls": [{"tool": "search_in_files", "words": ["invoice"], "files": ["settings.json"]}]}, answer=lambda q: answered("It is in line 3 of config/settings.json.", 1, 4))
        out = self.find(m, "where is invoice in my settings file")
        self.assertIn("config/settings.json", out["text"])
        self.assertEqual(self.steps.count("run"), 1)

    def test_a_file_that_is_not_there(self):
        m = says(plan=[{"calls": [{"tool": "read_files", "files": ["taxes2020.xlsx"]}]}, {"calls": [{"tool": "read_files", "files": ["notes.txt"]}]}], answer=answered("eggs", 1, 1))
        self.assertEqual(self.find(m, "what do i need")["is"], "done")
        self.assertIn("there is no file 'taxes2020.xlsx'", m.asked[1][1])

    def test_the_next_question(self):
        """Not enough: the model says which question comes next, the app asks how, and what was found before is still there."""
        m = says(plan=[{"calls": [{"tool": "search_in_files", "words": ["nowhere"], "files": []}]}, {"calls": [{"tool": "read_files", "files": ["notes.txt"]}]}],
                 answer=[{"way": "next question", "next": "what stands in the notes", "where": "files"}, answered("milk", 2, 1)])
        self.assertEqual(self.find(m, "what must i buy")["is"], "done")
        self.assertIn("Now to be answered first: what stands in the notes", m.asked[2][1])
        self.assertIn("search in files: nowhere", m.asked[2][1])

    def test_only_open_tools_are_offered(self):
        m = says(plan={"calls": [{"tool": "search_web", "searches": ["x y"]}]}, answer=answered("no idea at all"))
        self.find(m, "what is in there")
        self.assertNotIn("search_web", m.asked[0][1])
        self.assertNotIn("run_command", m.asked[0][1])

    def test_the_web_is_searched_when_it_goes_on_too_long(self):
        n = iter(range(100))
        m = says(plan=lambda q: {"calls": [{"tool": "search_web", "searches": [f"word {next(n)}"]}]} if "- search_web" in q and "- read_files" not in q else {"calls": [{"tool": "look_at_pc", "looks": ["disks"]}]}, pages={"open": [1]},
                 answer=lambda q: answered("The switch is called --in", int(__import__("re").search(r"source (\d+): How to fix", q)[1]), 1) if "since version 2" in q else {"way": "next question", "next": f"what about {next(n)}", "where": "pc"})
        out = self.find(m, "why does wordcrab not start", web=Net, about="this computer")
        self.assertTrue(Net.asked)
        self.assertIn("a.org", out["text"])

    def test_a_question_to_him_is_no_look_up(self):
        """12-24, real model: "find me deals": three rounds of 60 s with "which do you want?" as the next thing to look up; and "Yes, that's enough to answer him" stood in the answer."""
        m = says(plan={"calls": [{"tool": "read_files", "files": ["notes.txt"]}]}, answer=[{"way": "next question", "next": "Do you want milk or eggs?", "where": "files"}, answered("Yes, that's enough to answer him \u2014 and you need milk and more eggs.", 1, 1)])
        out = self.find(m, "what do i need")
        self.assertTrue(out["text"].startswith("You need milk"), out["text"])
        self.assertEqual(self.steps.count("run"), 1)

    def test_figures_in_a_file_are_never_copied(self):
        """12-24, real model: it reckoned 1.20 + 1.50 from the first two lines of the list and forgot the third."""
        m = says(plan=[{"calls": [{"tool": "calculate", "what": "apple 1.20 + pear 1.50"}]}, {"calls": [{"tool": "count_in", "files": ["shop/prices.csv"], "what": "all prices"}]}],
                 count={"over": ["shop/prices.csv"], "what": "sum", "column": "price", "times": "", "where": [], "group": "", "part": ""}, answer=answered("3.50 together [1:2]", 1, 2))
        out = self.find(m, "what do all things in the price list cost")
        self.assertIn("never copied by hand", m.asked[1][1])
        self.assertTrue(out["text"].startswith("3.50 together\n"), out["text"])

    def test_cites(self):
        from core.lang.pieces.find_out.v5 import cites
        self.assertEqual(cites("IPS [4:125; 6:5]. Yes (source 1, lines 49-51). [2] at 12:30"), ("IPS [4][6]. Yes [1]. [2] at 12:30", [{"source": 4, "line": 125}, {"source": 6, "line": 5}, {"source": 1, "line": 49}]))

    def test_pictures_are_there_too(self):
        (self.root / "img").mkdir()
        for n in ("cat.png", "dog.png"):
            (self.root / "img" / n).write_bytes(b"\x89PNG\0\0")
        m = says(plan={"calls": [{"tool": "read_files", "files": ["notes.txt"]}]}, answer=lambda q: answered("dog.png is not used", 1, 1) if "| img/dog.png" in q else answered("no"))
        self.assertIn("dog.png", self.find(m, "which pictures are not used")["text"])
        self.assertIn("Also there, no text: img/cat.png", m.asked[0][1])

    def test_nothing_is_open(self):
        out = self.find(says(), "what is new", about="web")
        self.assertEqual(out["is"], "impossible")
        self.assertIn("switched off", out["text"])

    def test_reckoning(self):
        m = says(plan={"calls": [{"tool": "calculate", "what": "15 % of 80"}]}, calc={"steps": [{"name": "part", "formula": "80 * 15 / 100"}]}, answer=answered("12", 1, 1))
        self.assertIn("12", self.find(m, "what is 15% of 80")["text"])

    def test_nothing_that_changes_is_run(self):
        (self.root / "a.py").write_text("print(1)")
        m = says(plan=[{"calls": [{"tool": "run_command", "command": "rm a.py"}]}, {"calls": [{"tool": "read_files", "files": ["a.py"]}]}], answer=answered("it works", 1, 1))
        self.find(m, "why does a.py crash")
        self.assertTrue((self.root / "a.py").exists())

    def test_the_answer_goes_into_a_file(self):
        m = says(plan={"calls": [{"tool": "read_files", "files": ["notes.txt"]}]}, answer=answered("Buy milk.", 1, 1))
        self.find(m, "what must i buy", file="OUT.md")
        self.assertIn("Buy milk", (self.root / "OUT.md").read_text(encoding="utf-8"))


class FixIt(His):
    def test_a_known_error_needs_no_model(self):
        self.assertEqual(self.run_tool("read_file", {"path": "leter_to_the_bank.txt"})["is"], "done")
        self.assertEqual(self.steps, ["begin", "fill", "allowed", "run", "left", "fix", "back", "fill", "allowed", "run", "close"])

    def test_no_card_makes_one(self):
        card = {"about": "x", "inputs": [{"name": "file", "type": "text", "needed": True, "about": ""}, {"name": "out", "type": "text", "needed": True, "about": ""}], "call": [["--in", "{file}"], ["--to", "{out}"]], "once": False}
        out = self.run_tool("wordcrab", {"file": "notes.txt", "out": "n.txt"}, lambda *a, **k: card)
        self.assertEqual(out["is"], "done", out)
        self.assertIn("create", self.steps)

    def test_six_tries_then_he_is_asked(self):
        n, asked = iter(range(100)), []
        m = says(judge=lambda q: {"problem": f"cause {next(n)}", "way": "other inputs", "what": "another name"}, inputs=lambda q: {"inputs": {"path": f"zz{next(n)}.qq"}}, pages={"open": [1]}, plan={"calls": [{"tool": "search_web", "searches": ["file is missing"]}]},
                 answer=answered("The switch is called --in", 2, 1))
        out = self.run_tool("read_file", {"path": "qqqq.zz"}, m, web=Net, user=lambda q, c: asked.append(q) or "stop")
        self.assertEqual(out["is"], "impossible")
        self.assertEqual(self.steps.count("fix"), 6)
        self.assertEqual(len(asked), 1)
        judged = [q for k, q in m.asked if k == "judge"]
        self.assertEqual(["Found out:" in q for q in judged], [False] * 3 + [True] * 3)      # the web from the 4th on
        self.assertIn("cause 0", judged[1])                                                  # it hears what was tried
        self.assertEqual(sum("find_out" in str(p) for p in [r["piece"] for r in e.trail(self.last.d["root"])]) > 0, True)

    def test_what_he_says_is_tried(self):
        m = says(judge=lambda q: {"problem": "x", "way": "other inputs", "what": "notes.txt"}, inputs=lambda q: {"inputs": {"path": "notes.txt" if "He means" in q else f"no{len(m.asked)}.qq"}})
        self.assertEqual(self.run_tool("read_file", {"path": "qqqq.zz"}, m, user=lambda q, c: "He means notes.txt")["is"], "done")

    def test_the_same_fix_is_refused(self):
        m = says(judge={"problem": "x", "way": "other inputs", "what": "again"}, inputs={"inputs": {"path": "qqqq.zz"}})
        self.run_tool("read_file", {"path": "qqqq.zz"}, m, tries=2)
        self.assertTrue(any("exactly the call that failed" in q for _k, q in m.asked))
        self.assertEqual(self.steps.count("run"), 1)

    def test_no_fix_inside_a_fix(self):
        m = says(judge={"problem": "x", "way": "do something first", "what": "run it"}, tool={"tool": "run_command"}, inputs={"inputs": {"command": "exit 3"}})
        self.run_tool("read_file", {"path": "qqqq.zz"}, m, tries=3)
        deep = [r["level"] for r in e.trail(self.last.d["root"]) if r["piece"] == "fix_it"]
        self.assertEqual(max(deep), 1)
        self.assertEqual(self.steps.count("fix"), 3)

    def test_a_fix_that_did_not_help_is_put_back(self):
        n = iter(range(100))
        m = says(judge={"problem": "x", "way": "do something first", "what": "write a file"}, tool={"tool": "write_file"}, inputs=lambda q: {"inputs": {"path": f"extra{next(n)}.txt", "content": "x"}})
        self.run_tool("read_file", {"path": "qqqq.zz"}, m, tries=2)
        self.assertFalse((self.root / "extra0.txt").exists())

    def test_text_is_never_changed_by_a_fix(self):
        (self.root / "books.py").write_text("keep me")
        m = says(judge={"problem": "x", "way": "other inputs", "what": "y"}, inputs={"inputs": {"path": "books.py", "content": "REPLACE_WITH_FULL_FILE_CONTENT"}})
        self.run_tool("write_file", {"path": str(self.root), "content": "borrower"}, m, tries=2)
        self.assertEqual((self.root / "books.py").read_text(), "keep me")

    def test_no_tool_named(self):
        """An action in words: one question for the tool, one for its inputs, the app does the rest."""
        m = says(pick={"tool": "edit_file"}, fill=lambda q: {"known": "milk" in q, "inputs": {"path": "notes.txt", "old_text": "milk", "new_text": "oat milk"}, "not_known": ""})
        self.assertEqual(self.run_tool("", {}, m, why="change milk to oat milk in notes.txt")["is"], "done")
        self.assertIn("oat milk", (self.root / "notes.txt").read_text())

    def test_another_separator_is_the_repair(self):
        m = says(judge={"problem": "it is a comma", "way": "other inputs", "what": "comma"}, inputs={"inputs": {"path": "shop/prices.csv", "old_text": "pear,1.50", "new_text": "pear,1.60"}})
        self.run_tool("edit_file", {"path": "shop/prices.csv", "old_text": "pear;1.50", "new_text": "pear;1.60"}, m)
        self.assertIn("pear,1.60", (self.root / "shop/prices.csv").read_text())

    def test_no_tests_is_no_result(self):
        self.run_tool("run_command", {"command": "echo Ran 0 tests in 0.000s; exit 5"}, tries=0, ask=False)
        self.assertEqual(self.steps, ["begin", "fill", "allowed", "run", "left", "close"])

    def test_standing_still_in_the_background_is_no_repair(self):
        m = says(judge={"problem": "x", "way": "other inputs", "what": "background"}, inputs={"inputs": {"command": "hang", "background": True}})
        self.assertEqual(self.run_tool("run_command", {"command": "hang"}, m, tries=1, quiet=2)["is"], "impossible")

    def test_his_no_is_not_asked_again(self):
        asked = []
        self.access.opt = lambda i, real=self.access.opt: "ask" if i == "do.install" else real(i)
        m = says(judge={"problem": "no java", "way": "do something first", "what": "install it"}, tool={"tool": "run_command"}, inputs={"inputs": {"command": "winget install java"}})
        self.run_tool("run_command", {"command": "javathing a.exe"}, m, user=lambda q, c: asked.append(q) or "no")
        self.assertEqual(self.steps.count("fix"), 1)
        self.assertEqual(len(asked), 2)                       # may I install it? and: it needs that, what now?

    def test_a_password_goes_straight_to_him(self):
        asked = []
        self.run_tool("run_command", {"command": "wantslogin"}, user=lambda q, c: asked.append(q) or "stop", quiet=60)
        self.assertIn("only you", asked[0])
        self.assertNotIn("fix", self.steps)


class Beside(unittest.TestCase):
    """12-24, real PC: the portable Python does not look beside a program, so main.py could not import its own files."""

    def test_the_line(self):
        for line, yes in (("python main.py birthdays", 1), ('cd x; python "a b.py" 1', 1), ("python -m unittest discover", 0), ('python -c "import x"', 0), ("python run.py; python b.py", 2), ("echo python main.py", 0)):
            self.assertEqual(tools.beside(line).count("run_here.py"), yes, line)

    def test_it_finds_them_and_hides_itself(self):
        import subprocess, sys, tempfile   # noqa: E401
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "store.py").write_text("X = 5\ndef bad():\n    raise ValueError('no')\n")
            (Path(d) / "main.py").write_text("import sys, store\nprint(store.X, sys.argv[1:], __name__)\nif len(sys.argv) > 2: store.bad()\n")
            here = str(Path(tools.__file__).with_name("run_here.py"))
            run = lambda *a: subprocess.run([sys.executable, "-I", here, str(Path(d) / "main.py"), *a], capture_output=True, text=True)   # noqa: E731
            self.assertEqual(run("a").stdout.strip(), "5 ['a'] __main__")
            bad = run("a", "b")
            self.assertEqual((bad.returncode, "ValueError: no" in bad.stderr, "run_here" in bad.stderr, "runpy" in bad.stderr), (1, True, False, False), bad.stderr)


class Allowed(His):
    def switch(self, value):
        self.app.settings.load = lambda: {"folders": [str(self.root)], "agent": {"tool.write_file": value, "do.commands": value}}
        from core import permissions, runner, undo
        self.access = permissions.Access(self.app, "t")
        self.desk = runner.Runner(self.app.base, self.access, undo.Changes(self.app.base, "t"))

    def test_switched_off_asks_him(self):
        for value in ("no", "ask", "later"):
            self.switch(value)
            (self.top / "job.json").unlink(missing_ok=True)
            asked = []
            out = self.run_tool("run_command", {"command": "echo hello"}, user=lambda q, c: asked.append(q) or "yes")
            self.assertEqual((out["is"], len(asked)), ("done", 1), f"{value}: {out}")
            self.assertIn("echo hello", asked[0])
            self.assertNotIsInstance(self.access.opt, tools.Once)            # open for one call, then shut again

    def test_his_no_ends_it(self):
        self.switch("no")
        out = self.run_tool("run_command", {"command": "echo hello"}, user=lambda q, c: "no")
        self.assertEqual((out["is"], self.steps[-1]), ("impossible", "close"))
        self.assertNotIn("fix", self.steps)

    def test_the_app_itself_is_never_stopped(self):
        import os
        asked = []
        self.run_tool("run_command", {"command": f"kill {os.getpid()}"}, user=lambda q, c: asked.append(q) or "yes")
        self.assertEqual(asked, [])


class Tables(unittest.TestCase):
    T = tables.Table("t", ["name", "price", "pieces", "day"], [["Apple", "1,50", 2, "2026-01-05"], ["Pear", "2,00", 1, "2026-02-01"], ["apple", "n/a", 4, "2026-02-09"]])

    def test_counts(self):
        c = lambda *a, **k: tables.count([self.T], *a, **k)   # noqa: E731
        self.assertIn("count of rows: 3", c("count"))
        self.assertIn("sum of price x pieces: 5", c("sum", "price", "pieces"))
        self.assertIn("left out: 1 rows", c("sum", "price"))
        self.assertIn("2026-02: 2", c("count", group="day", part="month"))
        self.assertIn("of these 2 where", c("count", where=[{"column": "name", "test": "is", "value": "APPLE"}]))
        self.assertIn("of these 2 where", c("count", where=[{"column": "day", "test": "is", "value": "2026-02"}]))
        self.assertIn("of these 1 where", c("count", where=[{"column": "day", "test": "less than", "value": "2026-02-01"}]))
        self.assertIn("Pear", c("biggest", "price").splitlines()[3])
        self.assertIn("holds, for example: Apple; Pear", c("count", where=[{"column": "name", "test": "is", "value": "Plum"}]))
        for bad in (("sum",), ("sum", "nix"), ("sum", "name"), ("nix",)):
            self.assertRaises(ValueError, c, *bad)

    def test_numbers(self):
        for text, comma, want in (("1.234,56", True, 1234.56), ("1,234.56", False, 1234.56), ("$ 12.50", None, 12.5), ("-3 %", None, -3), ("(5)", None, -5), ("1.200", True, 1200), ("12,5", None, 12.5), ("1,200", False, 1200), ("abc", None, None), ("2026-01-02", None, None)):
            self.assertEqual(tables.number(text, comma), want, text)

    def test_lists_that_belong_together(self):
        c = tables.Table("shop.db#customers", ["id", "name", "city"], [[1, "Ann", "Berlin"], [2, "Bo", "Ulm"]])
        o = tables.Table("shop.db#orders", ["id", "customer_id", "total"], [[1, 1, 20.5], [2, 2, 9], [3, 1, 100]])
        both = tables.joined([c, o])
        self.assertEqual([t.name for t in both], ["shop.db#orders with its customers"])
        self.assertIn("sum of total: 120.50", tables.count(both, "sum", "total", where=[{"column": "customers.city", "test": "is", "value": "berlin"}]))

    def test_words(self):
        self.assertIn("garden: 2x", tables.count([tables.Table("d#words", ["word"], [["garden"], ["wet"], ["garden"]])], "count"))

    def test_reckon_runs_nothing_else(self):
        self.assertIn("= 954.83", tables.reckon([{"name": "r", "formula": "0.04/12"}, {"name": "pay", "formula": "200000*r/(1-(1+r)**-360)"}]))
        for bad in ("__import__('os')", "open('x')", "x", "9**9**9", "1/0", "[1]*9", ""):
            self.assertRaises(ValueError, tables.reckon, [{"name": "a", "formula": bad}])


class Rubbish(His):
    """Whatever the model says, every piece ends, and nothing is changed or lost."""

    def value(self, r, shape, depth=0):
        if "anyOf" in shape:
            return self.value(r, r.choice(shape["anyOf"]), depth)
        if "enum" in shape:
            return r.choice(shape["enum"])
        kind = shape.get("type")
        if kind == "object":
            return {k: self.value(r, v, depth + 1) for k, v in shape.get("properties", {}).items() if r.random() > .05}
        if kind == "array":
            return [self.value(r, shape["items"], depth + 1) for _ in range(r.randint(0, 3))]
        if kind == "integer":
            return r.randint(-1, 9)
        if kind == "boolean":
            return r.random() > .5
        return r.choice(["", "notes.txt", "shop/prices.csv", "x", "apple", "report", "nowhere at all", "1+1", "*"])

    def test_it_always_ends(self):
        before = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        for seed in range(150):
            r = random.Random(seed)
            m = lambda q, shape, *a, r=r, **k: r.choice([self.value(r, shape), self.value(r, shape), self.value(r, shape), {}, ValueError("cut")]) if r.random() > .03 else "no form"   # noqa: E731

            def ask(q, shape, system="", think=False, tokens=0, m=m):
                a = m(q, shape)
                if isinstance(a, Exception):
                    raise a
                return a
            job = self.job(ask, web=r.choice([Net, Shut]), user=lambda q, c, r=r: r.choice(["no", "stop"]), path=self.top / f"j{seed}.json")
            job.sources["pc"] = Net
            job.d["wish"] = "what costs an apple"
            out = e.run(job, FIND, {"question": "what costs an apple", **({"about": r.choice(["files", "web", "this computer"])} if r.random() > .3 else {})})
            self.assertIn(out["is"], e.OUTCOMES)
            broke = [f"{t['piece']}.{t['step']} {t['note']}" for t in e.trail(job.d["root"]) if t["out"] == "broke"]
            self.assertEqual(broke, [], f"seed {seed}")
            self.assertNotIn("too many steps", str(out))
        self.assertEqual(before, {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file() and p in before})


if __name__ == "__main__":
    unittest.main()
