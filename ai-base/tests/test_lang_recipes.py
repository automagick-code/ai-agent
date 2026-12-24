"""READY LOOPS: the model fills in blanks, the app does the work and looks itself whether it is right. With the real USE A TOOL, FIX IT and files."""
import os
import random
import unittest

from core.lang import engine as e
from core.lang import recipes
from tests.test_lang_plan import Plans, says, st

SORT = {"fits": True, "folder": ".", "sort": True, "by": "year in the name", "groups": [], "leave": [], "copies": False, "also": []}
MANY = {"fits": True, "files": ["memos/*.memo"], "way": "program", "command": "conv {in} {out}", "change": "", "replace": [], "to": "texts", "ending": "txt", "leave": [], "also": []}
CONV = "import sys, pathlib\na, b = sys.argv[1:]\nt = pathlib.Path(a).read_text()\nif 'bad' in t: sys.exit('error: this is no memo')\npathlib.Path(b).write_text(t.upper()); print('done')\n"
JUDGE = {"judge": "what is the problem, and what is the way", "inputs": "what are all inputs", "tool": "which tool does that", "text": "what stands in the new file"}


class Ready(Plans):
    def setUp(self):
        super().setUp()
        for n in ("use_tool", "find_out", "output"):
            del self.fakes[n]
        for n in list(self.root.rglob("*")):
            if n.is_file():
                n.unlink()

    def put(self, **files):
        for n, t in files.items():
            self.file(n, t)

    def file(self, name, text="x"):
        (self.root / name).parent.mkdir(parents=True, exist_ok=True)
        (self.root / name).write_text(text, encoding="utf-8")

    def here(self):
        return {p.relative_to(self.root).as_posix(): p.read_text(encoding="utf-8") for p in self.root.rglob("*") if p.is_file()}

    def ready(self, recipe, blanks, goal="do it", more=None, **args):
        plain, extra = says(kind={"kind": "everyday job", "ready": recipe}, fill_in=blanks, **(more or {})), dict(more or {})

        def ask(question, shape, system="", think=False, tokens=0):
            for k, w in JUDGE.items():
                if w in question and k in extra:
                    plain.asked.append((k, question))
                    a = extra[k]
                    return a(question) if callable(a) else a
            return plain(question, shape, system, think, tokens)
        self.model = plain
        return self.go(ask, goal, **args)

    def asked(self):
        return [n for n, _q in self.model.asked]


