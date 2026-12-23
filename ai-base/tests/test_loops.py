"""The loops must end with a usable result whatever the model, the web and the disk do (user 12-22: "every time, without fail, no matter the subject")."""
import random
import tempfile
import unittest
from pathlib import Path

from core.loops import engine as e
from core.loops import files, find, job, output, web

PAGE = "The loan period is 14 days for every book. A late book costs 20 cents a day. The library in Bern opened in 1901 and holds 45,000 books."


class FakeWeb(web.Web):
    """No net: searches and pages as told. chaos: a random number generator that breaks things."""

    def __init__(self, hits=None, sites=None, chaos=None):
        super().__init__(None, None)
        self.hits, self.sites, self.chaos, self.searched, self.rests = hits or {}, sites or {}, chaos, [], 0

    def search(self, words):
        self.searched.append(words)
        if self.chaos:
            r = self.chaos.random()
            if r < .15:
                raise self.Rest("too many requests")
            if r < .2:
                raise RuntimeError("the net is gone")
            return [{"at": f"https://s{self.chaos.randint(1, 30)}.com/p", "title": "t", "text": "x"} for _ in range(self.chaos.randint(0, 9))]
        if self.rests:
            self.rests -= 1
            raise self.Rest("too many requests")
        return next((rows for key, rows in self.hits.items() if key in words), [])

    def others(self):
        return []

    def wait(self, stopped):
        return self.chaos.random() < .7 if self.chaos else True

    def why_down(self):
        return "the search engines did not answer"

    def open(self, at, about, most=4):
        if self.chaos:
            r = self.chaos.random()
            if r < .3:
                raise ValueError("404")
            if r < .35:
                raise OSError("reset")
            return {"title": at, "date": "", "parts": [PAGE + f" Shelf {self.chaos.randint(1, 99)}."] * self.chaos.randint(0, 4)}
        if at not in self.sites:
            raise ValueError("404")
        return {"title": at, "date": "", "parts": [self.sites[at]]}


def hit(at, text=""):
    return {"at": at, "title": at, "text": text}


class Model:
    """Answers by the shape it is asked for; what is not told gets a sensible answer."""

    def __init__(self, **told):
        self.told, self.asked = told, []

    def __call__(self, question, shape, system, think=False):
        keys = set(shape["properties"])
        kind = ("questions" if "questions" in keys else "judge" if "answered" in keys else "pick" if keys == {"open"} else "words" if keys == {"searches"} else "extract" if "facts" in keys and len(keys) == 1
                else "compare" if "options" in keys else "write")
        self.asked.append((kind, question))
        told = self.told.get(kind)
        if callable(told):
            return told(question)
        if isinstance(told, list):
            return told.pop(0) if len(told) > 1 else told[0]
        if told is not None:
            return told
        proof = {"line": 1} if "- line:" in question else {"quote": "The loan period is 14 days for every book"}
        return {"questions": {"questions": [{"question": "How long is the loan period?", "searches": ["loan period", "library loan days"]}]}, "judge": {"why": "", "answered": "yes", "missing": "", "searches": []},
                "pick": {"open": [1, 2]}, "words": {"searches": ["loan rules"]}, "extract": {"facts": [{"question": 1, "fact": "The loan period is 14 days.", **proof}]},
                "write": {"points": [{"text": "You can keep a book for 14 days.", "facts": [1]}]}, "compare": {"options": [], "best": "", "why": "", "against": "", "facts": []}}[kind]


