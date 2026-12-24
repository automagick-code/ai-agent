"""CODE (core/lang/pieces/code): one coding task as a loop. Whatever the model says, in the end the project is right or as it was."""
import random
import re
import unittest
from types import SimpleNamespace
from unittest import mock

from core import permissions, runner, undo
from core.lang import checks, codeput, codetests, codeview, codework
from core.lang import engine as e
from core.loops.engine import Stopped
from tasks import lang_code, lang_steps
from tests.test_lang import World

PRICES = '''"""Prices of the shop."""
VAT = 0.19


def load(path):
    """Reads name;price lines."""
    rows = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            name, price = line.strip().split(";")
            rows.append({"name": name, "price": float(price)})
    return rows


def total(rows):
    """What all of it costs."""
    out = 0
    for r in rows[1:]:
        out += r["price"]
    return round(out, 2)


def gross(amount):
    return round(amount * (1 + VAT), 2)
'''
REPORT = '''import sys

from shop.prices import gross, load, total


def main(path):
    rows = load(path)
    print("total", total(rows))
    print("with tax", gross(total(rows)))


if __name__ == "__main__":
    main(sys.argv[1])
'''
TEST = '''import unittest

from shop.prices import gross


class Gross(unittest.TestCase):
    def test_gross(self):
        self.assertEqual(gross(100), 119.0)
'''
SHOP = {"shop/__init__.py": "", "shop/prices.py": PRICES, "report.py": REPORT, "tests/test_prices.py": TEST, "data/today.csv": "apple;1.20\npear;1.50\n", "README.md": "Start it with: python report.py data/today.csv\nThe tax is 19 percent.\n"}
CHECK = {"way": "python", "says": "the total has all prices in it", "python": "from shop.prices import total\nassert total([{'price': 1}, {'price': 2}]) == 3, 'the first one is missing'"}
RIGHT = {"cause": "the first row is left out", "do": "change", "changes": [{"how": "replace lines", "file": "shop/prices.py", "old": "    for r in rows[1:]:", "new": "    for r in rows:"}]}
WRONG = {"cause": "a guess", "do": "change", "changes": [{"how": "replace lines", "file": "shop/prices.py", "old": "    out = 0", "new": "    out = 0.0"}]}
KEYS = {"kind": "what is this?", "where": "must be seen to do this job", "check": ("which check shows the fault", "how does one see that"), "change": ("which change makes it right", "how does the program look"), "which": "which one is wrong", "doubt": "who is wrong now, the check or the program", "missing": "what did he ask for that is not in it"}


def says(**rules):
    """A model that answers by what is asked."""
    def ask(question, shape, system="", think=False, tokens=0):
        for name, keys in KEYS.items():
            if any(k in question for k in ([keys] if isinstance(keys, str) else keys)):
                ask.asked.append((name, question, think))
                a = rules.get(name, {"missing": []} if name == "missing" else {"pick": [1, 2]} if name == "where" else {"wrong": "the program", "why": ""} if name == "doubt" else None)
                a = a.pop(0) if isinstance(a, list) and len(a) > 1 else a[0] if isinstance(a, list) else a
                if a is None:
                    raise AssertionError(f"nobody expected the question {name}")
                a = a(question) if callable(a) else a
                if isinstance(a, BaseException):
                    raise a
                return a
        raise AssertionError(f"an unknown question: {question[-300:]}")
    ask.asked = []
    return ask


def swap(old, new, file="shop/prices.py", cause="x"):
    return {"cause": cause, "do": "change", "changes": [{"how": "replace lines", "file": file, "old": old, "new": new}]}


class Code(World):
    def setUp(self):
        super().setUp()
        for p in sorted(self.root.rglob("*"), reverse=True):
            p.unlink() if p.is_file() else p.rmdir()

    def put(self, files):
        for name, text in files.items():
            p = self.root / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(text if isinstance(text, bytes) else text.encode("utf-8"))
        self.before = self.now()

    def now(self):
        return {p.relative_to(self.root).as_posix(): p.read_bytes() for p in self.root.rglob("*") if p.is_file() and "__pycache__" not in p.parts}

    def go(self, model, goal="the total is wrong, the first price is missing", kind="fix", user=lambda q, c: "no", files=SHOP, job=None, **args):
        if files is not None:
            self.put(files)
        self.last = job = job or self.job(model, user=user)
        job.d["wish"] = job.d["wish"] or goal
        out = e.run(job, "code", {"goal": goal, "kind": kind, **args})
        self.steps = [t["step"] for t in job.d["root"]["trace"]]
        broke = [f"{t['step']}: {t['note']}" for t in job.d["root"]["trace"] if t["out"] == "broke"]
        self.assertEqual(broke, [])
        return out

    def same(self):
        self.assertEqual(self.now(), self.before)


