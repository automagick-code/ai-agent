"""FIND OUT and its pieces (look into, choose, tell): every way on, with a made-up web and a model that says what the test wants."""
import os
import random
import tempfile
import unittest
from pathlib import Path

from core.lang import engine as e
from core.lang import pc, tools
from tests.test_lang import World, rubbish
from tests.test_loops import PAGE, FakeWeb, hit


class Mind:
    """Answers by the form it is asked for; what the test does not say gets a sensible answer."""

    def __init__(self, **told):
        self.told, self.asked = told, []

    KINDS = [("fits", "fits answer"), ("direct", "way answer"), ("mend", "old text"), ("find_kind", "questions own"), ("questions", "questions"), ("judge", "answered"), ("words", "searches"), ("premise", "so believed"), ("counts", "points unclear"), ("options", "options"), ("cells", "cells"), ("pick", "best second"),
             ("rules", "broken which"), ("code", "code"), ("write", "points")]

    def __call__(self, question, shape, system="", think=False, tokens=0):
        keys = set(shape.get("properties") or {k for f in shape["anyOf"] for k in f["properties"]})
        kind = "pages" if keys == {"open"} else "facts" if keys == {"facts"} else next(k for k, w in self.KINDS if set(w.split()) <= keys)
        self.asked.append((kind, question))
        told = self.told.get(kind)
        if callable(told):
            return told(question)
        if isinstance(told, list):
            return told.pop(0) if len(told) > 1 else told[0]
        if told is not None:
            return told
        proof = {"line": 1} if "- line:" in question else {"quote": "The loan period is 14 days for every book"}
        first = next((int(l.split(".")[0]) for l in question.splitlines() if l[:1].isdigit() and "." in l[:4]), 1)
        return {"find_kind": {"kind": "fact", "choose": "", "options": [], "questions": ["How long is the loan period?"], "own": []}, "questions": {"questions": [{"question": "How long is the loan period?", "searches": ["loan period"]}]},
                "pages": {"open": [1, 2]}, "facts": {"facts": [{"question": 1, "fact": "The loan period is 14 days.", **proof}]}, "judge": {"why": "", "answered": "yes", "missing": "", "searches": []}, "words": {"searches": ["loan rules"]},
                "premise": {"so": "yes", "believed": "", "facts": [], "is": ""}, "counts": {"points": [{"name": "price", "must": False, "said": False}], "unclear": ""}, "options": {"options": [{"name": "Ann", "facts": [first]}, {"name": "Bob", "facts": [first]}]},
                "cells": {"cells": [{"option": o, "point": 1, "says": "cheap", "fits": "yes", "facts": [first]} for o in (1, 2)]}, "pick": {"best": 1, "second": 2, "why": "it is cheap", "against": "old", "change": "more money"}, "rules": {"broken": False, "which": ""},
                "fits": {"fits": True, "why": "", "answer": "It is so."}, "write": {"points": [{"text": "You can keep a book for 14 days.", "facts": [first]}]}, "code": {"code": "print('3 lines')"}}[kind]


SITE = {"https://a.com/x": PAGE}
HITS = {"loan period": [hit("https://a.com/x")]}