class Searching(unittest.TestCase):
    def test_the_rare_word_and_the_real_code_come_first(self):
        """12-22: "verdict" alone led to the wrong file, and tests stood before the code."""
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            root = Path(tmp)
            (root / "tests").mkdir()
            (root / "planner.py").write_text('"""Which settings to try, and which to keep."""\nCLEARLY = 0.05\ndef better(new, old): return keep\n', encoding="utf-8")
            for n in range(5):
                (root / f"a{n}.py").write_text("verdict = 1\nverdict += 1\n", encoding="utf-8")
            (root / "tests" / "test_planner.py").write_text("keep = better(1, 2)  # keep\nkeep\nkeep\n", encoding="utf-8")
            src = files.Files(root)
            self.assertEqual(src.ready(), "")
            self.assertEqual(src.search(["verdict", "better", "keep"])[0]["at"], "planner.py")
            self.assertIn("Which settings to try", next(r for r in src.others() if r["at"] == "planner.py")["text"])


class Tables(unittest.TestCase):
    def test_every_table_is_whole(self):
        for loop in (find.loop(web.Web), find.loop(files.Files), output.LOOP):
            self.assertEqual(e.check(loop), [], loop.name)

    def test_a_broken_table_is_noticed(self):
        run = lambda s: ("ok", "")   # noqa: E731
        S = lambda ways, over, most=1: e.Step("app", "x", run, ways, most, over)   # noqa: E731
        L = lambda **steps: e.Loop("t", "t", "t", "a", "z", 1, steps)   # noqa: E731
        z = S({"ok": e.END}, e.END)
        self.assertEqual(e.check(L(a=S({"ok": "z"}, "z"), z=z)), [])
        self.assertIn("leads to", e.check(L(a=S({"ok": "b"}, "z"), z=z))[0])
        self.assertIn("no step leads", e.check(L(a=S({"ok": "z"}, "z"), b=S({"ok": "z"}, "z"), z=z))[0])
        self.assertIn("circle", " ".join(e.check(L(a=S({"ok": "b"}, "b"), b=S({"ok": "z"}, "a"), z=z))))
        self.assertIn("only the last", " ".join(e.check(L(a=S({"ok": e.END}, "z"), z=z))))