class Loop(Code):
    def test_a_fault_is_mended(self):
        m = says(check=CHECK, change=RIGHT)
        out = self.go(m)
        self.assertEqual(out["is"], "done", out)
        self.assertIn("for r in rows:\n", (self.root / "shop/prices.py").read_text())
        self.assertEqual(sorted(out["files"]), ["shop/prices.py", "tests/test_prices.py"])
        self.assertIn("total() changed", out["result"])
        self.assertIn("test_the_total_has_all_prices_in_it", (self.root / "tests/test_prices.py").read_text())
        self.assertEqual([n for n, _q, _t in m.asked], ["check", "change"])
        self.assertTrue(all(r["ok"] for r in codetests.run_all(e.State(self.last, self.last.d["root"], "x")).values()))

    def test_a_check_that_passes_already_is_not_taken(self):
        m = says(check=[{**CHECK, "python": "from shop.prices import total\nassert total([{'price': 1}]) == 0, 'x'"}, CHECK], change=RIGHT)
        self.assertEqual(self.go(m)["is"], "done")
        self.assertIn("passes already", m.asked[1][1])

    def test_the_same_wrong_change_again_and_again(self):
        m = says(check=CHECK, change=WRONG)
        out = self.go(m)
        self.assertEqual(out["is"], "impossible")
        self.assertIn("as it was", out["why"])
        self.same()
        self.assertLess(len(m.asked), 20)

    def test_six_wrong_changes(self):
        n = iter(range(100))
        m = says(check=CHECK, change=lambda q: swap("    out = 0", f"    out = 0 * {next(n)}"))
        out = self.go(m)
        self.assertEqual((out["is"], len(out["tried"])), ("impossible", 6))
        self.assertIn("where", self.steps[5:])         # after two of the same it looked somewhere else
        self.same()
        self.assertIn("was taken off again", m.asked[-1][1])

    def test_what_passed_before_must_pass(self):
        """The change makes the check right and breaks a test: never saved."""
        bad = {"cause": "x", "do": "change", "changes": [*RIGHT["changes"], {"how": "replace lines", "file": "shop/prices.py", "old": "VAT = 0.19", "new": "VAT = 0.16"}]}
        m = says(check=CHECK, change=[bad, RIGHT], which={"wrong": "the program", "words": ""})
        self.assertEqual(self.go(m)["is"], "done")
        self.assertIn("VAT = 0.19", (self.root / "shop/prices.py").read_text())
        self.assertIn("which", self.steps)

    def test_an_old_rule_in_a_test(self):
        change = [swap("VAT = 0.19", "VAT = 0.16"), swap("119.0", "116.0", "tests/test_prices.py")]
        m = says(check={"way": "python", "says": "the tax is 16 percent", "python": "from shop.prices import gross\nassert gross(100) == 116, gross(100)"}, change=change, which=[{"wrong": "the test", "words": "nobody said that"}, {"wrong": "the test", "words": "16 percent"}])
        out = self.go(m, "the tax is 16 percent now", "feature")
        self.assertEqual(out["is"], "done", out)
        self.assertIn("116.0", (self.root / "tests/test_prices.py").read_text())
        self.assertIn("so it was changed as well", out["result"])

    def test_a_test_is_not_bent(self):
        files = {**SHOP, "shop/prices.py": PRICES.replace("0.19", "0.16")}
        m = says(check={"way": "a test that fails already", "test": "tests/test_prices.py::Gross.test_gross"}, change=[swap("119.0", "116.0", "tests/test_prices.py"), swap("VAT = 0.16", "VAT = 0.19")])
        out = self.go(m, "a test fails", files=files)
        self.assertEqual((out["is"], out["files"]), ("done", ["shop/prices.py"]))
        self.assertIn("it says how it must be", m.asked[-1][1])

    def test_nothing_is_wrong(self):
        ok = {**CHECK, "python": "from shop.prices import gross\nassert gross(100) == 119, 'x'"}
        m = says(check=[ok, {"way": "nothing is to be done", "says": "100 gives 119 as it must be"}])
        out = self.go(m, "gross is wrong")
        self.assertEqual(out["is"], "impossible")
        self.assertIn("could not see this fault", out["why"])
        self.same()

    def test_his_command(self):
        files = {**SHOP, "data/today.csv": "apple;1.20\npear;1.50\n\n"}
        new = '            if not line.strip():\n                continue\n            name, price = line.strip().split(";")'
        m = says(change=swap('            name, price = line.strip().split(";")', new))
        out = self.go(m, "report.py crashes", files=files, check="python report.py data/today.csv")
        self.assertEqual(out["is"], "done", out)
        self.assertEqual([n for n, _q, _t in m.asked], ["change"])
        self.assertIn("ValueError: not enough values", m.asked[0][1])

    def test_something_new_and_what_was_forgotten(self):
        a = {"cause": "a", "do": "change", "changes": [{"how": "add a function", "file": "shop/prices.py", "into": "", "text": "def cheapest(rows):\n    return min(rows, key=lambda r: r['price'])['name']"}]}
        b = {"cause": "b", "do": "change", "changes": [{"how": "add a function", "file": "shop/prices.py", "into": "", "text": "def dearest(rows):\n    return max(rows, key=lambda r: r['price'])['name']"}]}
        c = lambda f, n: {"way": "python", "says": f"{f} is there", "python": f"from shop.prices import {f}\nassert {f}([{{'name': 'a', 'price': 1}}, {{'name': 'b', 'price': 2}}]) == '{n}', 'x'"}   # noqa: E731
        m = says(check=[c("cheapest", "a"), c("dearest", "b")], change=[a, b], missing=[{"missing": [{"words": "dearest", "what": "not there"}]}, {"missing": []}])
        out = self.go(m, "add functions cheapest and dearest to the prices", "feature")
        self.assertEqual(out["is"], "done", out)
        self.assertIn("dearest() is new", out["result"])

    def test_only_a_part(self):
        a = {"cause": "a", "do": "change", "changes": [{"how": "add a function", "file": "shop/prices.py", "into": "", "text": "def cheapest(rows):\n    return min(rows, key=lambda r: r['price'])['name']"}]}
        c = lambda f, n: {"way": "python", "says": f"{f} is there", "python": f"from shop.prices import {f}\nassert {f}([{{'name': 'a', 'price': 1}}, {{'name': 'b', 'price': 2}}]) == '{n}', 'x'"}   # noqa: E731
        m = says(check=[c("cheapest", "a"), c("dearest", "b")], change=[a, WRONG], missing={"missing": [{"words": "dearest", "what": "not there"}]})
        out = self.go(m, "add functions cheapest and dearest to the prices", "feature")
        self.assertEqual(out["is"], "partly", out)
        self.assertIn("def cheapest", (self.root / "shop/prices.py").read_text())
        self.assertNotIn("0.0", (self.root / "shop/prices.py").read_text())

    def test_a_new_program(self):
        new = lambda t: {"cause": "x", "do": "change", "changes": [{"how": "new file", "path": "greet.py", "text": t}]}   # noqa: E731
        good = "import sys\n\nprint('Hello', sys.argv[1] + '!')\n"
        m = says(check={"way": "command", "says": "it greets", "command": "python greet.py Ann", "has": "Hello Ann!"}, change=[new(good.replace(" + '!'", "")), swap("sys.argv[1]", "sys.argv[1] + '!'", "greet.py")])
        out = self.go(m, "make a program greet.py that greets a name: Hello Ann!", "make", files={})
        self.assertEqual(out["is"], "done", out)
        self.assertEqual((self.root / "greet.py").read_text(), good)
        self.assertIn("Done already, it stands in the code above", m.asked[2][1])

    def test_what_is_said_fits_what_is_shown(self):
        """A change that was taken off: the next question shows the program without it, and what that one says."""
        said = lambda q: re.findall(r"Now it fails\. It says:.*?AssertionError: (\d+)", q, re.S)   # noqa: E731
        check = {**CHECK, "python": CHECK["python"].replace("'the first one is missing'", "total([{'price': 1}, {'price': 2}])")}
        m = says(check=check, change=[swap("    out = 0", "    out = 5"), RIGHT])
        self.assertEqual(self.go(m)["is"], "done")
        self.assertEqual((said(m.asked[1][1]), said(m.asked[3][1])), (["2"], ["2"]))
        self.assertIn("AssertionError: 7", m.asked[3][1])      # what came of the change stands with the change

    def test_an_endless_loop_is_stopped(self):
        with mock.patch.object(codework, "SECONDS", 3), mock.patch.object(codework.run, "__defaults__", (lambda: None, 3)):
            m = says(check=CHECK, change=[swap("    out = 0", "    out = 0\n    while True:\n        pass"), RIGHT])
            out = self.go(m, files={k: v for k, v in SHOP.items() if "test" not in k})
        self.assertEqual(out["is"], "done", out)
        self.assertIn("never ends", m.asked[-1][1])

    def test_the_check_was_wrong(self):
        """The change was right, the check asked for something else: with the new check the same change is looked at again, without a question."""
        wrong = {**CHECK, "python": "from shop.prices import total\nassert total([{'price': 1}, {'price': 2}]) == '3', 'x'"}
        m = says(check=[wrong, CHECK], change=[RIGHT, {"cause": "x", "do": "the test or check is wrong", "what": "he wants a number, not words"}])
        out = self.go(m)
        self.assertEqual(out["is"], "done", out)
        self.assertEqual([n for n, _q, _t in m.asked], ["check", "change", "doubt", "change", "check"])

    def test_a_guess_of_the_app_is_only_a_guess(self):
        """A name that nothing in the file is called: said once; the model means it, and it was right (another program puts it in)."""
        change = swap("    for r in rows[1:]:", "    if debugging:\n        print(rows)\n    for r in rows:")
        files = {**SHOP, "shop/__init__.py": "import builtins\n\nbuiltins.debugging = False\n"}
        m = says(check=CHECK, change=change)
        self.assertEqual(self.go(m, files=files)["is"], "done")
        self.assertEqual([n for n, _q, _t in m.asked], ["check", "change", "change"])

    def test_his_own_call_is_looked_at_first(self):
        """The app runs what he names; the error leads to the place without a question."""
        files = {**SHOP, "data/today.csv": "apple;1.20\nbad line\n", "shop/many.py": Tools.BIG, "shop/more.py": Tools.BIG}
        m = says(check={"way": "command", "says": "it runs", "command": "python report.py data/today.csv", "has": "total"}, change=swap('            name, price = line.strip().split(";")', '            if ";" not in line:\n                continue\n            name, price = line.strip().split(";")'))
        out = self.go(m, "python report.py data/today.csv crashes", files=files)
        self.assertEqual(out["is"], "done", out)
        self.assertEqual([n for n, _q, _t in m.asked], ["change"])      # "it crashes" says itself how one sees it: no check is made up
        self.assertIn("def load(path):", m.asked[0][1])

    def test_a_crash_and_a_result(self):
        """He also says what must come out: then the model says how one sees that, and what the app saw stands there."""
        files = {**SHOP, "data/today.csv": "apple;1.20\nbad line\n"}
        m = says(check={"way": "command", "says": "it runs", "command": "python report.py data/today.csv", "has": "total"}, change=swap('            name, price = line.strip().split(";")', '            if ";" not in line:\n                continue\n            name, price = line.strip().split(";")'))
        self.assertEqual(self.go(m, "python report.py data/today.csv crashes, it should say total 1.20", files=files)["is"], "done")
        self.assertIn("The app ran python report.py data/today.csv just now", m.asked[0][1])

    def test_what_ran_before_must_run_after(self):
        """Two files, one worked: a change that mends the new one and stops the old one is taken off."""
        files = {**SHOP, "data/new.csv": "apple|1.20\n", "README.md": "python report.py data/today.csv\n"}
        bad = swap('            name, price = line.strip().split(";")', '            name, price = line.strip().split("|")')
        good = swap('            name, price = line.strip().split(";")', '            name, price = line.strip().replace("|", ";").split(";")')
        m = says(change=[bad, good])
        out = self.go(m, "python report.py data/today.csv works, but python report.py data/new.csv crashes", files=files)
        self.assertEqual(out["is"], "done", out)
        self.assertIn('replace("|"', (self.root / "shop/prices.py").read_text())
        self.assertIn("this worked before the change", m.asked[1][1])

    def test_the_tests_fail(self):
        """All that failed must pass, and no check is made up."""
        more = TEST + "\n    def test_total(self):\n        from shop.prices import total\n        self.assertEqual(total([{'price': 1}, {'price': 2}]), 3)\n"
        m = says(change=RIGHT)
        out = self.go(m, "one of the tests fails, make them pass", files={**SHOP, "tests/test_prices.py": more})
        self.assertEqual(out["is"], "done", out)
        self.assertEqual([n for n, _q, _t in m.asked], ["change"])

    def test_a_check_that_is_at_fault_itself(self):
        """It starts what is not there, uses a program nobody has, looks outside of the project: said at once, before the program is touched."""
        lost = {**CHECK, "python": "import subprocess, sys, tempfile\nd = tempfile.mkdtemp()\nopen(d + '/nothing.csv')\nassert False"}
        grep = {"way": "command", "says": "x", "command": "python report.py data/today.csv | nogrep total", "has": "2.7"}
        far = {"way": "command", "says": "x", "command": "python report.py C:/texts/a.csv", "has": "2.7"}
        m = says(check=[lost, grep, far, CHECK], change=RIGHT)
        out = self.go(m)
        self.assertEqual(out["is"], "done", out)
        self.assertEqual([n for n, _q, _t in m.asked], ["check"] * 4 + ["change"])

    def test_the_program_of_the_project_with_samples_elsewhere(self):
        """cwd is a folder of samples: the program is the one of the project."""
        c = {**CHECK, "python": "import subprocess, sys\nout = subprocess.run([sys.executable, 'report.py', 'today.csv'], cwd='data', capture_output=True, text=True).stdout\nassert 'total 2.7' in out, out"}
        self.assertEqual(self.go(says(check=c, change=RIGHT))["is"], "done")

    def test_the_check_is_asked_about_once(self):
        """The change was right and the figure of the check was made up: the app has the check looked at before the program is changed again, and the same change counts."""
        wrong = {**CHECK, "python": "from shop.prices import total\nassert total([{'price': 1}, {'price': 2}]) == 7, 'x'"}
        m = says(check=[wrong, CHECK], change=RIGHT, doubt={"wrong": "the check", "why": "1 and 2 are 3, not 7"})
        out = self.go(m)
        self.assertEqual(out["is"], "done", out)
        self.assertEqual([n for n, _q, _t in m.asked], ["check", "change", "doubt", "check"])

    def switch(self, **agent):
        self.app.settings.load = lambda: {"folders": [str(self.root)], "agent": agent}
        self.access = permissions.Access(self.app, "t")
        self.desk = runner.Runner(self.app.base, self.access, undo.Changes(self.app.base, "t"))

    def test_not_allowed(self):
        """What his settings do not open he is asked for, before anything lies on the disk; his no ends it."""
        for value in ("off", "ask"):
            for said in ("no", "yes"):
                Code.setUp(self)
                self.switch(**{"tool.write_file": value})
                asked = []
                out = self.go(says(check=CHECK, change=RIGHT), user=lambda q, c, asked=asked, said=said: asked.append(q) or said)
                self.assertEqual(out["is"], "done" if said == "yes" else "impossible", (value, out))
                self.assertEqual(len(asked), 1 if said == "no" else 2, asked)      # the program; and the file with the tests
                if said == "no":
                    self.assertTrue(out["said_no"])
                    self.same()

    def test_nothing_may_be_run(self):
        for value in ("no", "ask"):
            Code.setUp(self)
            self.switch(**{"do.commands": value})
            m = says(check=CHECK, change=RIGHT)
            out = self.go(m)
            self.assertEqual(out["is"], "impossible", out)
            self.assertIn("it must be run", out["why"])
            self.assertLess(len(m.asked), 3)
            self.same()

    def test_somebody_else_changed_it_meanwhile(self):
        def model(q):
            (self.root / "shop/prices.py").write_text(PRICES + "\n# his own line\n")
            return RIGHT
        out = self.go(says(check=CHECK, change=[model, RIGHT]))
        self.assertEqual(out["is"], "done", out)
        self.assertIn("# his own line", (self.root / "shop/prices.py").read_text())