class Sorting(Ready):
    def test_by_year(self):
        for n in ("img_20230514_0.jpg", "img_20230614_1.jpg", "trip 2024.jpg", "list.txt"):
            self.file(n, n)
        out = self.ready("sort files", SORT)
        self.assertEqual(out["is"], "done", out)
        self.assertEqual(set(self.here()), {"2023/img_20230514_0.jpg", "2023/img_20230614_1.jpg", "2024/trip 2024.jpg", "list.txt"})
        self.assertEqual(self.asked(), ["kind", "fill_in"])                      # two questions, and the app sees by itself that it is right
        self.assertIn("2023: img_20230514_0.jpg, img_20230614_1.jpg; 2024: trip 2024.jpg", self.told[0])

    def test_copies_and_what_stays_untouched(self):
        for n in ("down/bill.pdf", "down/bill (1).pdf", "down/keep/bill.pdf", "down/sub/deep.pdf"):
            self.file(n, "BILL")
        self.file("down/photo.jpg", "CAT")
        out = self.ready("sort files", {**SORT, "folder": "down", "sort": False, "copies": True, "leave": ["down/keep"]})
        self.assertEqual(out["is"], "done", out)
        self.assertEqual(set(self.here()), {"down/bill.pdf", "down/keep/bill.pdf", "down/photo.jpg"})

    def test_groups_and_names_that_are_taken(self):
        self.file("a b.PDF", "1"), self.file("c.txt", "2"), self.file("papers/a b.PDF", "other")
        out = self.ready("sort files", [{**SORT, "by": "groups", "groups": [{"to": "papers", "files": ["*.doc"]}]}, {**SORT, "by": "groups", "groups": [{"to": "papers", "files": ["*.pdf"]}]}])
        self.assertEqual(out["is"], "done")
        self.assertIn("no file there is called *.doc", self.model.asked[2][1])
        self.assertEqual(self.here(), {"papers/a b.PDF": "other", "papers/a b (2).PDF": "1", "c.txt": "2"})

    def test_he_corrects_it(self):
        """His words go into the blanks again: still the ready way."""
        self.file("2023 a.txt"), self.file("2024 b.txt", "y")
        out = self.ready("sort files", [SORT, {**SORT, "leave": ["2024 b.txt"]}], user=["leave 2024 b.txt where it is", "yes"])
        self.assertEqual(out["is"], "done")
        self.assertEqual(set(self.here()), {"2023/2023 a.txt", "2024 b.txt"})
        self.assertIn("He said then: leave 2024 b.txt", self.model.asked[2][1])

    def test_out_of_the_folder_is_refused(self):
        self.file("a 2023.txt")
        for bad in ({"folder": "../"}, {"folder": "/etc"}, {"by": "groups", "groups": [{"to": "../x", "files": ["*.txt"]}]}):
            (self.top / "job.json").unlink(missing_ok=True)
            self.ready("sort files", {**SORT, **bad}, more={"steps": {"steps": [st("tell him", "ask")], "unknown": []}}, user=lambda q, c: "stop")
            self.assertIn("steps", self.asked())                                 # no usable blanks: the free plan

    def test_lost_files_come_back(self):
        """Something else took a file away while it worked: the app sees it and puts everything back."""
        self.file("a 2023.txt", "A"), self.file("b 2023.txt", "B")
        real = recipes.sort_command
        recipes.sort_command = lambda rule: real(rule).replace("print(done,", "os.remove('2023/b 2023.txt'); print(done,")
        try:
            out = self.ready("sort files", SORT)
        finally:
            recipes.sort_command = real
        self.assertEqual(out["is"], "impossible", out)
        self.assertIn("lost: b 2023.txt; everything was put back", out["text"])
        self.assertEqual(self.here(), {"a 2023.txt": "A", "b 2023.txt": "B"})

    def test_it_can_be_done_again_with_new_files(self):
        """A saved workflow makes the same call: the rule is in it, not the names."""
        self.file("a 2023.txt")
        out = self.ready("sort files", SORT)
        call = out["plan"]["steps"][0]["made"][0]["args"]
        self.file("neu 2025 ü.txt")
        self.assertEqual(e.run(self.job(path=self.top / "again.json"), "use_tool@v2", {**call, "tries": 0})["is"], "done")
        self.assertIn("2025/neu 2025 ü.txt", self.here())


