"""THE RUNNER FOR LONG JOBS, all in one chat, with scripted answers: no model, nothing is installed, every run in a folder of its own."""
import json
import re
import tempfile
import unittest
from pathlib import Path

from core import planner, trail_close, trail_job, trail_one, trail_view
from core.trail import NOTE, Trail, size
from tests.test_planner import script, st

TOOLS = [{"type": "function", "function": {"name": n, "description": n, "parameters": {"type": "object", "required": [r], "properties": {r: {"type": "string"}}}}} for n, r in (("read_file", "path"), ("web_fetch", "url"), ("run_command", "command"), ("write_file", "path"))]
PAGE = "Ghidra 11.3 needs a Java 21 JDK.\nThe headless run is called analyzeHeadless.bat.\nIt is free."
ON = {"looks_at": "the thing", "is": trail_close.ON, "why": ""}
OFF = {"looks_at": "the source of a training library", "is": trail_close.OFF, "why": "it is not the server"}


def tool(name, **a):
    return {"text": "", "calls": [{"id": "", "name": name, "arguments": json.dumps(a)}]}


def said(text):
    return {"text": text, "calls": []}


def fact(text, line="", call=0):
    return {"fact": text, "line": line, "call": call}


def shut(*facts, state=trail_close.DONE, missing="", learnt="", files=()):
    return {"facts": list(facts), "learnt": learnt, "files": list(files), "missing": missing, "state": state}


def step(messages):
    """The note the step now begins with."""
    return next(str(m["content"]) for m in reversed(messages) if "YOUR STEP NOW" in str(m.get("content")))


def whole(messages):
    return "\n".join(str(m.get("content")) for m in messages)


class Side:
    """The side questions. plan: what core/planner.py asks (see script in test_planner). close, drift: a list, used up one by one, the last one stays; or a function of the question."""
    def __init__(self, close=(), drift=(), fits="the plan still fits", leave="go on with it", look="works", about=(), kind=(), **plan):
        self.plan, self.close, self.drift, self.fits, self.leave, self.look, self.about, self.kind, self.asked = script(**{"things": [{"thing": "the thing", "seen_by": "it runs"}], **plan}), close, drift, fits, leave, look, about, kind, []

    def next(self, rows, question, other):
        if callable(rows):
            return rows(question)
        rows = rows or [other]
        n = sum(k == self.now for k, _ in self.asked) - 1
        return rows[min(n, len(rows) - 1)]

    def __call__(self, question, shape, system=""):
        p = shape["properties"]
        self.now = "close" if "facts" in p else "drift" if "looks_at" in p else "about" if "about" in p else "park" if "stands" in p else "kind" if shape is trail_one.HEARD else "leave" if p.get("is") == trail_job.LEAVE["properties"]["is"] else "fits" if p.get("is") == trail_job.FITS["properties"]["is"] else "look" if any(k.startswith("item_") for k in p) else "plan"
        self.asked.append((self.now, question))
        if self.now == "close":
            return self.next(self.close, question, shut(fact("it is done")))
        if self.now == "drift":
            return self.next(self.drift, question, ON)
        if self.now == "about":
            return {"about": self.next(self.about, question, "something new")}
        if self.now == "kind":
            return {"is": self.next(self.kind, question, trail_one.WORK)}
        if self.now == "park":
            return {"stands": "half of it is written", "next": "write the other half"}
        if self.now == "leave":
            return {"is": self.leave}
        if self.now == "fits":
            return {"why": "", "is": self.fits}
        if self.now == "look":
            calls = re.findall(r"call (\d+): ran", question)
            return {k: {"changed_by": 1, "line": "OK it ran", "call": int(calls[-1]) if calls else 0, "state": self.look if calls else "changed"} for k in p}
        return self.plan(question, shape, system)

    def count(self, name):
        return sum(k == name for k, _ in self.asked)