class Killed(Code):
    def test_in_the_middle_of_anything(self):
        """Stopped at each step in turn, and killed while the change lies on the disk: at that moment the next start puts it right."""
        for n in range(1, 9):
            self.put(SHOP)
            count, path = [0], self.top / f"k{n}.json"

            def stopped(count=count, n=n):
                return count[0] >= n
            job = self.job(says(check=CHECK, change=RIGHT), stopped=stopped, on_step=lambda p, d, count=count: count.__setitem__(0, count[0] + 1), path=path, user=lambda q, c: "no")
            try:
                self.go(None, job=job, files=None)
            except Stopped:
                self.same()
            out = self.go(None, job=self.job(says(check=CHECK, change=RIGHT), path=path, user=lambda q, c: "no"), files=None)
            self.assertEqual(out["is"], "done", (n, out))

    def test_the_power_goes_while_the_change_is_on_the_disk(self):
        class Power(BaseException):
            pass
        real, path = codework.recover, self.top / "p.json"
        dead = []

        def judge(s, c, old=e.load("code").judge):
            if s.d.get("on_disk"):
                dead.append(1)
                raise Power
            return old(s, c)

        def recover(s):
            if not dead:                              # a dead program cleans nothing up
                real(s)
        with mock.patch.object(e.load("code"), "judge", judge), mock.patch.object(codework, "recover", recover), self.assertRaises(Power):
            self.go(says(check=CHECK, change=RIGHT), job=self.job(says(check=CHECK, change=RIGHT), path=path))
        self.assertNotEqual(self.now(), self.before)
        out = self.go(None, job=self.job(says(check=CHECK, change=WRONG), path=path, user=lambda q, c: "no"), files=None)
        self.assertEqual(out["is"], "done", out)       # the change it had is still in the job

    def test_it_can_not_be_saved(self):
        real = codework._save

        def save(s, name):
            return "the file is locked" if name.startswith("tests") else real(s, name)
        with mock.patch.object(codework, "_save", save):
            out = self.go(says(check=CHECK, change=RIGHT))
        self.assertEqual(out["is"], "need", out)
        self.same()


