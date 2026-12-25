"""THE PLANNER with scripted answers: good ones, rubbish, and the whole Ghidra job from the prompt to the last item (invented results, nothing is really done)."""
import os
import random
import unittest

from core import planner as p
from core.trail import Trail, size

GHIDRA = "figure out how to decompile this program (with Ghidra) and then write a new program that does the same"


def st(n, what, needs=(), kind="make", detail=True, does="nothing of these", for_=(1,), done="it is there"):
    return {"n": n, "what": what, "short": what[:80], "done_when": done, "kind": kind, "does": does, "needs": list(needs), "for": list(for_), "detail": detail}


def script(**says):
    """says: size, things, there, unknown, his, steps, changes. A list of answers is used up one by one, the last one stays; a function gets the question."""
    def ask(question, shape, system=""):
        name = next(k for k in shape["properties"] if k != "why")
        ask.asked.append((name, question))
        a = says.get(name, "good" if name == "size" else [])
        if callable(a):
            a = a(question)
        elif isinstance(a, tuple):
            n = ask.used[name] = ask.used.get(name, -1) + 1
            a = a[min(n, len(a) - 1)]
        if isinstance(a, Exception):
            raise a
        return a if isinstance(a, dict) else {name: a}
    ask.asked, ask.used = [], {}
    return ask


def made(prompt="build the thing", known="", **says):
    ask = script(**{"things": [{"thing": "the thing", "seen_by": "it runs"}], **says})
    t = Trail(ask)
    top = p.begin(t, prompt)
    return t, top, p.plan(ask, t, top, known), ask


def whats(rows):
    return [r["what"] for r in rows]


class Big(unittest.TestCase):
    def test_his_word_wins_and_nobody_is_asked(self):
        ask, t = script(size="one item"), None
        t = Trail(ask)
        for text, want in (("Make a plan for the new shop program", "long job"), ("decompile it. plan it first", "long job"), ("make a plan and then just do it", "long job"), ("decompile this and rebuild it, just do it", "several small ones"),
                           ("don't make a plan, fix main.py", "several small ones"), ("no plan needed, rebuild all", "several small ones")):
            self.assertEqual(p.big(ask, text, t), want, text)
        self.assertEqual(ask.asked, [])

    def test_else_the_model_says_and_rubbish_is_no_plan(self):
        for a, want in (("long job", "long job"), ("one item", "one item"), ("huge", "several small ones"), (ValueError("no json"), "several small ones"), ({}, "several small ones")):
            ask = script(size=a)
            self.assertEqual(p.big(ask, GHIDRA, Trail(ask)), want)

    def test_grown(self):
        t = Trail(script())
        t.add("fix it")
        t.calls = 30
        self.assertFalse(p.grown(t))
        t.add("python is missing", trip=True, state="open")
        self.assertTrue(p.grown(t))
        self.assertFalse(p.grown(t, since=10))
        self.assertFalse(p.grown(t, calls=40))
        self.assertTrue(p.grown(t, fill=2, calls=40))
        t.event("CLIPPED the worker's chat: 1 -> 2")
        self.assertFalse(p.grown(t, calls=40))
        t.event("CLIPPED the worker's chat: 1 -> 2")
        self.assertTrue(p.grown(t, calls=40))
        t.items[0]["state"] = "works"
        self.assertFalse(p.grown(t))

    def test_start_small_leaves_the_trail_alone(self):
        ask = script(size="one item")
        t = Trail(ask)
        self.assertIsNone(p.start(ask, t, "fix the typo"))
        self.assertEqual(t.items, [])


    def test_a_grown_wish_of_the_trail_gets_a_plan(self):
        ask = script(steps=[st(1, "Install Java", kind="install"), st(2, "Write a.py", [1])])
        t = Trail(ask)
        item, other = t.add("make a.py read the jar", short="read the jar"), t.add("fix the readme")
        t.note({"name": "run_command", "arguments": '{"command": "java -version"}'}, "error: java is not recognized")
        t.add("java is missing", trip=True, state="open", fault="x", first=1, mark=1, kind="problem")
        rows = p.plan(ask, t, item)
        self.assertIn("java is not recognized", ask.asked[0][1])
        self.assertEqual([r["kind"] for r in rows], ["ask the user", "install", "make"])
        self.assertIs(p.next_item(t, skip={rows[0]["id"]}), other)
        self.assertIn("[open]", t.card())             # the old card still reads it
        self.assertIn("make a.py read the jar", p.brief(t, rows[1]))
        p.revise(script(), t, other, "stuck")