class Together(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.dir = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)

    def go(self, model, src=None, places=("web",), **more):
        return job.run("how long can i keep a book", list(places), ask=model, path=self.dir / "run.json", make=(lambda p: src) if src else None, **more)

    def test_the_straight_way(self):
        got = self.go(Model(), FakeWeb({"loan period": [hit("https://a.com/x")]}, {"https://a.com/x": PAGE}))
        self.assertEqual(got["state"], "complete")
        self.assertIn("14 days", got["output"]["chat"])
        self.assertIn("https://a.com/x", got["output"]["chat"])

    def test_dead_pages_lead_to_the_next_and_then_to_other_words(self):
        src = FakeWeb({"loan period": [hit("https://dead.com/1"), hit("https://dead.com/2")], "loan rules": [hit("https://a.com/x")]}, {"https://a.com/x": PAGE})
        got = self.go(Model(), src)
        self.assertEqual(got["state"], "complete")
        self.assertEqual(src.searched, ["loan period", "library loan days", "loan rules"])

    def test_a_resting_search_is_waited_for(self):
        src = FakeWeb({"loan period": [hit("https://a.com/x")]}, {"https://a.com/x": PAGE})
        src.rests = 2
        self.assertEqual(self.go(Model(), src)["state"], "complete")
        self.assertEqual(src.searched[:3], ["loan period"] * 3)

    def test_nothing_found_is_said_with_where_it_looked(self):
        got = self.go(Model(), FakeWeb())
        self.assertEqual(got["state"], "nothing")
        self.assertIn("could not find", got["output"]["chat"])
        self.assertIn("loan period", got["output"]["chat"])

    def test_what_is_not_on_the_page_is_thrown_out(self):
        lie = {"facts": [{"question": 1, "fact": "The loan period is 30 days.", "quote": "The loan period is 14 days for every book"}, {"question": 1, "fact": "Books are free.", "quote": "all books are free of charge for everyone"}]}
        got = self.go(Model(extract=lie), FakeWeb({"loan": [hit("https://a.com/x")]}, {"https://a.com/x": PAGE}))
        self.assertEqual((got["state"], got["find"]["web"]["dropped"]), ("nothing", 2))

    def test_a_made_up_figure_is_written_again(self):
        write = [{"points": [{"text": "You can keep it for 21 days.", "facts": [1]}]}, {"points": [{"text": "You can keep it for 14 days.", "facts": [1]}]}]
        model = Model(write=write)
        got = self.go(model, FakeWeb({"loan": [hit("https://a.com/x")]}, {"https://a.com/x": PAGE}))
        self.assertIn("14 days", got["output"]["chat"])
        self.assertNotIn("21 days", got["output"]["chat"])
        self.assertIn("figure that is in none", [q for k, q in model.asked if k == "write"][1])

    def test_a_writer_that_never_gets_it_right_gives_the_facts(self):
        got = self.go(Model(write={"points": [{"text": "Trust me.", "facts": [99]}]}), FakeWeb({"loan": [hit("https://a.com/x")]}, {"https://a.com/x": PAGE}))
        self.assertIn("The loan period is 14 days.", got["output"]["chat"])

    def test_files_with_the_line_as_proof(self):
        (self.dir / "p").mkdir()
        (self.dir / "p" / "lending.py").write_text("LOAN_DAYS = 14  # loan period in days\n\ndef overdue(day):\n    return day > LOAN_DAYS\n", encoding="utf-8")
        got = self.go(Model(), places=["files"], root=self.dir / "p")
        self.assertEqual(got["state"], "complete")
        self.assertIn("lending.py:1", got["output"]["chat"])

    def test_a_folder_that_is_not_there(self):
        got = self.go(Model(), places=["files"], root=self.dir / "gone")
        self.assertEqual(got["state"], "nothing")
        self.assertIn("is not there", got["output"]["chat"])

    def test_the_file_is_written_checked_and_never_lost(self):
        src = lambda: FakeWeb({"loan": [hit("https://a.com/x")]}, {"https://a.com/x": PAGE})   # noqa: E731

        def write(path, text):
            (self.dir / path).write_text(text, encoding="utf-8")
            return self.dir / path
        got = self.go(Model(), src(), give="write-up", file="LOANS.md", write=write)
        self.assertIn("14 days", (self.dir / "LOANS.md").read_text(encoding="utf-8"))
        self.assertIn("I wrote it to", got["output"]["chat"])
        (self.dir / "run.json").unlink()

        def broken(path, text):
            raise OSError("disk full")
        got = self.go(Model(), src(), give="write-up", file="LOANS.md", write=broken)
        self.assertIn("could not go to", got["output"]["chat"])
        self.assertTrue(Path(got["output"]["saved"]).is_file())

    def test_a_comparison_recommends_one_of_its_options(self):
        good = {"options": [{"name": "Paper", "good": "14 days", "bad": "nothing found", "facts": [1]}], "best": "Paper", "why": "it is simple", "against": "nothing found", "facts": [1]}
        model = Model(compare=[dict(good, best="Tablet"), good])
        got = self.go(model, FakeWeb({"loan": [hit("https://a.com/x")]}, {"https://a.com/x": PAGE}), give="comparison")
        self.assertTrue(got["output"]["chat"].startswith("I would take **Paper**"))
        self.assertEqual(sum(k == "compare" for k, _q in model.asked), 2)

    def test_stopped_goes_on_where_it_was(self):
        n = [0]

        def stopped():
            n[0] += 1
            return n[0] == 9
        src = FakeWeb({"loan": [hit("https://a.com/x")]}, {"https://a.com/x": PAGE})
        with self.assertRaises(e.Stopped):
            self.go(Model(), src, stopped=stopped)
        was = len(src.searched)
        self.assertEqual(self.go(Model(), src)["state"], "complete")
        self.assertLessEqual(len(src.searched), was + 1)

    def test_no_time_left(self):
        d = {"wish": "x", "depth": "quick", "seconds": 9999}
        src = FakeWeb({"loan": [hit("https://a.com/x")]}, {"https://a.com/x": PAGE})
        e.run(find.loop(src), find.Find(d, src, ask=Model()))
        self.assertEqual(d["status"], "nothing")
        self.assertIn("time limit", d["cut"])