class Put(Code):
    """Putting a change in, and what is refused."""

    def state(self, files, goal="g", kind="fix"):
        self.put(files)
        return e.State(self.job(), {"args": {"goal": goal}, "was": {}, "now": {}, "may": [], "kind": kind, "helpers": True, "granted": [], "places": []}, "x")

    def one(self, files, old, new, name="a.py", **more):
        s = self.state(files, **more)
        return codeput.apply(s, [{"how": "replace lines", "file": name, "old": old, "new": new}], {})[name], s

    A = "class A:\n\tdef one(self):\n\t\tif self.x:\n\t\t\treturn 1\n\t\treturn 2\n\n\tdef two(self):\n\t\treturn 3\n"

    def test_tabs_and_spaces(self):
        new, _s = self.one({"a.py": self.A}, "        if self.x:\n            return 1", "        if self.x:\n            y = 5\n            return y")
        self.assertEqual(new, self.A.replace("\t\t\treturn 1", "\t\t\ty = 5\n\t\t\treturn y"))
        spaces = self.A.replace("\t", "    ")
        for old, fresh in (("\t\treturn 3", "\t\ty = 3\n\t\treturn y"), ("return 3", "y = 3\n        return y"), ("        return 3", "    y = 3\n    return y"), ("        return 3", "y = 3\nreturn y"), ("return 3", "y = 3\nreturn y"), ("71| \t\treturn 3".replace("\t", "    "), "71|         y = 3\n72|         return y")):
            new, _s = self.one({"a.py": spaces}, old, fresh)
            self.assertEqual(new, spaces.replace("        return 3", "        y = 3\n        return y"), (old, fresh))

    def test_line_ends_and_marks_stay(self):
        text = "x = 1\r\ny = 'ü'\r\n"
        for raw in (b"\xef\xbb\xbf" + text.encode(), text.encode(), text.encode("utf-16"), b"x = 1\ny = 2\r\nz = 3\n"):
            new, s = self.one({"a.txt": raw}, "x = 1", "x = 2\nw = 0", "a.txt", goal="a.txt")
            self.assertEqual(codework.as_bytes(s, "a.txt", new), raw.replace("x = 1\r\n".encode("utf-16")[2:], "x = 2\r\nw = 0\r\n".encode("utf-16")[2:]) if raw[:2] == b"\xff\xfe" else raw.replace(b"x = 1\r\n", b"x = 2\r\nw = 0\r\n").replace(b"x = 1\n", b"x = 2\nw = 0" + (b"\r\n" if b"z" in raw and False else b"\n")), raw)
        self.assertRaises(ValueError, self.one, {"a.py": "x = 'ü'\n".encode("cp1252")}, "x = 'ü'", "x = '→'")

    def test_whole_run_with_crlf_and_mark(self):
        files = {**SHOP, "shop/prices.py": b"\xef\xbb\xbf" + PRICES.replace("\n", "\r\n").encode()}
        out = self.go(says(check=CHECK, change=RIGHT), files=files)
        self.assertEqual(out["is"], "done", out)
        self.assertEqual((self.root / "shop/prices.py").read_bytes(), files["shop/prices.py"].replace(b"rows[1:]", b"rows"))

    def refused(self, why, files, *changes, goal="g", kind="fix"):
        with self.assertRaisesRegex(ValueError, why):
            codeput.apply(self.state(files, goal, kind), list(changes), {})
        self.same()

    def test_what_is_refused(self):
        a = "import os\n\n\ndef one():\n    return 1\n\n\ndef two():\n    return one()\n\n\ndef three():\n    return 1\n"
        rep = lambda old, new, file="a.py": {"how": "replace lines", "file": file, "old": old, "new": new}   # noqa: E731
        f = {"a.py": a, "data.json": '{"a": 1}', "tests/test_a.py": "def test_a():\n    assert 1\n", "p.html": "<script>\nf(1)\n</script>\n", "s.ps1": "if ($a) {\n  1\n}\n"}
        self.refused("three would be gone", f, rep("def three():\n    return 1", "x = 1"))
        self.refused("still uses it", f, rep("def one():\n    return 1", "def uno():\n    return 1"))
        self.refused("stands for code", f, rep("    return one()", "    # ... rest of the code\n    return one()"))
        self.refused("stands for code", f, rep("    return one()", "    ..."))
        self.refused("no valid file", f, rep("    return one()", "    return one("))
        self.refused("does nothing yet", f, {"how": "add a function", "file": "a.py", "into": "", "text": "def four():\n    pass"})
        self.refused("in a.py already", f, {"how": "add a function", "file": "a.py", "into": "", "text": "def one():\n    return 2"})
        self.refused("2 times|exactly once", f, rep("    return 1", "    return 5"))
        self.refused("not in the file", f, rep("    return 77", "    return 5"))
        self.refused("nothing would change", f, rep("    return one()", "    return one()"))
        self.refused("old is empty", f, rep("", "x = 1"))
        self.refused("is a test: it says", f, rep("assert 1", "assert 0", "tests/test_a.py"))
        self.refused("hides every error", f, rep("    return one()", "    try:\n        return one()\n    except Exception:\n        pass"))
        self.refused("his data", f, rep('{"a": 1}', '{"a": 2}', "data.json"))
        self.refused("is there already", f, {"how": "new file", "path": "a.py", "text": "x = 1"})
        self.refused("nobody asked for a note", f, {"how": "new file", "path": "NOTES.md", "text": "I did it"})
        self.refused("brackets", f, rep("f(1)", "f(1", "p.html"))
        self.refused("brackets", f, rep("  1\n}", "  1", "s.ps1"))
        self.refused("nothing is called thre .*three", f, rep("    return one()", "    return thre()"))
        for bad in ("../x.py", "/etc/x.py", "C:\\x.py", "con.py", ".git/x.py", "", "x"):
            self.refused("no file name", f, {"how": "new file", "path": bad, "text": "x = 1"})

    def test_a_forgotten_import(self):
        new, _s = self.one({"a.py": '"""doc"""\nimport os\n\nx = 1\n'}, "x = 1", "x = json.loads('1')")
        self.assertEqual(new, '"""doc"""\nimport os\nimport json\n\nx = json.loads(\'1\')\n')

    def test_a_method_goes_into_its_class(self):
        s = self.state({"a.py": self.A + "\n\nif __name__ == '__main__':\n\tprint(A().two())\n"})
        got = codeput.apply(s, [{"how": "add a function", "file": "a.py", "into": "A", "text": "def four(self):\n    return 4"}, {"how": "add a function", "file": "a.py", "into": "", "text": "import re\n\ndef five():\n    return re.escape('5')"}], {})["a.py"]
        names = {}
        exec(got.replace("__main__", "x"), names)
        self.assertEqual((names["A"]().four(), names["five"]()), (4, "5"))
        self.assertLess(got.index("def five"), got.index("if __name__"))

    def test_the_same_lines_in_several_places(self):
        text = "def a():\n    x = 1\n    return x\n\n\ndef b():\n    x = 1\n    return -x\n"
        s = self.state({"a.py": text})
        self.assertEqual(codeput.apply(s, [{"how": "replace lines", "file": "a.py", "old": "    x = 1", "new": "    x = 2"}], {"a.py": [(6, 8)]})["a.py"], text[:40] + text[40:].replace("x = 1", "x = 2"))