class Plan(unittest.TestCase):
    def test_unknown_first_choice_next_and_his_yes_before_installing(self):
        t, top, rows, _ = made(unknown=[{"question": "Which library reads such files?", "why": "all is built on it"}], his=[{"what": "which colour it has", "is": "a choice only the user can make"}, {"what": "installing the library", "is": "installs"}],
                               steps=[st(3, "Install the library", [1], "install"), st(4, "Write reader.py", [3, 2]), st(5, "Run reader.py on a.bin", [4], "try out")])
        self.assertEqual([r["kind"] for r in rows], ["research", "ask the user", "ask the user", "install", "make", "try out"])
        gate, inst = rows[2], rows[3]
        self.assertEqual((gate["act"], gate["needs"]), ("installs", [rows[0]["id"]]))
        self.assertIn(gate["id"], inst["needs"])
        self.assertIn("Install the library", gate["what"])
        self.assertEqual(top["what"], "build the thing")
        self.assertEqual(top["done_when"], "it runs")
        self.assertTrue(all({"what", "short", "done_when", "kind", "needs", "detail"} <= set(r) for r in rows))

    def test_a_step_that_forgot_its_needs_waits_for_the_research(self):
        t, _, rows, _ = made(unknown=[{"question": "Which library reads such files?", "why": ""}], steps=[st(2, "Write reader.py"), st(3, "Run reader.py", [2])])
        self.assertIs(p.next_item(t), rows[0])
        self.assertEqual(rows[1]["needs"], [rows[0]["id"]])

    def test_rubbish_is_asked_again_once_with_the_reason(self):
        bad = [st(1, ""), st(2, "Plan the work"), st(3, "Understand the program"), st(4, "Write a.py"), st(5, "write  A.py"), st(6, "Write a poem", for_=[]), st(7, "build the thing"), st(8, "Test a.py", [3, 4])]
        t, _, rows, ask = made(steps=(bad, [st(1, "Write a.py"), st(2, "Test a.py", [1])]))
        self.assertEqual(whats(rows), ["Write a.py", "Test a.py"])
        again = [q for n, q in ask.asked if n == "steps"]
        self.assertEqual(len(again), 2)
        for part in ("empty", "twice", "no step", "serves none", "the whole again"):
            self.assertIn(part, again[1])

    def test_still_rubbish_then_what_is_good_goes_on(self):
        bad = [st(1, "Look up the format", kind="research"), st(2, "Plan the work", [1]), st(3, "Write a.py", [2]), st(4, "Write a.py", [3]), st(5, "Test a.py", [4])]
        t, _, rows, ask = made(steps=bad)
        self.assertEqual(whats(rows), ["Look up the format", "Write a.py", "Test a.py"])
        self.assertEqual([r["needs"] for r in rows], [[], [rows[0]["id"]], [rows[1]["id"]]])      # through the thrown out step, and from the double to the first
        self.assertEqual(sum(n == "steps" for n, _ in ask.asked), 2)

    def test_nothing_at_all(self):
        for a in ([], ValueError("x"), {"steps": "none"}, {"steps": [None, 3]}, {}):
            t, top, rows, _ = made(steps=a, things=[], unknown=a if isinstance(a, list) else [], his=[])
            self.assertEqual(rows, [], a)
            self.assertIs(p.next_item(t), top)
            self.assertTrue(top["detail"])
        t, top, rows, _ = made(steps=[], unknown=[{"question": "How does one do that?", "why": ""}])
        self.assertEqual([(r["kind"], r["detail"]) for r in rows], [("research", True), ("make", False)])

    def test_thirty_steps_become_ten_and_none_is_lost(self):
        t, _, rows, _ = made(steps=[st(n, f"Write module m{n}.py", [n - 1] if n > 1 else []) for n in range(1, 31)])
        self.assertEqual(len(rows), 10)
        self.assertFalse(rows[-1]["detail"])
        for n in range(10, 31):
            self.assertIn(f"m{n}.py", rows[-1]["what"])

    def test_wrong_ids_and_circles_do_not_stop_the_job(self):
        t, _, rows, _ = made(steps=[st(1, "Write a.py", [3, 99, 1, -4]), st(2, "Write b.py", [1]), st(3, "Write c.py", [2, "x"])])
        got = []
        while (i := p.next_item(t)) and i in rows:
            got.append(i["what"])
            p.finish(t, i, "ok")
        self.assertEqual(sorted(got), ["Write a.py", "Write b.py", "Write c.py"])
        t = Trail(script())
        a = t.add("a", needs=[2])
        t.add("b", needs=[1])
        self.assertIs(p.next_item(t), a)              # somebody else put a circle in

    def test_a_wished_thing_without_a_step_gets_one(self):
        t, _, rows, _ = made(things=[{"thing": "the program", "seen_by": "it runs"}, {"thing": "a manual in manual.md", "seen_by": "manual.md"}], steps=[st(1, "Write a.py"), st(2, "Test a.py", [1])])
        self.assertEqual(rows[-1]["what"], "a manual in manual.md")

    def test_only_what_really_stands_there_is_believed(self):
        t, top, _, ask = made(known="a.exe\nnotes.txt", there=[{"name": "a.exe", "use": "the program"}, {"name": "b.dll", "use": "made up"}], steps=[st(1, "Write a.py"), st(2, "Test a.py", [1])])
        self.assertEqual(top["there"], ["a.exe: the program"])

    def test_buying_sending_deleting_seen_by_the_app_itself(self):
        t, _, rows, _ = made(steps=[st(1, "Write shop.py"), st(2, "Publish shop.py on the server", [1]), st(3, "Sort the files, then delete the old copies", [1]), st(4, "Write a script that can delete files", [1])])
        self.assertEqual([r["act"] for r in rows if r["act"]], ["sends or publishes", "deletes"])
        self.assertFalse(any(t.items[n - 1]["act"] for n in rows[-1]["needs"]))

    def test_it_said_deleting_but_no_step_shows_it(self):
        t, _, rows, _ = made(his=[{"what": "throwing away the doubles", "is": "deletes"}], steps=[st(1, "Write a list of all files", kind="research"), st(2, "Clean up the folder", [1])])
        self.assertEqual([r["kind"] for r in rows], ["research", "ask the user", "make"])
        self.assertIn(rows[1]["id"], rows[2]["needs"])


