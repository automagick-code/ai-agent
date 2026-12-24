"""Saved workflows (core/lang/workflows.py, saving.py, blanks.py, reruns.py, pieces/saved, the timer in clock.py): kept from a plan, run again in a changed world, healed, and nothing done twice."""
import json
import os
import random
import re
import threading
import time
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from core import permissions, runner, undo
from core.lang import blanks, clock, saving, workflows
from core.lang import engine as e
from core.loops.engine import Stopped
from tasks import lang_saved
from tests.test_lang import World

DAY = date(2026, 12, 21)
KEYS = {"keep": "what of that is another one the next time", "blanks": "which values does he want this time", "text": "what is the text this time", "find": "what stands there now in its place", "heal": "what has changed, and what does this step need now",
        "judge": "what is the problem, and what is the way", "fill": "what are all inputs for this one call", "inputs": "what are all inputs", "tool": "which tool does that, in one single call", "pick": "which tool does this step"}


def says(**rules):
    """A model that answers by what is asked; a question nobody expected gets no answer."""
    def ask(question, shape, system="", think=False, tokens=0):
        for name, words in KEYS.items():
            if words in question:
                ask.asked.append((name, question))
                a = rules.get(name)
                a = a.pop(0) if isinstance(a, list) and len(a) > 1 else a[0] if isinstance(a, list) else a
                a = a(question) if callable(a) else a
                if a is None:
                    raise ValueError(f"nobody expected the question {name}")
                return a
        raise ValueError(f"an unknown question: {question[-200:]}")
    ask.asked = []
    return ask


def named(question: str, **how) -> dict:
    """An answer to the one question of keeping: which of the numbered things are new."""
    rows = re.findall(r'^(\d+)\. "(.*?)" \(', question, re.M)
    return {"name": "x", "about": "y", "blanks": [{"number": int(n), "name": how[t], "how": "new each time"} for n, t in rows if t in how]}


def fix(command: str):
    return {"judge": {"problem": "it is called another way now", "way": "other inputs", "what": command}, "inputs": {"inputs": {"command": command}}}


class Base(World):
    def setUp(self):
        super().setUp()
        os.environ["LOCAL_AGENT_QUIET"] = "1"
        self.base, self.day = self.top / "base", [DAY]
        p = mock.patch.object(blanks, "today", lambda: self.day[0])
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(workflows._mine.clear)
        self.number = 0
        for f in self.root.rglob("*"):
            if f.is_file():
                f.unlink()

    def put(self, name, text):
        (self.root / name).parent.mkdir(parents=True, exist_ok=True)
        (self.root / name).write_text(text, encoding="utf-8")

    def read(self, name):
        return (self.root / name).read_text(encoding="utf-8") if (self.root / name).exists() else ""

    def keep(self, name, goal, *steps, **more):
        """steps: (what, seen_by, (tool, inputs), ...), really run once."""
        rows = [lang_saved.step(w, *calls, seen=seen) for w, seen, *calls in steps]
        plan = lang_saved.first(SimpleNamespace(root=self.root), self.box(), rows, goal)
        return workflows.keep(self.base, plan, name, message=goal, root=self.root, box=self.box(), **more)

    def go(self, name, model=None, user=lambda q, c: "stop", job=None, **more):
        self.number += 1
        self.job_ = job or self.job(model or says(), path=self.top / f"run{self.number}.json", user=user, base=self.base, stopped=more.pop("stopped", lambda: False))
        return workflows.run(self.job_, {"name": name, **more})

    def tool_runs(self, d=None):
        return [r for r in e.trail(d or self.job_.d["roots"][0]) if (r["piece"], r["step"]) == ("use_tool", "run")]


RUN = lambda c: ("run_command", {"command": c})   # noqa: E731