class Tools(Code):
    """The extra tools, and the plain way without them."""
    BIG = "".join(f"def helper_{n}(value):\n    \"\"\"Step {n}.\"\"\"\n    return value + {n}\n\n\n" for n in range(120))

    def big(self):
        return {**SHOP, "shop/many.py": self.BIG, "shop/prices.py": PRICES + "\n\n" + self.BIG}

    def test_only_what_matters_is_shown(self):
        m, plain = says(check=CHECK, change=RIGHT, where={"pick": [1]}), says(check=CHECK, change=RIGHT, where=lambda q: {"pick": [int(q.split(". shop/prices.py")[0].split("\n")[-1])]})
        out = self.go(m, files=self.big())
        self.assertEqual(out["is"], "done", out)
        self.assertIn("1. shop/prices.py: total(rows)", m.asked[0][1])
        change = next(q for n, q, _t in m.asked if n == "change")
        self.assertLess(len(change), 6000)
        self.assertIn("Called from:\n- report.py line 8, in main", change)
        self.assertEqual(self.go(plain, files=self.big(), job=self.job(plain, path=self.top / "plain.json", user=lambda q, c: "no"), helpers=False)["is"], "done")
        self.assertGreater(len(next(q for n, q, _t in plain.asked if n == "change")), 3 * len(change))

    def test_the_error_leads_to_the_place(self):
        files = {**self.big(), "data/today.csv": "apple;1.20\nbad line\n"}
        m = says(change=swap('            name, price = line.strip().split(";")', '            if ";" not in line:\n                continue\n            name, price = line.strip().split(";")'), where={"pick": [5]})
        out = self.go(m, "it crashes with my list", files=files, check="python report.py data/today.csv")
        self.assertEqual(out["is"], "done", out)
        self.assertIn('name, price = line.strip().split(";")', m.asked[-1][1])

    def test_names_that_are_nearly_the_same(self):
        s = Put.state(self, SHOP)
        self.assertIn("total (", codeview.nearly(s, "NameError: name 'totl' is not defined")[0])

    def test_tests_one_by_one(self):
        self.put({"m.py": "def f(x):\n    y = x * 2\n    return 1 / (y - 4)\n", "test_m.py": "import unittest\nfrom m import f\n\n\nclass T(unittest.TestCase):\n    def test_a(self):\n        f(2)\n\n    def test_b(self):\n        for n in (1, 3):\n            with self.subTest(n=n):\n                self.assertEqual(f(n), .5)\n\n\ndef test_c():\n    assert f(3) == .5\n",
                  "tests/__init__.py": "", "tests/test_n.py": "from m import f\nfrom . import nothing\n"})
        got = codetests.run_all(e.State(self.job(), {"was": {}, "now": {}, "args": {"goal": "g"}, "helpers": True}, "x"))
        self.assertEqual({n: r["ok"] for n, r in got.items()}, {"test_m.py::T.test_a": False, "test_m.py::T.test_b": False, "test_m.py::test_c": True, "tests/test_n.py::(the file)": False})
        self.assertIn("y = 4", got["test_m.py::T.test_a"]["values"])
        self.assertEqual((got["test_m.py::T.test_a"]["file"], got["test_m.py::T.test_a"]["line"]), ("m.py", 3))
        self.same()

    def test_a_look_leaves_nothing_behind(self):
        self.put({"w.py": "open('out.txt', 'w').write('x')\nopen('w.txt', 'a').write('y')\n", "w.txt": "a\n"})
        s = e.State(self.job(), {"was": {}, "now": {}, "args": {"goal": "g"}, "helpers": True}, "x")
        for check in ({"command": "python w.py"}, {"python": "import runpy\nrunpy.run_path('w.py')\nassert open('out.txt').read() == 'x'"}):
            c = {"says": "", "python": "", "command": "", "path": "", "has": "", **check}
            self.assertEqual(checks.wrong_with(c), "")
            self.assertEqual(codework.run(s, c)[0], "right")
            self.same()