class FindOut(World):
    def go(self, mind=None, web=None, piece="find_out", user=None, use=None, **args):
        self.mind = mind or Mind()
        web = web or FakeWeb(HITS, SITE)
        self.j = self.job(self.mind, sources={"web": lambda: web}, user=user, path=self.top / f"{random.random()}.json", use=use)
        return e.run(self.j, piece, {"question": "how long can i keep a book", "about": "web", **args} if piece == "find_out" else args)

    def kinds(self):
        return [k for k, _q in self.mind.asked]

    def test_a_small_folder_is_one_question(self):
        yes = {"way": "answer", "answer": "The pear costs 1.50.", "proof": [{"file": "shop/prices.csv", "line": "pear,1.50"}]}
        made_up = {**yes, "proof": [{"file": "shop/prices.csv", "line": "pear,9.99"}]}
        out = self.go(Mind(direct=[made_up, yes, yes]), question="what does a pear cost in the shop", about="this computer", use={"find_out": "v2"})
        self.assertEqual((out["is"], self.kinds()), ("done", ["direct", "direct"]))
        self.assertIn("shop/prices.csv:3", out["text"])
        out = self.go(Mind(direct={"way": "count", "answer": "", "proof": [], "program": "print(3 + 'x')"}, mend={"old": "'x'", "text": "0.5"}), question="what do all things in the shop cost together", about="files", use={"find_out": "v2"})
        self.assertEqual((out["is"], self.kinds()[:2]), ("done", ["direct", "mend"]))
        self.assertIn("TypeError", self.mind.asked[1][1])
        self.assertEqual(self.kinds()[2:], ["fits"])

    def test_it_ran_but_it_is_wrong(self):
        fits = [{"fits": False, "why": "pear,1.50 is there and was not counted", "answer": ""}, {"fits": True, "why": "", "answer": "All together 9.99."}, {"fits": True, "why": "", "answer": "All together 3.50."}]
        out = self.go(Mind(direct={"way": "count", "answer": "", "proof": [], "program": "print('total', 0)"}, mend={"old": "0", "text": "3.5"}, fits=fits), question="what do all things in the shop cost together", about="files", use={"find_out": "v3"})
        self.assertEqual((out["is"], self.kinds()), ("done", ["direct", "fits", "mend", "fits", "fits"]))
        self.assertIn("was not counted", self.mind.asked[2][1])
        self.assertIn("3.50", out["text"])

    def test_a_look_into_data_files(self):
        import sqlite3
        import zipfile
        from core.lang import peek
        db = sqlite3.connect(self.root / "shop.db")
        db.execute("create table customers (id integer, city text)")
        db.execute("insert into customers values (1, 'Berlin')")
        db.commit()
        db.close()
        self.assertIn("table customers (1 rows): id INTEGER, city TEXT\n  1 | Berlin", peek.text(self.root / "shop.db"))
        with zipfile.ZipFile(self.root / "x.xlsx", "w") as z:
            z.writestr("xl/workbook.xml", '<workbook><sheets><sheet name="Money"/></sheets></workbook>')
            z.writestr("xl/sharedStrings.xml", "<sst><si><t>rent</t></si></sst>")
            z.writestr("xl/worksheets/sheet1.xml", '<worksheet><sheetData><row><c t="s"><v>0</v></c><c><v>850</v></c></row></sheetData></worksheet>')
        self.assertIn("sheet Money (1 rows):\n  rent | 850", peek.text(self.root / "x.xlsx"))
        (self.root / "u.txt").write_bytes("groß".encode("utf-16"))
        self.assertIn("groß", peek.text(self.root / "u.txt"))
        (self.root / "bad.db").write_bytes(b"\0\1nothing")
        self.assertEqual(peek.text(self.root / "bad.db"), "")
        self.go(Mind(direct={"way": "count", "answer": "", "proof": [], "program": ""}, find_kind={"kind": "sum", "choose": "", "options": [], "questions": ["how many customers"], "own": []}), question="how many customers are in shop.db", about="web", use={"find_out": "v3"})
        self.assertIn("table customers", next(q for k, q in self.mind.asked if k == "code"))

    def test_a_big_folder(self):
        for n in range(60):
            (self.root / f"part{n}.py").write_text(f"def thing{n}():\n    return 'nothing much {n}'\n" * 20)
        (self.root / "rules.py").write_text("x = 1\n" * 900 + "LOAN_DAYS = 14  # how long a book may stay\n" + "y = 2\n" * 900)
        look = {"way": "look further", "answer": "", "proof": [], "open": [], "words": ["LOAN_DAYS"]}
        yes = {"way": "answer", "answer": "14 days.", "proof": [{"file": "rules.py", "line": "901| LOAN_DAYS = 14  # how long a book may stay"}], "open": [], "words": []}
        out = self.go(Mind(direct=[look, yes, yes]), question="how long can i keep it", about="files", use={"find_out": "v3"})
        self.assertEqual((out["is"], self.kinds()), ("done", ["direct", "direct"]))
        self.assertIn("rules.py:901", out["text"])
        self.assertIn("901| LOAN_DAYS", self.mind.asked[1][1])

    def test_an_answer(self):
        out = self.go()
        self.assertEqual(out["is"], "done")
        self.assertIn("14 days", out["text"])
        self.assertIn("https://a.com/x", out["text"])
        self.assertNotIn("counts", self.kinds())      # nothing was chosen

    def test_advice_is_the_same_with_a_choice(self):
        out = self.go(Mind(find_kind={"kind": "should I", "choose": "Ann or Bob", "options": ["Ann", "Bob"], "questions": ["How long is the loan period?"], "own": []}))
        self.assertEqual(out["is"], "done")
        self.assertIn("Ann", out["text"])
        self.assertEqual(self.kinds().count("pick"), 2)
        self.assertEqual(self.j.tray["decisions"][0]["second"], "Bob")

    def test_nothing_found_says_where_it_looked(self):
        out = self.go(web=FakeWeb({}, {}))
        self.assertEqual(out["is"], "impossible")
        self.assertIn("I searched for: loan period", out["text"])

    def test_it_rests_on_something_false(self):
        no = {"so": "no", "believed": "books cost money", "facts": [1], "is": "books are free"}
        self.assertEqual(self.go(Mind(premise=no))["is"], "done")            # a plain question claims nothing, so it is not even asked
        out = self.go(Mind(premise=no, find_kind={"kind": "fact", "choose": "", "options": [], "questions": ["What does a book cost?"], "own": [], "claims": "books cost money"}))
        self.assertEqual((out["is"], out["so"]), ("other", "books are free"))
        self.assertIn("That is not so", [q for k, q in self.mind.asked if k == "write"][0])

    def test_the_own_pc_first(self):
        self.go(Mind(find_kind={"kind": "fact", "choose": "", "options": [], "questions": ["Is it enough?"], "own": [{"what": "Which card is in it?", "where": "this computer"}]}))
        looks = [t["note"] for t in e.trail(self.j.d["root"]) if t["step"] == "place" and t["out"] == "look"]
        self.assertEqual(looks, ["on this PC", "on the web"])

    def test_files_then_a_file(self):
        (self.root / "notes.txt").write_text(PAGE + " loan period\n")
        out = self.go(about="files", file="ANSWER.md")
        self.assertEqual(out["is"], "done")
        self.assertIn("14 days", (self.root / "ANSWER.md").read_text())
        self.assertIn("notes.txt", " ".join(f["at"] for f in self.j.tray["facts"]))

    def test_counting_is_done_by_a_program(self):
        wild = {"code": "import os; os.remove('notes.txt'); print(1)"}
        good = {"code": "print('there are', len(open('notes.txt').read().split()), 'words')"}
        out = self.go(Mind(find_kind={"kind": "sum", "choose": "", "options": [], "questions": ["How many words?"], "own": []}, code=[{"code": "print(1/0)"}, wild, good], write=lambda q: {"points": [{"text": "There are 5 words.", "facts": [1]}]}), about="files")
        self.assertIn("5 words", out["text"])
        self.assertTrue((self.root / "notes.txt").exists())
        self.assertIn("may only read", " ".join(q for k, q in self.mind.asked if k == "code"))

    def test_his_rules_are_checked(self):
        self.mind = Mind(rules={"broken": True, "which": "it is in English, he wants German"})
        self.j = self.job(self.mind, sources={"web": lambda: FakeWeb(HITS, SITE)})
        self.j.d["rules"] = ["answer in German"]
        e.run(self.j, "find_out", {"question": "how long can i keep a book", "about": "web"})
        self.assertIn("Last time this was wrong: it is in English", [q for k, q in self.mind.asked if k == "write"][-1])

    # ---- choose
    def choose(self, mind=None, user=None, facts=2, **args):
        self.mind = mind or Mind()
        self.j = self.job(self.mind, sources={"web": lambda: FakeWeb(HITS, SITE)}, user=user, path=self.top / f"{random.random()}.json")
        self.j.tray["facts"] += [{"id": n, "question": "", "text": f"fact {n}", "quote": "q", "at": "https://a.com/x", "title": "", "date": ""} for n in range(1, facts + 1)]
        return e.run(self.j, "choose", {"thing": "a helper", "wish": "a cheap helper", **args})

    MUST = {"points": [{"name": "price", "must": True, "said": True}], "unclear": ""}

    def test_another_order_another_pick_is_a_tie(self):
        out = self.choose(Mind(pick=[{"best": 1, "second": 2, "why": "a", "against": "", "change": ""}, {"best": 1, "second": 2, "why": "b", "against": "", "change": ""}]))
        self.assertTrue(out["decision"]["tie"])
        self.assertEqual((out["decision"]["pick"], out["decision"]["second"]), ("Ann", "Bob"))

    def test_too_few_options_are_looked_up_once(self):
        out = self.choose(Mind(options={"options": [{"name": "Ann", "facts": [1]}]}))
        self.assertEqual((out["result"], self.kinds().count("options")), ("Ann", 2))
        self.assertIn("only one", out["decision"]["why"])
        self.assertEqual(self.choose(Mind(options={"options": []}))["is"], "need")

    def test_a_gap_that_matters_is_looked_up_and_only_twice(self):
        out = self.choose(Mind(counts=self.MUST, cells={"cells": []}))
        self.assertEqual(out["is"], "done")
        self.assertEqual(sum(1 for t in self.j.d["root"]["trace"] if t["step"] == "gap"), 2)

    def test_none_fits(self):
        bad = {"cells": [{"option": o, "point": 1, "says": "900", "fits": "no", "facts": [1]} for o in (1, 2)]}
        out = self.choose(Mind(counts=self.MUST, cells=bad))
        self.assertIn("None of them meets \"price\"", out["decision"]["no_fit"])
        self.assertEqual(self.choose(Mind(counts=self.MUST, cells=bad), matters=True)["is"], "waiting")
        self.assertEqual(self.choose(Mind(counts=self.MUST, cells=bad), matters=True, user=lambda q, c: "stop")["is"], "impossible")
        self.assertEqual(self.choose(Mind(counts=self.MUST, cells=[bad, Mind()("cells", {"properties": {"cells": 1}})]), matters=True, user=lambda q, c: c[0])["is"], "done")

    def test_when_it_matters_he_decides(self):
        self.assertEqual(self.choose(matters=True)["is"], "waiting")
        self.assertEqual(self.choose(matters=True, user=lambda q, c: "Bob please")["result"], "Bob")
        self.assertEqual(self.choose(matters=True, user=lambda q, c: "yes")["result"], "Ann")
        self.assertTrue(self.choose(matters=True, user=lambda q, c: "none of them")["said_no"])

    def test_the_second_one_when_the_first_failed(self):
        self.choose()
        asked = len(self.mind.asked)
        job = self.job(self.mind, path=self.top / "again.json")
        job.d["tray"] = self.j.tray
        self.assertEqual(e.run(job, "choose", {"thing": "a helper", "failed": ["Ann"]})["result"], "Bob")
        self.assertEqual(len(self.mind.asked), asked)

    # ---- tell
    def test_what_was_done_is_told_by_the_app(self):
        self.j = self.job(Mind())
        self.j.tray["did"] += [{"what": "wrote a.txt", "ok": True, "proof": "it is there"}, {"what": "send it", "ok": False, "why": "you said no"}]
        text = e.run(self.j, "tell", {"kind": "report", "open": ["the date"]})["text"]
        for want in ("Partly done.", "wrote a.txt\n  Checked: it is there", "send it: you said no", "the date"):
            self.assertIn(want, text)

    # ---- the pc
    def test_the_looks_only_read(self):
        from core import kinds
        for name, row in pc.LOOKS.items():
            acts, touched = kinds.look(row[2], Path("."))
            self.assertFalse(set(acts) - {"scripts"}, f"{name}: {acts}")
            self.assertFalse([t for t in touched if t[1] != "read"], name)

    def test_look_at_the_pc(self):
        out = self.go(Mind(facts=lambda q: {"facts": [{"question": 1, "fact": "The disk Filesystem is listed", "line": 1}]}), about="this computer")
        self.assertIn(out["is"], ("done", "partly"))
        self.assertTrue(all(f["place"] == "pc" for f in self.j.tray["facts"]))

    # ---- rubbish
    def test_rubbish(self):
        for seed in range(150):
            r = random.Random(seed)

            def model(q, shape, system="", think=False, tokens=0, r=r):
                if r.random() < .15:
                    raise ValueError("cut")
                return rubbish(shape, r)
            job = self.job(model, sources={"web": lambda r=r: FakeWeb(chaos=r), "pc": lambda r=r: FakeWeb(chaos=r)}, user=lambda q, c, r=r: r.choice([*c, "hm"]), path=None if seed % 3 else self.top / f"{seed}.json", box=tools.Box(lambda n, a, r=r: r.choice(["ok", "", "x" * 9000])))
            out = e.run(job, r.choice(["find_out", "choose"]), {"question": "which is best", "thing": "x", "about": r.choice(["web", "files", "this computer"]), "matters": r.random() < .5})
            self.assertIn(out["is"], e.OUTCOMES, seed)
            self.assertTrue(out.get("text") or out.get("decision") or out.get("why") or out.get("what"), seed)


if __name__ == "__main__":
    unittest.main()