class Finding(unittest.TestCase):
    """The blanks, by the app alone."""

    def test_dates_in_any_form(self):
        for text, name, form in (("r_2026-12-24.txt", "today", "YYYY-MM-DD"), ("r_20261224.txt", "today", "YYYYMMDD"), ("am 24.12.2026", "today", "DD.MM.YYYY"), ("12/24/2026", "today", "MM/DD/YYYY"), ("December 24, 2026", "today", "MMMM D, YYYY"), ("24. Dezember 2026", "today", "D. MMMM YYYY"),
                                 ("2026-12-23", "yesterday", "YYYY-MM-DD"), ("x-2026-12.zip", "this_month", "YYYY-MM"), ("November 2026", "last_month", "MMMM YYYY"), ("2026-11-30", "last_of_last_month", "YYYY-MM-DD"), ("2026-W52", "today", "YYYY-Www")):
            steps, found = blanks.find([{"n": "1", "args": {"command": f"do {text}"}, "gave": ""}], "x", {}, date(2026, 12, 24))
            self.assertEqual([(b["name"], b["form"]) for b in found], [(name, form)], text)
            self.assertEqual(blanks.fill(steps[0]["args"], {name: found[0]["was"]})["command"], f"do {text}")

    def test_over_the_new_year(self):
        at = lambda which, day, form="YYYY-MM-DD": blanks.say(blanks.moved(day, which), form)   # noqa: E731
        self.assertEqual(at("yesterday", date(2027, 1, 1)), "2026-12-31")
        self.assertEqual(at("last_month", date(2027, 1, 31), "YYYY-MM"), "2026-12")
        self.assertEqual(at("last_month", date(2027, 3, 31)), "2027-02-28")
        self.assertEqual(at("next_month", date(2026, 12, 31), "MM.YYYY"), "01.2027")
        self.assertEqual(at("today", date(2027, 1, 1), "YYYY-Www"), "2026-W53")

    def test_a_number_that_only_looks_like_one(self):
        steps, found = blanks.find([{"n": "1", "args": {"command": "x 120261224 --port 2026"}, "gave": ""}], "", {}, date(2026, 12, 24))
        self.assertEqual(found, [])

    def test_the_newest_of_a_kind(self):
        self.assertEqual([blanks.kind_of(n) for n in ("a/bank_2026-12-20.csv", "bank 20 Dec 2026 (3).csv", "notes.txt", "IMG_0042.jpg", "v2/data.csv")], ["a/bank_*.csv", "bank *.csv", "notes.txt", "IMG_*.jpg", "v2/data.csv"])
        there = {n: Path(n) for n in ("b_2026-12-20.csv", "b_2027-01-02.csv", "b_2026-12-31.csv", "c_2028-01-01.csv")}
        self.assertEqual(blanks.like(there, "b_*.csv")[0], "b_2027-01-02.csv")
        self.assertEqual(blanks.like({n: Path(n) for n in ("31.12.2026.csv", "02.01.2027.csv")}, "*.csv")[0], "02.01.2027.csv")

    def test_what_a_step_brought(self):
        steps, found = blanks.find([{"n": "1", "args": {"command": "sum"}, "gave": "rows: 12\ntotal: 30.50"}, {"n": "2", "args": {"content": "It is 30.50 now"}, "gave": ""}], "", {}, DAY)
        self.assertEqual((found[0]["kind"], blanks.take("rows: 7\ntotal: 1,200.75", found[0]), blanks.take("nothing", found[0])), ("step", "1,200.75", None))
        self.assertNotIn("30.50", steps[1]["args"]["content"])

    def test_not_every_file(self):
        call = lambda n, line: {"n": n, "what": "x", "piece": "use_tool@v2", "args": {"tool": "run_command", "inputs": {"command": line}}, "gave": ""}   # noqa: E731
        there = {n: Path(n) for n in ("a.py", "b.py", "in/a.txt", "in/b.txt", "in/c.txt")}
        size = lambda *lines: len(blanks.together([call(str(i), x) for i, x in enumerate(lines)], there))   # noqa: E731
        self.assertEqual(size("python a.py", "python b.py"), 2)                                    # two programs
        self.assertEqual(size("python t.py in/a.txt", "python t.py in/b.txt"), 2)                  # two of three: somebody chose them
        self.assertEqual(size(*(f"python t.py in/{n}.txt" for n in "abc")), 1)
        self.assertEqual(size(*(f"del in/{n}.txt" for n in "abc")), 3)                             # never "delete everything like it"

    def test_one_figure_alone(self):
        steps, found = blanks.find([{"n": "1", "args": {"command": "x"}, "gave": "rows: 3\nopen: 5"}, {"n": "2", "args": {"content": "Miller has open: 5 of 3"}, "gave": ""}], "", {}, DAY)
        self.assertEqual((len(found), blanks.take("rows: 9\nopen: 12", found[0])), (1, "12"))
        step = {"piece": "use_tool@v2", "args": {"tool": "write_file", "inputs": {"path": "a.txt", **steps[1]["args"]}}}
        self.assertTrue(saving.written_text(step, [{"gave": "rows: 3\nopen: 5"}]))              # the 3 is still a figure of that day: the text is written anew

    def test_a_value_brings_no_command(self):
        for value in ("a; rm -rf x", "$(x)", "a | b", 'a"b', "a\nb", "-rf", "`x`"):
            self.assertRaises(blanks.Bad, blanks.fill, {"command": "show \u27e6w\u27e7"}, {"w": value})
        self.assertEqual(blanks.fill({"command": "show \u27e6w\u27e7"}, {"w": "a b"})["command"], "show 'a b'")
        self.assertEqual(blanks.fill({"command": "show '\u27e6w\u27e7'"}, {"w": "a b"})["command"], "show 'a b'")
        self.assertRaises(blanks.Bad, blanks.fill, {"command": "show '\u27e6w\u27e7'"}, {"w": "it's"})
        self.assertEqual(blanks.fill({"command": "a \u27e6f\u27e7 out/\u27e6file name\u27e7 >\u27e6f\u27e7; b"}, {"f": "x", "file name": "it's a.txt"}, True)["command"], "a x 'out/it''s a.txt' >x; b")
        self.assertEqual(blanks.fill({"content": "{x} [[w]] \u27e6w\u27e7"}, {"w": "a; b"})["content"], "{x} [[w]] a; b")      # his own brackets are no blanks

    def test_once(self):
        step = lambda what, **i: {"piece": "use_tool@v2", "what": what, "args": {"tool": i.pop("tool", "run_command"), "inputs": i}}   # noqa: E731
        yes = [step("x", command="echo a >> log.txt"), step("x", command="Add-Content log.txt a"), step("send the report to Ann", command="python go.py"), step("x", command="git push"), step("x", tool="edit_file", path="a", old_text="end", new_text="end\nmore")]
        no = [step("count the orders", command="python count.py orders.csv"), step("x", command="copy a b"), step("x", tool="edit_file", path="a", old_text="1", new_text="2"), step("x", tool="write_file", path="a", content="send"), step("send it", tool="read_file", path="a")]
        self.assertEqual([saving.only_once(s) for s in yes + no], [True] * 5 + [False] * 5)

    def test_a_repair_that_only_hides(self):
        step = lambda c: {"args": {"inputs": {"command": c}}}   # noqa: E731
        self.assertEqual([bool(saving.no_repair(step("python a.py"), step(c))) for c in ("echo done", "python a.py; exit 0", "python a.py 2>$null", "python a.py --new", "python b.py")], [True, True, True, False, False])


class Worlds(Base):
    """The jobs for the real model (tasks/lang_saved.py), with a model that gives the right answers: the worlds are solvable, and the rest is the app."""

    def play(self, name, **rules):
        rules.setdefault("keep", lambda q: named(q))
        model = says(**rules)
        w = SimpleNamespace(root=self.root, desk=self.desk, kept=self.kept, access=self.access)
        for n, text in lang_saved.JOBS[name][1].items():
            self.put(n, text)
        wrong, self.trail, self.texts = lang_saved.one(self.app, model, w, name, self.top / "out", base=self.base)
        self.assertEqual(wrong, "", "\n".join([self.trail, *self.texts]))
        return [n for n, _q in model.asked]

    def test_newest_file(self):
        self.assertEqual(self.play("newest_file"), ["keep"])      # moved folder, new year: not one question to the model

    def test_separator(self):
        self.assertEqual(self.play("separator", **fix("python sums.py sales.csv --sep semicolon")), ["keep", "judge", "inputs"])      # and back to the comma: the older way, no question

    def test_new_column(self):
        self.play("new_column", **fix("python pick.py people.csv 3"))

    def test_option_renamed(self):
        self.assertEqual(self.play("option_renamed", **fix("python export.py --from names.json --target names.txt")), ["keep", "judge", "inputs"])

    def test_folder_of_files(self):
        self.assertEqual(self.play("folder_of_files"), ["keep"])

    def test_never_twice(self):
        self.play("never_twice", keep=lambda q: named(q, **{"82": "weight"}), judge={"problem": "no data", "way": "only the user", "what": "the scale must send its data"})

    def test_nothing_to_do(self):
        self.assertEqual(self.play("nothing_to_do"), ["keep"])

    def test_new_year(self):
        self.assertEqual(self.play("new_year"), ["keep"])

    def test_his_words(self):
        self.play("his_words", keep=lambda q: named(q, Miller="customer"), blanks={"values": [{"name": "customer", "value": "van Dyk"}]})

    def test_text_anew(self):
        self.play("text_anew", text=lambda q: {"text": "Today: paint the fence, then feed the horse."} if "feed the horse" in q else None)


