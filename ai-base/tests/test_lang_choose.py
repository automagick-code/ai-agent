"""CHOOSE v2, OUTPUT and SORT: a fixed number of options, where a result goes, and which piece a message starts."""
import json
import random
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from core import help_request
from core.lang import engine as e
from core.lang import sort
from core.lang.pieces.choose.v2 import read
from core.loops.engine import END, Loop
from tasks import lang_sort
from tests.test_lang import Told
from tests.test_lang_his import His, Rubbish

CHOOSE, OUTPUT = "choose@v2", "output@v1"
THREE = [["PNG", "sharp, big"], ["JPG", "small"], ["SVG", "for drawings"]]


REPO = help_request.ROOT


def own_repo(test) -> None:
    """The help prompt is written to help/request.md of the repository: in a test to one of its own (12-24: the real one was overwritten)."""
    top = test.top / "repo"
    (top / "docs").mkdir(parents=True)
    (top / "docs" / "HELP.md").write_text((REPO / "docs" / "HELP.md").read_text(encoding="utf-8"), encoding="utf-8")
    there = mock.patch.object(help_request, "ROOT", top)
    there.start()
    test.addCleanup(there.stop)


def picks(*names):
    """A model that wants these options, by name, whatever number they have in the question."""
    left = list(names)

    def ask(question, shape, system="", think=False, tokens=0):
        ask.asked.append((question, think))
        want = left.pop(0) if len(left) > 1 else left[0]
        if isinstance(want, Exception):
            raise want
        number = lambda n: "0" if n == "none" else next((r.split(".")[0] for r in question.splitlines() if r.partition(". ")[2].split(":")[0] == n), "99")   # noqa: E731
        return {"why": f"because of {want}", "picks": [number(n) for n in want]} if isinstance(want, list) else {"why": f"because of {want}", "pick": number(want)}
    ask.asked = []
    return ask


def user(*says):
    left = list(says)

    def said(question, choices):
        said.asked.append((question, choices))
        return left.pop(0) if len(left) > 1 else left[0]
    said.asked = []
    return said


