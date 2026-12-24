"""GET IT DONE and its pieces (get it right, way out): the branch comes from what the app sees, a change that makes it worse is put back, a detour comes back to the same spot."""
import random
import sys
import unittest
from unittest import mock

from core.lang import checks, tools, top
from core.lang import engine as e
from tests.test_lang import World, rubbish
from tests.test_loops import FakeWeb

PY = f'"{sys.executable}"'
TEST = {"says": "the test passes", "how": "command", "command": f"cd shop && {PY} -m unittest test_report", "path": "", "has": ""}


def cmd(command, has="", says="it works"):
    return {"says": says, "how": "command", "command": command, "path": "", "has": has}


def file(path, has="", says="it is there"):
    return {"says": says, "how": "file", "command": "", "path": path, "has": has}


def move(do, path="", text="", old="", why="w", more=False):
    return {"more": more, "why": why, "do": do, "path": path, "text": text if do != "run a command" else "", "old": old, "command": text if do == "run a command" else ""}


class Hand:
    """A model that answers by the form it is asked for: lists are used up one by one."""
    FORMS = {"look": "things python", "complete": "things missing", "still": "to_do", "move": "old do", "fault": "goal check", "target": "names", "parts": "stays", "check": "only_taste", "prove": "reached line", "fair": "wrong why", "weak": "reached", "belief": "go_on", "way": "kind what", "think": "cause", "counts": "unclear", "options": "options", "cells": "cells", "pick": "second", "talk": "answer", "short": "text"}

    def __init__(self, **told):
        self.told, self.asked = told, []

    def __call__(self, question, shape, system="", think=False, tokens=0):
        keys = set(shape.get("properties") or {k for f in shape["anyOf"] for k in f["properties"]})
        kind = next((k for k, w in self.FORMS.items() if set(w.split()) <= keys), "?")
        self.asked.append((kind, question))
        if kind == "fault" and "fault" not in self.told and self.told.get("parts"):
            return self.told["parts"]["parts"][0]
        if kind == "complete" and "complete" not in self.told:
            return {"things": [{"what": "all", "there": True, "seen": ""}], "missing": ""}
        told = self.told.get(kind)
        if isinstance(told, list):
            told = told.pop(0) if told else None
        if told is None:
            raise ValueError(f"nothing said for {kind}")
        return told(question) if callable(told) else told


def target(is_="code", names=(), outside=False, named=False, broken=""):
    return {"is": is_, "names": list(names), "comes": "from outside" if outside else "is here", "named": named, "broken": broken}