class Healing(Base):
    OLD = "import sys\nfrom pathlib import Path\nif '--out' not in sys.argv: sys.exit('error: unknown option')\nPath('o.txt').write_text('fine')\nprint('ok')\n"

    def setUp(self):
        super().setUp()
        self.put("t.py", self.OLD)
        self.keep("make it", "make o.txt", ("make o.txt", "o.txt is there", RUN("python t.py --out o.txt")))

    def test_twice_right_is_trusted(self):
        self.assertEqual(workflows.current(workflows.get(self.base, "make it"))["state"], "new")
        self.assertEqual(self.go("make it")["is"], "done")
        self.assertEqual(workflows.current(workflows.get(self.base, "make it"))["state"], "trusted")
        self.assertEqual(len(self.tool_runs()), 1)

    def test_repair_only_after_a_whole_right_run(self):
        self.put("t2.py", "print('second')")
        self.keep("two", "two things", ("make o.txt", "o.txt is there", RUN("python t.py --out o.txt")), ("the second", "", RUN("python t2.py")))
        self.put("t.py", self.OLD.replace("--out", "--to"))
        self.put("t2.py", "import sys; sys.exit('error: broken for good')")
        m = says(judge=lambda q: {"problem": "x", "way": "other inputs", "what": "--to"} if "t.py" in q.split("What is not working")[0].split("The step we are on")[1] else None, inputs={"inputs": {"command": "python t.py --to o.txt"}})
        out = self.go("two", m)
        self.assertEqual(out["is"], "partly", out["text"])
        self.assertIn("only for this run", out["text"])
        self.assertEqual(len(workflows.versions(self.base, "two")), 1)
        self.put("t2.py", "print('second')")
        m = says(**fix("python t.py --to o.txt"))
        self.assertEqual(self.go("two", m)["is"], "done")
        self.assertEqual([v["state"] for v in workflows.versions(self.base, "two")], ["new", "new"])
        self.go("two", m)
        self.assertEqual((workflows.versions(self.base, "two")[1]["state"], len(m.asked)), ("trusted", 2))

    def test_the_older_way_before_he_is_asked(self):
        """The repair fails later: the way from before is tried once, by the app alone, and that is a new version too. Nothing is lost."""
        self.put("t.py", self.OLD.replace("--out", "--to"))
        self.go("make it", says(**fix("python t.py --to o.txt")))
        self.put("t.py", self.OLD)
        m, asked = says(), []
        self.assertEqual(self.go("make it", m, user=lambda q, c: asked.append(q) or "stop")["is"], "done")
        self.assertEqual((m.asked, asked, len(self.tool_runs())), ([], [], 2))
        self.assertEqual([v["steps"][0]["args"]["inputs"]["command"] .replace("\u27e6word\u27e7", "o.txt") for v in workflows.versions(self.base, "make it")], [f"python t.py {o} o.txt" for o in ("--out", "--to", "--out")])

    def test_what_has_changed(self):
        """FIX IT finds no way: the one question brings something that must be done before, and it stays in the workflow."""
        self.put("raw.txt", "a")
        self.put("use.py", "from pathlib import Path\nt = Path('in.txt')\nif not t.exists(): raise SystemExit('error: the data is not ready')\nPath('u.txt').write_text(t.read_text())\n")
        self.put("in.txt", "a")
        self.keep("use", "use the data", ("make u.txt", "u.txt is there", RUN("python use.py")))
        (self.root / "in.txt").unlink()
        seen = []
        m = says(judge={"problem": "x", "way": "other inputs", "what": "?"}, inputs=lambda q: {"inputs": {"command": f"python use.py {len(m.asked)}"}} if "for run_command now" in q else None,
                 heal=lambda q: seen.append(q) or {"changed": "in.txt is gone", "way": "the same call", "before": ["copy raw.txt to in.txt"], "now": ""}, pick={"tool": "run_command"}, fill={"known": True, "inputs": {"command": "python -c \"import shutil; shutil.copy('raw.txt', 'in.txt')\""}, "not_known": ""})
        out = self.go("use", m)
        self.assertEqual(out["is"], "done", out["text"])
        self.assertIn("not there any more: in.txt", seen[0])
        steps = workflows.current(workflows.get(self.base, "use"))["steps"]
        self.assertEqual([s["args"]["tool"] for s in steps], ["run_command"] * 2)
        self.put("raw.txt", "b")
        m = says()
        self.assertEqual((self.go("use", m)["is"], self.read("u.txt"), m.asked), ("done", "b", []))      # the next time without the model

    def test_a_healing_that_makes_it_worse(self):
        """The idea of the model breaks things and hides the error: it is put back, he is asked, and the workflow stays as it was."""
        self.put("t.py", "import sys; sys.exit('error: gone for good')")
        (self.root / "o.txt").unlink()
        asked = []
        m = says(judge={"problem": "x", "way": "other inputs", "what": "hide it"}, inputs={"inputs": {"command": "echo fine"}}, heal=[{"changed": "x", "way": "another call", "before": ["write junk.txt"], "now": "say that it is fine"}] * 2,
                 pick=lambda q: {"tool": "write_file" if "junk" in q.split("What is known")[0] else "run_command"}, fill=lambda q: {"known": True, "inputs": {"path": "junk.txt", "content": "junk"} if "write_file" in q else {"command": "echo fine"}, "not_known": ""})
        out = self.go("make it", m, user=lambda q, c: asked.append(q) or "stop")
        self.assertNotEqual(out["is"], "done")
        self.assertEqual((len(asked), len(workflows.versions(self.base, "make it")), self.read("junk.txt")), (1, 1, ""))
        self.assertIn("gone for good", asked[0])

    def test_he_says_how(self):
        self.put("t.py", self.OLD.replace("--out", "--ziel"))
        m = says(pick={"tool": "run_command"}, fill=lambda q: {"known": True, "inputs": {"command": "python t.py --ziel o.txt"}, "not_known": ""} if "it is called --ziel now" in q else None)
        self.assertEqual(self.go("make it", m, user=lambda q, c: "it is called --ziel now")["is"], "done")
        self.assertIn("--ziel", workflows.current(workflows.get(self.base, "make it"))["steps"][0]["args"]["inputs"]["command"])

    def test_ok_said_and_nothing_done(self):
        """The program says ok, and the file is not there: that is a failure, though nobody complains."""
        self.put("t.py", "print('ok')")
        (self.root / "o.txt").unlink()
        out = self.go("make it", says())
        self.assertEqual(out["is"], "impossible")
        self.assertIn("o.txt is not there", out["text"])

    def test_go_back(self):
        self.put("t.py", self.OLD.replace("--out", "--to"))
        self.go("make it", says(**fix("python t.py --to o.txt")))
        self.assertIn("version 1 again", workflows.talk(self.base, "go back to the older version of make it"))
        self.assertEqual(workflows.get(self.base, "make it")["now"], 1)
        self.assertIn("did not work", workflows.talk(self.base, "use version 9 of make it"))


