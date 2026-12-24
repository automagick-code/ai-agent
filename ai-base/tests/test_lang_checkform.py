"""The check as blanks (core/lang/checkform.py): what is run and what must come out; the app reckons, and what shows nothing is refused at once."""
import shutil
import unittest

from core.lang import checkform, checks
from tasks import lang_checks, lang_code, lang_steps
from tests.test_lang_code import KEYS, RIGHT, SHOP, Code, says, swap

RUN = "the app will run the program and look at what comes out"
MUST = "what must it say when he has what he wants"


def start(*calls, samples=()):
    return {"way": "start the program", "samples": [{"file": f, "text": t} for f, t in samples], "calls": [{"program": f"python {c[0]}", "args": list(c[1:])} for c in calls]}


def must(*rows, never=()):
    return {"is": "it must say something else", "must": [{"words": w, "figure": f, "file": x} for w, f, x in (r if len(r) == 3 else (*r, "") for r in rows)], "never": list(never)}


def use(*calls):
    return {"way": "use a function", "samples": [], "uses": [{"function": f, "with": w} for f, w in calls]}


# the practice jobs, filled in by hand: Python, JavaScript, a page, several calls, a part of a big program
BY_HAND = {"cart_js":(use(("cart.js: addItem(name, price, count)",'"apple", 1, 3'),("cart.js: addItem(name, price, count)",'"pear", 2, 1'),("cart.js: countItems()","")),must(("","3+1"))),
"tip_page":(use(("tip.html: share(sum, people, percent)","100, 4, 10")),must(("","100*1.1/4"))),
"two_places":(start(("box.py","add","Tom","2.50"),("box.py","add","Tom","1.25"),("box.py","sum")),must(("","5+2.50+1.25"))),
"big_step":(use(('office/shipping.py: cost(kg, country)',"1, \"DE\"")),must(("","3.90"))),
"both_sides":(start(("notes.py","add","tuesday: call","at 10:30: Bo"),("notes.py","show","tuesday: call")),must(("at 10:30: Bo",""))),
"three_layers":(start(("shop.py","order","bread","1","tomorrow please"),("shop.py","list")),must(("1 x bread (tomorrow please)",""))),
"todo_remove":(start(("main.py","remove","2"),("main.py","list")),must(("2. [ ] tax",""),never=["call Bo"])),
"bank_format":(start(("spend.py","new.csv")),must(("food","-31.05-10")))}