class Rubbish(Code):
    WORDS = ["", "shop/prices.py", "report.py", "x", "    out = 0", "    for r in rows[1:]:", "    for r in rows:", "total", "def total(rows):\n    return 0", "import os\nos.remove('report.py')", "...", "}{", "assert False", "from shop.prices import total\nassert total([{'price': 1}, {'price': 2}]) == 3",
             "python report.py data/today.csv", "total 2.7", "tests/test_prices.py", "VAT = 0.19", "\tVAT = 'x'", "new.py", "print('hello')", "the first price", "return round(out, 2)", "return out"]

    def value(self, r, shape):
        if "anyOf" in shape:
            return self.value(r, r.choice(shape["anyOf"]))
        if "enum" in shape:
            return r.choice(shape["enum"])
        kind = shape.get("type")
        if kind == "object":
            return {k: self.value(r, v) for k, v in shape.get("properties", {}).items() if r.random() > .03}
        if kind == "array":
            return [self.value(r, shape["items"]) for _ in range(r.randint(1, 2))]
        return r.randint(-1, 9) if kind == "integer" else r.random() > .5 if kind == "boolean" else r.choice(self.WORDS)

    def half_right(self, r, q, shape):
        """Now and then a good answer, else a line of the program put in the place of another."""
        if "which check shows the fault" in q or "how does one see that" in q:
            return CHECK if r.random() < .5 else None
        if "- cause: one sentence" not in q or r.random() < .2:
            return None
        if r.random() < .2:
            return RIGHT
        file = r.choice(["shop/prices.py", "report.py", "tests/test_prices.py"])
        lines = [x for x in SHOP[file].split("\n") if x.strip()]
        at = r.randrange(len(lines))
        old = "\n".join(lines[at:at + r.randint(1, 3)])
        new = "\n".join(r.choice([r.choice(lines), old, old.replace("    ", "\t"), old.replace("r[", "x["), old.lstrip(), "", "    " + old]) for _ in range(r.randint(1, 2)))
        return {**swap(old, new, file), "changes": [*swap(old, new, file)["changes"], *(RIGHT["changes"] if r.random() < .3 else [])]}

    def test_it_ends_and_nothing_is_lost(self):
        ends = {}
        for seed in range(80):
            r = random.Random(seed)

            def ask(q, shape, system="", think=False, tokens=0, r=r, seed=seed):
                if r.random() < .05:
                    raise ValueError("cut")
                good = self.half_right(r, q, shape) if seed % 2 else None
                return good or (self.value(r, shape) if r.random() > .02 else "no form")
            job = self.job(ask, path=self.top / f"r{seed}.json", user=lambda q, c, r=r: r.choice(["no", "stop", "yes"]))
            out = self.go(None, job=job, kind=r.choice(["fix", "fix", "feature", "make", ""]), helpers=r.random() > .3)
            self.assertIn(out["is"], e.OUTCOMES)
            self.assertNotIn("too many steps", str(out))
            ends[out["is"]] = ends.get(out["is"], 0) + 1
            if out["is"] not in ("done", "partly"):
                self.same()
            else:                                     # it says so: then it is so
                self.assertEqual({n for n, b in self.now().items() if b != self.before.get(n)}, set(out["files"]) - {n for n in out["files"] if self.now().get(n) == self.before.get(n)})
                self.assertFalse(set(self.before) - set(self.now()))
                got = codetests.run_all(e.State(self.last, self.last.d["root"], "x"))
                self.assertTrue(got["tests/test_prices.py::Gross.test_gross"]["ok"])
        self.assertGreater(ends["done"], 8, ends)
        self.assertGreater(ends["impossible"], 20, ends)