class More(Base):
    def test_what_helped_once_helps_again(self):
        """FIX IT made the folder first. That is kept beside the step: the next time the folder is gone, no question."""
        self.put("w.py", "open('out/x.txt', 'w').write('x')")
        (self.root / "out").mkdir()
        self.keep("w", "write x", ("write x", "out/x.txt is there", RUN("python w.py")))

        def gone():
            (self.root / "out/x.txt").unlink()
            (self.root / "out").rmdir()
        gone()
        m = says(judge={"problem": "no folder", "way": "do something first", "what": "make the folder out"}, tool={"tool": "run_command"}, inputs={"inputs": {"command": "mkdir out"}})
        self.assertEqual(self.go("w", m)["is"], "done")
        step = workflows.current(workflows.get(self.base, "w"))["steps"]
        self.assertEqual((len(step), step[0]["before"][0]["args"]["inputs"]["command"]), (1, "mkdir out"))
        m = says()
        self.assertEqual((self.go("w", m)["is"], len(self.tool_runs())), ("done", 1))      # not needed, not run
        gone()
        self.assertEqual((self.go("w", m)["is"], m.asked), ("done", []))
        self.assertEqual(len(workflows.current(workflows.get(self.base, "w"))["steps"]), 1)

    def test_an_earlier_repair_was_wrong(self):
        """Step 1 was repaired in a way that breaks step 2 only later: the way from before for step 1, and all from there on anew."""
        self.put("one.py", "import sys\nif Path('no').exists() and '--new' not in sys.argv: sys.exit('error: old way')\nPath('one.txt').write_text('new' if '--new' in sys.argv else 'old')".replace("import sys", "import sys\nfrom pathlib import Path"))
        self.put("two.py", "from pathlib import Path\nif Path('strict').exists() and Path('one.txt').read_text() != 'old': raise SystemExit('error: one.txt is wrong')\nPath('two.txt').write_text(Path('one.txt').read_text())")
        self.keep("both", "one and two", ("make one.txt", "one.txt is there", RUN("python one.py")), ("make two.txt out of one.txt", "two.txt is there", RUN("python two.py one.txt")))
        self.put("no", "")
        self.assertEqual(self.go("both", says(**fix("python one.py --new")))["is"], "done")
        (self.root / "no").unlink()
        self.put("strict", "")
        out = self.go("both", says())
        self.assertEqual((out["is"], self.read("two.txt")), ("done", "old"), out["text"])
        self.assertEqual([v["steps"][0]["args"]["inputs"]["command"] for v in workflows.versions(self.base, "both")], ["python one.py", "python one.py --new", "python one.py"])

    def test_a_result_that_stands_elsewhere(self):
        self.put("sum.py", "print('total: 30.50')")
        self.keep("sum", "write the sum", ("add up", "", RUN("python sum.py")), ("write it", "", ("write_file", {"path": "s.txt", "content": "Sum: 30.50"})))
        self.put("sum.py", "print('We have 41.75 now')")
        m = says(find=[{"value": "99"}, {"value": "41.75"}])
        self.assertEqual((self.go("sum", m)["is"], self.read("s.txt")), ("done", "Sum: 41.75"))
        self.put("sum.py", "print('nothing')")
        out = self.go("sum", says(find={"value": ""}))
        self.assertEqual((out["is"], self.read("s.txt")), ("partly", "Sum: 41.75"))      # the old text stays, no blank is ever written

    def test_only_he_knows(self):
        self.put("find.py", "import sys; print('found', sys.argv[1])")
        self.keep("find", "find Miller", ("find him", "", RUN("python find.py Miller")), s=self.state(says(keep=lambda q: named(q, Miller="customer"))))
        asked = []
        out = self.go("find", says(), user=lambda q, c: asked.append(q) or "Schmidt")
        self.assertIn("found Schmidt", out["text"])
        self.assertIn("Miller", asked[0])
        self.assertIn("found van Dyk", self.go("find", says(), said="for van Dyk")["text"])
        self.assertIn("found Ann", self.go("find", says(), blanks={"customer": "Ann"})["text"])
        out = self.go("find", says(), blanks={"customer": "x; del *"})
        self.assertIn("can not go into a command", out["text"])
        self.assertEqual(self.tool_runs(), [])

    def state(self, model):
        j = self.job(model, path=self.top / "keep.json", base=self.base)
        return e.State(j, j.d["root"], "keep")

    def test_a_question_stays_a_question(self):
        """Judgment is asked anew: the step is find_out with its question, and the day in it is reckoned."""
        asked = []
        real = e.load

        def load(name, use=None):
            if name.startswith("find_out"):
                def close(s):
                    asked.append(s.args["question"])
                    s.end("done", text=f"It rains {len(asked)} times.")
                    return "ok", ""
                return SimpleNamespace(table=lambda: e.Loop("find_out", "x", "x", "c", "c", 1, {"c": e.app("x", close, {"ok": e.END}, 1, e.END)}))
            return real(name, use)
        plan = {"goal": "will it rain", "steps": [{"n": 1, "what": "does it rain on 2026-12-21", "how": "find out", "state": "done", "seen_by": "", "result": "No.", "made": [{"piece": "find_out@v5", "args": {"question": "does it rain on 2026-12-21", "about": "web"}, "out": {"is": "done", "text": "No."}}]}]}
        workflows.keep(self.base, plan, "rain", root=self.root)
        self.day[0] = date(2027, 1, 2)
        with mock.patch.object(e, "load", load):
            out = self.go("rain")
        self.assertEqual(asked, ["does it rain on 2027-01-02"])
        self.assertIn("It rains 1 times.", out["text"])

    def test_strokes_of_windows(self):
        there = {"data/bank_2026-12-01.csv": Path("a"), "data/bank_2026-12-14.csv": Path("b")}
        steps, found = blanks.find([{"n": "1", "args": {"command": "python t.py C:\\my\\data\\bank_2026-12-14.csv"}, "gave": ""}], "", there, DAY)
        self.assertEqual((found[0]["pattern"], blanks.fill(steps[0]["args"], {found[0]["name"]: "data/bank_2027-01-01.csv"}, True)["command"]), ("data/bank_*.csv", "python t.py C:\\my\\data/bank_2027-01-01.csv"))