class Walk(unittest.TestCase):
    def test_no_means_shut_and_the_rest_goes_on(self):
        t, _, rows, ask = made(steps=[st(1, "Install Ghidra", kind="install"), st(2, "Run Ghidra once", [1], "try out"), st(3, "Write the readme")])
        gate = p.next_item(t)
        self.assertRaises(ValueError, p.finish, t, gate, "the model says yes")
        self.assertIs(p.next_item(t, skip={gate["id"]}), rows[3])
        self.assertFalse(p.answer(t, gate, ""))
        self.assertFalse(p.closed(gate))
        self.assertFalse(p.answer(t, gate, "yes, but not on this computer"))
        self.assertEqual(p.blocked(t), [rows[1]])
        self.assertIs(p.next_item(t), rows[3])
        p.finish(t, rows[3], "readme.md")
        self.assertIsNone(p.next_item(t))
        ask2 = script(changes=[{"id": rows[1]["id"], "do": "change", "what": "Unpack the portable Ghidra folder", "short": "Portable Ghidra", "done_when": "it starts", "kind": "make", "does": "nothing of these", "detail": True, "why": "no installing"}])
        p.revise(ask2, t, rows[1], "yes, but not on this computer")
        new = p.next_item(t)
        self.assertEqual(new["act"], "installs")      # the other way is shown to him before it is gone
        self.assertTrue(p.answer(t, new, "yes"))
        self.assertIs(p.next_item(t), rows[1])

    def test_after_a_no_he_is_asked_once_more_then_it_is_dropped(self):
        for second in ("yes", "no"):
            t, _, rows, _ = made(steps=[st(1, "Install Ghidra", kind="install"), st(2, "Run Ghidra once", [1], "try out")])
            p.answer(t, p.next_item(t), "no")
            self.assertEqual(p.blocked(t), [rows[1]])
            again = p.revise(script(), t, rows[1], "no")[0]
            self.assertIs(p.next_item(t), again)
            p.answer(t, again, second)
            if second == "yes":
                self.assertIs(p.next_item(t), rows[1])
            else:
                p.revise(script(), t, rows[1], "no")
                self.assertEqual(rows[1]["state"], "dropped")
                self.assertIs(p.next_item(t), rows[2])

    def test_a_yes_is_no_yes(self):
        for text, want in (("yes", True), ("ok go ahead", True), ("Go!", True), ("go to the shop", False), ("no", False), ("yes if it is free", False), ("ok, which one?", False), ("only ghidra", False)):
            t, _, rows, _ = made(steps=[st(1, "Install Ghidra", kind="install"), st(2, "Run it", [1])])
            self.assertEqual(p.answer(t, rows[0], text), want, text)

    def test_a_new_name_wants_a_new_yes(self):
        t, _, rows, ask = made(steps=[st(1, "Install Ghidra", kind="install", detail=False), st(2, "Run Ghidra once", [1])])
        p.answer(t, rows[0], "yes")
        kids = p.split(script(steps=[st(1, "Install Ghidra 11", kind="install"), st(2, "Install the Java runtime", [1], "install")]), t, rows[1])
        self.assertEqual([k["kind"] for k in kids], ["install", "ask the user", "install"])
        self.assertIn("Java", kids[1]["what"])

    def test_parents_close_and_dropped_ones_do_not_block(self):
        t, top, rows, _ = made(steps=[st(1, "Write a.py", detail=False), st(2, "Test a.py", [1])])
        kids = p.split(script(steps=[st(1, "Write the reader"), st(2, "Write the writer", [1])]), t, rows[0])
        self.assertIs(p.next_item(t), kids[0])
        p.finish(t, kids[0], "reader.py", "mind the BOM")
        kids[1].update(state="dropped", result="dropped: not needed")
        self.assertIs(p.next_item(t), rows[1])
        self.assertEqual((rows[0]["state"], rows[0]["learnt"]), ("works", "mind the BOM"))
        p.finish(t, rows[1], "runs", shown=False)
        self.assertIsNone(p.next_item(t))
        self.assertEqual(top["state"], "taken as done")

    def test_not_deeper_than_four(self):
        t, top, rows, _ = made(steps=[st(1, "Write a.py", detail=False), st(2, "Test a.py", [1])])
        item, n = rows[0], 0
        while True:
            got = p.split(script(steps=[st(1, f"Write part {n} of it", detail=False), st(2, f"Try part {n} really", [1])]), t, item)
            if not got:
                break
            item, n = got[0], n + 1
        self.assertEqual((n, p.level(t, item), item["detail"]), (2, 4, True))

    def test_split_knows_what_was_learnt_and_asks_nothing_twice(self):
        t, _, rows, _ = made(unknown=[{"question": "Which library reads such files?", "why": ""}], steps=[st(2, "Write the reader", [1], detail=False), st(3, "Test the reader", [2])])
        p.finish(t, rows[0], "pefile reads them", "use version 2023")
        ask = script(unknown=[{"question": "Which library reads such files?", "why": ""}], steps=[st(1, "Write reader.py"), st(2, "Write tests", [1])])
        kids = p.split(ask, t, rows[1])
        self.assertIn("pefile reads them Learnt: use version 2023", ask.asked[-1][1])
        self.assertEqual(whats(kids), ["Write reader.py", "Write tests"])