class Choose(His):
    def choose(self, model=None, him=None, options=THREE, **args):
        job = self.job(model or picks("nobody asks"), user=him)
        out = e.run(job, CHOOSE, {"question": "Which format?", "options": options, **args})
        self.steps, self.last = [t["step"] for t in job.d["root"]["trace"]], job
        self.assertNotIn("broke", [t["out"] for t in job.d["root"]["trace"]], job.d["root"]["trace"])
        return out

    def test_one_question(self):
        m = picks("JPG")
        out = self.choose(m)
        self.assertEqual((out["is"], out["pick"], out["picks"], len(m.asked)), ("done", "JPG", ["JPG"], 1))
        self.assertIn("2. JPG: small", m.asked[0][0])

    def test_twice_the_same(self):
        m = picks("JPG")
        out = self.choose(m, think=True)
        self.assertEqual((out["pick"], out["sure"], [t for _q, t in m.asked]), ("JPG", True, [True, False]))
        self.assertLess(m.asked[1][0].index("SVG"), m.asked[1][0].index("PNG"))          # the other order

    def test_a_tie_break_between_the_two(self):
        m = picks("PNG", "SVG", "SVG")
        out = self.choose(m, think=True)
        self.assertEqual((out["pick"], out["sure"], len(m.asked)), ("SVG", False, 3))
        self.assertNotIn("JPG", m.asked[2][0])

    def test_always_the_first_one_is_never_sure(self):
        out = self.choose(lambda *a, **k: {"why": "x", "pick": "1"}, think=True)
        self.assertEqual((out["is"], out["sure"]), ("done", False))

    def test_none_only_when_allowed(self):
        self.assertEqual(self.choose(picks("none"))["is"], "impossible")
        self.assertIn("no usable answer", self.last.d["root"]["out"]["why"])
        (self.top / "job.json").unlink()
        out = self.choose(picks("none"), none=True, think=True)
        self.assertEqual((out["is"], out["none"]), ("impossible", True))

    def test_none_against_one(self):
        out = self.choose(picks("none", "PNG", "PNG"), none=True, think=True)
        self.assertEqual((out["pick"], out["sure"]), ("PNG", False))

    def test_the_same_wrong_number_again_and_again(self):
        m = Told(lambda q, shape: {"why": "x", "pick": "7"})
        self.assertEqual(self.choose(m)["is"], "impossible")
        self.assertEqual(len(m.asked), 2)                    # said the same twice: a third time brings nothing
        (self.top / "job.json").unlink()
        n = iter(("7", "0", "99", "5"))
        m = Told(lambda q, shape: {"why": "x", "pick": next(n)})
        self.assertEqual((self.choose(m)["is"], len(m.asked) <= 3), ("impossible", True))

    def test_a_bad_second_answer_keeps_the_first(self):
        n = iter(range(9))
        out = self.choose(lambda *a, **k: {"why": "x", "pick": "2"} if next(n) == 0 else {"pick": "44"}, think=True)
        self.assertEqual((out["pick"], out["sure"]), ("JPG", False))

    def test_several(self):
        out = self.choose(picks(["PNG", "SVG"], ["SVG", "PNG"]), many=2, think=True)
        self.assertEqual((sorted(out["picks"]), out["sure"]), (["PNG", "SVG"], True))
        (self.top / "job.json").unlink()
        self.assertEqual(self.choose(picks(["PNG", "SVG"], ["PNG"]), many=2, think=True)["picks"], ["PNG"])      # only what both answers had

    def test_odd_options(self):
        self.assertEqual(self.choose(options=[])["is"], "impossible")
        (self.top / "job.json").unlink()
        self.assertEqual(self.choose(options=["only", "ONLY", ""])["pick"], "only")
        (self.top / "job.json").unlink()
        self.assertIn("too many", self.choose(options=[f"n{i}" for i in range(13)])["why"])

    def test_he_chooses(self):
        for said, want in (("2", "JPG"), ("the second one", "JPG"), ("svg please", "SVG"), ("das dritte", "SVG"), ("the last", "SVG"), ("Number 1!", "PNG"), ("jpgg", "JPG"), ("maybe jpg?", "JPG")):
            (self.top / "job.json").unlink(missing_ok=True)
            him = user(said)
            out = self.choose(him=him, by="user") if want else None
            self.assertEqual((out["is"], out.get("pick"), len(him.asked)), ("done", want, 1), said)
            self.assertEqual(him.asked[0][1], ["PNG", "JPG", "SVG"])

    def test_his_no_ends_it(self):
        for said in ("no", "none of them", "Stop!", "never mind", "nein"):
            (self.top / "job.json").unlink(missing_ok=True)
            out = self.choose(him=user(said), by="user")
            self.assertEqual((out["is"], out["said_no"]), ("impossible", True), said)

    def test_no_the_second(self):
        m = lambda *a, **k: {"picks": ["2"], "no": False}   # noqa: E731
        self.assertEqual(self.choose(m, user("no, the second"), by="user")["pick"], "JPG")

    def test_yes_and_no_as_options(self):
        self.assertEqual(self.choose(him=user("no"), by="user", options=[["yes", ""], ["no", ""]])["pick"], "no")

    def test_he_leaves_it_to_the_model(self):
        out = self.choose(picks("SVG"), user("you decide"), by="user")
        self.assertEqual((out["pick"], self.steps), ("SVG", ["begin", "ask_him", "ask", "close"]))

    def test_three_times_not_clear(self):
        him = user("my dog is brown", "9", "")
        out = self.choose(lambda *a, **k: {"picks": [], "no": False}, him, by="user")
        self.assertEqual((out["is"], out["said_no"], len(him.asked)), ("impossible", False, 3))
        self.assertIn("did not understand \"9\"", him.asked[2][0])
        (self.top / "job.json").unlink()
        same = user("blah")
        self.assertEqual(self.choose(lambda *a, **k: {"picks": [], "no": False}, same, by="user")["is"], "impossible")
        self.assertEqual(len(same.asked), 3)

    def test_it_waits_for_him(self):
        job = self.job(picks("x"))
        out = e.run(job, CHOOSE, {"question": "Which?", "options": THREE, "by": "user"})
        self.assertEqual((out["is"], out["choices"]), ("waiting", ["PNG", "JPG", "SVG"]))
        again = self.job(lambda *a, **k: {"picks": [], "no": False})
        e.answer(again, "hm")
        self.assertEqual(e.run(again, CHOOSE, {})["is"], "waiting")
        last = self.job(picks("x"))
        e.answer(last, "3")
        self.assertEqual(e.run(last, CHOOSE, {})["pick"], "SVG")

    def test_reading(self):
        gb = [["8 GB", ""], ["16 GB", ""], ["2 GB", ""]]
        for said, rows, many, want in (("2", gb, 1, None), ("16", gb, 1, None), ("16 gb", gb, 1, [1]), ("not 2", THREE, 1, None), ("1 and 3", THREE, 2, [0, 2]), ("1 and 3", THREE, 1, None), ("all but jpg", THREE, 3, None),
                                       ("C", [["C++", ""], ["C", ""]], 1, [1]), ("png small", [["png", ""], ["png small", ""]], 1, [1]), ("", THREE, 1, None), ("0", THREE, 1, None), ("²", THREE, 1, None)):
            self.assertEqual(read(said, rows, many), want, said)