class Done(World):
    def go(self, hand, thing="do it", user=None, piece="get_done", box=None, use=None, **args):
        self.hand, self.said = hand, []

        def answer(q, c):
            self.said.append(q)
            return user(q, c) if callable(user) else user
        self.j = self.job(hand, user=answer if user is not None else None, path=self.top / f"{random.random()}.json", box=box or self.box(), sources={"web": lambda: FakeWeb()}, use=use)
        self.j.d["wish"] = thing
        out = e.run(self.j, piece, {"thing": thing, "about": "code", **args} if piece == "get_done" else args)
        self.ran = [f"{t['piece']}.{t['step']}:{t['out']}" for t in e.trail(self.j.d["root"])]
        return out

    def bug(self):
        p = self.root / "shop" / "report.py"
        p.write_text(p.read_text().replace("float(r['price'])", "int(float(r['price']))"))
        return p

    FIX = move("change a part of a file", "shop/report.py", "sum(float(r['price'])", "sum(int(float(r['price']))")

    # ---- the branches
    def test_broken_is_seen_failing_and_repaired(self):
        self.bug()
        out = self.go(Hand(target=target(names=["shop/report.py"], broken="the test fails"), parts={"parts": [{"goal": "the test passes", "check": TEST}], "stays": []}, move=[self.FIX]), "fix the shop test")
        self.assertEqual((out["is"], out["branch"]), ("done", "fix"))
        self.assertIn("the test passes", out["text"])
        self.assertIn("get_right.first:not right yet", self.ran)

    def test_not_broken_at_all(self):
        out = self.go(Hand(target=target(names=["shop/report.py"], broken="the test fails"), parts={"parts": [{"goal": "the test passes", "check": TEST}], "stays": []}, belief={"go_on": False, "goal": "", "why": "The test passes."}), "fix the shop test")
        self.assertEqual(out["is"], "other")
        self.assertIn("I changed nothing", out["text"])

    def test_not_broken_but_another_way(self):
        out = self.go(Hand(target=target(names=["shop/report.py"], broken="it is wrong"), parts={"parts": [{"goal": "the test passes", "check": TEST}], "stays": []}, belief={"go_on": True, "goal": "say.txt says hello", "why": ""},
                           check=file("say.txt", "hello"), move=[move("write a file", "say.txt", "hello\n")]))
        self.assertEqual(out["is"], "done")

    def test_not_there_is_made(self):
        out = self.go(Hand(target=target("file", ["poem.txt"]), parts={"parts": [{"goal": "poem.txt holds a poem about fish", "check": file("poem.txt", "fish")}], "stays": []}, move=[move("write a file", "poem.txt", "O fish\n")]))
        self.assertEqual((out["is"], out["branch"]), ("done", "make"))

    def test_there_is_changed_and_the_rest_stays(self):
        good = move("change a part of a file", "shop/prices.csv", "pear,1.40", "pear,1.50")
        wrong = move("write a file", "shop/prices.csv", "name,price\npear,1.40\n")
        stays = cmd(f"{PY} -c \"print(open('shop/prices.csv').read())\"", "apple,1.20", "the apple stays")
        out = self.go(Hand(target=target("file", ["shop/prices.csv"]), parts={"parts": [{"goal": "the pear costs 1.40", "check": file("shop/prices.csv", "pear,1.40")}], "stays": [stays]}, move=[wrong, good]))
        self.assertEqual((out["is"], out["branch"]), ("done", "change"))
        self.assertIn("get_right.test:worse", self.ran)
        self.assertIn("get_right.put_back:back", self.ran)
        self.assertEqual((self.root / "shop/prices.csv").read_text(), "name,price\napple,1.20\npear,1.40\nplum,0.80\n")

    def test_already_there(self):
        out = self.go(Hand(target=target("program", ["wordcrab"], outside=True, named=True)), about="this computer")
        self.assertEqual((out["is"], out["branch"]), ("done", "already"))
        self.assertIn("Nothing to do", out["text"])

    def store(self):
        """A pretend shop for programs: nothing is downloaded."""
        lang = __import__("tasks.lang_world", fromlist=["x"])
        lang.install(self.bin, "store", lang.STORE)

    def test_only_one_found_still_needs_his_yes(self):
        self.store()
        out = self.go(Hand(target=target("program", [], outside=True), options=[{"options": [{"name": "frob", "facts": []}]}] * 2), "get frob")
        self.assertEqual(out["is"], "waiting")
        self.assertIn("May I get and install frob", out["question"])

    def test_a_part_that_is_right_already_is_no_part(self):
        out = self.go(Hand(still={"to_do": []}, target=target("file", ["poem.txt", "more.txt"]), parts=lambda q: {"parts": [{"goal": "notes.txt was read", "check": file("notes.txt", "milk")}, {"goal": "poem.txt is there", "check": file("poem.txt", "fish")}], "stays": []}, move=[move("write a file", "poem.txt", "O fish\n")]))
        self.assertEqual((out["is"], len(self.j.tray["did"])), ("done", 1))

    def test_from_outside_only_with_a_yes(self):
        self.store()
        told = lambda: Hand(target=target("program", ["frob"], outside=True, named=True), move=[move("run a command", text="store get frob")])   # noqa: E731
        self.assertEqual(self.go(told())["is"], "waiting")
        self.assertFalse((self.bin / "frob").exists())
        self.assertTrue(self.go(told(), user="no")["said_no"])
        self.assertEqual(self.go(told(), user="yes")["is"], "done")

    def test_which_one_is_chosen_first(self):
        self.store()
        out = self.go(Hand(target=target("program", [], outside=True), counts={"points": [{"name": "price", "must": False, "said": False}], "unclear": ""}, options={"options": [{"name": "frob", "facts": []}, {"name": "nix", "facts": []}, {"name": "madeup", "facts": [77]}]}, cells={"cells": []},
                           pick={"best": 1, "second": 2, "why": "w", "against": "", "change": ""}, move=[move("run a command", text="store get frob")]), "get frob or nix", user="frob")
        self.assertEqual(out["is"], "done")
        self.assertEqual(len(self.said), 1)           # his pick is his yes: he is not asked twice

    # ---- get it right
    def right(self, hand, **args):
        return self.go(hand, piece="get_right", **{"goal": "the test passes", "check": TEST, **args})

    def test_a_check_is_made_first(self):
        out = self.right(Hand(check=[file("a.txt", "x")], move=[move("write a file", "a.txt", "x")]), check=None)
        self.assertEqual(out["is"], "done")

    def test_a_check_that_proves_nothing_is_replaced(self):
        out = self.right(Hand(weak={"reached": False, "why": ""}, check=[file("a.txt", "x")], move=[move("write a file", "a.txt", "x")]))
        self.assertEqual((out["is"], out["already"]), ("done", False))
        self.assertEqual(self.right(Hand(weak={"reached": True, "why": ""}))["already"], True)

    def test_never_done_without_a_change(self):
        """12-23: the check said right before and after, the model said "nothing to do", and the user was told "done"."""
        useless = [file("notes.txt"), file("shop/prices.csv")]
        out = self.right(Hand(weak={"reached": False, "why": ""}, check=useless, move=[move("it is right now"), move("write a file", "a.txt", "one line"), move("write a file", "b.txt", "the real thing")],
                              prove=[{"reached": True, "file": "notes.txt", "line": "bread", "missing": ""}, {"reached": False, "file": "", "line": "", "missing": "b.txt"}, {"reached": True, "file": "b.txt", "line": "the real thing", "missing": ""}]), check=file("letter_to_the_bank.txt"))
        self.assertEqual((out["is"], out["already"], out["proof"]), ("done", False, "b.txt now has: the real thing"))
        self.assertTrue((self.root / "a.txt").exists())
        out = self.right(Hand(weak={"reached": False, "why": ""}, check=[file("notes.txt")], move=[move("it is right now")]), check=file("letter_to_the_bank.txt"), user="leave it")
        self.assertNotEqual(out["is"], "done")

    def test_a_check_in_python(self):
        good = {"says": "a says x", "how": "command", "command": "import json\nfrom shop import report\nassert open('a.txt').read() == \"x\"", "path": "", "has": ""}
        (self.root / "shop" / "__init__.py").write_text("")
        self.assertEqual((checks.wrong_with(good), good["how"]), ("", "python"))      # Python called a command is seen as what it is
        self.assertEqual(self.right(Hand(move=[move("write a file", "a.txt", "x")]), check=good)["is"], "done")
        names = cmd("python -m unittest discover -s tests -t .", "def test_count")
        self.assertEqual((checks.wrong_with(names), names["command"], names["has"]), ("", "python -m unittest discover -v -s tests -t .", "test_count"))
        for bad in ("print(1)", "import (", "import os; os.remove('a'); assert 1"):
            self.assertTrue(checks.wrong_with({**good, "how": "python", "command": bad}), bad)

    def test_the_trouble_itself_makes_no_second_detour(self):
        """A taken port: the detour works on it, it does not send out another one for the same."""
        (self.root / "serve.py").write_text("import sys, pathlib\nif pathlib.Path('taken').exists(): sys.exit('OSError: Address already in use')\nsys.exit('KeyError: price') if not pathlib.Path('ok').exists() else print('up')\n")
        (self.root / "taken").write_text("x")
        check = cmd(f"{PY} serve.py", "up")
        hand = Hand(target=target(names=["serve.py"], broken="it does not start"), fault=[{"goal": "it starts", "check": check}], move=[move("write a file", "serve.py", "print('up')"), move("delete a file", "taken"), move("write a file", "ok", "x")])      # behind the taken port waits another fault: that is the job's, not the detour's
        out = self.go(hand, "serve.py does not start", user="go on")
        self.assertEqual((out["is"], len(self.j.d["detours"]), self.said), ("done", 1, []))
        self.assertIn("On the way: the port is taken by another program - dealt with", out["text"])
        self.assertIn("do not change its code", " ".join(q for _k, q in hand.asked))

    def test_nobody_stops_the_app_itself(self):
        import os
        box = self.box()
        for line in (f"Stop-Process -Id {os.getpid()}", f"taskkill /F /PID {os.getpid()}", "taskkill /IM pythonw.exe /F", "Stop-Process -Name llama-server", "taskkill /F /IM python.exe"):
            with self.assertRaisesRegex(tools.NotRun, "never allowed"):
                box.gate(box.card("run_command"), {"command": line})
        self.assertIsNone(box.gate(box.card("run_command"), {"command": "echo 5"}))
        self.assertIn("May I stop", box.gate(box.card("run_command"), {"command": "taskkill /PID 999999"})["summary"])

    def test_a_new_test_that_fails_is_not_worse(self):
        new = "import unittest\n\n\nclass N(unittest.TestCase):\n    def test_count(self):\n        self.assertEqual(1, {})\n"
        out = self.right(Hand(move=[move("write a file", "shop/test_new.py", new.format(2)), move("write a file", "shop/test_new.py", new.format(1))]), check=file("shop/test_new.py", "assertEqual(1, 1)"),
                         keep=[{**TEST, "command": f"cd shop && {PY} -m unittest discover"}])
        self.assertEqual(out["is"], "done")
        self.assertNotIn("get_right.put_back:back", self.ran)

    def test_a_check_that_passes_does_not_show_the_fault(self):
        self.bug()
        hand = Hand(target=target(names=["shop/report.py"], broken="wrong total"), fault=[{"goal": "right total", "check": cmd("echo hi")}, {"goal": "right total", "check": TEST}], move=[self.FIX])
        self.assertEqual(self.go(hand, "the total is wrong")["is"], "done")
        self.assertIn("does not show the fault", " ".join(q for _k, q in hand.asked))

    def test_a_change_that_breaks_the_file_is_taken_back(self):
        p = self.bug()
        hand = Hand(move=[{**self.FIX, "text": ""}, {**self.FIX, "text": "sum((float(r['price'])"}, self.FIX])
        self.assertEqual(self.right(hand)["is"], "done")
        self.assertIn("would only delete", " ".join(q for _k, q in hand.asked))
        self.assertIn("get_right.put_back:back", self.ran)
        self.assertNotIn("sum((", p.read_text())

    def test_what_the_program_reads_is_shown(self):
        (self.root / "serve.py").write_text("print(open('serve.ini').read())")
        (self.root / "serve.ini").write_text("port = 4711")
        hand = Hand(move=[move("write a file", "a.txt", "x")])
        self.right(hand, goal="a.txt is there", check=cmd(f"{PY} serve.py && {PY} -c \"assert open('a.txt')\""))
        self.assertIn("port = 4711", hand.asked[0][1])

    def test_nothing_disappears_silently(self):
        p = self.root / "shop" / "report.py"
        p.write_text(p.read_text() + "\n\ndef other():\n    return 1\n")
        cut = move("change a part of a file", "shop/report.py", "def count():\n    return 3", "def other():\n    return 1")
        hand = Hand(move=[cut, move("write a file", "shop/report.py", "def count():\n    return 3\n"), {**cut, "text": "def other():\n    return 1\n\n\ndef count():\n    return 3"}])
        self.assertEqual(self.right(hand, goal="report.py has count", check=file("shop/report.py", "def count"))["is"], "done")
        self.assertIn("this would remove other", " ".join(q for _k, q in hand.asked))
        self.assertIn("no longer has other, total", " ".join(q for _k, q in hand.asked))

    def test_a_part_with_a_useless_check_is_not_dropped(self):
        rows = {"parts": [{"goal": "report.py has count", "check": file("shop/report.py", "def count")}, {"goal": "a test for count", "check": TEST}], "stays": []}
        hand = Hand(target=target(names=["shop/report.py"]), parts=[rows, rows], still={"to_do": [2]}, check=[file("shop/test_new.py")],
                    move=[move("change a part of a file", "shop/report.py", "def count():\n    return 3\n\n\ndef total", "def total"), move("write a file", "shop/test_new.py", "x = 1\n")])
        out = self.go(hand, "add count, with a test for it")
        self.assertEqual((out["is"], len(self.j.tray["did"])), ("done", 2))
        self.assertIn("passes now already", " ".join(q for _k, q in hand.asked))
        self.assertIn("- shop/test_new.py: w", out["text"])

    def test_what_he_wants_besides_the_repair(self):
        self.bug()
        hand = Hand(target=target(names=["shop/report.py"], broken="the total is wrong"), fault={"goal": "right total", "check": TEST, "also": [{"goal": "note.txt says what it was", "check": file("note.txt", "int")}]}, move=[self.FIX, move("write a file", "note.txt", "int cut the cents")])
        self.assertEqual((self.go(hand, "the total is wrong, fix it and write down in note.txt what it was")["is"], len(self.j.tray["did"])), ("done", 2))

    def test_a_check_made_anew_after_the_repair(self):
        self.bug()
        bad = {**TEST, "has": "3.5 euros"}
        hand = Hand(move=[self.FIX, move("the check is wrong", text="it never says euros")], check=[TEST])
        out = self.right(hand, check=bad, broken=True)
        self.assertEqual((out["is"], len(out["changes"])), ("done", 1))

    def test_changes_that_belong_together(self):
        code, test = (self.root / "shop" / n for n in ("report.py", "test_report.py"))
        one = move("change a part of a file", "shop/report.py", "def summe(path)", "def total(path)", why="total must go", more=True)
        two = move("write a file", "shop/test_report.py", test.read_text().replace("total", "summe"), more=False)
        keep = [TEST]
        bad = self.right(Hand(move=[one, {**two, "text": "import nothere\n"}, move("write a file", "z.txt", "x")], way={"kind": "stop", "what": "x"}), goal="total is now summe", check=file("shop/report.py", "def summe"), keep=keep, user="leave it")
        self.assertIn("def total", code.read_text())  # both went back, not only the last one
        self.assertNotIn("nothere", test.read_text())
        self.assertNotEqual(bad["is"], "done")
        two["text"] = test.read_text().replace("import total", "import summe").replace("(total(", "(summe(")
        half = self.right(Hand(move=[one], way={"kind": "stop", "what": "x"}), goal="total is now summe", check=file("shop/report.py", "def summe"), keep=keep, user="leave it")
        self.assertEqual((half["is"], "def total" in code.read_text()), ("impossible", True))
        out = self.right(Hand(move=[one, two]), goal="total is now summe", check=file("shop/report.py", "def summe"), keep=keep)
        self.assertEqual((out["is"], len(out["changes"])), ("done", 2))

    def test_a_new_name_is_no_loss(self):
        from core.lang.pieces.get_right.v1 import gone_names
        self.assertEqual(gone_names("def test_fourteen_days_is_not_overdue(self):", "def test_twenty_one_days_is_not_overdue(self):", ""), [])
        self.assertEqual(gone_names("def tagged(self):", "def count(self):", ""), ["tagged"])

    def test_a_check_that_asks_too_much(self):
        picky = {"says": "s", "how": "python", "command": "import subprocess, sys\nassert subprocess.run([sys.executable, 'x.py'], capture_output=True, text=True).stdout == 'B\\nA\\n'", "path": "", "has": ""}
        fine = {**picky, "command": picky["command"].replace("== 'B\\nA\\n'", "in ('A\\nB\\n', 'B\\nA\\n')")}
        x = lambda n: move("write a file", "x.py", f"print('A')\nprint('B')\n# {n}\n")   # noqa: E731
        out = self.right(Hand(move=[x(1), x(2), x(3)], fair={"wrong": True, "why": "nobody asked for an order"}, check=[fine]), goal="x.py prints A and B", check=picky)
        self.assertEqual(out["is"], "done")
        self.assertEqual(self.j.d["detours"], [])
        self.assertIn("how the code is written", checks.wrong_with({"says": "s", "how": "python", "command": "assert open('x.py').read().startswith('import sys')", "path": "", "has": ""}))

    def test_a_new_file_with_a_mistake_is_not_right(self):
        hand = Hand(move=[move("write a file", "x.py", "x = (\n"), move("write a file", "x.py", "'print(1)\nprint(2)\n'")])
        self.assertEqual(self.right(hand, goal="x.py is there", check=file("x.py"))["is"], "done")
        self.assertEqual((self.root / "x.py").read_text(), "print(1)\nprint(2)\n")

    def test_the_last_look(self):
        lost = {"things": [{"what": "poem.txt", "there": True, "seen": ""}, {"what": "song.txt", "there": False, "seen": ""}], "missing": "song.txt holds a song"}
        told = lambda: dict(target=target("file", ["poem.txt"]), parts={"parts": [{"goal": "poem.txt has fish", "check": file("poem.txt", "fish")}], "stays": []}, move=[move("write a file", "poem.txt", "fish"), move("write a file", "song.txt", "la la la")], check=[file("song.txt", "la")])   # noqa: E731
        out = self.go(Hand(**told(), complete=[lost, {"things": [{"what": "x", "there": True, "seen": ""}], "missing": ""}]), "a poem and a song")
        self.assertEqual((out["is"], (self.root / "song.txt").exists()), ("done", True))
        (self.root / "poem.txt").unlink(), (self.root / "song.txt").unlink()
        out = self.go(Hand(**told(), complete=[lost, lost]), "a poem and a song")
        self.assertEqual(out["is"], "partly")
        self.assertIn("song.txt", out["text"].split("Still open")[1])

    def test_nothing_is_bent_to_please_the_check(self):
        """12-23: a check looked at the wrong line, so the user's data was put in another order."""
        wrong = {"says": "s", "how": "python", "command": "assert open('notes.txt').read().startswith('bread')", "path": "", "has": ""}
        before = (self.root / "notes.txt").read_text()
        out = self.right(Hand(move=[{**move("write a file", "notes.txt", "bread"), "why": "The check expects bread in the first line"}, move("write a file", "new.txt", "hello")], fair={"wrong": True, "why": "nobody asked for an order"}, check=file("new.txt", "hello")), check=wrong)
        self.assertEqual(out["is"], "done")
        self.assertEqual((self.root / "notes.txt").read_text(), before)

    def test_a_check_nobody_can_pass(self):
        c = {"says": "s", "how": "python", "command": "import sys\nx = 1\nassert x == 1\nsys.exit('it is wrong')", "path": "", "has": "crash"}
        self.assertEqual(checks.wrong_with(c), "")
        self.assertEqual((c["command"], c["has"]), ("import sys\nx = 1\nassert x == 1", ""))
        self.assertIn("always fails", checks.wrong_with({"says": "s", "how": "python", "command": "import sys; x = 1; sys.exit('it is wrong')", "path": "", "has": ""}))
        fine = "import sys\nif 1 == 2:\n    sys.exit('no')\nsys.exit(0)"
        c = {"says": "s", "how": "python", "command": fine, "path": "", "has": ""}
        self.assertEqual((checks.wrong_with(c), c["command"]), ("", fine))

    def test_work_first_then_the_look(self):
        seen = lambda there: [{"what": "one.txt says hello", "there": True, "seen": "one.txt"}, {"what": "two.txt says more", "there": there, "seen": ""}]   # noqa: E731
        both = {"says": "both", "python": "assert open('one.txt').read() == 'hello' and open('two.txt').read() == 'more'", "command": "", "path": "", "has": "", "only_taste": False}
        hand = Hand(target=target("files", ["one.txt", "two.txt"]), move=[{**move("write a file", "one.txt", "hello"), "then": []}, {**move("write a file", "two.txt", "more"), "then": []}], look=[{"things": seen(False), "missing": "two.txt says more", **both}, {"things": seen(True), "tell": "There is a third list you did not name.", **both}])
        out = self.go(hand, "make one.txt that says hello and two.txt that says more", use={"get_done": "v4", "get_right": "v4"})
        self.assertEqual(out["is"], "done")
        self.assertEqual([k for k, _q in hand.asked], ["target", "move", "look", "move", "look"])
        self.assertIn("two.txt says more", hand.asked[3][1])
        self.assertIn("There is a third list", out["text"])
        self.assertIn("new: one.txt, two.txt", hand.asked[4][1])

    def test_the_look_says_yes_and_its_check_says_no(self):
        def look(code):
            return {"things": [{"what": "x", "there": True, "seen": "one.txt"}], "says": "s", "python": code, "command": "", "path": "", "has": "", "only_taste": False}
        write = {**move("write a file", "one.txt", "hello"), "then": []}
        go = lambda *looks, **more: self.go(Hand(target=target("files", ["one.txt"]), move=[write], look=list(looks), **more), "make one.txt that says hello", use={"get_done": "v4", "get_right": "v4"})   # noqa: E731
        self.assertEqual(go(look("assert open('one.txt').read() == 'bye'"), look("assert open('one.txt').read() == 'hello'"), fair={"wrong": True, "why": "he said hello"})["is"], "done")
        self.assertNotIn("move", [k for k, _q in self.hand.asked][3:])
        (self.root / "one.txt").unlink()
        out = go(*(look(f"assert open('one.txt').read() == 'bye{n}'") for n in range(3)), fair={"wrong": True, "why": "he said hello"})
        self.assertEqual(out["is"], "done")
        self.assertIn("no program could check it", out["text"])
        self.assertNotIn("get_done.whole:one is not", self.ran)              # the faulty check does not open the finished job again

    def test_work_first_and_a_wrong_check_later(self):
        look = [{"things": [{"what": "x", "there": True, "seen": ""}], "says": "s", "python": "assert open('one.txt').read() == 'bye'", "command": "", "path": "", "has": "", "only_taste": False},
                {"things": [{"what": "x", "there": True, "seen": ""}], "says": "s", "python": "assert open('one.txt').read() == 'hello'", "command": "", "path": "", "has": "", "only_taste": False}]
        hand = Hand(target=target("files", ["one.txt"]), move=[{**move("write a file", "one.txt", "hello"), "then": []}, {**move("the check is wrong", "", "he said hello, not bye"), "then": []}], look=look)
        self.assertEqual(self.go(hand, "make one.txt that says hello", use={"get_done": "v4", "get_right": "v4"})["is"], "done")

    def test_lines_of_python(self):
        lines = 'import os\nfor n in ("a", "b"):\n    with open(n + ".txt", "w") as f:\n        f.write("it is \\"" + n + "\\"")'
        out = self.right(Hand(move=[move("run Python", "", "for x in"), move("run Python", "", lines)]), check=file("b.txt", 'it is "b"'))
        self.assertEqual((out["is"], (self.root / "a.txt").read_text()), ("done", 'it is "a"'))
        self.assertIn("no valid Python", self.hand.asked[1][1])

    def test_python_that_came_as_a_command(self):
        one = {**move("run Python", "", ""), "command": 'python -c "import os\\nfor n in [1, 2]:\\n    open(str(n) + \'.txt\', \'w\').write(\'x\')"; echo done'}
        self.assertEqual(self.right(Hand(move=[one]), check=file("2.txt", "x"))["is"], "done")

    def test_his_words_name_a_folder_here(self):
        from core.lang import places
        job = self.job(None, path=self.top / "y.json")
        self.assertEqual([places.named_here(job, q) for q in ("how much is all in the shop", "what is a black hole", "whats in notes.txt")], ["files", "", "files"])

    def test_two_mistakes_in_one_file(self):
        (self.root / "set.json").write_text('{\n "a": 1\n "b": 2,\n}\n')
        check = {"says": "s", "how": "python", "command": "import json\nassert json.load(open('set.json')) == {'a': 1, 'b': 2}", "path": "", "has": ""}
        hand = Hand(move=[move("change a part of a file", "set.json", '"a": 1,', '"a": 1\n'), move("change a part of a file", "set.json", '"a": 1,', '"a": 1\n'), move("change a part of a file", "set.json", '"b": 2\n', '"b": 2,\n')])
        self.assertEqual(self.right(hand, check=check)["is"], "done")
        self.assertIn("stands in the file already", hand.asked[2][1])

    def test_a_big_list_does_not_hide_the_program(self):
        from core.lang.pieces.get_right import v1
        (self.root / "names.txt").write_text("\n".join(f"name {n}" for n in range(9000)))
        s = e.State(self.job(None, path=self.top / "x.json"), {"args": {"goal": "x"}, "shown": ["shop/report.py", "names.txt"]}, "x")
        text = "\n".join(v1.files(s))
        self.assertIn("def total", text)
        self.assertIn("name 1", text)
        self.assertLess(len(text), 27000)

    def test_a_program_is_mended_not_written_anew(self):
        hand = Hand(move=[move("run Python", "", "rows = ['x']\nopen('a.txt', 'w').write(rows[1])"), move("mend the program", "", "rows[0]", "rows[9]"), move("mend the program", "", "rows[0]", "rows[1]")])
        self.assertEqual(self.right(hand, check=file("a.txt", "x"))["is"], "done")
        self.assertIn("IndexError", hand.asked[1][1])
        self.assertIn("before line 2: rows = ['x']", hand.asked[1][1])
        self.assertIn("exactly one place", hand.asked[2][1])

    def test_a_command_that_fails_is_not_mended_by_the_tool(self):
        hand = Hand(move=[move("run Python", "", "raise ValueError('semicolons')"), move("write a file", "a.txt", "x")])
        self.assertEqual(self.right(hand, check=file("a.txt", "x"))["is"], "done")
        self.assertEqual([k for k, _q in hand.asked], ["move", "move"])
        self.assertIn("semicolons", hand.asked[1][1])

    def test_a_list_he_wants_written_does_not_come_from_outside(self):
        hand = Hand(target=target("files", ["shopping.txt"], outside=True), move=[{**move("write a file", "shopping.txt", "milk"), "then": []}], look=[{"things": [{"what": "x", "there": True, "seen": ""}], "missing": "", "tell": "", "says": "s", "python": "assert 'milk' in open('shopping.txt').read()", "command": "", "path": "", "has": "", "only_taste": False}])
        self.assertEqual(self.go(hand, "write what runs out into shopping.txt", use={"get_done": "v4", "get_right": "v4"})["is"], "done")

    def test_a_question_first_and_then_the_work(self):
        look = {"things": [{"what": "x", "there": True, "seen": ""}], "missing": "", "tell": "", "says": "s", "python": "assert 'milk' in open('list.txt').read()", "command": "", "path": "", "has": "", "only_taste": False}
        hand = Hand(target=target("files", ["list.txt"]), move=[{"why": "", "do": "ask the user", "text": "Milk or cheese?"}, {**move("write a file", "list.txt", "milk"), "then": []}], look=[look])
        out = self.go(hand, "write a list", user="milk", use={"get_done": "v4", "get_right": "v4"})
        self.assertEqual((out["is"], self.said[0]), ("done", "Milk or cheese?"))
        self.assertEqual([k for k, _q in hand.asked], ["target", "move", "move", "look"])

    def test_the_mended_program_starts_from_his_file(self):
        """12-23: phone numbers, wrong after the first run, and the second run worked on the wrong ones."""
        (self.root / "n.txt").write_text("17\n")
        look = lambda there: {"things": [{"what": "it says 170", "there": there, "seen": ""}], "missing": "" if there else "it says 171", "tell": "", "says": "s", "python": "assert open('n.txt').read() == '170'", "command": "", "path": "", "has": "", "only_taste": False}   # noqa: E731
        hand = Hand(target=target("files", ["n.txt"]), move=[{"why": "", "do": "run Python", "text": "t = open('n.txt').read().strip()\nopen('n.txt', 'w').write(t + '1')"}, {"why": "", "do": "mend the program", "old": "'1'", "text": "'0'"}], look=[look(False), look(True)])
        out = self.go(hand, "put a 0 behind it", use={"get_done": "v4", "get_right": "v4"})
        self.assertEqual((out["is"], (self.root / "n.txt").read_text()), ("done", "170"))
        self.assertIn("BEFORE this job\n17", hand.asked[2][1])

    def test_a_new_program_from_his_file(self):
        (self.root / "n.txt").write_text("17\n")
        twice = "t = open('n.txt').read().strip()\nopen('n.txt', 'w').write(t + '%s')"
        good = {"says": "s", "how": "python", "command": "assert open('n.txt').read() == '170'", "path": "", "has": ""}
        hand = Hand(move=[{"why": "", "do": "run Python", "text": twice % 1}, {"why": "", "do": "run Python", "start": "before my last program", "text": twice % 0}])
        self.assertEqual(self.right(hand, check=good, use={"get_right": "v4"})["is"], "done")
        self.assertIn("start = \"before my last program\"", hand.asked[1][1])

    def test_moved_is_not_lost(self):
        (self.root / "u.py").write_text("def keep():\n    return 1\n\n\ndef go():\n    return 2\n")
        flat = move("write a file", "d.py", "def go():\\n    return 2\\n")
        hand = Hand(move=[flat, move("write a file", "u.py", "def keep():\n    return 1\n")])
        check = {"says": "s", "how": "python", "command": "import sys; sys.path.insert(0, '.')\nimport d, u\nassert d.go() == 2 and not hasattr(u, 'go')", "path": "", "has": ""}
        self.assertEqual(self.right(hand, check=check, goal="go stands in d.py")["is"], "done")
        self.assertEqual(len(hand.asked), 2)

    def test_line_breaks_as_signs(self):
        code = r"out = []\nfor x in 'a b'.split():\n    out.append(x)\nopen('a.txt', 'w').write('\n'.join(out))"
        out = self.right(Hand(move=[move("run Python", "", code)]), check=file("a.txt", "b"))
        self.assertEqual((out["is"], len(self.hand.asked), (self.root / "a.txt").read_text()), ("done", 1, "a\nb"))

    def test_his_limit_is_counted_by_the_app(self):
        hand = Hand(move=[move("write a file", "a.txt", "one two three four five")], short=[{"text": "one two three four"}, {"text": "one two three"}])
        self.assertEqual(self.right(hand, check=file("a.txt", "one"), goal="write it into a.txt, 3 words at most")["is"], "done")
        self.assertIn("This text has 5 words. It may have 3 at most", hand.asked[1][1])
        self.assertIn("one two three four\n", hand.asked[2][1])                                # the next one goes on from the shorter one
        self.assertEqual((self.root / "a.txt").read_text().strip(), "one two three")
        from core.lang.pieces.get_right.v1 import too_long
        self.assertEqual([bool(too_long(w, "x.md", "Hi. Ho. Hu.\nx")) for w in ("not longer than 2 sentences", "max 3 lines", "about 2 words", "5 sentences")], [True, False, False, False])

    def test_a_check_does_not_hide_why_a_program_failed(self):
        """12-23: the check read only what report.py printed; "No module named fancytable" was never seen, so nobody fetched it."""
        from core.lang import checks
        (self.root / "report.py").write_text("import fancytable_\nprint('apple')")
        code = "import subprocess, sys\nout = subprocess.run([sys.executable, 'report.py'], capture_output=True, text=True).stdout\nassert 'apple' in out, 'report.py did not run'"
        s = e.State(self.job(Hand(), box=self.box()), {}, "x")
        state, said, need = checks.run(s, {"how": "python", "command": code, "says": "", "path": "", "has": ""})
        self.assertIn("No module named 'fancytable_'", said)
        self.assertEqual((state, need["kind"]), ("need", "missing"))

    def test_the_word_first_then_what_belongs_to_it(self):
        """12-23: the line that reads the old name in old files was renamed as well."""
        (self.root / "a.py").write_text("row = {}\nx = row['loaned_to']\n")
        (self.root / "b.py").write_text("loaned_to = 1\n")
        first = {**move("change a part of a file", "a.py", "x = row.get('borrower', row.get('loaned_to'))", old="x = row['loaned_to']"), "then": [{"do": "replace a word in all files", "old": "loaned_to", "text": "borrower"}]}
        out = self.right(Hand(move=[first]), check=file("b.py", "borrower"), goal="rename loaned_to to borrower, old files must still load", use={"get_right": "v4"})
        self.assertEqual((out["is"], (self.root / "a.py").read_text(), (self.root / "b.py").read_text()), ("done", "row = {}\nx = row.get('borrower', row.get('loaned_to'))\n", "borrower = 1\n"))
        self.assertEqual(sorted(out["files"]), ["a.py", "b.py"])

    def test_a_big_group_is_one_change(self):
        """12-23: a rename in seven places stopped half done, because "6 changes" were used up."""
        first = {**move("write a file", "f0.py", "x = 0"), "then": [{"do": "write a file", "path": f"f{n}.py", "text": f"x = {n}"} for n in range(1, 7)]}
        out = self.right(Hand(move=[move("write a file", "a.py", "x = 1"), first]), check=file("f6.py", "x = 6"), use={"get_right": "v4"})
        self.assertEqual(out["is"], "done")
        from core.lang import checks
        self.assertEqual([checks._holds("name | price\napple | 1.20\npear | 1.50", h) for h in ("apple pear 1.20 1.50", "apple pear 1.20 1.55", "apple 1.50")], [True, False, False])

    def test_a_rename_that_did_it_all_by_itself(self):
        (self.root / "a.py").write_text("loaned_to = 1\n")
        (self.root / "b.py").write_text("print('loaned_to')\n")
        first = {**move("change a part of a file", "a.py", "borrower = 1", old="loaned_to = 1"), "then": [{"do": "replace a word in all files", "old": "loaned_to", "text": "borrower"}, {"do": "change a part of a file", "path": "b.py", "old": "print('loaned_to')", "text": "print('borrower')"}]}
        out = self.right(Hand(move=[first]), check=file("b.py", "borrower"), goal="rename loaned_to to borrower", use={"get_right": "v4"})
        self.assertEqual((out["is"], (self.root / "a.py").read_text(), len([k for k, _q in self.hand.asked if k == "move"])), ("done", "borrower = 1\n", 1))

    def test_a_file_that_is_not_there_is_asked_for(self):
        """12-23: "in report.docx change the title": it tried to make a report.docx of its own, 90 s."""
        ask = lambda: Hand(target=target("file", ["report.txt"]), move=[{**move("write a file", "sub/reprot.txt", "Summer 2027"), "then": []}], look=[{"things": [{"what": "x", "there": True, "seen": ""}], "says": "s", "python": "assert 'Summer' in open('sub/reprot.txt').read()", "command": "", "path": "", "has": "", "only_taste": False}])   # noqa: E731
        out = self.go(ask(), "in report.txt change the title to Summer 2027", user="leave it", use={"get_done": "v4", "get_right": "v4"})
        self.assertEqual(out["is"], "impossible")
        self.assertIn("report.txt is not in", out["text"])
        self.assertEqual([k for k, _q in self.hand.asked], ["target"])
        (self.root / "sub").mkdir()
        (self.root / "sub" / "reprot.txt").write_text("Spring")
        out = self.go(ask(), "in report.txt change the title to Summer 2027", user="yes", use={"get_done": "v4", "get_right": "v4"})
        self.assertIn("Do you mean sub/reprot.txt", self.said[0])
        self.assertEqual((out["is"], (self.root / "sub" / "reprot.txt").read_text()), ("done", "Summer 2027"))
        from core.lang.pieces.get_done.v1 import lost
        s = e.State(self.job(ask()), {"args": {"thing": "write the prices into new.txt"}}, "x")
        self.assertFalse(lost(s, {"from_outside": False}, [], ["new.txt"]))

    def test_a_long_text_is_read_in_parts(self):
        """12-23: "sum up story.txt": the end was cut off, and he got half a story."""
        from core.lang import inparts
        text = "".join(f"Chapter {n}. " + "The ship sails on. " * 900 for n in range(1, 6)) + "Mara burns the map."
        s = e.State(self.job(lambda q, *a, **k: {"notes": "burns the map" if "burns the map" in q else "nothing"}), {}, "x")
        got = inparts.notes(s, "story.txt", text, "sum it up")
        self.assertTrue(got.splitlines()[-1].endswith("burns the map"))
        self.assertEqual(len(got.splitlines()), len(s.asked))
        self.assertIs(inparts.notes(s, "story.txt", text, "sum it up"), got)
        self.assertEqual([inparts.wanted(*x) for x in (("a.txt", "sum up a.txt"), ("a.csv", "sum up"), ("a.txt", "change the date"))], [True, False, False])

    def test_tests_that_it_wrote_are_run(self):
        """12-23: "the test file runs clean", and it did not."""
        for p in (self.root / "shop").glob("test_*.py"):
            p.unlink()
        bad, good = "import unittest\n\n\nclass T(unittest.TestCase):\n    def test_a(self):\n        self.assertEqual(1, 2)\n", "import unittest\n\n\nclass T(unittest.TestCase):\n    def test_a(self):\n        self.assertEqual(1, 1)\n"
        look = {"things": [{"what": "x", "there": True, "seen": ""}], "says": "s", "python": "import prog\nassert prog.x == 1", "command": "", "path": "", "has": "", "only_taste": False}
        hand = Hand(target=target("code", ["prog.py"]), move=[{**move("write a file", "prog.py", "x = 1"), "then": [{"do": "write a file", "path": "test_prog.py", "text": bad}]}, {**move("write a file", "test_prog.py", good), "then": []}], look=[look, look])
        out = self.go(hand, "make prog.py with a test", use={"get_done": "v4", "get_right": "v4"})
        self.assertIn("get_done.whole:one is not", self.ran)
        self.assertEqual((out["is"], (self.root / "test_prog.py").read_text()), ("done", good))

    def test_names_nobody_ever_had(self):
        """12-23: "make both.py faster": the check wanted Alice, Bob and Carol, and the program was changed until it did something else."""
        from core.lang import checks
        s = e.State(self.job(None), {"args": {"goal": "it is fast and gives the same"}}, "x")
        look = lambda code: checks.invented(s, {"how": "python", "command": code})   # noqa: E731
        self.assertIn("Alice", look("import x\nassert x.f() == ['Alice', 'Bob'], 'wrong names'"))
        for fine in ("assert 'milk' in open('notes.txt').read(), 'nobody'", "rows = ['Alice']\nassert rows == ['Alice']", "assert g() == '12.50'"):
            self.assertEqual(look(fine), "", fine)

    def test_a_forgotten_import(self):
        from core.lang.checks import with_imports
        self.assertEqual(with_imports("rows = csv.reader(open(Path('a')))"), "import csv; from pathlib import Path\nrows = csv.reader(open(Path('a')))")
        for same in ("import csv\ncsv.reader", "csv = 1\nprint(csv)", "def f(re):\n    return re", "print('csv')", "from os import *\ngetcwd(); sys"):
            self.assertEqual(with_imports(same), same)

    def test_what_was_not_looked_up_is_said(self):
        """12-23: a page about TV ads was written from memory, the web was closed, and he was told "Done"."""
        out = self.right(Hand(move=[move("look on the web", "", "how does a tv get ads"), move("write a file", "ADS.md", "They come at night, and they are many.")]), check=file("ADS.md", "night"), goal="write how a tv gets its ads into ADS.md")
        self.assertEqual(out["is"], "done")
        self.assertIn("written from memory", out["tell"])
        hand = Hand(move=[*(move("look on the web", "", f"how does a tv get ads {n}") for n in range(5)), move("write a file", "ADS.md", "They come at night, and they are many.")])
        (self.root / "ADS.md").unlink()
        self.assertEqual(self.right(hand, check=file("ADS.md", "night"), goal="write how a tv gets its ads into ADS.md")["is"], "done")
        self.assertTrue(any("It can not be looked at any more" in q for k, q in hand.asked if k == "move"))

    def test_no_talk_of_checks_to_him(self):
        from core.lang.pieces.get_right.v1 import for_him
        for text, stays in (("Apple is now 1.1 and pear 1.65. The check that was written cannot pass, because it expects 1.21. If you want it to pass, allow a difference.", "Apple is now 1.1 and pear 1.65."),
                            ("The list is right now. But the fix cannot be checked with Python.", "The list is right now."), ("Please check the date yourself. The price is missing.", "Please check the date yourself. The price is missing.")):
            self.assertEqual(for_him(text, "raise the prices"), stays)

    def test_no_note_that_nobody_asked_for(self):
        hand = Hand(move=[{**move("write a file", "a.py", "x = 1"), "then": [{"do": "write a file", "path": "notes/fix.md", "text": "I fixed it"}]}])
        out = self.right(hand, check=file("a.py", "x"), goal="it runs again", broken=True, use={"get_right": "v4"})
        self.assertEqual((out["is"], (self.root / "notes").exists()), ("done", False))

    def test_his_data_does_not_please_a_check(self):
        """12-23: it turned the books in books.json around so that its own wrong check passed, and said "done"."""
        (self.root / "books.json").write_text('["b", "a"]')
        hand = Hand(move=[move("write a file", "books.json", '["a", "b"]'), move("write a file", "a.txt", "x")])
        out = self.right(hand, check=file("a.txt", "x"), goal="export.py runs again", broken=True, use={"get_right": "v4"})
        self.assertEqual((out["is"], (self.root / "books.json").read_text()), ("done", '["b", "a"]'))
        self.assertIn("holds his own data", hand.asked[1][1])
        from core.lang.pieces.get_right.v1 import NOTHING
        self.assertEqual([bool(NOTHING.match(m)) for m in ("Nothing missing: the export runs, and both titles come out as one field.", "nothing", "Nothing was written into a.txt yet, it must hold x", "The readme is missing")], [True, True, False, False])

    def test_http_is_no_disk(self):
        out = self.right(Hand(move=[move("run Python", "", "import os\nfor d, _s, f in os.walk('.'):\n    pass\nopen('a.txt', 'w').write('x'.replace('http://', 'y'))")]), check=file("a.txt", "x"))
        self.assertEqual((out["is"], len(self.hand.asked)), ("done", 1))

    def test_a_guess_of_the_app_gives_way(self):
        sweep = move("run Python", "", "import os\nn = sum(1 for _ in os.walk('C:/')) if False else 0\nopen('a.txt', 'w').write('x')")
        out = self.right(Hand(move=[dict(sweep) for _ in range(3)]), check=file("a.txt", "x"))
        self.assertEqual((out["is"], len(self.hand.asked)), ("done", 2))

    def test_the_text_in_the_wrong_field(self):
        out = self.right(Hand(move=[{**move("write a file", "a.txt", ""), "command": "one\ntwo"}]), check=file("a.txt", "two"))
        self.assertEqual(out["is"], "done")

    def test_the_apps_tools_are_no_programs(self):
        hand = Hand(move=[{**move("run a command", "", ""), "command": "write_file a.txt hello"}, move("write a file", "a.txt", "hello")])
        self.assertEqual(self.right(hand, check=file("a.txt", "hello"))["is"], "done")
        self.assertIn("that is no program", hand.asked[1][1])

    def test_what_the_job_makes_itself_is_not_got(self):
        hand = Hand(way={"kind": "missing", "what": "make_all.py"})
        self.assertEqual(self.go(hand, piece="way_out", need={"kind": "", "what": "nothing helps"}, goal="all.csv is there", tried=[])["is"], "done")
        self.assertEqual(self.j.d["detours"], [])

    def test_a_move_brings_what_belongs_to_it(self):
        together = {"why": "both", "do": "write a file", "path": "a.txt", "command": "", "old": "", "text": "one", "then": [{"do": "write a file", "path": "b.txt", "command": "", "old": "", "text": "two"}, {"do": "change a part of a file", "path": "a.txt", "command": "", "old": "one", "text": "one and two"}]}
        both = {"says": "s", "how": "python", "command": "assert open('a.txt').read() == 'one and two' and open('b.txt').read() == 'two'", "path": "", "has": ""}
        hand = Hand(move=[dict(together)])
        out = self.right(hand, check=both, use={"get_right": "v4"})
        self.assertEqual(out["is"], "done")
        self.assertEqual(len([1 for k, _q in hand.asked if k == "move"]), 1)
        self.assertEqual(len(out["changes"]), 3)

    def test_what_came_along_and_does_not_fit_is_asked_anew(self):
        first = {"why": "both", "do": "write a file", "path": "a.txt", "command": "", "old": "", "text": "one", "then": [{"do": "change a part of a file", "path": "a.txt", "command": "", "old": "nothing like this", "text": "x"}]}
        hand = Hand(move=[first, {"why": "b", "do": "write a file", "path": "b.txt", "command": "", "old": "", "text": "two", "then": []}])
        out = self.right(hand, check=file("b.txt", "two"), use={"get_right": "v4"})
        self.assertEqual(out["is"], "done")
        self.assertIn("did not fit", hand.asked[-1][1])

    def test_what_was_done_along_is_not_done_again(self):
        hand = Hand(target=target("files", ["notes.txt"]), move=[move("write a file", "one.txt", "hello and more")],
                    parts={"parts": [{"goal": "one.txt says hello", "check": file("one.txt", "hello")}, {"goal": "one.txt says more", "check": file("one.txt", "more")}], "stays": []})
        out = self.go(hand, "make one.txt that says hello and more")
        self.assertEqual(out["is"], "done")
        self.assertEqual([k for k, _q in hand.asked if k in ("weak", "prove", "move")], ["move"])

    def test_a_mistake_in_the_check_itself(self):
        s = e.State(self.job(None, path=self.top / "x.json"), {"args": {"goal": "x"}}, "x")
        look = lambda code: checks.run(s, {"says": "s", "how": "python", "command": code, "path": "", "has": ""})[0]   # noqa: E731
        self.assertEqual([look("assert found.search('a', 'a')"), look("import os\nassert os.nothing_like_this()")], ["broken", "wrong"])

    def test_a_failing_check_shows_what_it_saw(self):
        s = e.State(self.job(None, path=self.top / "x.json"), {"args": {"goal": "x"}}, "x")
        state, said, _n = checks.run(s, {"says": "s", "how": "python", "command": "import json\nlines = open('notes.txt').read().splitlines()\nassert lines[0] == 'bread'", "path": "", "has": ""})
        self.assertEqual(state, "wrong")
        self.assertIn("lines = ['milk', 'bread', 'eggs and butter']", said)
        self.assertIn("assert lines[0] == 'bread'", said)
        self.assertNotIn("json =", said)

    def test_what_brought_nothing_does_not_stay(self):
        out = self.right(Hand(move=[move("write a file", f"junk{n}.txt", "x") for n in range(3)], fair={"wrong": False, "why": ""}, way={"kind": "stop", "what": "x"}), check=file("never.txt"), user="leave it")
        self.assertEqual(out["is"], "impossible")
        self.assertEqual(list(self.root.glob("junk*")), [])

    def test_right_but_not_alone(self):
        """14 becomes 21 days: alone it breaks the test that says 14. Proposed again, the app takes it as the first of a group."""
        (self.root / "shop/days.py").write_text("DAYS = 14\n")
        (self.root / "shop/test_days.py").write_text("import unittest\nimport days\n\n\nclass D(unittest.TestCase):\n    def test_days(self):\n        self.assertEqual(days.DAYS, 14)\n")
        one = move("change a part of a file", "shop/days.py", "DAYS = 21", "DAYS = 14")
        two = move("change a part of a file", "shop/test_days.py", "days.DAYS, 21", "days.DAYS, 14")
        out = self.right(Hand(move=[one, one, two]), goal="it is 21 days", check=file("shop/days.py", "DAYS = 21"), keep=[{**TEST, "command": f"cd shop && {PY} -m unittest test_days"}])
        self.assertEqual((out["is"], len(out["changes"])), ("done", 2))

    def test_a_word_in_all_files(self):
        out = self.right(Hand(move=[move("replace a word in all files", text="summe", old="total")]), goal="total is now summe everywhere", check=file("shop/report.py", "def summe"), keep=[TEST])
        self.assertEqual(out["is"], "done")
        self.assertIn("import summe", (self.root / "shop/test_report.py").read_text())
        self.assertIn("test_total", (self.root / "shop/test_report.py").read_text())      # only the whole word

    def test_go_on_is_not_believed_for_ever(self):
        self.go(Hand(), piece="get_right", goal="x", check=cmd("echo Please sign in to continue; exit 1"), user="go on")
        self.assertEqual(len(self.said), 2)

    def test_a_broken_check_is_made_again(self):
        out = self.right(Hand(check=[file("a.txt", "x")], move=[move("write a file", "a.txt", "x")]), check=cmd(f'{PY} -c "print(1"'))
        self.assertEqual(out["is"], "done")

    def test_the_same_change_is_refused(self):
        self.bug()
        nothing = move("write a file", "other.txt", "x")
        hand = Hand(move=[nothing, nothing, self.FIX])
        self.assertEqual(self.right(hand)["is"], "done")
        self.assertIn("exactly this was tried already", hand.asked[-1][1])

    def test_a_program_from_outside_is_not_rewritten(self):
        hand = Hand(move=[move("write a file", str(self.bin / "frob_.py"), "x"), move("the check is wrong", text="it asks for b"), move("write a file", "a.txt", "x")], check=[file("a.txt", "x")])
        self.assertEqual(self.right(hand, check=file("b.txt"))["is"], "done")
        self.assertFalse((self.bin / "frob_.py").exists())
        self.assertIn("does not belong to this job", " ".join(q for _k, q in hand.asked))

    def test_a_program_he_names_is_introduced(self):
        hand = Hand(move=[move("write a file", "a.txt", "x")])
        self.go(hand, "use wordcrab on it", piece="get_right", goal="a.txt is there", check=file("a.txt"))
        self.assertIn("--in SRC", hand.asked[0][1])

    def test_a_check_that_calls_what_is_not_there(self):
        out = self.right(Hand(check=[file("a.txt", "x")], move=[move("write a file", "a.txt", "x")]), check=cmd(f"{PY} nothere.py"))
        self.assertEqual(out["is"], "done")

    def test_it_can_not_be_done_only_after_a_try(self):
        no = move("it can not be done", text="the input file is damaged, nothing can read it")
        out = self.right(Hand(move=[no, move("run a command", text="exit 3"), no], think={"cause": "x", "way": "it can not work", "inputs": {"command": "x"}, "kind": "know", "what": ""}), check=file("b.txt"))
        self.assertEqual(out["is"], "impossible")
        self.assertIn("damaged", out["why"])

    def test_what_a_check_leaves_behind_goes_away(self):
        check = {"says": "s", "how": "python", "command": "import subprocess, sys\nsubprocess.run([sys.executable, '-c', \"open('left.txt', 'w').write('x')\"])\nassert open('a.txt').read()", "path": "", "has": ""}
        s = e.State(self.job(None, path=self.top / "x.json"), {"args": {"goal": "x"}}, "x")
        (self.root / "a.txt").write_text("x")
        self.assertEqual(checks.run(s, check)[0], "right")
        self.assertFalse((self.root / "left.txt").exists())

    def test_the_form_becomes_a_check(self):
        form = lambda **k: {"says": "s", "python": "", "command": "", "path": "", "has": "", "only_taste": False, **k}   # noqa: E731
        for given, how in ((form(python="assert open('a').read()"), "python"), (form(python="```python\nassert 1 == 1\n```"), "python"), (form(command="python x.py\n"), "command"), (form(path="a.txt\n"), "file"), (form(only_taste=True), "user"), (form(python="import os; assert os.path.exists('a')", path="a.txt"), "python")):
            self.assertEqual(checks.wrong_with(given), "")
            self.assertEqual(given["how"], how)
        self.assertIn("fill in", checks.wrong_with(form()))

    def test_a_dangerous_check_is_not_used(self):
        self.assertIn("may not", checks.wrong_with(cmd("rm -rf shop")))
        self.assertIn("only looks", checks.wrong_with(cmd("mkdir texts")))
        self.assertIn("only looks", checks.wrong_with(cmd("mkdir -p a; for f in b; do x; done")))
        self.assertIn("only looks", checks.wrong_with(cmd("echo hi > t.txt")))
        for good in (TEST, cmd("python -c \"assert 3 > 2\""), cmd("python -c \"print(1 if len('a')>0 else 2)\""), cmd("Get-Content a.txt 2>$null"), cmd("python -c \"d = open('a.txt').read(); assert len(d) >= 3\"")):
            self.assertEqual(checks.wrong_with(good), "", good["command"])

    def test_never_right_ends_with_what_is_open(self):
        self.bug()
        n = iter(range(99))
        out = self.right(Hand(move=lambda q: move("write a file", f"n{next(n)}.txt", "x"), way={"kind": "stop", "what": "no idea"}), user="go on")
        self.assertEqual(out["is"], "impossible")
        self.assertLessEqual(len(self.j.d["detours"]), 6)

    def test_taste_is_his(self):
        said = iter(["too long", "yes"])
        out = self.right(Hand(move=[move("write a file", "a.txt", "long"), move("write a file", "a.txt", "short")]), check={"says": "the text is nice", "how": "user", "command": "", "path": "", "has": ""}, user=lambda q, c: next(said))
        self.assertEqual(out["is"], "done")

    # ---- detours
    def needs(self):
        (self.root / "shop" / "report.py").write_text("import fancytable\nprint(fancytable.NAME)\n")
        self.store()

    def test_a_missing_package_is_got_and_the_job_goes_on(self):
        self.needs()
        check = cmd(f"{PY} shop/report.py", "fancy")
        hand = Hand(target=target(names=["shop/report.py"], broken="the report crashes"), parts={"parts": [{"goal": "the report runs", "check": check}], "stays": []},
                    move=[move("run a command", text="store package fancytable . && store package fancytable shop")])
        out = self.go(hand, "make the shop report run", user="yes")
        self.assertEqual(out["is"], "done", out)
        self.assertIn("way_out.get:done", self.ran)
        self.assertIn("get_right.way:done", self.ran)
        self.assertEqual(self.j.d["detours"][0]["way"], "get")

    def test_no_to_the_detour_ends_the_job_honestly(self):
        self.needs()
        hand = Hand(target=target(names=["shop/report.py"], broken="the report crashes"), parts={"parts": [{"goal": "the report runs", "check": cmd(f"{PY} shop/report.py", "fancy")}], "stays": []})
        out = self.go(hand, "make the shop report run", user="no")
        self.assertEqual((out["is"], out["said_no"]), ("impossible", True))
        self.assertEqual(len(self.said), 1)

    def test_the_way_out_keeps_its_limits(self):
        out = self.go(Hand(way={"kind": "know", "what": "the colour"}), piece="way_out", need={"kind": "", "what": "odd"}, goal="g")
        self.assertEqual((out["is"], out["what"] if "what" in out else out["question"][:10]), ("waiting", "I am stuck"))      # looked it up, found nothing, asks him
        out = self.go(Hand(), piece="way_out", need={"kind": "user", "what": "you must sign in"}, goal="g", user="my password is 1234")
        self.assertEqual(out["is"], "done")
        self.assertNotIn("1234", " ".join(self.j.tray["notes"]))
        self.assertEqual(self.go(Hand(), piece="way_out", need={"kind": "user", "what": "you must sign in"}, goal="g", user="leave it")["is"], "impossible")

    # ---- killed, and rubbish
    def test_killed_in_the_middle_it_goes_on(self):
        """The power goes at every 3rd save in turn. The end is always the same, the repair is made once."""
        for kill in range(2, 40, 3):
            p = self.bug()
            hand = lambda: Hand(target=target(names=["shop/report.py"], broken="the test fails"), parts={"parts": [{"goal": "the test passes", "check": TEST}], "stays": []}, move=lambda q: self.FIX)   # noqa: E731
            path, saves, save = self.top / f"k{kill}.json", [0], e.Job.save

            def dying(me):
                saves[0] += 1
                if saves[0] == kill:
                    raise KeyboardInterrupt
                save(me)
            job = self.job(hand(), path=path)
            job.d["wish"] = "fix it"
            with mock.patch.object(e.Job, "save", dying):
                try:
                    e.run(job, "get_done", {"thing": "fix it", "about": "code"})
                except KeyboardInterrupt:
                    pass
            out = e.run(self.job(hand(), path=path), "get_done", {"thing": "fix it", "about": "code"})
            self.assertEqual(out["is"], "done", f"{kill}: {out}")
            self.assertEqual(p.read_text().count("int(float"), 0)
            p.write_text(p.read_text())

    def test_rubbish(self):
        for seed in range(150):
            r = random.Random(seed)

            def execute(name, args, r=r):
                if r.random() < .4:
                    raise ValueError(r.choice(["boom", "429", "ModuleNotFoundError: No module named 'q'", "Address already in use", "FAIL: a", "login required"]))
                return r.choice(["ok", "", "[Files in x: created 0, changed 0, deleted 0.]", "x" * 7000])

            def model(q, shape, system="", think=False, tokens=0, r=r):
                if r.random() < .1:
                    raise ValueError("cut")
                return rubbish(shape, r)
            job = self.job(model, box=tools.Box(execute), sources={"web": lambda r=r: FakeWeb(chaos=r), "pc": lambda r=r: FakeWeb(chaos=r)}, user=lambda q, c, r=r: r.choice([*c, "hm"]), path=None)
            job.d["wish"] = "x"
            out = e.run(job, r.choice(["get_done", "get_right", "way_out"]), {"thing": "x", "goal": "x", "need": {"kind": r.choice(["", "know", "missing", "broken", "choice", "user"]), "what": "q"}})
            self.assertIn(out["is"], e.OUTCOMES, seed)