class Revise(unittest.TestCase):
    def setUp(self):
        self.t, self.top, self.rows, _ = made(steps=[st(1, "Look up the tool", kind="research"), st(2, "Write a.py", [1]), st(3, "Write b.py", [2]), st(4, "Test all", [3])])
        p.finish(self.t, self.rows[0], "a tool does all of b already")

    def ch(self, n, do, what="", **more):
        return {"id": n, "do": do, "what": what, "short": what, "done_when": "seen", "kind": "make", "does": "nothing of these", "detail": True, "why": "because", **more}

    def test_later_ones_change_done_ones_and_his_words_never(self):
        a, b, c = (r["id"] for r in self.rows[1:])
        ask = script(changes=[self.ch(self.rows[0]["id"], "drop"), self.ch(self.top["id"], "change", "something else"), self.ch(77, "drop"), self.ch(b, "drop", why=""), self.ch(a, "change", "Write a.py with the tool"), self.ch(a, "add after", "Write the config")])
        got = p.revise(ask, self.t, self.rows[0], "the tool does b")
        self.assertEqual(self.rows[0]["state"], "works")
        self.assertEqual(self.top["what"], "build the thing")
        self.assertEqual((self.rows[2]["state"], self.rows[2]["result"]), ("dropped", "dropped: the tool does b"))
        self.assertEqual((self.rows[1]["what"], self.rows[1]["was"]), ("Write a.py with the tool", ["Write a.py"]))
        order = []
        while (i := p.next_item(self.t)):
            order.append(i["what"])
            p.finish(self.t, i, "ok")
        self.assertEqual(order, ["Write a.py with the tool", "Write the config", "Test all"])
        self.assertEqual(len(got), 3)

    def test_nothing_to_change(self):
        self.assertEqual(p.revise(script(changes=[]), self.t, self.rows[0], "all well"), [])
        self.assertEqual(len(p.kids(self.t, self.top)), 4)

    def test_stuck_and_nobody_knows_then_he_is_asked(self):
        a = self.rows[1]
        got = p.revise(script(changes=[self.ch(999, "change", "x")]), self.t, a, "the compiler is missing")
        self.assertEqual(got[0]["kind"], "ask the user")
        self.assertIs(p.next_item(self.t), got[0])
        self.assertTrue(p.answer(self.t, got[0], "take the other compiler"))
        self.assertIs(p.next_item(self.t), a)
        self.assertIn("take the other compiler", p.brief(self.t, a))

    def test_something_is_missing_before(self):
        a = self.rows[1]
        p.revise(script(changes=[self.ch(a["id"], "add before", "Install MinGW", kind="install")]), self.t, a, "no compiler")
        first = p.next_item(self.t)
        self.assertEqual(first["act"], "installs")
        p.answer(self.t, first, "yes")
        self.assertEqual(p.next_item(self.t)["what"], "Install MinGW")

    def test_dropping_the_question_opens_nothing(self):
        a = self.rows[1]
        p.revise(script(changes=[self.ch(a["id"], "add before", "Install MinGW", kind="install")]), self.t, a, "no compiler")
        gate = p.next_item(self.t)
        p.revise(script(changes=[self.ch(gate["id"], "drop")]), self.t, a, "too many questions")
        self.assertEqual(p.next_item(self.t)["act"], "installs")
        self.assertIsNot(p.next_item(self.t), gate)