class Blanks(Code):
    def play(self, model, goal="the total is wrong, the first price is missing", kind="fix", files=SHOP):
        self.put(files)
        job = self.job(model)
        job.use["check_form"] = "blanks"
        return self.go(model, goal, kind, files=None, job=job)

    def setUp(self):
        super().setUp()
        KEYS.update(run=("The app will run the program and look",), must=("what must it say when",))
        self.addCleanup(lambda: [KEYS.pop(k, None) for k in ("run", "must")])

    def test_his_own_file(self):
        m = says(run=start(("report.py", "data/today.csv")), must=must(("total", "1.20 + 1.50")), change=RIGHT)
        out = self.play(m)
        self.assertEqual(out["is"], "done", out)
        self.assertEqual([n for n, _q, _t in m.asked], ["run", "must", "change"])
        self.assertIn("It says now:\ntotal 1.5", m.asked[1][1])
        self.assertIn("must say", m.asked[2][1])
        self.assertIn("total 2.7", out["result"])

    def test_a_made_up_figure_is_asked_about(self):
        m = says(run=start(("report.py", "data/today.csv")), must=[must(("total", "148*0.8")), must(("total", "1.2+1.5"))], change=RIGHT)
        self.assertEqual(self.play(m)["is"], "done")
        self.assertIn("where does 148 come from", m.asked[2][1])

    def test_what_it_says_already_shows_nothing(self):
        m = says(run=start(("report.py", "data/today.csv")), must=[must(("total", "1.5")), must(("total", "2.7*1+0"))], change=RIGHT)
        self.play(m)
        self.assertIn("it says that already now (total 1.5)", m.asked[2][1])

    def test_samples_and_a_function(self):
        m = says(run=start(("report.py", "s.csv"), samples=[("s.csv", "a;10\nb;20\n")]), must=must(("total", "10 + 20")), change=RIGHT)
        self.assertEqual(self.play(m)["is"], "done")
        self.assertFalse((self.root / "s.csv").exists())
        f = {"way": "use a function", "samples": [], "uses": [{"function": "shop/prices.py: total(rows)", "with": "[{'price': 1}, {'price': 2}]"}]}
        m = says(run=f, must=must(("", "1+2")), change=RIGHT)
        self.assertEqual(self.play(m)["is"], "done")

    def test_nothing_outside_and_no_programs(self):
        bad = [start(("report.py", "C:/texts/a.csv")), start(("report.py", "x"), samples=[("x.py", "a")]), start(("report.py", "data/today.csv"))]
        m = says(run=bad, must=must(("total", "1.2+1.5")), change=RIGHT)
        self.assertEqual(self.play(m)["is"], "done")
        self.assertIn("is a program. Samples are data", "".join(q for _n, q, _t in m.asked))

    def test_right_already(self):
        m = says(run=start(("report.py", "data/today.csv")), must={"is": "this is right already", "why": "1.20 + 1.50 is 2.70"})
        out = self.play(m, files={**SHOP, "shop/prices.py": SHOP["shop/prices.py"].replace("rows[1:]", "rows")})
        self.assertEqual(out["is"], "impossible")
        self.assertIn("1.20 + 1.50 is 2.70", out["why"])

    def test_a_new_program(self):
        m = says(change={"cause": "a", "do": "change", "changes": [{"how": "new file", "path": "hi.py", "text": "import sys\n\nprint('Hello', sys.argv[1])\n"}]}, run=start(("hi.py", "Ann")), must=must(("Hello Ann", "")), missing={"missing": []})
        out = self.play(m, "write hi.py: python hi.py NAME greets NAME with Hello", "make", files={"a.txt": "x"})
        self.assertEqual(out["is"], "done", out)

    def test_the_practice_jobs(self):
        jobs = {**lang_code.JOBS, **lang_steps.JOBS}
        for name, (run, want) in BY_HAND.items():
            if name in ("cart_js", "tip_page") and not shutil.which("node"):
                continue
            Code.setUp(self)
            j = jobs[name]
            m = says(run=run, must=want, change=lang_checks.form(j, j[4], ""), where={"pick": [1, 2, 3], "look_for": ""})
            self.assertEqual(self.play(m, j[1], j[0], j[2])["is"], "done", name)

    def test_the_app_counts(self):
        new = {"cause": "a", "do": "change", "changes": [{"how": "new file", "path": "w.py", "text": "import sys\n\nprint('tea', open(sys.argv[1]).read().lower().split().count('tea'))\n"}]}
        m = says(change=new, run=start(("w.py", "s.txt"), samples=[("s.txt", "tea Tea milk tea teapot")]), must=must(("tea", 'count("tea", "s.txt")')), missing={"missing": []})
        out = self.play(m, "write w.py: it says how often tea is in a file", "make", files={"a.txt": "x"})
        self.assertEqual(out["is"], "done", out)
        self.assertIn("tea 3", out["result"])

    def test_missing_and_yet_there(self):
        new = {"cause": "a", "do": "change", "changes": [{"how": "new file", "path": "hi.py", "text": "import sys\n\nprint('Hello', *sys.argv[1:])\n"}]}
        m = says(change=new, run=[start(("hi.py", "Ann")), start(("hi.py", "Ann", "Bo"))], must=[must(("Hello Ann", "")), {"is": "this is right already", "why": "it greets both"}], missing=[{"missing": [{"words": "greets all of them", "what": "only the first"}]}, {"missing": []}])
        out = self.play(m, "write hi.py: python hi.py NAME NAME greets all of them with Hello", "make", files={"a.txt": "x"})
        self.assertEqual(out["is"], "done", out)

    def test_figures(self):
        space: dict = {}
        exec("import re, os\n" + checkform.LOOK, space)
        for text, words, n, want in (("food: -41,05", "food", -41.05, True), ("rent: -1.200,00", "rent", -1200, True), ("1 x bread", "bread", 2, False), ("tea 4\nthe 3", "the", 4, False), ("total: 2,700.50 euros", "total", 2700.5, True), ("a b", "A  B", None, True)):
            self.assertEqual(space["stands"](text, words, n), want, text)

    def test_the_built_check_is_one_the_app_takes(self):
        code = checkform.HEAD + checkform.CALL.format(parts="[sys.executable, 'a.py']") + checkform.tail([{"words": "x", "figure": 1.0, "file": ""}], [], True)
        self.assertEqual(checks.wrong_with({"says": "x", "how": "python", "command": code, "path": "", "has": ""}), "")


if __name__ == "__main__":
    unittest.main()
