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

    def test_a_sum_is_no_invention(self):
        from core.lang.pieces.find_out.v1 import not_added_up
        self.assertEqual(not_added_up(["54.45", "42.45", "94.45"], "23,40 + 31,05 = 54,45, less 12,00 = 42,45, not 94,45", {"23.40", "31.05", "12.00"}), ["94.45"])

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

    # ---- the web and this PC in one go (v4)
    V4 = {"find_out": "v4", "look_into": "v2"}
    QUOTE = "The loan period is 14 days for every book"

    def at_once(self, answers, web=None, plan=None, pcs=None, about="web", **args):
        """answers: what the model says to the one question, one after the other."""
        answers = list(answers)

        def model(question, shape, system="", think=False, tokens=0):
            keys = set(shape.get("properties") or {k for f in shape["anyOf"] for k in f["properties"]})
            self.seen.append(question)
            if "proof" in keys:
                return answers.pop(0) if len(answers) > 1 else answers[0]
            if "open" in keys:
                return {"open": [1, 2, 3, 4, 5, 6]}
            return {"way": "look it up", **(plan or {"searches": ["loan period"], "looks": []})}
        self.seen, web = [], web or FakeWeb(HITS, SITE)
        self.j = self.job(model, sources={"web": lambda: web, "pc": lambda: pcs or FakeWeb({}, {})}, path=self.top / f"{random.random()}.json", use=self.V4)
        return e.run(self.j, "find_out", {"question": "how long can i keep a book", "about": about, **args})

    def test_the_web_in_three_questions(self):
        out = self.at_once([{"way": "answer", "answer": "You can keep a book for 14 days [1].", "proof": [{"source": 1, "quote": self.QUOTE}], "searches": [], "looks": []}])
        self.assertEqual(out["is"], "done")
        self.assertIn("14 days [1]", str(out))
        self.assertIn("https://a.com/x", str(out))
        self.assertLessEqual(len(self.seen), 3)

    def test_made_up_quotes_and_figures_go_back(self):
        good = {"way": "answer", "answer": "You can keep a book for 14 days [1].", "proof": [{"source": 1, "quote": self.QUOTE}], "searches": [], "looks": []}
        out = self.at_once([{**good, "proof": [{"source": 1, "quote": "Books may be kept for ever and a day"}]}, {**good, "answer": "You can keep a book for 77 days [1]."}, good])
        self.assertEqual(out["is"], "done")
        self.assertIn("14 days", str(out))
        self.assertTrue(any("77" in q for q in self.seen))

    def test_what_is_missing_is_searched_for(self):
        web = FakeWeb({"loan period": [hit("https://a.com/x")], "book fees": [hit("https://b.com/y")]}, {**SITE, "https://b.com/y": "A book that is late costs twenty cents a day, up to three euro. " * 4})
        more = {"way": "look further", "answer": "", "proof": [], "searches": ["book fees"], "looks": []}
        done = {"way": "answer", "answer": "Fourteen days [1], late it costs twenty cents a day [2].", "proof": [{"source": 2, "quote": "A book that is late costs twenty cents a day"}], "searches": [], "looks": []}
        out = self.at_once([more, done], web)
        self.assertEqual(web.searched, ["loan period", "book fees"])
        self.assertIn("https://b.com/y", str(out))

    def test_it_ends_when_it_always_wants_more(self):
        more = {"way": "look further", "answer": "", "proof": [], "searches": ["loan period"], "looks": []}
        out = self.at_once([more])
        self.assertIn(out["is"], e.OUTCOMES if hasattr(e, "OUTCOMES") else ("done", "part", "not here", "stopped", "failed", "asked", "cannot"))
        self.assertLess(len(self.seen), 60)

    def test_this_pc_and_the_web_together(self):
        pcs = FakeWeb({}, {"memory": "Memory: 3.1 GB of 63.8 GB free"})
        out = self.at_once([{"way": "answer", "answer": "Your PC has 63.8 GB and 3.1 GB are free [1].", "proof": [{"source": 1, "quote": "Memory: 3.1 GB of 63.8 GB free"}], "searches": [], "looks": []}],
                           plan={"searches": ["loan period"], "looks": ["memory"]}, pcs=pcs, about="this computer")
        self.assertEqual(out["is"], "done")
        self.assertIn("63.8", str(out))

    def test_what_needs_no_looking_up(self):
        """12-23: "what do i pay each month for a loan of 9800" was looked for on the web and not found."""
        out = self.at_once([{"fits": True, "why": "", "answer": "x"}], plan={"way": "say it", "answer": "Good morning is Guten Morgen."}, question="what is good morning in german")
        self.assertEqual((out["is"], out["text"], len(self.seen)), ("done", "Good morning is Guten Morgen.", 1))
        code = "rate = 0.042 / 12\nm = 9800 * rate / (1 - (1 + rate) ** -36)\nprint(f'monthly {m:.2f}, total {m * 36:.2f}')"

        def model(question, shape, system="", think=False, tokens=0):
            keys = set(shape.get("properties") or {k for f in shape["anyOf"] for k in f["properties"]})
            return {"fits": True, "why": "", "answer": "You pay 290.21 each month."} if "fits" in keys else {"way": "reckon", "program": code}
        j = self.job(model, box=self.box(), sources={"web": lambda: FakeWeb({}, {}), "pc": lambda: FakeWeb({}, {})}, path=self.top / "r.json", use=self.V4)
        out = e.run(j, "find_out", {"question": "i pay back 9800 with 4.2 percent over 3 years, what a month", "about": "web"})
        self.assertEqual(out["is"], "done")
        self.assertIn("each month", out["text"])

    def test_he_says_it_crashes_then_it_is_tried(self):
        code = "import csv, tempfile, os\nfrom shop.report import total\np = os.path.join(tempfile.mkdtemp(), 'p.csv')\nwith open(p, 'w') as f:\n    f.write('name,price,tax\\npear,1.50,0.10\\n')\nprint('total with a tax column', total(p))"
        said = {"way": "answer", "answer": "Because the tax column can not be read.", "proof": [{"file": "shop/prices.csv", "line": "pear,1.50"}], "program": ""}
        out = self.go(Mind(direct=[said, {"way": "count", "answer": "", "proof": [], "program": code}], fits={"fits": True, "why": "", "answer": "It does not crash: with a tax column it says 1.5."}),
                      question="why does the shop report crash when the price list has a tax column", about="files", use=self.V4)
        self.assertEqual(out["is"], "done", out)
        self.assertIn("does not crash", out["text"])
        from core.lang.pieces.find_out import v1
        self.assertIn("only read", v1.bad_code(self.j_state(), "open('x.csv', 'w').write('a')\nprint(1)\nimport tempfile"))

    def j_state(self):
        return type("S", (), {"job": self.j})()

    def test_advice_is_not_a_shrug(self):
        shrug = {"way": "answer", "answer": "The files don't say. That choice is yours.", "proof": [{"file": "shop/prices.csv", "line": "pear,1.50"}], "program": ""}
        out = self.at_once([shrug, {"way": "elsewhere", "answer": "", "proof": [], "program": ""}, {"way": "answer", "answer": "Keep it as it is, 14 days are enough [2].", "proof": [{"source": 2, "quote": self.QUOTE}]}], about="files", question="should this shop keep prices.csv or switch to a database")
        self.assertIn("Keep it", out["text"])

    def test_it_can_not_copy_a_line(self):
        out = self.at_once([{"way": "answer", "answer": "prices.csv holds the prices, the pear too.", "proof": [{"file": "shop/prices.csv", "line": "the pear is there"}], "program": ""}], about="files", question="where are the prices in the shop")
        self.assertIn("could not find the exact lines", out["text"])
        self.assertIn("shop/prices.csv", out["text"])

    def test_a_long_story_is_read_not_counted(self):
        """12-23: "sum up story.txt": a KeyError, then a program that counted the chapters, and he was told that nothing happens."""
        (self.root / "story.txt").write_text("Chapter 1\n" + "The ship sails on. " * 1300 + "\nMara burns the map.\n")
        answers = [{"way": "count", "answer": "", "proof": [], "program": "print(1)"}, {"way": "answer", "answer": "Nothing much, then Mara burns the map.", "proof": [{"file": "story.txt (part 3)", "line": "the notes say so"}], "program": ""}]

        def model(question, shape, system="", think=False, tokens=0):
            seen.append(question)
            return {"notes": "Mara burns the map." if "burns the map" in question else "nothing"} if "notes" in str(shape) else answers.pop(0)
        seen = []
        out = e.run(self.job(model, path=self.top / "s.json", use=self.V4, box=self.box()), "find_out", {"question": "sum up story.txt for me, what really happens", "about": "files"})
        self.assertEqual(out["is"], "done")
        self.assertIn("burns the map", out["text"])
        self.assertIn("**Sources:** story.txt", out["text"])
        self.assertIn("part 3: Mara burns the map.", seen[-2])

    def test_what_only_he_can_judge(self):
        """12-23: "is there anything in the folder old that i still need" was looked up on the web."""
        out = self.at_once([{"way": "elsewhere", "answer": "", "proof": [], "program": ""}, {"way": "answer", "answer": "Only a price list, two lines; the report uses it.", "proof": [{"file": "shop/prices.csv", "line": "pear,1.50"}], "program": ""}],
                           about="files", question="is there anything in the folder shop that i still need?")
        self.assertEqual((out["is"], len(self.seen)), ("done", 2))
        self.assertIn("last changed 20", self.seen[0])

    def test_the_app_finds_the_proof_itself(self):
        """12-23: a right answer about his disks was thrown away three times because the quotes were missing."""
        from core.lang import together
        pcs = FakeWeb({}, {"disks": "3|  C   NTFS   2656.9 3724.8\n4|  FriendlyName MediaType"})
        out = self.at_once([{"way": "answer", "answer": "Your disk C has 2656.9 GB free of 3724.8, that is 71 percent [1].", "proof": []}], plan={"searches": [], "looks": ["disks"]}, pcs=pcs, about="this computer")
        self.assertEqual((out["is"], len(self.seen)), ("done", 2))
        books = [{"text": "Projects 512.11 GB\nai-agent 140.88 GB"}]
        self.assertEqual(together.reckoned(["512", "141", "653", "777"], "Projects 512.11 and ai-agent 140.88, together 653, not 777", books), ["777"])
        self.assertEqual(together.reckoned(["2654", "3724", "71"], "2654 GB free of 3724 GB (about 71 percent)", [{"text": "C NTFS 2654.6 3724.8"}]), [])
        self.assertEqual(together.reckoned(["19.69"], "together 19.69 GB: temp 3.43, Windows 0.00, Downloads 15.52, bin 0.74", [{"text": "3.43 0.00 15.52 0.74"}]), [])

    def test_without_proof_he_is_told(self):
        out = self.at_once([{"way": "answer", "answer": "Books can be borrowed quite long, ask there.", "proof": []}])
        self.assertIn("could not find the exact lines", out["text"])
        self.assertLess(len(self.seen), 7)

    def test_his_files_and_the_web(self):
        """What the files alone can not answer: they stay in front of it next to the pages."""
        out = self.at_once([{"way": "elsewhere", "answer": "", "proof": [], "program": ""}, {"way": "answer", "answer": "The pear is 1.50 with you [1], the loan is 14 days [2].", "proof": [{"source": 1, "quote": "pear,1.50"}, {"source": 2, "quote": self.QUOTE}], "searches": [], "looks": []}],
                           about="files", question="is the pear in prices.csv too dear")
        self.assertEqual(out["is"], "done")
        self.assertIn("his file", out["text"])
        self.assertIn("https://a.com/x", out["text"])

    def test_look_into_in_one_go(self):
        self.at_once([{"way": "answer", "answer": "You can keep a book for 14 days [1].", "proof": [{"source": 1, "quote": self.QUOTE}], "searches": [], "looks": []}])
        model = self.j.asker
        self.j = self.job(model, sources={"web": lambda: FakeWeb(HITS, SITE)}, path=self.top / "li.json", use={"look_into": "v2"})
        out = e.run(self.j, "look_into", {"question": "how long can i keep a book", "places": ["web"]})
        self.assertEqual(out["is"], "done")
        self.assertEqual([f["id"] for f in self.j.tray["facts"]], out["facts"])
        self.assertIn("14 days", self.j.tray["facts"][-1]["text"])
        self.j = self.job(model, sources={"web": lambda: FakeWeb({}, {})}, path=self.top / "l2.json", use={"look_into": "v2"})
        self.assertEqual(e.run(self.j, "look_into", {"question": "how long can i keep a book", "places": ["web"]})["is"], "need")

    def test_no_net_no_crash(self):
        out = self.at_once([{"way": "answer", "answer": "x" * 30, "proof": [], "searches": [], "looks": []}], FakeWeb({}, {}))
        self.assertNotEqual(out["is"], "done")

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
            job = self.job(model, use=[None, self.V4][seed % 2], sources={"web": lambda r=r: FakeWeb(chaos=r), "pc": lambda r=r: FakeWeb(chaos=r)}, user=lambda q, c, r=r: r.choice([*c, "hm"]), path=None if seed % 3 else self.top / f"{seed}.json", box=tools.Box(lambda n, a, r=r: r.choice(["ok", "", "x" * 9000])))
            out = e.run(job, r.choice(["find_out", "choose"]), {"question": "which is best", "thing": "x", "about": r.choice(["web", "files", "this computer"]), "matters": r.random() < .5})
            self.assertIn(out["is"], e.OUTCOMES, seed)
            self.assertTrue(out.get("text") or out.get("decision") or out.get("why") or out.get("what"), seed)


if __name__ == "__main__":
    unittest.main()