class Take(unittest.TestCase):
    def test_a_clean_list_asks_nobody_and_keeps_his_words(self):
        ask = script()
        t = Trail(ask)
        top = p.take(t, "Here is my plan:\n\n1. Research which decompiler fits\n2. Install it\n   - with Java\n3. [x] Write the loader\n   Done when: it loads a.exe\n4. Test it with `a.exe`\n")
        rows = p.kids(t, top)
        self.assertEqual(ask.asked, [])
        self.assertEqual([r["what"] for r in rows if not r["act"]], ["Research which decompiler fits", "Install it", "Write the loader\nDone when: it loads a.exe", "Test it with `a.exe`"])
        self.assertEqual([r["kind"] for r in rows], ["research", "ask the user", "install", "make", "try out"])
        self.assertEqual(rows[3]["state"], "taken as done")
        self.assertEqual(rows[3]["done_when"], "it loads a.exe")
        self.assertEqual(whats(p.kids(t, rows[2])), ["with Java"])

    def test_headings_become_parents(self):
        t = Trail(script())
        top = p.take(t, "# Rebuild it\n\n## Phase 1: look\n- find the entry point\n- list the functions\n\n## Phase 2: write\n- write main.py\n- run it\n")
        self.assertEqual(top["what"], "Rebuild it")
        self.assertEqual(whats(p.kids(t, top)), ["Phase 1: look", "Phase 2: write"])
        self.assertEqual(p.next_item(t)["what"], "find the entry point")

    def test_free_text_is_cut_up_and_only_his_words_count(self):
        text = "First we look which tool fits. Then we write the loader, and in the end it runs on a.exe."
        ask = script(steps=[{"words": "First we look which tool fits."}, {"words": "Then we write the loader"}, {"words": "buy a book"}, {"words": "in the end it runs on a.exe."}])
        t = Trail(ask)
        self.assertEqual(whats(p.kids(t, p.take(t, text))), ["First we look which tool fits.", "Then we write the loader", "in the end it runs on a.exe."])
        self.assertIsNone(p.take(Trail(script()), "hello there"))