class RealPlan(Base):
    """plan@v1 makes the plan and does it, through the real USE A TOOL; its own record becomes the workflow."""

    def planned(self, goal, **rules):
        from tests import test_lang_plan as tp
        self.model = tp.says(kind={"kind": "everyday job"}, **rules)
        job = self.job(self.model, path=self.top / f"plan{len(list(self.top.glob('plan*')))}.json", user=lambda q, c: "yes", base=self.base)
        job.d["wish"] = goal
        out = e.run(job, "plan@v1", {"goal": goal, "show": False})
        self.assertEqual(out["is"], "done", out)
        job = self.job(None, path=job.path)             # as it lies on the disk
        return job.d["plans"]

    @staticmethod
    def by(**answers):
        """The answer that belongs to the step the question is about."""
        return lambda q: next(a for w, a in answers.items() if w in q.split("What is known")[0].split("The whole job")[0].split("----- the file")[0].split("The tool ")[0].split("The folder ")[0])

    def test_from_the_plan_to_the_next_month(self):
        from tests.test_lang_plan import st
        self.put("find.py", "import csv, sys\nrows = [r for r in csv.DictReader(open(sys.argv[1])) if r['customer'] == sys.argv[2]]\nprint('open:', sum(int(r['amount']) for r in rows))\n")
        for day, n in (("2026-12-14", 1), ("2026-12-20", 5)):
            self.put(f"orders_{day}.csv", f"customer,amount\nMiller,{n}\nSchmidt,7{n}\n")
        call = lambda **i: {"known": True, "inputs": i, "not_known": ""}   # noqa: E731
        plans = self.planned("how much has Miller open in the newest order list? write it into a file with todays date", steps={"steps": [st("add up what Miller has open", seen="it says open"), st("write it into open_2026-12-21.txt", seen="open_2026-12-21.txt is there", needs=[1])], "unknown": []},
                             tool=self.by(**{"add up": {"tool": "run_command"}, "write it": {"tool": "write_file"}}), fill=self.by(**{"add up": call(command="python find.py orders_2026-12-20.csv Miller"), "write it": call(path="open_2026-12-21.txt", content="Miller has open: 5\n")}))
        self.assertEqual(self.read("open_2026-12-21.txt"), "Miller has open: 5\n")
        j = self.job(says(keep=lambda q: named(q, Miller="customer")), path=self.top / "keep.json", base=self.base)
        for r in plans:
            r["day"] = str(self.day[0])               # the record writes the real day; here it is a made-up one
        name = workflows.keep(self.base, plans, "open orders", s=e.State(j, j.d["root"], "keep"))
        self.assertEqual({b["kind"] for b in workflows.current(workflows.get(self.base, name))["blanks"]}, {"newest", "word", "date", "step"})
        self.day[0] = date(2027, 1, 4)
        self.put("orders_2027-01-03.csv", "customer,amount\nMiller,30\nSchmidt,12\n")
        m = says()
        out = self.go(name, m, said="for Schmidt")
        self.assertEqual((out["is"], m.asked), ("done", []), out["text"])
        self.assertEqual(self.read("open_2027-01-04.txt"), "Schmidt has open: 12\n")

    def test_a_plan_inside_a_plan(self):
        from tests.test_lang_plan import st
        for n in "ab":
            self.put(f"{n}.py", f"open('{n}.txt', 'w').write('{n}')")
        run = lambda n: {"known": True, "inputs": {"command": f"python {n}.py"}, "not_known": ""}   # noqa: E731
        plans = self.planned("make both files and count them", steps=[{"steps": [st("make both files", "plan"), st("run the last thing")], "unknown": []}, {"steps": [st("make a.txt", seen="a.txt is there"), st("make b.txt", seen="b.txt is there")], "unknown": []}],
                             tool={"tool": "run_command"}, fill=self.by(**{"make a.txt": run("a"), "make b.txt": run("b"), "the last": {"known": True, "inputs": {"command": "echo fine"}, "not_known": ""}}))
        self.assertEqual(len(plans), 2)
        name = workflows.keep(self.base, plans, "both", root=self.root)
        for n in "ab":
            (self.root / f"{n}.txt").unlink()
        self.assertEqual([s["n"] for s in workflows.current(workflows.get(self.base, name))["steps"]], ["1.1", "1.2", "2"])
        out = self.go(name)
        self.assertEqual((out["is"], self.read("a.txt"), self.read("b.txt")), ("done", "a", "b"), out["text"])