class Output(His):
    def setUp(self):
        super().setUp()
        own_repo(self)

    def put(self, model=None, him=None, wish="find the best tea", **args):
        (self.top / "job.json").unlink(missing_ok=True)
        job = self.job(model or picks("nobody asks"), user=him)
        job.d["wish"] = wish
        out = e.run(job, OUTPUT, {"text": "Green tea.", **args})
        self.steps, self.last = [t["step"] for t in job.d["root"]["trace"]], job
        self.assertNotIn("broke", [t["out"] for t in job.d["root"]["trace"]], job.d["root"]["trace"])
        return out

    def test_the_chat(self):
        out = self.put(to="chat")
        self.assertEqual((out["is"], out["to"], out["text"]), ("done", "chat", "Green tea."))
        self.assertEqual(self.put(to="chat", text=" ")["is"], "impossible")

    def test_a_file(self):
        out = self.put(to="file", file="tea.md")
        self.assertEqual((out["to"], Path(out["saved"])), ("file", self.root / "tea.md"))
        self.assertEqual((self.root / "tea.md").read_text(encoding="utf-8"), "Green tea.")
        self.assertEqual(self.put(to="file", file="tea.md")["is"], "done")                      # the same again: nothing to do, nobody asked
        self.assertNotIn("write", self.steps)

    def test_a_name_of_the_apps_own(self):
        self.assertEqual(Path(self.put(to="file")["saved"]).name, "find-the-best-tea.md")
        self.assertEqual(Path(self.put(to="file", text="Black tea.")["saved"]).name, "find-the-best-tea 2.md")
        self.assertEqual(Path(self.put(to="file", wish="con")["saved"]).name, "the-con.md")
        self.assertEqual(Path(self.put(to="file", wish="???")["saved"]).name, "result.md")
        self.assertEqual(Path(self.put(to="file", file="shop/", wish="x y")["saved"]), self.root / "shop" / "x-y.md")

    def test_nothing_is_overwritten_in_silence(self):
        old = (self.root / "notes.txt").read_text(encoding="utf-8")
        for said, want in (("other name", "notes 2.txt"), ("yes", "notes 3.txt"), ("dont overwrite it!", "notes 4.txt"), ("purple", "notes 5.txt")):
            out = self.put(to="file", file="notes.txt", him=user(said))
            self.assertEqual(Path(out["saved"]).name, want, said)
            self.assertEqual((self.root / "notes.txt").read_text(encoding="utf-8"), old)
        out = self.put(to="file", file="notes.txt", him=user("stop"))
        self.assertEqual((out["is"], out["said_no"], out["text"]), ("impossible", True, "Green tea."))
        self.assertEqual((self.root / "notes.txt").read_text(encoding="utf-8"), old)
        self.assertEqual(self.put(to="file", file="notes.txt", him=user("overwrite"))["is"], "done")
        self.assertEqual((self.root / "notes.txt").read_text(encoding="utf-8"), "Green tea.")

    def test_his_settings_hold(self):
        self.app.settings.load = lambda: {"folders": [str(self.root)], "agent": {"tool.write_file": "ask"}}
        from core import permissions, runner, undo
        self.access = permissions.Access(self.app, "t")
        self.desk = runner.Runner(self.app.base, self.access, undo.Changes(self.app.base, "t"))
        him = user("no")
        out = self.put(to="file", file="tea.md", him=him)
        self.assertEqual((out["is"], out["said_no"], len(him.asked), (self.root / "tea.md").exists()), ("impossible", True, 1, False))

    def test_a_write_that_fails_never_hits_a_file_of_the_same_name(self):
        """FIX IT may go to another folder: not when a file of that name is somewhere."""
        (self.root / "shop" / "tea.md").write_text("his", encoding="utf-8")
        (self.root / "block").write_text("a file, no folder", encoding="utf-8")
        way = lambda q, shape, *a, **k: {"problem": "x", "way": "other inputs", "what": "the shop folder"} if "way" in shape["properties"] else {"inputs": {"path": "shop/tea.md", "content": "x"}}   # noqa: E731
        out = self.put(way, user("stop"), to="file", file="block/tea.md")
        self.assertEqual((out["is"], out["text"]), ("impossible", "Green tea."))
        self.assertEqual((self.root / "shop" / "tea.md").read_text(encoding="utf-8"), "his")

    def test_a_question(self):
        out = self.put(to="question", question="Milk?", choices=["with milk", "without"], him=user("2"))
        self.assertEqual((out["said"], out["to"]), ("without", "question"))
        self.assertEqual(self.put(to="question", question="Milk?", choices=["with milk", "without"], him=user("only on sundays"))["said"], "only on sundays")
        him = user("", "oat")
        self.assertEqual(self.put(to="question", question="Milk?", him=him)["said"], "oat")
        self.assertEqual(self.put(to="question", question="Milk?", him=user(""))["is"], "impossible")

    def test_only_what_is_allowed(self):
        self.assertEqual(self.put(allowed=["chat"])["to"], "chat")
        self.assertEqual(self.put(to="file", allowed=["chat"])["to"], "chat")
        self.assertEqual(self.put(allowed=["nix"])["is"], "impossible")
        m = picks("file")
        self.assertEqual(self.put(m, allowed=["chat", "file"])["to"], "file")
        self.assertNotIn("helper", m.asked[0][0])
        self.assertEqual(self.put(Told(lambda q, s: {}), allowed=["chat", "file"])["to"], "chat")          # no usable answer: where nothing is changed
        him = user("1")
        self.assertEqual(self.put(him=him, by="user", allowed=["chat", "file"])["to"], "chat")
        self.assertEqual(him.asked[0][1], ["chat", "file"])
        self.assertTrue(self.put(him=user("no"), by="user", allowed=["chat", "file"])["said_no"])

    def helper(self, there=True):
        if not there:
            (help_request.ROOT / "docs" / "HELP.md").unlink()

    def test_another_model(self):
        self.helper()
        him = user("ok", "Use loose tea.")
        out = self.put(to="helper", question="Which tea?", text="I tried ```bags```\n" + "line\n" * 80, him=him)
        self.assertEqual((out["is"], out["said"]), ("done", "Use loose tea."))
        self.assertIn("CURRENT STEP: Which tea?", out["text"])
        self.assertIn("REPLY RULES", out["text"])
        self.assertNotIn("ai-agent", out["text"])                                                     # it tells of this app only when the job is about it
        self.assertTrue(self.put(to="helper", question="Which tea?", him=user("stop"))["said_no"])

    def test_no_helper_is_no_choice(self):
        self.helper(False)
        self.assertIn("no helper", self.put(to="helper", question="q")["why"])
        m = picks("chat")
        self.put(m, allowed=["chat", "file", "helper"])
        self.assertNotIn("helper", m.asked[0][0])