# ---------- the whole Ghidra job ----------
STEPS = {
    "": [st(4, "Decide which programs are used for taking apart, and which language the new program is written in", [1, 2, 3], "decide"), st(5, "Install the chosen decompiler and what it needs", [4], "install", False), st(6, "Install the tools that let the app drive the decompiler without its window", [5], "install", False),
         st(7, "Try the way of working on one small function, and add what is missing", [6], "try out", False), st(8, "Write the way of working down as one script that can be repeated for every function", [7], "make"), st(9, "Recode all functions from the output", [8], "make", False), st(10, "Compare the new program with the old one on the same inputs", [9], "try out")],
    "Install the chosen": [st(1, "Install Java 21", kind="install"), st(2, "Unpack Ghidra 11.2 and start it once", [1], "install", done="the window of Ghidra opens")],
    "Install the tools": [st(1, "Install pyghidra", kind="install"), st(2, "Open calc.exe with pyghidra and print the number of functions", [1], "try out", done="a number of functions is printed")],
    "Try the way": [st(1, "Decompile the function at the entry point to C", kind="try out"), st(2, "Recode this function in Python and compare the results", [1])],
    "Recode all": [st(1, "Write all functions into functions.csv, with who calls whom"), st(2, "Recode the arithmetic functions", [1]), st(3, "Recode reading the input", [1]), st(4, "Recode the window and put all together", [2, 3], detail=False)],
    "Recode the window": [st(1, "Recode the window with tkinter"), st(2, "Write main.py that joins all parts", [1])],
}
RESULTS = {"Which": ("Ghidra is free and gives C for x86; alternatives: IDA Free, Binary Ninja", "Ghidra 11.2 wants Java 21"), "What kind": ("calc.exe is a 32 bit C++ program, not packed", ""), "Decide": ("Ghidra 11.2 with Java 21, driven by pyghidra; the new program in Python", ""),
           "Open calc.exe": ("412 functions", "analysis must be run before the count, else it says 0"), "Decompile": ("entry.c, 40 lines", "library functions are named by Ghidra, they need no recoding"), "Write all": ("functions.csv: 412, of them 37 are not from a library", "only 37 functions must be recoded")}


def ghidra(question):
    part = question.partition("THIS PART of the job:\n")[2]
    return next((v for k, v in STEPS.items() if k and part.startswith(k)), STEPS[""])