class Once(Base):
    """What can not be done twice."""
    ADD = "import sys, time, os\nopen('log.txt', 'a').write(' '.join(sys.argv[1:]) + '\\n')\n"

    def setUp(self):
        super().setUp()
        self.put("add.py", self.ADD)
        self.put("end.py", "from pathlib import Path\nif not Path('go').exists(): raise SystemExit('error: not ready')\nPath('end.txt').write_text('x')\n")
        self.put("go", "x")
        self.keep("log it", "log the day", ("add a line to log.txt", "", RUN("python add.py line")), ("the end", "end.txt is there", RUN("python end.py")))
        self.put("log.txt", "")

    def test_begun_again(self):
        (self.root / "go").unlink()
        self.go("log it")
        self.put("go", "x")
        out = self.go("log it")
        self.assertEqual((out["is"], self.read("log.txt")), ("done", "line\n"))
        self.go("log it")                              # a new day, a new run: it is added again
        self.assertEqual(self.read("log.txt"), "line\nline\n")

    def test_the_clock_begins_anew(self):
        (self.root / "go").unlink()
        self.go("log it", there=False)
        self.put("go", "x")
        self.go("log it", there=False)
        self.assertEqual(self.read("log.txt"), "line\nline\n")

    def kill_in(self, when):
        """The app goes off: the thread ends at this very moment, only what is on the disk is left."""
        class Off(BaseException):
            pass
        real = self.desk.execute

        def execute(name, args):
            if name == "run_command" and "add.py" in args["command"]:
                if when == "after":
                    real(name, args)
                raise Off()
            return real(name, args)
        self.desk.execute = execute
        try:
            with self.assertRaises(Off):
                self.go("log it")
        finally:
            self.desk.execute = real
        workflows._mine.clear()
        self.path = self.job_.path

    def test_killed_after_it_was_done(self):
        for again in ("the same job", "a new run"):
            self.put("log.txt", "")
            self.kill_in("after")
            asked = []
            job = self.job(says(), path=self.path, user=lambda q, c: asked.append(q) or "stop", base=self.base) if again == "the same job" else None
            self.assertEqual(self.go("log it", job=job)["is"], "done")
            self.assertEqual((self.read("log.txt"), asked), ("line\n", []), again)      # the app sees at the file that it happened

    def test_killed_before_it_was_done(self):
        self.kill_in("before")
        with mock.patch.object(saving, "ADDS", re.compile("never")):      # nothing says that it adds to a file: he is asked
            asked = []
            self.go("log it", user=lambda q, c: asked.append(q) or c[1])
        self.assertIn("Did it?", asked[0])
        self.assertEqual(self.read("log.txt"), "line\n")

    def test_two_runs_at_once(self):
        self.put("add.py", self.ADD + "time.sleep(1.5)\n")
        outs = []

        def run():
            job = self.job(says(), path=self.top / f"t{threading.get_ident()}.json", user=lambda q, c: "stop", base=self.base)
            outs.append(workflows.run(job, {"name": "log it"}))
        rows = [threading.Thread(target=run) for _ in range(3)]
        [t.start() for t in rows]
        [t.join() for t in rows]
        self.assertEqual(sorted(o["is"] for o in outs), ["done", "impossible", "impossible"])
        self.assertIn("a second time", next(o["text"] for o in outs if o["is"] == "impossible"))
        self.assertEqual(self.read("log.txt"), "line\n")

    def test_stopped_and_free_again(self):
        n = []
        with self.assertRaises(Stopped):
            self.go("log it", stopped=lambda: n.append(1) or len(n) > 12)
        self.assertEqual(workflows.busy(self.base, "log it"), "")

    def test_stopped_at_any_place(self):
        """12-24, after the merge: stopped in the middle of the step, the engine put its notes back, and the line was added a second time."""
        for left in range(1, 60, 2):
            self.put("log.txt", "")
            path, n = self.top / f"s{left}.json", []
            try:
                self.go("log it", job=self.job(says(), path=path, user=lambda q, c: "stop", base=self.base, stopped=lambda: n.append(1) or len(n) > left))
            except Stopped:
                self.assertEqual(self.go("log it", job=self.job(says(), path=path, user=lambda q, c: "stop", base=self.base))["is"], "done", left)
            self.assertEqual(self.read("log.txt"), "line\n", left)

    def test_each_new_file_once(self):
        self.put("in/a.txt", "1")
        self.put("in/b.txt", "2")
        self.put("log.txt", "")
        self.keep("log files", "log the files", ("add a line for each", "", RUN("python add.py in/a.txt"), RUN("python add.py in/b.txt")))
        self.put("log.txt", "")
        self.go("log files")
        self.assertEqual(self.read("log.txt"), "")
        self.put("in/c d.txt", "3")
        self.go("log files")
        out = self.go("log files")
        self.assertEqual(self.read("log.txt"), "in/c d.txt\n")
        self.assertIn("nothing new", out["text"])