def step(thing="x", piece="get it done", about="files", size="one", when="now"):
    return {"thing": thing, "piece": piece, "about": about, "size": size, "when": when}


class Sort(His):
    def sorts(self, message, *steps, names=("weekly report", "backup"), earlier=()):
        job = e.Job({"wish": message}, ask=lambda *a, **k: {"steps": list(steps) or [step(message)]}, sleep=lambda s: None)
        return sort.rows(job, message, earlier, names=names)

    def letters(self, message, *steps, **more):
        return lang_sort.letters(self.sorts(message, *steps, **more))

    def test_a_question_never_starts_work(self):
        for message in ("why is my printer so slow", "whats the best way to clean up my pc?", "wie lösche ich einen ordner", "hey! does it crash often?", "is the backup done", "how do i build a website", "can you tell me what my function does"):
            for size in ("one", "several", "large"):
                for about in ("files", "code", "this computer", "people and accounts"):
                    for when in ("now", "later"):
                        self.assertEqual(self.letters(message, step(message, size=size, about=about, when=when)), "A", message)

    def test_a_question_and_a_wish(self):
        self.assertEqual(self.letters("why is it so slow, fix it", step("why is it so slow, fix it", size="several")), "P")
        self.assertEqual(self.letters("why does the page load twice? find out and fix it", step("x", "find out", "code")), "C")

    def test_wishes_stay_apart(self):
        got = self.sorts("make a folder x and whats the capital of peru", step("make a folder x"), step("whats the capital of peru", "find out", "web"))
        self.assertEqual([(r["piece"], r["thing"]) for r in got], [("do one thing", "make a folder x"), ("answer a question", "whats the capital of peru")])
        self.assertEqual(self.letters("delete a and rename b", step("delete a.log"), step("rename b.log to c.log")), "D+D")
        self.assertEqual(self.letters("look up x and put it in y", step("look up the prices", "find out", "web"), step("put them in a list")), "P")

    def test_misses_of_the_real_model(self):
        """12-24, the first round: about = "another device" for poems and photos, "them" written out, one more button called large."""
        far = lambda text, size="one": self.letters(text, step(text, about="another device", size=size))   # noqa: E731
        self.assertEqual(far("write a file hello.txt that says hi mum"), "D")
        self.assertEqual(far("sort all my photos into folders by year", "several"), "P")
        self.assertEqual(far("schreib mir ein kleines programm das würfelt", "several"), "C")
        self.assertEqual(far("my tv shows no picture", "several"), "A")
        self.assertEqual(far("mein handy lädt nicht", "several"), "A")
        self.assertEqual(self.letters("convert all flac in music to mp3 and copy them on the usb stick", step("convert all flac in music to mp3", size="several"), step("copy the mp3 files on the usb stick")), "P")
        self.assertEqual(self.letters("add a dark mode button to the settings page of the app", step("x", about="code", size="large")), "C")
        self.assertEqual(self.letters("build a shop system where i can add items", step("x", about="code", size="large")), "P")
        self.assertIn("another device = only when he names one", sort.question("hi"))

    def test_workflows(self):
        for message, want in (("run weekly report", "run"), ("backup", "run"), ("delete the workflow backup", "drop"), ("make a workflow that zips my mails", "make"), ("which workflows do i have", "list"), ("save that as a workflow", "keep")):
            row = self.sorts(message)[0]
            self.assertEqual((row["piece"], row.get("does")), ("workflow", want), message)
        for message in ("delete all files the backup workflow made", "backup my documents folder", "run the tests and delete the backup folder"):
            self.assertNotEqual((self.sorts(message)[0].get("does"), self.sorts(message)[0]["piece"]), ("drop", "workflow"), message)
            self.assertNotEqual(self.sorts(message)[0]["piece"], "workflow", message)

    def test_the_clock(self):
        self.assertEqual(self.letters("remind me at 5 to call mum"), "T")
        self.assertEqual(self.letters("what did i spend in the last three months", step(when="later", piece="find out")), "A")
        self.assertEqual(self.letters("run weekly report", step(when="later")), "W")

    def test_no_usable_answer(self):
        rows = lambda text: lang_sort.letters(sort.rows(e.Job({}, ask=lambda *a, **k: {}, sleep=lambda s: None), text, names=()))   # noqa: E731
        self.assertEqual([rows("how old is the moon"), rows("remind me at 8 to eat"), rows("delete everything")], ["A", "T", "Q"])

    def test_the_words_the_list_was_tuned_on(self):
        """With a model that is right about its small part, the app's own corrections break nothing in the tuned half."""
        raw = {"A": ("find out", "files", "one", "now"), "D": ("get it done", "files", "one", "now"), "P": ("get it done", "files", "several", "now"), "C": ("get it done", "code", "several", "now"), "W": ("get it done", "files", "several", "now"),
               "T": ("get it done", "files", "one", "later"), "U": ("undo", "files", "one", "now"), "K": ("talk", "files", "one", "now"), "Q": ("ask", "files", "one", "now")}
        for c in lang_sort.cases():
            if c["part"] != "tuned" or "+" in c["right"] or "complete shop" in c["message"]:
                continue
            got = [self.letters(c["message"], step(c["message"], *raw[r]), names=lang_sort.FLOWS, earlier=lang_sort.earlier(c)) for r in c["right"].split("|")]
            self.assertTrue(any(lang_sort.good(g, c["right"]) for g in got), f"{c['message']}: {got}, right {c['right']}")

    def test_the_messages(self):
        c = lang_sort.cases()
        self.assertGreaterEqual(len(c), 120)
        self.assertEqual(len({x["message"] + x["before"] for x in c}), len(c))
        self.assertGreater(sum(x["part"] == "fresh" for x in c), 60)
        with tempfile.TemporaryDirectory() as d:
            rows = lang_sort.run(None, lambda *a, **k: {"steps": [step("x", "find out")]}, Path(d), only=["t01", "f20"], times=2)
            self.assertEqual(len(rows), 4)
            self.assertIn("## Misses", (Path(d) / "summary.md").read_text(encoding="utf-8"))