class Many(Ready):
    def setUp(self):
        super().setUp()
        from tasks import lang_world
        lang_world.install(self.bin, "conv", CONV)
        for n in ("one", "two b", "$three"):
            self.file(f"memos/{n}.memo", n)

    def texts(self):
        return {k: v for k, v in self.here().items() if k.startswith("texts/")}

    def test_every_file(self):
        out = self.ready("many files", MANY)
        self.assertEqual(out["is"], "done", out)
        self.assertEqual(self.texts(), {"texts/one.txt": "ONE", "texts/two b.txt": "TWO B", "texts/$three.txt": "$THREE"})
        self.assertEqual(self.asked(), ["kind", "fill_in"])
        self.assertEqual(len(out["plan"]["steps"][0]["made"]), 3)
        self.assertEqual({m["piece"] for m in out["plan"]["steps"][0]["made"]}, {"use_tool@v2"})

    def test_one_bad_file_stops_nothing(self):
        self.file("memos/a.memo", "bad")
        out = self.ready("many files", MANY, more={"judge": {"problem": "it is broken", "way": "only the user", "what": "a whole file"}})
        self.assertEqual(out["is"], "partly")
        self.assertEqual(len(self.texts()), 3)
        self.assertIn("a.memo: ", out["text"])
        self.assertIn("this is no memo", out["text"])
        self.assertEqual(self.asked().count("judge"), 1)                         # one look by FIX IT at the end, not one for each
        self.assertEqual(len(self.told), 1)

    def test_a_wrong_call_is_mended_once_for_all(self):
        for i in range(6):
            self.file(f"memos/n{i}.memo", "x")
        out = self.ready("many files", {**MANY, "command": "conv --please {in} {out}"}, more={"judge": {"problem": "no such switch", "way": "other inputs", "what": "without --please"},
                         "inputs": lambda q: {"inputs": {"command": "conv \"memos/$three.memo\" \"texts/$three.txt\"".replace('"', "'"), "cwd": str(self.root)}}})
        self.assertEqual(out["is"], "done", out)
        self.assertEqual((len(self.texts()), self.asked().count("judge")), (9, 1))
        tried = [t for t in e.trail(self.last.d["root"]) if t["piece"] == "each" and t["step"] == "tick" and t["out"] == "failed"]
        self.assertEqual(len(tried), 3)                                          # after three it was clear that the way is wrong

    def test_texts_by_the_model(self):
        self.file("memos/empty.memo", "")
        out = self.ready("many files", {**MANY, "way": "text", "command": "", "change": "translate it"}, more={"text": lambda q: {"text": "TR " + q.split("-----\n")[1].split("\n-----")[0]}})
        self.assertEqual(out["is"], "partly")
        self.assertEqual(self.texts()["texts/one.txt"], "TR one")
        self.assertIn("empty.memo: there is no text in it", out["text"])

    def test_one_text_for_another(self):
        self.file("a.ini", "port = 8080\nport = 8080\n"), self.file("b.md", "http://localhost:8080 and 8080-B"), self.file("c.md", "nothing")
        out = self.ready("many files", {**MANY, "files": ["*.ini", "*.md"], "way": "replace", "replace": [{"old": "port = 8080", "new": "port = 9090"}, {"old": "localhost:8080", "new": "localhost:9090"}], "to": "", "ending": ""})
        self.assertEqual(out["is"], "done", out)
        self.assertEqual([self.here()[n] for n in ("a.ini", "b.md", "c.md")], ["port = 9090\nport = 9090\n", "http://localhost:9090 and 8080-B", "nothing"])

    def test_nothing_is_written_over(self):
        self.file("texts/one.txt", "his own")
        self.ready("many files", MANY)
        self.assertEqual((self.texts()["texts/one.txt"], self.texts()["texts/one (2).txt"]), ("his own", "ONE"))

    def test_killed_in_the_middle(self):
        """Again from the disk after every save: each file is done once, the end is the same."""
        import json
        from unittest import mock

        class Killed(BaseException):
            pass
        real, saves = e.Job.save, []
        with mock.patch.object(e.Job, "save", lambda job: (saves.append(1), real(job))[1]):
            self.ready("many files", MANY)
        for at in range(1, len(saves), 3):
            (self.top / "job.json").unlink(missing_ok=True)
            for n in self.texts():
                (self.root / n).unlink()
            n = iter(range(1, 9999))

            def save(job, n=n, at=at):
                real(job)
                if next(n) == at:
                    raise Killed()
            with mock.patch.object(e.Job, "save", save):
                try:
                    self.ready("many files", MANY)
                except Killed:
                    pass
            out = self.ready("many files", MANY)
            self.assertEqual((out["is"], sorted(self.texts().values())), ("done", ["$THREE", "ONE", "TWO B"]), f"killed at {at}")
            json.dumps(self.last.d)

    def test_three_hundred(self):
        for i in range(300):
            self.file(f"memos/z{i}.memo", "x " * 300)
        out = self.ready("many files", {**MANY, "way": "text", "command": "", "change": "shorten it"}, more={"text": {"text": "short"}})
        self.assertEqual((out["is"], len(self.texts())), ("done", 303))
        self.assertLess((self.top / "job.json").stat().st_size, 3_000_000)