class TheTop(unittest.TestCase):
    def test_neighbours_that_are_one_job(self):
        from core.lang.top import together
        r = lambda piece, thing, about="code", when="now": {"piece": piece, "thing": thing, "about": about, "when": when}   # noqa: E731
        when = lambda m: together([{"piece": "find out", "when": "later", "about": "files", "thing": m}], m)[0]["when"]   # noqa: E731
        self.assertEqual([when(m) for m in ("how much did i spend in the last three months, and write it down after that", "remind me at 5 to call mum", "tell me when the price drops")], ["now", "later", "later"])
        self.assertEqual([top.vague(m, ()) for m in ("fix it", "can you please make it work again", "fix the door", "repair main.py")], [True, True, False, False])
        piece = lambda m: together([{"piece": "find out", "when": "now", "about": "code", "thing": m}], m)[0]["piece"]   # noqa: E731
        self.assertEqual([piece(m) for m in ("find the cause, add a test, then fix it", "why does it crash? dont fix it yet", "how do i fix it", "i need a program that turns .memo files into text, soundtext i think", "i need a program for pdfs, which one is best")], ["get it done", "find out", "find out", "get it done", "find out"])
        need = "i need the program that turns .memo files into text, i think it was called soundtext. get it please"
        self.assertEqual(together([{"piece": "find out", "when": "now", "about": "this computer", "thing": "x"}, {"piece": "get it done", "when": "now", "about": "this computer", "thing": "y"}], need), [{"piece": "get it done", "when": "now", "about": "this computer", "thing": need}])
        from core.lang.pieces.get_done.v1 import called
        self.assertEqual([called(m) for m in (need, "get the soundtext program", "install ffmpeg", "i need a program to edit pdfs", "get me a good tool for photos", "download the pdf tool")], ["soundtext", "soundtext", "ffmpeg", "", "", ""])
        two = [{"piece": "get it done", "when": "now", "about": "files", "thing": "turn the memos into text"}, {"piece": "find out", "when": "now", "about": "this computer", "thing": "soundtext"}]
        self.assertEqual(len(together(two, "turn the memos into text. there is a program for it here, soundtext")), 1)
        two = [{"piece": "get it done", "when": "now", "about": "files", "thing": "sort words.csv"}, {"piece": "find out", "when": "now", "about": "files", "thing": "which english word is the longest"}]
        self.assertEqual([r["thing"] for r in together(two, "sort words.csv, and tell me which english word is the longest")], ["sort words.csv; and tell him: which english word is the longest"])
        said = lambda m: together([{"piece": "get it done", "when": "now", "about": "files", "thing": m}], m)[0]["piece"]   # noqa: E731
        self.assertEqual([said(m) for m in ("sum up story.txt for me in 5 sentences", "sum up story.txt and write it into short.md", "please explain what prices.py does")], ["find out", "get it done", "find out"])
        back = lambda m: together([{"piece": "undo", "when": "now", "about": "another device", "thing": m}], m)[0]["piece"]   # noqa: E731
        self.assertEqual([back(m) for m in ("ok, delete the folder old", "undo that", "put it back the way it was", "remove the last line")], ["get it done", "undo", "undo", "get it done"])
        size = lambda *rows: len(together(list(rows), "m tomorrow"))   # noqa: E731
        self.assertEqual(when("which things run out within the next week"), "now")
        self.assertEqual(size({"piece": "find out", "when": "now", "about": "files", "thing": "which things run out"}, {"piece": "get it done", "when": "now", "about": "files", "thing": "write them into shopping.txt"}), 1)
        self.assertEqual(size(r("find out", "why the test fails"), r("get it done", "fix it")), 1)
        self.assertEqual(size(r("get it done", "add count"), r("get it done", "all tests must pass")), 1)
        self.assertEqual(size(r("get it done", "fix it"), r("find out", "what each bug was (a report)")), 1)
        self.assertEqual(size(r("get it done", "clean up"), r("find out", "what the weather is", "web")), 2)
        self.assertEqual(size(r("find out", "the best vacuum", "web"), r("get it done", "order it", "web")), 2)
        self.assertEqual(size(r("get it done", "fix it"), r("get it done", "run it every night", when="later")), 2)