def fake(outs, seen):
    """Pieces of others: each ends as the test says."""
    real = e.load

    def load(name, use=None):
        base = name.partition("@")[0]
        if base not in outs:
            return real(name, use)

        def close(s):
            seen.append((base, dict(s.args)))
            out = dict(outs[base])
            if out["is"] == "ask":
                s.end("done", text=f"he said {s.ask_user(out['q'], [])}")
            else:
                s.end(out.pop("is"), **out)
            return "ok", ""
        return types.SimpleNamespace(table=lambda: Loop(base, base, "x", "a", "a", 1, {"a": e.app("x", close, {"ok": END}, 1, END)}))
    return mock.patch.object(e, "load", load)


class Run(His):
    def go(self, message, steps, outs, job=None, **d):
        self.seen, job = [], job or self.job(lambda *a, **k: {"steps": steps})
        job.d.update(d)
        with fake(outs, self.seen):
            return sort.run(job, message)

    def test_the_shape(self):
        out = self.go("a.txt and peru", [step("delete a.txt"), step("whats the capital of peru", "find out", "web")], {"use_tool": {"is": "done", "result": "x", "inputs": {"path": "a.txt"}, "tool": "delete"}, "find_out": {"is": "done", "text": "Lima"}})
        self.assertEqual((out["is"], len(out["rows"]), [sorted(d) for d in out["done"]]), ("done", 2, [["changes", "is", "row", "text"]] * 2))
        self.assertIn("Lima", out["text"])
        self.assertEqual(self.seen[0], ("use_tool", {"tool": "", "inputs": {}, "why": "delete a.txt"}))

    def test_what_comes_after_a_no(self):
        out = self.go("x", [step("delete a.txt"), step("delete b.txt"), step("how tall is k2", "find out", "web")], {"use_tool": {"is": "impossible", "why": "you said no", "said_no": True}, "find_out": {"is": "done", "text": "8611 m"}})
        self.assertEqual([n for n, _a in self.seen], ["use_tool", "find_out"])
        self.assertEqual(out["is"], "partly")
        self.assertIn("Not started (you said no", out["text"])

    def test_undo_in_a_mix_is_said(self):
        out = self.go("undo that and delete b.txt", [step("undo that", "undo"), step("delete b.txt")], {"use_tool": {"is": "done", "result": "x"}})
        self.assertEqual(self.seen, [])
        self.assertIn("undo", out["text"])

    def test_he_is_asked_and_it_goes_on(self):
        steps, outs = [step("delete a.txt"), step("set up a vpn", size="several")], {"use_tool": {"is": "done", "result": "ok"}, "plan": {"is": "ask", "q": "Which one?"}}
        self.assertEqual(self.go("x", steps, outs)["is"], "waiting")
        job = self.job(Told())
        e.answer(job, "wireguard")
        out = self.go("x", steps, outs, job=job)
        self.assertEqual((out["is"], [n for n, _a in self.seen]), ("done", ["plan"]))                    # what was done is not done again
        self.assertIn("he said wireguard", out["text"])
        json.dumps(out)

    def test_the_clock_only_in_the_chat(self):
        steps, outs = [step("call mum at 5", when="later")], {"later": {"is": "done", "text": "On the clock."}}
        self.assertIn("needs a clock", self.go("remind me at 5 to call mum", steps, outs)["text"])
        (self.top / "job.json").unlink()
        self.assertEqual(self.go("remind me at 5 to call mum", steps, outs, clock=True)["text"], "On the clock.")

    def test_a_new_workflow_is_kept(self):
        kept, there = [], types.ModuleType("core.lang.workflows")
        there.keep, there.all, there.forget = lambda base, plan, **more: kept.append(plan) or "zips", lambda base: ["zips"], lambda base, name: kept.append(name)
        with mock.patch.dict(sys.modules, {"core.lang.workflows": there}), mock.patch("core.lang.workflows", there, create=True):
            out = self.go("make a workflow that zips my mails", [step("x")], {"plan": {"is": "done", "text": "Zipped.", "plan": {"goal": "g"}}})
        self.assertEqual(kept, [{"goal": "g"}])
        self.assertIn("run zips", out["text"])

    def test_an_order_of_the_clock(self):
        there = types.ModuleType("core.lang.workflows")
        there.all, there.called = lambda base: [{"name": "zips"}], lambda base, m: {"name": "zips", "blanks": {"day": "monday"}, "there": False, "said": "with day = monday"} if "clock" in m else None
        with mock.patch.dict(sys.modules, {"core.lang.workflows": there}), mock.patch("core.lang.workflows", there, create=True):
            job = self.job(Told(), base=self.top)
            self.assertEqual(self.go('Run the workflow "zips" (from the clock) with day = monday', [], {"saved": {"is": "done", "text": "Zipped."}}, job=job)["text"], "Zipped.")
        self.assertEqual(self.seen, [("saved", {"name": "zips", "blanks": {"day": "monday"}, "there": False, "said": "with day = monday"})])

    def test_the_real_tool(self):
        """Nothing faked but the model: the file is there, and undo has something to go back to."""
        m = lambda q, shape, *a, **k: {"steps": [step("write hi.txt")]} if "steps" in shape["properties"] else {"tool": "write_file"} if "tool" in shape["properties"] else {"known": True, "inputs": {"path": "hi.txt", "content": "hi mum"}, "not_known": ""}   # noqa: E731
        out = sort.run(self.job(m), "write a file hi.txt that says hi mum")
        self.assertEqual((out["is"], (self.root / "hi.txt").read_text(encoding="utf-8")), ("done", "hi mum"))
        self.assertTrue(out["done"][0]["changes"])
        self.assertIn("hi mum", out["text"])

    def test_the_model_is_not_there(self):
        def gone(*a, **k):
            raise ConnectionError("refused")
        out = sort.run(self.job(gone), "delete a.txt")
        self.assertEqual((out["is"], out["rows"]), ("waiting", []))
        self.assertIn("model does not answer", out["question"])