class Runs(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name)
        self.ran, self.chats = [], []

    def execute(self, call):
        a = json.loads(call["arguments"])
        self.ran.append((call["name"], a))
        if call["name"] == "web_fetch":
            return PAGE
        if call["name"] == "write_file":
            (self.root / a["path"]).write_text(a.get("content", ""), encoding="utf-8")
            return "Saved"
        if call["name"] == "read_file":
            return (self.root / a["path"]).read_text(encoding="utf-8")
        return "error: exit code 1\nValueError: no" if a["command"] == "bad" else "OK it ran"

    def job(self, side, turns, tell=lambda q: None, name="job.json", **more):
        """turns: a list of what the worker says, or a function of its messages."""
        def worker(messages, tools):
            self.chats.append(json.loads(json.dumps(messages)))
            self.assertFalse([k for m in messages for k in m if k.startswith("_")])
            got = turns(messages) if callable(turns) else turns.pop(0) if len(turns) > 1 or not isinstance(turns[0], dict) or turns[0]["calls"] else turns[0]      # the last word is said again when it is asked again
            if isinstance(got, BaseException):
                raise got
            return json.loads(json.dumps(got))
        return trail_job.Job(self.root / name, side, worker, self.execute, tell, tools=TOOLS, folder=self.root / "notes", root=str(self.root), **more)

    def by(self, job, what):
        return next(i for i in job.outer.items if what in i["what"])

    def steady(self):
        """Inside one step nothing that was sent before changes: the server reads only what is new. And the chat stays one chat."""
        for a, b in zip(self.chats, self.chats[1:]):
            self.assertEqual(b[:2], a[:2])
            if step(a) == step(b):
                self.assertEqual(b[:len(a)], a)

    def begun(self):
        """The first chat that was sent for each step."""
        out = []
        for c in self.chats:
            if not out or step(out[-1]) != step(c):
                out.append(c)
        return out

    # ---------- the walk ----------
    def test_a_normal_walk(self):
        side = Side(unknown=[{"question": "Which Java does Ghidra need?", "why": "the setup"}], steps=[st(2, "Write the converter conv.py", [1]), st(3, "Try the converter conv.py on a file", [2], "try out")],
                    close=[shut(fact("Ghidra 11.3 needs Java 21", "Ghidra 11.3 needs a Java 21 JDK.", 1), learnt="the 64 bit one"), shut(fact("conv.py is there")), shut(fact("it runs", "OK it ran", 1))])
        job = self.job(side, [tool("web_fetch", url="http://x"), said("Java 21, says the page."), tool("write_file", path="conv.py", content="x"), tool("run_command", command="python conv.py"), said("written"), tool("run_command", command="python conv.py a"), said("it runs")])
        job.begin("Find out how it works and make a converter")
        self.assertEqual(job.run(), trail_job.OVER)
        java, conv, tried = self.by(job, "Which Java"), self.by(job, "Write the conv"), self.by(job, "Try the conv")
        self.assertEqual([x["state"] for x in (java, conv, tried)], ["works"] * 3)
        self.assertNotIn(trail_close.UNSHOWN, java["result"])
        begun = self.begun()
        self.assertEqual(len(begun), 3)
        self.assertEqual({c[1]["content"] for c in self.chats}, {"Find out how it works and make a converter"})      # one chat, his words stay as they are
        self.assertIn("Ghidra 11.3 needs Java 21", step(begun[1]))
        self.assertIn("the 64 bit one", step(begun[1]))
        self.assertIn("YOUR STEP NOW, only this one: Which Java", whole(begun[1]))      # there is room: what was read stays
        self.assertIn("Step 2 (Which Java does Ghidra need?) is over", whole(begun[1]))
        self.assertIn("Java 21, says the page.", whole(begun[1]))        # the last exchanges stay a while
        self.assertFalse(any(step(c).startswith(NOTE) for c in begun))   # else core/trail.py throws it away when it clips
        self.assertEqual((self.root / "notes" / "calls" / "1.txt").read_text(encoding="utf-8"), PAGE)
        note = (self.root / java["note"]).read_text(encoding="utf-8")
        self.assertIn("web_fetch http://x", note)
        self.assertIn("Java 21, says the page.", note)
        self.assertIn(java["note"], java["result"])
        self.steady()
        self.assertIn("side trip" if java["trips"] else "=> ", trail_job.told(job))

    def test_a_question_that_stays_unanswered_by_the_model_does_not_stop_it(self):
        def broken(question):
            raise ValueError("no json")
        job = self.job(Side(steps=[], close=broken), [tool("run_command", command="x"), said("all is well")])
        job.begin("make the thing")
        self.assertEqual(job.run(), trail_job.OVER)
        self.assertIn(f"all is well {trail_close.UNSHOWN}", job.outer.items[0]["result"])

    # ---------- the user ----------
    def with_choice(self, tell, **more):
        side = Side(his=[{"what": "which colour it gets", "is": "a choice only the user can make"}], steps=[st(2, "Paint it in that colour", [1]), st(3, "Write the manual for it", [], "write down")], close=[shut(fact("done"))])
        side.plan = script(things=[], his=[{"what": "which colour it gets", "is": "a choice only the user can make"}], steps=[st(2, "Paint it in that colour", [1]), st(3, "Write the manual for it", [], "write down")])
        return self.job(side, lambda m: said("done"), tell, **more)

    def test_he_is_away_and_the_rest_goes_on(self):
        job = self.with_choice(lambda q: None)
        job.begin("paint the thing")
        self.by_hand(job)
        self.assertEqual(job.run(), trail_job.WAITS)
        self.assertTrue(planner.closed(self.by(job, "manual")))
        self.assertFalse(planner.closed(self.by(job, "Paint it")))
        q = job.questions()
        self.assertEqual(len(q), 1)
        again = self.with_choice(lambda q: self.fail("he has answered already"))
        self.assertEqual(again.status, trail_job.WAITS)
        self.assertEqual(again.questions(), q)
        again.answer(q[0]["id"], "blue")
        self.assertEqual(again.run(), trail_job.OVER)
        self.assertIn("blue", step(self.chats[-1]))

    def by_hand(self, job):
        """The manual needs nothing from him: without this the planner lets every step wait for the question."""
        plan = job.make_plan

        def planned(top):
            plan(top)
            self.by(job, "manual")["needs"].clear()
        job.make_plan = planned

    def test_he_says_no(self):
        def changes(question):
            self.assertIn("nothing new on my pc", question)
            n = int(re.search(r"Item (\d+) \(", question)[1])
            return [{"id": n, "do": "change", "why": "he said no", "what": "Use the program that is there already", "short": "use what is there", "done_when": "it runs", "kind": "make", "does": "nothing of these", "detail": True}]
        side = Side(steps=[st(1, "Install Ghidra", kind="install", does="installs"), st(2, "Take the program apart", [1])], changes=changes)
        asked = []
        job = self.job(side, lambda m: said("done"), lambda q: asked.append(q) or ("no, nothing new on my pc" if len(asked) < 2 else "yes"))
        job.begin("take it apart")
        self.assertEqual(job.run(), trail_job.OVER)
        self.assertEqual(len(asked), 2)
        self.assertIn("Use the program that is there", asked[1])      # after a no he sees the other way before it is gone
        self.assertFalse(any("Install Ghidra" in step(c).split("YOUR STEP NOW")[1] for c in self.chats))
        self.assertEqual(self.by(job, "Use the program")["state"], "taken as done")

    def test_the_worker_asks_him(self):
        side = Side(steps=[], close=[shut(state=trail_close.HIS, missing="Which of the two folders?"), shut(fact("it is made"))])
        job = self.job(side, [tool("run_command", command="x"), said("Which folder?"), said("made in the second")], lambda q: "the second")
        job.begin("make the thing")
        self.assertEqual(job.run(), trail_job.OVER)
        self.assertIn("the second", self.chats[-1][-1]["content"])
        self.steady()

    def test_the_worker_asks_him_and_he_is_away(self):
        side = Side(steps=[st(1, "Copy the photos"), st(2, "Write the list")], close=[shut(state=trail_close.HIS, missing="Which of the two folders?"), shut(fact("it is made"))])
        job = self.job(side, lambda m: said("ok"))
        job.begin("make the thing with photos")
        job.run()
        self.assertEqual(job.status, trail_job.WAITS)
        self.assertIn("Which of the two folders?", job.questions()[0]["question"])
        job.answer(job.questions()[0]["id"], "the red one")
        self.assertEqual(job.run(), trail_job.OVER)
        self.assertTrue(any("the red one" in step(c) and "begun before" in step(c) and "half of it is written" in step(c) for c in self.chats))

    # ---------- a restart ----------
    def test_a_restart_in_the_middle_of_an_item(self):
        side = Side(steps=[], close=[shut(fact("Java 21", "needs a Java 21 JDK", 1))])
        job = self.job(side, [tool("web_fetch", url="http://x"), tool("run_command", command="one"), ConnectionError("the server is gone")])
        job.begin("make the thing")
        with self.assertRaises(ConnectionError):
            job.run()
        new = self.job(side, [said("Java 21")])
        self.assertEqual(new.cur["item"], 1)
        self.assertEqual(new.inner.kept[1], PAGE)
        self.assertEqual(new.run(), trail_job.OVER)
        self.assertEqual(self.chats[3], self.chats[2])        # the very same chat goes on
        self.assertEqual(len(self.ran), 2)
        self.assertNotIn(trail_close.UNSHOWN, new.outer.items[0]["result"])

    def test_cut_off_while_a_command_ran(self):
        side, first = Side(steps=[]), self.execute
        self.execute = lambda call: (_ for _ in ()).throw(KeyboardInterrupt())
        job = self.job(side, [tool("run_command", command="install it")])
        job.begin("make the thing")
        with self.assertRaises(KeyboardInterrupt):
            job.run()
        self.execute = first
        new = self.job(side, [said("I looked: it is there")])
        new.run()
        self.assertEqual(self.ran, [])                # not simply done again
        self.assertIn("nobody knows how far it came", self.chats[1][-1]["content"])

    def test_stop_and_the_last_word_is_not_asked_again(self):
        side, stop = Side(steps=[]), [False]
        job = self.job(side, lambda m: stop.__setitem__(0, len(m) > 3) or (said("made") if len(m) > 3 else tool("run_command", command="x")), stopped=lambda: stop[0])
        job.begin("make the thing")
        self.assertEqual(job.run(), trail_job.HALT)
        self.assertEqual(self.job(side, []).run(), trail_job.OVER)

    def test_everything_survives_the_file(self):
        t = trail_close.Inner(None)
        t.faults, t.good, t.kept = {"x": {"keys": {"a", "b"}, "times": 1}}, {"q"}, {3: "three"}
        u = trail_job.fill(trail_close.Inner(None), json.loads(json.dumps(trail_job.dump(t))))
        self.assertEqual((u.faults, u.good, u.kept), (t.faults, t.good, t.kept))

    # ---------- stuck, drift, lies ----------
    def test_a_stuck_item_goes_another_way_and_then_to_him(self):
        def changes(question):
            n = int(re.search(r"Item (\d+) \(", question)[1])
            changes.n = getattr(changes, "n", 0) + 1
            return [{"id": n, "do": "change", "why": "other way", "what": f"Unpack it with tool number {changes.n}", "short": "unpack", "done_when": "", "kind": "make", "does": "nothing of these", "detail": True}]
        side = Side(steps=[st(1, "Unpack the thing"), st(2, "Write the list", [1])], changes=changes, leave="leave it out", close=lambda q: shut(state=trail_close.NO, missing="the file is locked") if "Unpack" in q.split("It is done when")[0] else shut(fact("written")))
        job = self.job(side, lambda m: said("no way") if "YOUR STEP NOW, only this one: Unpack" in step(m) else said("written"), lambda q: "leave it out then")
        job.begin("unpack and list")
        self.assertEqual(job.run(), trail_job.OVER)
        self.assertEqual(changes.n, 2)
        self.assertEqual(self.by(job, "tool number 2")["state"], "dropped")
        self.assertEqual(self.by(job, "Write the list")["state"], "taken as done")
        self.assertTrue(any("Tried before: the file is locked" in step(c) for c in self.chats))
        self.assertEqual(len(list((self.root / "notes").glob("*.md"))), 4)

    def test_a_part_is_missing(self):
        side = Side(steps=[], close=[shut(state=trail_close.PART, missing="the second file"), shut(fact("both are there"))])
        job = self.job(side, [tool("run_command", command="x"), said("one"), said("two")])
        job.begin("make two files")
        self.assertEqual(job.run(), trail_job.OVER)
        self.assertIn("Missing: the second file", self.chats[2][-1]["content"])

    def test_drift(self):
        side = Side(unknown=[{"question": "Which flags does the running server use?", "why": "speed"}], steps=[st(2, "Write them down", [1], "write down")], drift=[OFF, ON], close=[shut(fact("Java 21", "Java 21 JDK", 1))])
        n = [0]

        def turns(m):
            n[0] += 1
            return tool("web_fetch", url=f"http://x/{n[0]}") if n[0] <= 14 else said("Java 21")
        job = self.job(side, turns)
        job.begin("which flags are used")
        self.assertEqual(job.run(), trail_job.OVER)
        self.assertIn("You are not on your step any more", self.chats[12][-1]["content"])
        self.assertIn("Which flags does the running server use?", self.chats[12][-1]["content"])
        self.assertEqual(side.count("drift"), 2)
        self.steady()

    def test_drifting_twice_is_stuck(self):
        side = Side(unknown=[{"question": "Which flags does the running server use?", "why": "speed"}], steps=[st(2, "Write them down", [1], "write down")], drift=[OFF, OFF, ON], close=[shut(fact("a library has flags"))],
                    changes=lambda q: [{"id": 2, "do": "change", "why": "x", "what": "Look at the command line of the running server", "short": "look", "done_when": "", "kind": "research", "does": "nothing of these", "detail": True}])
        job = self.job(side, lambda m: said("the library says so"))
        job.begin("which flags are used")
        self.assertEqual(job.run(), trail_job.OVER)
        item = self.by(job, "command line")
        self.assertEqual(item["was"], ["Which flags does the running server use?"])
        self.assertTrue(any("lost its way" in x for x in item["tried"]))

    def test_lies_are_marked(self):
        facts = [fact("Ghidra needs Java 21", "Ghidra 11.3 needs a Java 21 JDK.", 7), fact("It costs 90 dollars", "It costs 90 dollars.", 1), fact("Version 12.9 is the newest", "It is free.", 1), fact("The test passed", "ALL TESTS PASSED", 2)]
        side = Side(steps=[], close=[shut(*facts)])
        real = self.execute
        self.execute = lambda c: "ALL TESTS PASSED" if c["name"] == "run_command" else real(c)
        job = self.job(side, [tool("web_fetch", url="http://x"), tool("run_command", command="echo ALL TESTS PASSED"), said("so it is")])
        job.begin("what does it need")
        job.run()
        item = job.outer.items[0]
        self.assertEqual([f["call"] for f in item["facts"]], [1, 0, 0, 0])      # a wrong number is put right; a line that is not there, a number that is not there, and what it typed itself
        self.assertEqual(item["result"].count(trail_close.UNSHOWN), 3)
        self.assertEqual(item["state"], "taken as done")

    def test_the_record_shows_lines_without_a_common_word(self):
        t = trail_close.Inner(None)
        t.note({"name": "read_file", "arguments": json.dumps({"path": "n.txt"})}, "1| 12.01. fuel 61,20\n2| tyres 412 euro")
        self.assertIn("\ntyres 412 euro", trail_close.record(t, {"what": "Read everything", "kind": "research"}, "done"))

    def test_from_its_head_it_is_marked_not_sent_back(self):
        side = Side(unknown=[{"question": "Which Java does Ghidra need?", "why": "x"}], steps=[st(2, "Write it down", [1], "write down")], close=[shut(fact("Java 17")), shut(fact("Java 21", "Java 21 JDK", 1))])
        job = self.job(side, [said("17"), said("noted")])
        job.begin("which java")
        job.run()
        self.assertEqual(self.by(job, "Which Java")["state"], "taken as done")
        self.assertIn(trail_close.UNSHOWN, self.by(job, "Which Java")["result"])

    def test_own_text_read_again_shows_nothing(self):
        t = trail_close.Inner(None)
        t.note({"name": "write_file", "arguments": json.dumps({"path": "n.md", "content": "Java 9"})}, "Saved")
        t.note({"name": "read_file", "arguments": json.dumps({"path": "n.md"})}, "1| Java 9 is needed")
        self.assertEqual(trail_close.seen(t, {"what": "x", "kind": "research"}, "Java 9", "Java 9 is needed", 2), 0)
        self.assertEqual(trail_close.seen(t, {"what": "x", "kind": "make"}, "Java 9", "Java 9 is needed", 2), 2)

    def test_it_never_ends(self):
        side = Side(steps=[], close=[shut(fact("half"), state=trail_close.PART, missing="much")])
        n = [0]

        def turns(m):
            n[0] += 1
            return tool("run_command", command=f"x{n[0]}")
        job = self.job(side, turns, most=20)
        job.begin("make the thing")
        self.assertEqual(job.run(), trail_job.WAITS)
        self.assertEqual(n[0], 21)
        self.assertIn("does not go on", job.questions()[0]["question"])

    # ---------- it has grown, it is seen ----------
    def small(self):
        t = Trail(None)
        t.said.append("make the shop program")
        t.add("make the shop program", state="a part is missing")
        t.note({"name": "write_file", "arguments": json.dumps({"path": "shop.py", "content": "x"})}, "Saved")
        t.note({"name": "run_command", "arguments": json.dumps({"command": "python shop.py"})}, "error: KeyError: 'price'")
        t.add("the module is not found", trip=True, state="closed", result="a path", learnt="start it in the folder")
        return t

    def test_a_grown_job(self):
        side = Side(steps=[st(1, "Write the page of the shop"), st(2, "Try the whole shop", [1], "try out")])
        job = self.job(side, lambda m: said("done"))
        job.from_small(self.small())
        self.assertEqual(job.run(), trail_job.OVER)
        self.assertIn("wrote shop.py", next(q for k, q in side.plan.asked if k == "steps"))      # the planner knows what is done
        self.assertIn("Files changed: shop.py", step(self.chats[0]))
        self.assertIn("start it in the folder", step(self.chats[0]))
        self.assertIn("KeyError", (self.root / "notes" / "0-before.md").read_text(encoding="utf-8"))

    def test_a_grown_list_keeps_every_wish(self):
        t = self.small()
        t.add("the invoice", state="works", result="shown")
        t.add("the letters")
        job = self.job(Side(steps=[]), lambda m: said("done"))
        job.from_small(t)
        self.assertEqual([x["state"] for x in planner.kids(job.outer, job.outer.items[0])], ["works", "works", "not started", "not started"])
        self.assertEqual(job.run(), trail_job.OVER)
        self.assertEqual(len(self.begun()), 2)

    def test_the_picture(self):
        side = Side(steps=[st(1, "Write the page"), st(2, "Try the page", [1], "try out")])
        base, shown = self.root / "app", []
        side.plan = script(things=[], steps=[st(1, "Write the page"), st(2, "Try the page", [1], "try out")], what={"what": "the module is gone", "is": "a new problem in the project"}, cause={"cause": "c", "mended_by": "a path", "learnt": "l"})

        def show(job):
            trail_job.publish(base, "c", job)
            shown.append(trail_view.shown(base, "c"))
        job = self.job(side, [*[tool("run_command", command="bad")] * 8, tool("run_command", command="good"), said("written"), said("written"), said("tried"), said("tried")], show=show, pick_up=lambda j: trail_job.pick_up(base, "c", j))
        job.begin("make a page")
        job.run()
        trip = next(v for v in shown if v["stack"])
        page = next(r for r in trip["items"] if r["what"] == "Write the page")
        row = next(r for r in trip["items"] if r["trip"])
        self.assertEqual((row["parent"], row["now"], page["waiting"], trip["running"]), (page["id"], True, True, True))
        self.assertTrue(any(r["now"] and r["id"] == page["id"] for v in shown for r in v["items"]))
        last = shown[-1]
        self.assertFalse(last["running"])
        self.assertTrue(any(r["trip"] for r in last["items"]))      # still under its item when that is done

    def test_thirty_steps_in_one_chat(self):
        real, n = self.execute, [0]
        self.execute = lambda c: "\n".join(f"line {k} of {json.loads(c['arguments'])['url']} with some words in it" for k in range(60)) if c["name"] == "web_fetch" else real(c)

        def turns(m):
            n[0] += 1
            return tool("web_fetch", url=f"http://x/{n[0]}") if n[0] % 5 else said(f"chapter {n[0] // 5} is read")
        side = Side(close=lambda q: shut(fact(f"The chapter tells of {n[0]} things that somebody must know who writes the next one", "", 0), learnt=f"trap {n[0]}"))
        job = self.job(side, turns, window=16000)
        job.begin("Read these chapters\n" + "\n".join(f"{k}. Read chapter number {k} about {word}" for k, word in enumerate("ants bees cats dogs eels frogs goats hens ibis jays kiwis lions mice newts owls pigs quails rats seals toads".split() + [f"thing{k}" for k in range(10)], 1)))
        self.assertEqual(job.run(), trail_job.OVER)
        sizes, begun = [size(c) for c in self.chats], [size(c) for c in self.begun()]
        self.assertEqual(len(begun), 30)
        self.assertLess(max(sizes), 16000 * .75)
        self.assertLess(max(begun), 16000 * .6)
        self.assertLess(max(begun[20:]), max(begun[8:20]) * 1.15)      # it does not grow with the job
        self.assertEqual({c[1]["content"] for c in self.chats}, {self.chats[0][1]["content"]})
        self.assertFalse(any("a new one begins" in e["what"] for e in job.outer.events))
        self.assertLess(job.path.stat().st_size, 600000)               # answers of old steps lie in files of their own

    def test_forty_small_steps_fold_their_notes(self):
        n = [0]
        side = Side(close=lambda q: shut(fact(f"Number {n[0]} tells of many things that somebody must know who writes the next one, and of some more")))
        job = self.job(side, lambda m: n.__setitem__(0, n[0] + 1) or said("read"), window=12000, prove=False)
        job.begin("Read them\n" + "\n".join(f"{k}. Read chapter number {k}" for k in range(1, 41)))
        self.assertEqual(job.run(), trail_job.OVER)
        self.assertEqual(sum((i.get("spent") or {}).get("clips", 0) for i in job.outer.items), 0)      # never full
        notes = [size([m for m in c if str(m["content"]).startswith(NOTE)]) for c in self.chats]
        self.assertLess(max(notes), 12000 * trail_one.FOLD * 1.2)
        folded = [m["content"] for m in self.chats[-1] if "one line each" in m["content"]]
        self.assertEqual(len(folded), 1)
        self.assertIn("notes/", folded[0])

    def test_a_put_away_answer_is_shown_again(self):
        job = self.job(Side(steps=[st(1, "Look at the page"), st(2, "Write the text", [1])]), lambda m: said("ok") if m[-1]["role"] == "tool" else tool("web_fetch", url="http://x") if "Look at" in step(m).split("YOUR STEP NOW")[1] else tool("look_again", call=1))
        job.begin("look and write")
        self.assertEqual(job.run(), trail_job.OVER)
        self.assertEqual(self.chats[-1][-1]["content"], PAGE) if self.chats[-1][-1]["role"] == "tool" else self.assertIn(PAGE, whole(self.chats[-1]))

    # ---------- topics ----------
    def test_two_topics_back_and_forth(self):
        side = Side(steps=[st(1, "Write the page of the shop"), st(2, "Write the list of prices")], size=("one item",), about=["something new", "topic 1", "topic 4"], kind=[trail_one.WORK, trail_one.BACK, trail_one.CHANGE])
        heard, box = [], {}

        def turns(m):
            now, k = step(m).split("YOUR STEP NOW, only this one: ")[1], len(self.chats)
            if k == 2:
                box["job"].hear("wait, first rename my holiday photos")
            if k == 4:
                box["job"].hear("ok, back to the shop now")
            if k == 7:
                box["job"].hear("the photos should have the year first")
            heard.append(now.split("\n")[0])
            return tool("run_command", command=f"x{k}") if m[-1]["role"] != "tool" or k in (1, 2, 3, 4) else said("done")
        job = box["job"] = self.job(side, turns)
        job.begin("make a shop page")
        self.assertEqual(job.run(), trail_job.OVER)
        order = [x for n, x in enumerate(heard) if not n or heard[n - 1] != x]
        self.assertEqual(order[:3], ["Write the page of the shop", "wait, first rename my holiday photos", "Write the page of the shop"])
        photos = next(c for c in self.chats if "photos" in step(c).split("YOUR STEP NOW")[1])
        self.assertNotIn("call 1", whole(photos).replace("calls", ""))
        self.assertFalse(any(m["role"] == "tool" for m in photos))       # the work of the shop is out of the way
        self.assertIn("is parked", whole(photos))
        back = next(c for c in self.chats if "begun before" in step(c))
        self.assertIn("The topic now is this one again:\n\"make a shop page\"", step(back))
        self.assertIn("half of it is written Next: write the other half", step(back))
        self.assertIn("look_again", step(back))
        photo = self.by(job, "rename my holiday")
        self.assertIn("The user added: the photos should have the year first", photo["what"])
        for text in ("make a shop page", "wait, first rename my holiday photos", "ok, back to the shop now", "the photos should have the year first"):
            self.assertEqual(sum(m["content"] == text for m in self.chats[-1]), 1, text)
        self.assertTrue(all(planner.closed(i) for i in job.outer.items if not i["trip"]))
        self.assertEqual(job.parked, {})
        calls = [int(n) for e in job.outer.items for n in [(e.get("spent") or {}).get("calls", 0)]]
        self.assertEqual(sum(calls), len(self.ran))

    def test_a_question_in_between_is_answered_and_the_step_goes_on(self):
        said_, box = [], {}

        def turns(m):
            if len(self.chats) == 1:
                box["job"].hear("is it blue?")
                return tool("run_command", command="x")
            return said("yes, blue") if m[-1]["content"] == "is it blue?" else said("made")
        job = box["job"] = self.job(Side(steps=[], about=["topic 1"], kind=[trail_one.QUESTION]), turns, say=said_.append)
        job.begin("make the thing")
        self.assertEqual(job.run(), trail_job.OVER)
        self.assertEqual(said_, ["yes, blue"])
        self.assertIn("The question is answered", whole(self.chats[-1]))
        self.steady()

    def test_a_question_about_something_that_is_over_and_a_restart_while_parked(self):
        said_, stop, box = [], [False], {}
        side = Side(steps=[st(1, "Write the page"), st(2, "Write the list")], size="one item", about=["something new", "topic 1"], kind=[trail_one.WORK, trail_one.QUESTION])

        def turns(m):
            if len(self.chats) == 1:
                box["job"].hear("rename the photos")
                return tool("run_command", command="x")
            stop[0] = len(self.chats) == 2
            return tool("run_command", command="y") if stop[0] else said("done")
        job = box["job"] = self.job(side, turns, stopped=lambda: stop[0])
        job.begin("make a page")
        self.assertEqual(job.run(), trail_job.HALT)
        self.assertEqual(list(job.parked), [2])
        stop[0] = False
        new = self.job(side, turns, stopped=lambda: False)
        self.assertEqual((list(new.parked), new.cur["item"], new.chat), ([2], job.cur["item"], json.loads(json.dumps(trail_job.pack(job.chat)))))
        self.assertEqual(new.run(), trail_job.OVER)
        self.assertEqual(new.parked, {})
        last = self.job(side, lambda m: said("in html"), say=said_.append)
        last.hear("what is the page written in?")
        self.assertEqual(last.run(), trail_job.OVER)
        self.assertEqual(said_, ["in html"])
        self.assertIn("The user asks this in between", step(self.chats[-1]))
        self.assertIn("Step 2 (Write the page) is over", whole(self.chats[-1]))

    def test_without_the_proving(self):
        job = self.job(Side(steps=[]), [said("made")], prove=False)
        job.begin("make the thing")
        self.assertEqual(job.run(), trail_job.OVER)
        self.assertEqual(len(self.chats), 1)
        self.assertEqual(job.outer.items[0]["state"], "taken as done")

    def test_he_corrects_the_plan_while_it_runs(self):
        base = self.root / "app"

        def turns(m):
            if "Write the page" in step(m).split("YOUR STEP NOW")[1]:
                v = trail_view.shown(base, "c")
                trail_view.send_fix(base, "c", "drop", next(r["id"] for r in v["items"] if r["what"] == "Write the page"))
                trail_view.send_fix(base, "c", "add", what="Buy a frame for it")
                return tool("run_command", command="x")
            return said("done")
        job = self.job(Side(steps=[st(1, "Write the page"), st(2, "Print the page")]), turns, show=lambda j: trail_job.publish(base, "c", j), pick_up=lambda j: trail_job.pick_up(base, "c", j))
        job.begin("make a page")
        self.assertEqual(job.run(), trail_job.WAITS)
        self.assertEqual(self.by(job, "Write the page")["state"], "dropped")
        self.assertEqual(self.by(job, "Print the page")["state"], "taken as done")
        self.assertIn("May this be bought", job.questions()[0]["question"])      # also what he adds himself is asked for before money goes

    def test_a_small_window_clips_and_keeps_the_brief(self):
        real = self.execute
        self.execute = lambda c: "A long line of text about nothing at all.\n" * 100 if c["name"] == "web_fetch" else real(c)
        n = [0]

        def turns(m):
            n[0] += 1
            self.assertIn("YOUR STEP NOW", step(m))
            self.assertEqual(m[1]["content"], "read and write")
            return tool("web_fetch", url=f"http://x/{n[0]}") if n[0] < 25 else said("so")
        job = self.job(Side(steps=[st(1, "Read the pages"), st(2, "Write a text", [1])]), turns, window=6000)
        job.begin("read and write")
        self.assertEqual(job.run(), trail_job.OVER)
        self.assertGreater(self.by(job, "Read the pages")["spent"]["clips"], 0)


if __name__ == "__main__":
    unittest.main()