class InTheChat(World):
    """core/lang/chat.py: the reply is the app's own, his next message is the answer, undo goes back."""

    def setUp(self):
        super().setUp()
        from types import SimpleNamespace
        from core import memo
        from core.lang import top
        self.app.base.mkdir(parents=True, exist_ok=True)
        memo.open_db(self.app.base)
        self.opt = {"lang.way": "new"}
        self.row = {"thing": "write poem.txt", "piece": "get it done", "about": "files", "when": "now"}
        self.plan = lambda model: SimpleNamespace(chat="c1", base=self.app.base, desk=self.desk, ask_lang=model, opt=lambda k: self.opt.get(k) or self.access.opt(k), _proot=lambda: str(self.root), lt=SimpleNamespace(project_id=None), say_now="", lang_trail="")
        self.forms = set(top.SHAPE["properties"])

    def say(self, message, **told):
        from core.lang import chat
        hand = Hand(**told)
        model = lambda q, shape, system="", think=False, tokens=0: ({"steps": [self.row]} if set(shape.get("properties") or ()) == self.forms else hand(q, shape, system))   # noqa: E731
        plan = self.plan(model)
        self.assertTrue(chat.on(plan))
        return chat.begin(plan, message), plan

    WORK = dict(target=target("file", ["poem.txt"]), parts={"parts": [{"goal": "poem.txt holds a poem", "check": file("poem.txt", "fish")}], "stays": []})

    def test_a_job_and_back_again(self):
        mine, plan = self.say("write poem.txt", **self.WORK, move=[move("write a file", "poem.txt", "O fish\n")])
        self.assertTrue(mine)
        self.assertIn("Checked: it is there", plan.say_now)
        self.assertIn("get right > move", plan.lang_trail)
        self.assertTrue((self.root / "poem.txt").exists())
        self.row = {**self.row, "piece": "undo"}
        _mine, plan = self.say("undo that")
        self.assertFalse((self.root / "poem.txt").exists(), plan.say_now)

    def test_a_question_and_its_answer_in_the_next_message(self):
        _m, plan = self.say("write poem.txt", **self.WORK, move=[move("ask the user", text="About fish or birds?")])
        self.assertIn("About fish or birds?", plan.say_now)
        _m, plan = self.say("fish", move=[move("write a file", "poem.txt", "O fish\n")])
        self.assertIn("Done.", plan.say_now)

    def test_stop_while_it_waits(self):
        from core.lang import chat
        self.say("write poem.txt", **self.WORK, move=[move("ask the user", text="About fish or birds?")])
        self.assertIn("Nothing was changed", chat.drop(self.plan(None)))
        self.assertEqual(chat.drop(self.plan(None)), "")

    def test_small_talk_goes_the_old_way(self):
        self.row = {**self.row, "piece": "talk"}
        self.assertFalse(self.say("nice")[0])         # no answer came: the older way

    def test_small_talk_is_answered_at_once(self):
        self.row = {**self.row, "piece": "talk"}
        mine, plan = self.say("nice", talk={"answer": "Glad you like it."})
        self.assertEqual((mine, plan.say_now), (True, "Glad you like it."))


if __name__ == "__main__":
    unittest.main()