class Texts(Ready):
    DOC = {"fits": True, "documents": [{"file": "inv.txt", "what": "a friendly invitation", "must": ["saturday 14"], "leave_out": ["money"], "words": 12}], "sources": ["party.txt"], "also": []}

    def test_a_document(self):
        self.file("party.txt", "saturday 14 march, 6 pm. money: 230 euros")
        texts = ["Come on saturday 14 march, bring money", "word " * 40, "Come on saturday 14 march at 6 pm."]
        out = self.ready("write a document", self.DOC, more={"write": lambda q: {"text": texts.pop(0)}})
        self.assertEqual(out["is"], "done", out)
        self.assertEqual(self.here()["inv.txt"].strip(), "Come on saturday 14 march at 6 pm.")
        asked = [q for n, q in self.model.asked if n == "write"]
        self.assertIn("he does not want 'money' in it", asked[1])
        self.assertIn("12 at most", asked[2])

    def test_never_over_a_source(self):
        self.file("party.txt", "x")
        self.ready("write a document", [{**self.DOC, "documents": [{**self.DOC["documents"][0], "file": "party.txt"}]}, self.DOC], more={"write": {"text": "saturday"}})
        self.assertIn("never goes over it", self.model.asked[2][1])

    def test_a_comparison(self):
        self.file("offers/a.txt", "Alpha 10 euros"), self.file("offers/b.txt", "Beta 20 euros")
        texts = ["Alpha is good", "name;price\nAlpha;10\nBeta;20", "Take Alpha."]
        out = self.ready("compare", {"fits": True, "things": ["Alpha", "Beta"], "points": ["price"], "where": "his files", "sources": ["offers/*.txt"], "table": "t.csv", "advice": "", "also": []}, more={"write": lambda q: {"text": texts.pop(0)}})
        self.assertEqual(out["is"], "done", out)
        self.assertEqual(self.here()["t.csv"].strip(), "name;price\nAlpha;10\nBeta;20")
        self.assertTrue(out["text"].startswith("Take Alpha."))

    def test_figures_from_nowhere(self):
        flaw = recipes.flaws(None, "It costs 4711 euros", {}, "it costs 20 euros")
        self.assertIn("4711", flaw)
        self.assertTrue(flaw.startswith("~"))


class Others(Ready):
    def test_install(self):
        self.fakes["find_out"] = lambda a, s: {"is": "done", "text": "winget install zorp9"}
        self.fakes["use_tool"] = lambda a, s: ((self.bin / "zorp9").write_text("#!/bin/sh\n"), (self.bin / "zorp9").chmod(0o755), {"is": "done", "result": "", "tool": "run_command", "inputs": {}})[2]
        out = self.ready("install", {"fits": True, "program": "zorp9", "how": "winget install zorp9", "settings": [], "also": []})
        self.assertEqual(out["is"], "done", out)
        self.assertIn("I need your yes for:\n- step 1: it installs", self.told[0])
        self.assertEqual(len(self.told), 1)

    def test_installed_but_not_there(self):
        self.fakes["find_out"] = self.fakes["use_tool"] = lambda a, s: {"is": "done", "result": "", "text": "x", "tool": "t", "inputs": {}}
        out = self.ready("install", {"fits": True, "program": "zorp9", "how": "", "settings": [], "also": []})
        self.assertEqual(out["is"], "partly")                                    # the model says all is there; the app looked and it is not
        self.assertIn("the command zorp9 is not there yet", out["text"])

    def test_pc_trouble(self):
        self.fakes["find_out"] = lambda a, s: {"is": "done", "text": "the disk is full"}
        self.fakes["use_tool"] = lambda a, s: {"is": "done", "result": "", "tool": "t", "inputs": {}}
        self.fakes["output"] = lambda a, s: {"is": "done", "said": "yes, fast again" if "right again" in a["text"] else "done"}
        out = self.ready("pc trouble", {"fits": True, "cause": "the disk is full", "steps": [{"what": "clean the temp folder", "risk": "no"}, {"what": "You: plug in the other disk", "risk": "no"}], "see": "it starts in a minute"})
        self.assertEqual(out["is"], "done", out)
        self.assertEqual([s["how"] for s in self.rec["steps"]], ["do", "ask", "ask"])
        self.assertNotIn("more", self.asked())

    def test_watch(self):
        self.file("a.txt")
        out = self.ready("watch", {"fits": True, "thing": "every day look whether b.txt is there"}, more={"tool": None})
        self.assertIn(out["is"], e.OUTCOMES)                                     # LATER asks its own question; here nobody answers it
        self.assertIn("clock", self.steps)

    def test_none_fits(self):
        self.fakes["use_tool"] = lambda a, s: {"is": "done", "result": "", "tool": "t", "inputs": {}}
        out = self.ready("sort files", {**SORT, "fits": False}, more={"steps": {"steps": [st("do the other thing")], "unknown": []}})
        self.assertEqual((out["is"], self.rec["recipe"]), ("done", ""))
        out = self.ready("none fits", None, more={"steps": {"steps": [st("do the other thing")], "unknown": []}})
        self.assertNotIn("fill_in", self.asked()[2:])

    def test_also(self):
        self.file("a 2023.txt", "A")
        self.ready("sort files", {**SORT, "also": [{"what": "say how many there are", "how": "output", "seen_by": ""}]}, more={"write": {"text": "One."}})
        self.assertEqual([s["needs"] for s in self.rec["steps"]], [[], [1]])
        self.assertIn("more", self.asked())