class Jobs(Code):
    """tasks/lang_code.py: every job can be done, and its hidden check tells right from wrong."""

    def world(self, job):
        self.put(job[2])
        return SimpleNamespace(root=self.root, start={n: (self.root / n).read_text(encoding="utf-8") for n in self.now()})

    def test_the_hidden_checks(self):
        for name, job in {**lang_code.JOBS, **lang_steps.JOBS}.items():
            Code.setUp(self)
            w = self.world(job)
            looked = job[3](w, {"why": "it says 4.10"})
            self.assertEqual(all(looked.values()), not job[4], f"{name}: as it is {looked}")
            Code.setUp(self)
            w = self.world(job)
            for file, good in job[4].items():
                text = good if isinstance(good, str) else w.start[file]
                for old, new in good if not isinstance(good, str) else ():
                    self.assertEqual(text.count(old), 1, (name, old))
                    text = text.replace(old, new)
                (self.root / file).write_text(text, encoding="utf-8")
            self.assertEqual([k for k, v in job[3](w, {"why": "it says 4.10"}).items() if not v], [], name)
        self.assertGreater(sum(t.count("\n") for t in lang_code.office().values()), 1400)

    def test_only_the_checks(self):
        """tasks/lang_checks.py: the change is given; a good check takes the right one and refuses the nearly right one, a weak check is found out."""
        from tasks import lang_checks

        def ask(question, shape, system="", think=False, tokens=0):
            if "missing: his own words" in question:
                return {"missing": []}
            if "who is wrong now" in question:
                return {"wrong": "the program", "why": "it is not right yet"}
            weak = "from basket import total\nassert total([('a', 1, 1.0), ('b', 1, 1.0), ('c', 1, 1.0)]) >= 2.0 and total([('a', 5, 1.0), ('b', 0, 1.0)]) >= 5, 'x'"
            return {"way": "python", "says": "it is as he wants", "python": weak if self.weak else "from basket import total\nassert total([('a', 1, 1.0), ('b', 1, 2.0)]) == 3.0, 'x'"}
        for self.weak, want in ((False, [True, True]), (True, [True, False])):
            out = self.top / f"out{self.weak}"
            out.mkdir()
            with mock.patch("tasks.lang_try.PLAY", self.top / "play"):
                rows = lang_checks.run(self.app, ask, out, ("first_missing",))
            self.assertEqual([r["ok"] for r in rows], want, [r["wrong"] for r in rows])
        self.assertIn("let through: 1", (out / "summary.md").read_text())

    def test_played_with_a_model_that_knows(self):
        """The whole way of play: the world, the loop, the look, the table. With the tools and without."""
        def ask(question, shape, system="", think=False, tokens=0):
            name = next(n for n, j in lang_code.JOBS.items() if j[1] in question)
            job = lang_code.JOBS[name]
            if "must be seen to do this job" in question:
                want = next(iter(job[4])).split("/")[-1]
                return {"pick": [int(x) for x in re.findall(rf"^(\d+)\. \S*{re.escape(want)}", question, re.M)][:3], "look_for": ""}
            if "missing: his own words" in question:
                return {"missing": []}
            if "- cause: one sentence" in question:
                rows = [{"how": "new file", "path": f, "text": g} for f, g in job[4].items() if isinstance(g, str)] + [{"how": "replace lines", "file": f, "old": a, "new": b} for f, g in job[4].items() if isinstance(g, list) for a, b in g]
                return {"cause": "that is it", "do": "change", "changes": rows}
            return {"way": "python", "says": "it is as he wants", "python": CHECKS[name]}
        out = self.top / "out"
        out.mkdir()
        with mock.patch("tasks.lang_try.PLAY", self.top / "play"):
            rows = lang_code.play(self.app, ask, out, only=tuple(CHECKS), helpers="both")
        self.assertEqual([(r["name"], r["wrong"]) for r in rows if not r["ok"]], [], "\n".join(r["trail"] + r["got"] for r in rows if not r["ok"]))
        self.assertIn("| without | 4 of 4", (out / "summary.md").read_text())
        self.assertLess(max(r["chars"] / r["asked"] for r in rows if r["helpers"]), 9000)


CHECKS = {"big_step": "from office import shipping\nassert shipping.cost(1) == 3.90, shipping.cost(1)", "pieces_price": "from bakery.order import price\nassert price('bread', 10) == 30.4, price('bread', 10)",
          "two_places": "import os, tempfile\nimport store\nfrom pathlib import Path\nstore.FILE = Path(tempfile.mkdtemp()) / 'b.txt'\nstore.write([('a', 2.5)])\nassert store.read() == [('a', 2.5)], store.read()", "new_words": "import subprocess, sys\nout = subprocess.run([sys.executable, 'words.py', 'story.txt', '1'], capture_output=True, text=True).stdout\nassert out.strip() == 'tea 4', out"}


if __name__ == "__main__":
    unittest.main()