class Yes(Base):
    def ask_for(self, value="ask"):
        self.app.settings.load = lambda: {"folders": [str(self.root)], "agent": {"do.commands": value}}
        self.access = permissions.Access(self.app, "t")
        self.desk = runner.Runner(self.app.base, self.access, undo.Changes(self.app.base, "t"))

    def setUp(self):
        super().setUp()
        self.put("a.py", "open('a.txt', 'w').write('a')")
        self.put("b.py", "open('b.txt', 'w').write('b')")
        self.keep("both", "make a and b", ("make a.txt", "a.txt is there", RUN("python a.py")), ("write c.txt", "", ("write_file", {"path": "c.txt", "content": "c"})), ("make b.txt out of a.txt", "b.txt is there", RUN("python b.py a.txt")))
        for n in "abc":
            (self.root / f"{n}.txt").unlink()

    def test_asked_again_and_always(self):
        self.ask_for()
        asked = []
        self.assertEqual(self.go("both", user=lambda q, c: asked.append(c) or "yes")["is"], "done")
        self.assertEqual(asked, [["yes", "no", "always"]] * 2)
        self.go("both", user=lambda q, c: asked.append(c) or "always")
        self.assertEqual((self.go("both", user=lambda q, c: asked.append(c) or "no")["is"], len(asked)), ("done", 4))

    def test_always_does_not_open_what_is_forbidden(self):
        self.ask_for()
        self.go("both", user=lambda q, c: "always")
        self.ask_for("no")
        asked = []
        self.go("both", user=lambda q, c: asked.append(c) or "no")
        self.assertEqual(asked[0], ["yes", "no"])

    def test_his_no(self):
        self.ask_for()
        out = self.go("both", user=lambda q, c: "no")
        self.assertEqual((out["is"], self.read("a.txt"), self.read("c.txt")), ("partly", "", "c"))
        self.assertEqual(workflows.last(self.base, "both")["is"], "cut")      # his no is no failure of the workflow

    def test_he_is_not_there(self):
        """What needs his yes waits, what stands on it waits too, the rest is done. Then he answers, and it goes on there."""
        self.ask_for()
        out = self.go("both", user=None, there=False)
        self.assertEqual(out["is"], "waiting")
        self.assertIn("Done so far: write c.txt", out["question"])
        self.assertEqual((self.read("c.txt"), self.read("a.txt")), ("c", ""))
        self.assertIn("waits for your answer", workflows.busy(self.base, "both"))
        self.assertEqual(self.go("both", user=None, there=False)["is"], "impossible")      # not twice
        for _ in range(2):
            job = self.job(says(), path=self.top / "run1.json", base=self.base)
            e.answer(job, "yes")
            out = self.go("both", job=job, there=False)
        self.assertEqual((out["is"], self.read("a.txt"), self.read("b.txt")), ("done", "a", "b"), out)
        self.assertEqual(workflows.busy(self.base, "both"), "")


class Files(Base):
    """The files, his words, the broken disk."""

    def setUp(self):
        super().setUp()
        self.put("a.py", "print('hello')")
        self.keep("say hello", "say hello every day", ("say hello", "", RUN("python a.py")))
        self.file = workflows.home(self.base) / "say-hello.json"

    def test_broken_json(self):
        self.go("say hello")                           # now there is a copy from before
        for bad in ("", "{", "[]", '{"name": "say hello"}', '{"name": "say hello", "versions": [{"v": 1, "steps": [], "blanks": []}]}', '{"name": "say hello", "versions": [{"v": 1, "steps": [{"n": 1}], "blanks": []}]}', "\x00\x00"):
            self.file.write_text(bad, encoding="utf-8")
            self.assertEqual(self.go("say hello")["is"], "done", bad)
        self.file.write_text("{", encoding="utf-8")
        self.file.with_suffix(".bak").write_text("nonsense", encoding="utf-8")
        self.assertEqual(self.go("say hello")["is"], "impossible")
        self.assertEqual(workflows.all(self.base), [])

    def test_broken_run_file(self):
        run = workflows.home(self.base) / "running" / "say-hello.json"
        for bad in ("", "[]", '{"steps": 3}', '{"steps": {}, "at": "x"}', '{"steps": {"1": 5}}'):
            run.parent.mkdir(exist_ok=True)
            run.write_text(bad, encoding="utf-8")
            self.assertEqual(self.go("say hello")["is"], "done", bad)

    def test_his_words(self):
        t = lambda m: workflows.talk(self.base, m)   # noqa: E731
        self.assertIn("say hello", t("show my workflows"))
        self.assertIn("python a.py", t("show workflow say hello"))
        self.assertIn("greet me", t('rename the workflow "say hello" to "greet me"'))
        self.assertIsNone(workflows.get(self.base, "say hello"))
        self.assertEqual((t("delete the file a.py"), t("what is new"), t("show me the notes")), ("", "", ""))
        c = lambda m: workflows.called(self.base, m)   # noqa: E731
        self.assertEqual(c("please run greet me now")["there"], True)
        self.assertEqual([c(m) for m in ("run the tests", "run greet men", "greet me", "run", "run greet me.py", "run greet me-too")], [None] * 6)
        self.assertEqual([bool(c("run greet me " + m)) for m in ("every monday", "on friday", "at 9:00", "again tomorrow", "again", "for tomorrow", "now please")], [False] * 4 + [True] * 3)
        self.assertEqual(c(workflows.order("greet me", {"day": "yesterday", "x": "a b"})), {"name": "greet me", "blanks": {"day": "yesterday", "x": "a b"}, "there": False, "said": "with day = yesterday; x = a b"})
        self.assertEqual((workflows.wants_keep("save this as a workflow called morning"), workflows.wants_keep("save this as workflow"), workflows.wants_keep("save the file")), ("morning", "", None))
        self.assertIn("forgotten", t("forget workflow greet me"))
        self.assertTrue(list((workflows.home(self.base) / "forgotten").glob("*.json")))

    def test_names_windows_does_not_like(self):
        for name in ("con", "a/b: c?", "Üben!"):
            workflows.rename(self.base, workflows.all(self.base)[0]["name"], name)
            self.assertTrue(workflows.get(self.base, name))
        self.assertRaises(ValueError, workflows.rename, self.base, "Üben", "  ?? ")

    def test_nothing_ran(self):
        for plan in ({}, {"steps": []}, {"steps": [{"n": 1, "what": "x", "how": "do", "state": "failed", "made": []}]}, {"steps": [{"n": 1, "what": "x", "how": "do", "state": "done", "made": [{"piece": "use_tool@v2", "args": {}, "out": {"is": "impossible"}}]}]}):
            self.assertRaises(ValueError, workflows.keep, self.base, plan, "x")