class Whole(unittest.TestCase):
    def test_from_the_prompt_to_the_last_item(self):
        first = lambda rows: lambda q: [] if "THIS PART" in q else rows
        ask = script(size="long job", things=[{"thing": "a new program that does the same as calc.exe", "seen_by": "both give the same output for the same input"}], there=[{"name": "calc.exe", "use": "the program to take apart"}], steps=ghidra,
                     unknown=first([{"question": "Which decompilers can take such a program apart, and what do they need?", "why": "the programs"}, {"question": "What kind of program is calc.exe, and is it packed?", "why": "the way of working"}]),
                     his=first([{"what": "Must the new program look the same, or only do the same?", "is": "a choice only the user can make"}, {"what": "Installing the decompiler", "is": "installs"}]))
        t = Trail(ask)
        top = p.start(ask, t, GHIDRA, "calc.exe  1.2 MB\nWindows 11, Python 3.12")
        shown, briefs, order = ["THE PLAN AT THE START\n" + p.tree(t)], [], []
        for _ in range(80):
            i = p.next_item(t)
            if not i:
                break
            if i["kind"] == "ask the user":
                order.append(i)
                p.answer(t, i, "yes" if i["act"] else "only do the same")
                continue
            if i["detail"] is False and p.split(ask, t, i):
                continue
            b = p.brief(t, i)
            self.assertLessEqual(len(b), 3600)
            self.assertIn(GHIDRA, b)
            self.assertEqual(b.count("<== YOU ARE HERE"), 1)
            briefs.append(b)
            for n in i["needs"]:
                self.assertTrue(p.closed(t.items[n - 1]))
            order.append(i)
            p.finish(t, i, *next((v for k, v in RESULTS.items() if i["what"].startswith(k)), (f"done: {i['short'][:40]}", "")))
        shown += ["THE PLAN AT THE END\n" + p.tree(t), "WHAT THE WORKER OF ONE STEP SEES\n" + next(b for b in briefs if "YOUR STEP NOW, only this one: Recode the arithmetic" in b)]
        print("\n\n" + "\n\n".join(shown))
        self.assertEqual(top["state"], "works")
        self.assertEqual(top["what"], GHIDRA)
        self.assertEqual(order[-1]["what"], STEPS[""][-1]["what"])
        for i in order:                               # nothing was installed without his yes standing before it
            if i.get("does") == "installs":
                self.assertTrue(any(g["act"] == "installs" and g["allowed"] and order.index(g) < order.index(i) for g in order if g.get("act")))
        self.assertIn('The user answered: "only do the same"', next(b for b in briefs if "only this one: Recode the window with" in b))
        self.assertIn("only 37 functions must be recoded", next(b for b in briefs if "only this one: Recode reading the input" in b))

    def test_a_brief_stays_small(self):
        t, top, rows, _ = made(prompt="word " * 3000, steps=[st(n, f"Write module m{n}.py " + "x" * 60, list(range(1, n))[-7:]) for n in range(1, 11)])
        for r in rows[:-1]:
            p.finish(t, r, "result " * 300, "learnt " * 100)
        b = p.brief(t, rows[-1])
        self.assertLess(size([{"content": b}]), 1220)
        self.assertIn("m10.py", b)
        self.assertIn("YOU ARE HERE", b)


class Rubbish(unittest.TestCase):
    """Whole jobs with thrown dice for a model: every job ends, and nothing is installed, bought, sent or deleted without his yes. PLAN_SEEDS=150 for more."""
    WHAT = ["Install Ghidra", "Write a.py", "Plan it", "", "Delete the old files", "Run a.py", "Recode part", "Look up x tool", "Publish it", "Understand", "Ask the user which one"]

    def dice(self, r, s):
        if r.random() < .04:
            return r.choice([None, "x", 7, [], {}])
        if "enum" in s:
            return r.choice(s["enum"])
        kind = s.get("type")
        return (r.randint(-1, 40) if kind == "integer" else r.random() < .6 if kind == "boolean" else r.choice(self.WHAT) + r.choice(["", f" {r.randint(1, 30)}"]) if kind == "string" else
                [self.dice(r, s["items"]) for _ in range(r.randint(0, 14))] if kind == "array" else {k: self.dice(r, v) for k, v in s["properties"].items() if r.random() > .03})

    def test_any_rubbish_ends(self):
        for seed in range(int(os.environ.get("PLAN_SEEDS") or 40)):
            r = random.Random(seed)

            def ask(q, s, system=""):
                if r.random() < .05:
                    raise ValueError("no")
                return self.dice(r, s)
            t = Trail(ask)
            top = p.begin(t, "do the big job")
            p.plan(ask, t, top, "a.exe")
            for _ in range(1500):
                i = p.next_item(t)
                if not i:
                    if not p.blocked(t):
                        break
                    p.revise(ask, t, p.blocked(t)[0], "he said no")
                    continue
                way = [i, *p.above(t, i)]
                if i.get("does"):
                    self.assertTrue(any(g.get("act") == i["does"] and g["allowed"] for x in way for g in (p.get(t, n) for n in p.reach(t, x.get("needs") or []))), (seed, i))
                if i["kind"] == "ask the user":
                    p.answer(t, i, r.choice(["yes"] * 8 + ["no", "use y"]))
                elif i["detail"] is False and p.split(ask, t, i):
                    pass
                elif r.random() < .04:
                    p.revise(ask, t, i, "it fails")
                else:
                    self.assertLessEqual(len(p.brief(t, i)), 3650)
                    p.finish(t, i, "res", "l" if r.random() < .3 else "")
                    if r.random() < .03:
                        p.revise(ask, t, i, "other result")
            self.assertTrue(p.closed(top), seed)
            self.assertEqual(top["what"], "do the big job")
            self.assertLessEqual(max(p.level(t, x) for x in t.items), 4)


if __name__ == "__main__":
    unittest.main()