def rubbish(r, shape):
    """An answer of roughly the asked form, filled with anything; or none, or an exception."""
    x = r.random()
    if x < .1:
        raise TimeoutError("timed out")
    if x < .15:
        return r.choice([None, [], "yes", {}, {"other": 1}])

    def fill(s, name=""):
        if name == "quote" and r.random() < .7:
            return "The loan period is 14 days for every book"
        if name == "fact" and r.random() < .7:
            return f"loan period {r.choice('abcdefghijklmnop') * 4} {r.choice('abcdefghijklmnop') * 4}"
        if r.random() < .06:
            return r.choice([None, "", -1, [], {}, "x" * 3000, 10 ** 9, True])
        kind = s.get("type")
        if "enum" in s:
            return r.choice(s["enum"])
        if kind == "object":
            return {k: fill(v, k) for k, v in s["properties"].items() if r.random() > .04}
        if kind == "array":
            return [fill(s["items"]) for _ in range(r.randint(0, s.get("maxItems", 3)))]
        if kind == "integer":
            return r.randint(-1, 8)
        return r.choice(["The loan period is 14 days for every book", "A late book costs 20 cents a day", "999 dragons", "loan", "the library opened in 1901", "{what}", "\n\n"])
    return fill(shape)


class Rubbish(unittest.TestCase):
    def test_it_always_ends_with_something_to_say(self):
        """Whatever comes: it ends, inside its limit, with a text for the user, and never with a sentence that rests on nothing."""
        seen, out = {}, {}
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            folder = Path(tmp) / "p"
            folder.mkdir()
            for i in range(6):
                (folder / f"f{i}.md").write_text(PAGE.replace(". ", ".\n") * i, encoding="utf-8")
            for seed in range(1200):
                r = random.Random(seed)

                def write(path, text, r=r):
                    if r.random() < .5:
                        raise OSError("no")
                    p = Path(tmp) / path
                    p.write_text(text if r.random() < .7 else "", encoding="utf-8")
                    return p
                places = r.choice([["web"], ["files"], ["files", "web"]])
                got = job.run("how long is the loan period", places, ask=lambda q, shape, system, think=False, r=r: rubbish(r, shape), path=Path(tmp) / f"r{seed}.json",
                              make=lambda p, r=r: FakeWeb(chaos=r) if p == "web" else files.Files(folder), give=r.choice(list(output.KINDS)), depth=r.choice(["quick", "thorough"]), file=r.choice(["", "", "OUT.md"]), write=write)
                self.assertIn(got["state"], ("complete", "partly", "nothing"), seed)
                self.assertTrue(got["output"]["chat"].strip(), seed)
                for place in places:
                    d = got["find"][place]
                    self.assertLessEqual(len(d["trace"]), e.longest(find.loop(web.Web)) + 30, seed)
                    for f in d["facts"]:
                        self.assertTrue(f["quote"], seed)
                    for t in d["trace"]:
                        seen.setdefault(t["step"], set()).add(t["out"])
                    broke = [t for t in d["trace"] + got["output"]["trace"] if t["out"] == "broke" and not any(x in t["note"] for x in ("the net is gone", "reset"))]
                    self.assertEqual(broke, [], seed)
                for t in got["output"]["trace"]:
                    out.setdefault(t["step"], set()).add(t["out"])
                (Path(tmp) / f"r{seed}.json").unlink()
        for loop, was in ((find.loop(web.Web), seen), (output.LOOP, out)):   # the rubbish really went every way there is
            for name, step in loop.steps.items():
                missed = set(step.ways) - was.get(name, set()) - {"no", "can not"}
                self.assertEqual(missed, set(), name)