class Rubbish2(Rubbish):
    """Whatever the model and he say: it ends, nothing breaks, and nothing of his is changed without a yes."""
    test_it_always_ends = None

    def setUp(self):
        super().setUp()
        own_repo(self)

    def files(self):
        return {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}

    def model(self, r):
        def ask(q, shape, system="", think=False, tokens=0):
            if r.random() < .1:
                raise ValueError("cut")
            return "no form" if r.random() < .05 else self.value(r, shape)
        return ask

    def said(self, r):
        return lambda q, c: r.choice(["", "no", "2", "99", "-1", "the second", "you choose", "???", "purple", "yes", "ok", "none", "1 and 2", "ja", *map(str, c)] if "overwrite" not in q else ["", "no", "2", "purple", "other name", "yes", "dont overwrite"])

    def test_choose(self):
        for seed in range(300):
            r = random.Random(seed)
            args = {"question": "Which?", "options": r.choice([THREE, ["a"], [], [["yes", ""], ["no", ""]], [None, 3, {"name": "x"}, ["", "y"]], [["1", ""], ["2", ""], ["3", "x"]]]), "by": r.choice(["model", "user"]), "many": r.choice([1, 1, 2, 9, None, "x"]), "think": r.random() > .5, "none": r.random() > .5}
            job = self.job(self.model(r), user=self.said(r), path=self.top / f"c{seed}.json")
            out = e.run(job, CHOOSE, args)
            self.assertIn(out["is"], ("done", "impossible"))
            self.assertEqual([t for t in e.trail(job.d["root"]) if t["out"] == "broke"], [], f"seed {seed}")
            if out["is"] == "done":
                self.assertTrue(0 < len(out["picks"]) <= max(1, args["many"] if isinstance(args["many"], int) else 1), f"seed {seed}: {out}")
            else:
                self.assertTrue(out["why"])

    def test_output(self):
        before = self.files()
        for seed in range(200):
            r = random.Random(seed)
            args = {"text": r.choice(["", "x", "# Title: a/b?\nbody", "ü" * 9000]), "to": r.choice(["", "", "chat", "file", "question", "nix"]), "allowed": r.choice([None, ["chat", "file"], ["file"], ["question", "file"], []]), "file": r.choice(["", "", "notes.txt", "shop/prices.csv", "shop", "new/deep/a.md", "..\\x.md", "notes.txt/x.md"]),
                    "question": r.choice(["", "What now?"]), "choices": r.choice([[], ["a", "b"]]), "by": r.choice(["model", "user", ""])}
            job = self.job(self.model(r), user=self.said(r), path=self.top / f"o{seed}.json")
            out = e.run(job, OUTPUT, args)
            self.assertIn(out["is"], ("done", "impossible"), f"seed {seed}")
            self.assertEqual([t for t in e.trail(job.d["root"]) if t["out"] == "broke"], [], f"seed {seed}")
            self.assertTrue(out["is"] == "impossible" or out["to"] != "file" or Path(out["saved"]).is_file(), f"seed {seed}: {out}")
        now = self.files()
        self.assertEqual(before, {p: now.get(p) for p in before})

    def test_killed_at_every_step(self):
        """The app is closed after each step in turn: the job goes on from its file and ends the same, with one file written."""
        for n in range(1, 12):
            path, left = self.top / f"k{n}.json", [n]
            args = {"text": f"Text {n}", "allowed": ["chat", "file"], "file": "", "by": "user"}

            def stopped(left=left):
                left[0] -= 1
                return left[0] < 0
            job = self.job(picks("x"), user=user("file"), path=path, stopped=stopped)
            job.d["wish"] = f"note {n}"
            try:
                e.run(job, OUTPUT, args)
            except e.Stopped:
                pass
            out = e.run(self.job(picks("x"), user=user("file"), path=path), OUTPUT, args)
            self.assertEqual((out["is"], Path(out["saved"]).name), ("done", f"note-{n}.md"), n)
            self.assertEqual(len(list(self.root.glob(f"note-{n}*"))), 1)

    def test_sort(self):
        words = "please undo delete run weekly report make workflow a.py every day why how ? remind me at 8 the it and then fix stop backup löschen , !".split()
        outs = {n: {"is": k} for n, k in (("find_out", "done"), ("use_tool", "impossible"), ("plan", "partly"), ("code", "need"), ("saved", "other"), ("later", "done"))}
        for seed in range(500):
            r = random.Random(seed)
            job = e.Job({}, ask=self.model(r), box=self.box(), path=self.top / f"s{seed}.json", user=self.said(r), sleep=lambda s: None, base=self.top)
            message = " ".join(r.choice(words) for _ in range(r.randint(0, 9)))
            with fake(outs, []):
                out = sort.run(job, message)
            self.assertIn(out["is"], e.OUTCOMES, message)
            self.assertLessEqual(len(out["done"]), 6)
            json.dumps(out)


del Rubbish, His                                      # their own tests run in their own files

if __name__ == "__main__":
    unittest.main()