class Rubbish(Ready):
    def test_whatever_is_filled_in(self):
        """400 times nonsense in the blanks, with real files: it ends, and no content is ever lost unless a copy of it stays."""
        from tests.test_lang_plan import Rubbish as R
        words = ["", ".", "..", "*", "*.txt", "a 2023.txt", "memos", "memos/*", "/etc", "x.md", "texts", "conv {in} {out}", "cp {in} {out}", "A", "2023", "\\", "a\nb", "nul", "{out}"]
        for seed in range(400):
            r = random.Random(seed)
            names = list(recipes.READY)

            def value(shape, r=r):
                if "enum" in shape:
                    return r.choice(shape["enum"])
                kind = shape.get("type")
                return {k: value(v) for k, v in shape["properties"].items() if r.random() > .05} if kind == "object" else [value(shape["items"]) for _ in range(r.randint(0, 3))] if kind == "array" else r.randint(-1, 40) if kind == "integer" else r.random() > .2 if kind == "boolean" else r.choice(words)

            def ask(q, shape, system="", think=False, tokens=0, r=r, names=names, seed=seed):
                if "what kind of job" in q:
                    return {"kind": "everyday job", "ready": names[seed % 7]}
                if r.random() < .05:
                    raise ValueError("cut")
                return {**value(shape), **({"fits": True} if "fits" in shape.get("properties", {}) else {})} if "properties" in shape and "anyOf" not in shape else R.value(None, r, shape)
            for n in self.here():
                os.unlink(self.root / n)
            for n, t in (("a 2023.txt", "A1"), ("b 2024.txt", "B1"), ("copy of a.txt", "A1"), ("memos/m.memo", "M1")):
                self.file(n, t)
            self.fakes["find_out"] = lambda a, s: {"is": "done", "text": "A 2023"}
            self.fakes["later"] = lambda a, s: {"is": "done", "text": "ok"}
            real = self.box

            def box(real=real, **k):
                b = real(**k)
                b.execute = (lambda ex: lambda name, args: "ok" if name == "run_command" and "work(" not in str(args) and "run_check" not in str(args) else ex(name, args))(b.execute)
                return b
            self.box = box
            (self.top / "job.json").unlink(missing_ok=True)
            out = self.go(ask, "do it", user=lambda q, c, r=r: r.choice(["yes", "yes", "no", "stop", "other name", "x"]))
            self.box = real
            self.assertIn(out["is"], e.OUTCOMES)
            if names[seed % 7] == "sort files" and self.rec.get("recipe") == "sort files" and out["is"] == "done":
                self.assertLessEqual({"A1", "B1", "M1"}, set(self.here().values()), f"seed {seed}")


if __name__ == "__main__":
    unittest.main()