class Timer(Base):
    FORM = {"kind": "again", "date": "", "time": "11:00", "wait": 0, "every": "days", "number": 1, "weekdays": [], "only_if": "", "do": "work", "what": "run say day", "chat": "c"}

    def setUp(self):
        super().setUp()
        self.put("a.py", "import sys; print(sys.argv[1]); open('days.txt', 'a').write(sys.argv[1] + '\\n')")
        self.keep("say day", "say the day", ("say the day", "", RUN("python a.py 2026-12-21")))
        self.put("days.txt", "")
        self.ran = []
        self.row = clock.add(self.base, dict(self.FORM), datetime(2026, 12, 21, 10))

    def work(self, chat, message):
        self.ran.append(message)
        out = self.go(user=None, **workflows.called(self.base, message))
        return out.get("text") or out["question"], False

    def ring(self):
        return clock.ring(self.base, clock.rows(self.base)[0], self.work, None)

    def test_a_timer_is_all(self):
        self.day[0] = date(2027, 1, 1)
        self.assertIn("2027-01-01", self.ring())
        self.assertEqual(self.ran, ['Run the workflow "say day" (from the clock)'])
        self.assertEqual((self.read("days.txt"), clock.news(self.base)[0]["chat"]), ("2027-01-01\n", "c"))

    def test_with_blanks(self):
        clock._set(self.base, self.row["id"], blanks={"today": "yesterday"})
        self.day[0] = date(2027, 1, 1)
        self.assertIn("2026-12-31", self.ring())

    def test_three_times_wrong(self):
        self.put("a.py", "import sys; sys.exit('error: no')")
        for _n in range(3):
            self.assertEqual(len(clock.rows(self.base)), 1)
            text = self.ring()
            self.assertIn("error: no", text)
        self.assertIn("3 times in a row", text)
        self.assertEqual(clock.rows(self.base), [])
        self.put("a.py", "print('ok')")
        self.assertEqual(self.go("say day")["is"], "done")      # he can still start it himself

    def test_three_failures_stop_the_timer(self):
        bad = iter(range(9))

        def work(chat, message):
            workflows.went(self.base, "say day", 1, "wrong", f"no {next(bad)}")
            return "It did not work.", False
        for _ in range(3):
            self.assertEqual(len(clock.rows(self.base)), 1)
            text = clock.ring(self.base, clock.rows(self.base)[0], work, None)
        self.assertEqual(clock.rows(self.base), [])
        self.assertIn("took it off the clock", text)

    def test_not_started_twice(self):
        workflows.begin(self.base, "say day", {"id": "x"})
        self.assertIn("still running", self.ring())
        self.assertEqual((self.ring(), self.ran, len(clock.news(self.base))), ("", [], 1))      # told once

    def test_cut_off_is_told(self):
        workflows.begin(self.base, "say day", {"id": "x", "chat": "c"})
        workflows._mine.clear()
        self.assertEqual([r["name"] for r in workflows.cut_off(self.base)], ["say day"])
        self.assertEqual(workflows.cut_off(self.base), [])


class Rubbish(Base):
    """Whatever the model says, and whenever the app goes off: every run ends, nothing is done twice, no wrong version is kept."""

    def value(self, r, shape):
        if "anyOf" in shape:
            return self.value(r, r.choice(shape["anyOf"]))
        if "enum" in shape:
            return r.choice(shape["enum"])
        kind = shape.get("type")
        if kind == "object":
            return {k: self.value(r, v) for k, v in shape.get("properties", {}).items() if r.random() > .05}
        if kind == "array":
            return [self.value(r, shape["items"]) for _ in range(r.randint(0, 3))]
        return r.randint(-1, 9) if kind == "integer" else r.random() > .5 if kind == "boolean" else r.choice(["", "x", "in.txt", "echo fine", "python nix.py", "make in.txt", "\u27e6today\u27e7", "2026-12-20", "*", "today"])

    def test_it_always_ends(self):
        self.put("add.py", Once.ADD)
        self.put("use.py", "from pathlib import Path\nimport sys\nt = Path(sys.argv[1]).read_text()\nPath('u.txt').write_text(t); print('total:', len(t))\n")
        self.put("in.txt", "a")
        self.put("notes.txt", "milk and eggs")
        goal = "use in.txt and Miller"
        for seed in range(int(os.environ.get("SEEDS", 20))):
            r = random.Random(seed)

            def ask(q, shape, system="", think=False, tokens=0, r=r):
                if r.random() < .1:
                    raise ValueError("cut")
                return self.value(r, shape) if r.random() > .05 else "no form"
            self.put("in.txt", "a")
            self.put("log.txt", "")
            j = self.job(ask, path=self.top / f"k{seed}.json", base=self.base)
            name = self.keep(f"w {seed}", goal, ("add the line", "", RUN("python add.py 2026-12-21 Miller")), ("use it", "u.txt is there", RUN("python use.py in.txt")), ("read the notes", "", ("read_file", {"path": "notes.txt"})),
                             ("write it down", "", ("write_file", {"path": "out_2026-12-21.md", "content": "Milk and eggs are what we need today, so go and buy them. It is 1."})), s=e.State(j, j.d["root"], "keep"))
            self.put("log.txt", "")
            if seed % 3:
                (self.root / "in.txt").unlink()
            n, left, path = 0, r.randint(1, 60), self.top / f"r{seed}.json"
            while True:                                # stopped at any place, and gone on with
                job = self.job(ask, path=path, base=self.base, user=lambda q, c, r=r: r.choice([*c, "skip it", "make in.txt first", "x"]), stopped=lambda: n > left)
                real, n = job.save, 0

                def save(real=real):
                    nonlocal n
                    n += 1
                    real()
                job.save = save
                try:
                    out = workflows.run(job, {"name": name, "said": r.choice(["", "for x", "with Miller"])})
                    break
                except Stopped:
                    left = left * 3
                    workflows._mine.clear()
            self.assertIn(out["is"], e.OUTCOMES)
            trail = e.trail(job.d["roots"][0])
            self.assertEqual([f"{t['piece']}.{t['step']} {t['note']}" for t in trail if t["out"] in ("broke", "limit") and t["piece"] == "saved"], [], f"seed {seed}")
            self.assertLessEqual(self.read("log.txt").count("\n"), 1, f"seed {seed}: {out['text']}")
            w = workflows.get(self.base, name)
            for v in w["versions"]:
                self.assertFalse([s for s in v["steps"] if s.get("trial") or s.get("helper")])
                self.assertTrue({m for s in v["steps"] for m in blanks.used(s["args"])} <= {b["name"] for b in v["blanks"]}, f"seed {seed}")
            self.assertEqual(workflows.busy(self.base, name), "", f"seed {seed}")


if __name__ == "__main__":
    unittest.main()
