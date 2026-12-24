"""PLAN: the app holds the plan. A scripted model, made-up pieces for the work (the real ones have their own tests), and the real USE A TOOL and FIND OUT once through."""
import json
import os
import random
import unittest
from types import SimpleNamespace
from unittest import mock

from core.lang import clock
from core.lang import engine as e
from core.lang import planning as p
from core.loops.engine import END, Loop
from tasks import lang_plan
from tests.test_lang import World
from tests.test_lang_his import Net, Shut

PLAN = "plan@v1"
KEYS = {"kind": "what kind of job is this", "pick": "which of them matter here", "ways": "which ways does this answer name", "opens": "does this answer open a new question", "decide": "what has to be decided before", "explain": "what is the answer to him",
        "steps": "which steps lead there", "correct": "what does that change?", "write": "what is the text?", "seen": "is this step done, all of it", "trouble": "One question: what now?", "fill_in": "what goes into its blanks", "price": "what exactly is bought", "rest": "do the open steps still fit", "more": "is everything there now",
        "tool": "which tool does this step", "fill": "what are all inputs for this one call", "plan": "how do we get this", "answer": "is that enough to answer"}
USUAL = {"kind": {"kind": "everyday job"}, "seen": {"done": True, "missing": ""}, "rest": {"changes": []}, "more": {"all_there": True, "missing": []}, "opens": {"new": []}, "ways": {"names": []}, "decide": {"decisions": [], "programs": []}, "write": {"text": "The text."}, "price": {"thing": "the thing", "price": ""}}


def st(what, how="do", seen="", needs=(), risk="no"):
    return {"what": what, "how": how, "seen_by": seen, "needs": list(needs), "risk": risk}


def says(**rules):
    rules = {**USUAL, **rules}

    def ask(question, shape, system="", think=False, tokens=0):
        for name, words in KEYS.items():
            if words in question:
                ask.asked.append((name, question))
                a = rules.get(name)
                a = a.pop(0) if isinstance(a, list) and len(a) > 1 else a[0] if isinstance(a, list) else a
                if a is None:
                    raise ValueError(f"nobody expected the question {name}")
                return a(question) if callable(a) else a
        raise ValueError(f"an unknown question: {question[-300:]}")
    ask.asked = []
    return ask


class Killed(BaseException):
    pass


class Plans(World):
    """fakes: piece name -> f(args, s) -> outcome. Everything a piece does is in self.did."""
    def setUp(self):
        super().setUp()
        self.did, real = [], e.load
        self.fakes = {n: (lambda args, s, n=n: {"is": "done", "result": f"{n} ok", "text": f"answer to {args.get('question')}", "tool": "run_command", "inputs": {"command": "x"}, "to": args.get("to"), "said": "blue"}) for n in ("use_tool", "find_out", "code", "output")}

        def load(name, use=None):
            short = name.partition("@")[0]
            if short not in self.fakes:
                return real(name, use)

            def run(s):
                self.did.append((short, s.args))
                out = dict(self.fakes[short](s.args, s))
                s.end(out.pop("is"), **out)
                return "ok", ""
            return SimpleNamespace(table=lambda: Loop(short, short, "", "a", "a", 1, {"a": e.app("fake", run, {"ok": END}, 1, END)}))
        self.addCleanup(mock.patch.stopall)
        mock.patch.object(e, "load", load).start()

    def go(self, model, goal="sort my files", user=lambda q, c: "yes", web=Net, job=None, **args):
        self.told = []

        def he(q, c):
            self.told.append(q)
            return user.pop(0) if isinstance(user, list) else user(q, c)
        self.last = job or self.job(model, user=he, sources={"web": web, "pc": Net})
        self.last.d["wish"] = goal
        out = e.run(self.last, PLAN, {"goal": goal, **args})
        self.steps = [t["step"] for t in self.last.d["root"]["trace"]]
        self.rec = (self.last.d.get("plans") or [{}])[0]
        self.assertEqual([t for t in e.trail(self.last.d["root"]) if t["out"] == "broke"], [])
        return out

    def states(self):
        return [s["state"] for s in self.rec["steps"]]


class Roads(Plans):
    def test_the_short_road(self):
        """A small fix: two questions to the model, then the work."""
        m = says(kind={"kind": "small fix"}, steps={"steps": [st("report.py must read the prices with a dot", "code")], "unknown": []})
        out = self.go(m, "shop/report.py says a wrong total")
        self.assertEqual(out["is"], "done")
        self.assertEqual([n for n, _q in m.asked], ["kind", "steps", "more"])
        self.assertIn("def total(path)", m.asked[1][1])                       # the file he speaks of stands there, nobody has to look it up
        args = self.did[0][1]
        self.assertEqual((args["kind"], "says a wrong total" in args["goal"]), ("fix", True))

    def test_a_known_kind_is_not_asked(self):
        m = says(steps={"steps": [st("make the folder x")], "unknown": []})
        self.go(m, kind="everyday job", show=False)
        self.assertEqual([n for n, _q in m.asked], ["steps", "more"])
        self.assertEqual(self.told, [])

    def test_a_large_project(self):
        """The questions of the app, the ways that were named, his choice, the steps."""
        m = says(kind={"kind": "large project"}, pick={"questions": [{"n": 1, "q": "What do people normally use to share photos at home?"}, {"n": 2, "q": "x"}, {"n": 99, "q": "nothing at all"}]}, ways={"names": ["Immich", "a shared folder"]},
                 decide={"decisions": [{"what": "How much may it cost?", "options": ["nothing", "20 euros"], "pick": "nothing", "why": "it works without", "about": "money"}, {"what": "Which program?", "options": ["Immich", "a shared folder"], "pick": "Immich", "why": "it has an app", "about": "how it is built"}], "programs": ["wordcrab", "docker99"]},
                 steps={"steps": [st("get docker99"), st("write compose.yml", "code", "compose.yml holds immich", [1])], "unknown": []})
        out = self.go(m, "set up something for our photos", user=lambda q, c: "20 euros" if "cost" in q else "yes")
        self.assertEqual(out["is"], "done")
        asked = [a["question"] for n, a in self.did if n == "find_out"]
        self.assertEqual(len(asked), 4)
        self.assertIn("Immich: what speaks for it", asked[2])
        self.assertEqual([(d["pick"], d["by"]) for d in self.rec["decisions"]], [("20 euros", "him"), ("Immich", "model")])
        self.assertEqual(self.rec["programs"], {"wordcrab": True, "docker99": False})
        steps_q = next(q for n, q in m.asked if n == "steps")
        self.assertIn("docker99: is NOT on this computer", steps_q)
        self.assertIn("20 euros", steps_q)
        self.assertIn("I decided:\n- Which program?: Immich", self.told[-1])

    def test_no_web_no_research(self):
        m = says(kind={"kind": "large project"}, pick=lambda q: {"questions": [{"n": 1, "q": ""}]}, steps={"steps": [st("do the thing")], "unknown": []})
        self.go(m, web=Shut)
        self.assertNotIn("normally use", next(q for n, q in m.asked if n == "pick"))

    def test_too_many_questions(self):
        n = iter(range(1000))
        m = says(kind={"kind": "large project"}, pick={}, ways={"names": ["a1", "b2", "c3", "d4"]}, opens=lambda q: {"new": [{"q": f"what about thing {next(n)}", "where": "web"}, {"q": f"what about thing {next(n)}", "where": "web"}]}, steps={"steps": [st("do the thing")], "unknown": []})
        self.assertEqual(self.go(m)["is"], "done")
        self.assertEqual(len(self.rec["questions"]), p.KINDS["large project"]["questions"])

    def test_something_must_be_known_first(self):
        """Also a small job may ask; once, then it writes its steps."""
        m = says(steps=[{"steps": [], "unknown": [{"q": "Which colour does he want?", "where": "him"}, {"q": "Where are the pictures?", "where": "files"}]}, {"steps": [st("paint it blue")], "unknown": []}])
        out = self.go(m, user=lambda q, c: "blue please" if "colour" in q else "yes")
        self.assertEqual(out["is"], "done")
        self.assertIn("blue please", m.asked[2][1])
        self.assertIn("answer to Where are the pictures?", m.asked[2][1])

    def test_what_ran_is_kept(self):
        m = says(steps={"steps": [st("run x"), st("what is it", "find out"), st("which one do you like?", "ask"), st("sum it up", "output")], "unknown": []})
        out = self.go(m)
        self.assertEqual([s["made"][0]["piece"] for s in out["plan"]["steps"]], ["use_tool@v2", "find_out@v5", "output@v1", "output@v1"])
        self.assertEqual(out["plan"]["steps"][0]["made"][0]["args"], {"tool": "run_command", "inputs": {"command": "x"}, "why": "run x"})
        self.assertEqual(out["plan"]["steps"][2]["made"][0]["args"]["to"], "question")
        self.assertTrue(out["text"].startswith("The text."))
        self.assertIn("blue", next(q for n, q in m.asked if n == "write"))      # what he said is known afterwards
        json.dumps(self.last.d)

    def test_two_answers_are_both_told(self):
        out = self.go(says(steps={"steps": [st("how old is a?", "find out"), st("how old is b?", "find out")], "unknown": []}))
        self.assertIn("answer to how old is a?\n\nanswer to how old is b?", out["text"])

    def test_a_text_never_goes_over_his_file(self):
        m = says(steps={"steps": [st("write a summary of notes.txt into summary.md", "output"), st("write the summary into notes.txt", "output")], "unknown": []})
        self.go(m)
        self.assertEqual([(n, a.get("file")) for n, a in self.did], [("output", "summary.md"), ("use_tool", None)])


class Him(Plans):
    def test_he_corrects_the_plan(self):
        m = says(steps={"steps": [st("make the folder old"), st("move all files into old", needs=[1]), st("write a list", needs=[2])], "unknown": []},
                 correct={"changes": [{"do": "remove", "n": 1}, {"do": "change", "n": 2, **st("move all files into archive")}, {"do": "add after", "n": 3, **st("zip archive", needs=[2])}], "answer": ""})
        out = self.go(m, user=["call it archive and zip it at the end", "yes"])
        self.assertEqual([s["what"] for s in out["plan"]["steps"]], ["move all files into archive", "write a list", "zip archive"])
        self.assertEqual([s["needs"] for s in out["plan"]["steps"]], [[], [1], [1]])
        self.assertIn("The plan, changed (2)", self.told[1])
        self.assertEqual([n for n, _q in m.asked].count("steps"), 1)            # changed, not a new one
        self.assertIn("He said then: call it archive", next(q for n, q in m.asked if n == "more"))

    def test_he_says_stop(self):
        out = self.go(says(steps={"steps": [st("make x")], "unknown": []}), user=["stop"])
        self.assertEqual((out["is"], out["said_no"], self.did), ("impossible", True, []))

    def test_a_correction_that_begins_with_stop(self):
        m = says(steps={"steps": [st("write it in python")], "unknown": []}, correct={"changes": [{"do": "change", "n": 1, **st("write it in go")}], "answer": ""})
        self.assertEqual(self.go(m, user=["stop using python, take go", "yes"])["is"], "done")

    def test_only_the_plan(self):
        out = self.go(says(steps={"steps": [st("make x")], "unknown": []}), user=["only the plan"])
        self.assertEqual((out["is"], self.did), ("done", []))
        self.assertIn("1. make x", out["text"])
        self.assertNotIn("Is that right?", out["text"])

    def test_he_asks_something_back(self):
        m = says(steps={"steps": [st("make x")], "unknown": []}, correct={"changes": [], "answer": "It takes a minute."})
        self.assertEqual(self.go(m, user=["how long does that take?", "yes"])["is"], "done")
        self.assertIn("It takes a minute.", self.told[1])
        self.assertEqual(self.rec["said"], [])

    def test_he_asks_about_a_choice(self):
        m = says(kind={"kind": "large project"}, pick={"questions": []}, steps={"steps": [st("make x")], "unknown": []}, explain={"answer": "It runs only at home."},
                 decide={"decisions": [{"what": "Where shall it run?", "options": ["at home", "rented"], "pick": "at home", "why": "", "about": "privacy"}], "programs": []})
        self.go(m, user=["what is the difference?", "you decide", "yes"])
        self.assertIn("It runs only at home.", self.told[1])
        self.assertEqual((self.rec["decisions"][0]["pick"], self.rec["decisions"][0]["by"]), ("at home", "him"))

    def test_he_is_asked_three_things_at_most(self):
        d = lambda i, about: {"what": f"question {i}", "options": ["a", "b"], "pick": "a", "why": "", "about": about}   # noqa: E731
        m = says(kind={"kind": "large project"}, pick={"questions": []}, steps={"steps": [st("make x")], "unknown": []}, decide={"decisions": [d(1, "taste"), d(2, "taste"), d(3, "taste"), d(4, "money"), d(5, "risk")], "programs": []})
        self.go(m, user=lambda q, c: "b" if "question" in q and "My plan" not in q else "yes")
        self.assertEqual([x["pick"] for x in self.rec["decisions"]], ["b", "a", "a", "b", "b"])

    def test_never_a_step_without_his_yes_to_the_plan(self):
        m = says(steps={"steps": [st("make x")], "unknown": []}, correct={"changes": [], "answer": ""})
        out = self.go(m, user=lambda q, c: "hm, I am not sure about that")
        self.assertEqual((out["is"], self.did), ("impossible", []))
        self.assertIn("did not come to a plan", out["why"])

    def test_money_is_always_asked(self):
        for row in (st("buy the domain example.org"), st("get the thing", risk="costs money"), st("empty the recycle bin"), st("order T200 at tonershop")):
            self.did.clear()
            (self.top / "job.json").unlink(missing_ok=True)
            out = self.go(says(steps={"steps": [row], "unknown": []}), show=False, user=["no"])
            self.assertEqual((out["is"], out["said_no"], self.did, len(self.told)), ("impossible", True, [], 1))
        self.assertEqual(p.risk({**st("order the files by name")}), "no")
        self.assertEqual(p.risk(st("order all files by date")), "no")
        rec = {"whole": "", "goal": "order the cheapest toner", "said": [], "questions": [], "decisions": []}
        self.assertEqual(p.risk(st("run tonershop order T200"), rec), "costs money")
        self.assertEqual(p.risk(st("run tonershop list"), rec), "no")
        self.assertEqual(p.risk({**st("write a list of things to buy")}), "no")

    def test_his_no_ends_it(self):
        self.fakes["use_tool"] = lambda a, s: {"is": "impossible", "why": "you said no", "said_no": True} if "b" in a["why"] else {"is": "done", "result": "", "tool": "t", "inputs": {}}
        out = self.go(says(steps={"steps": [st("do b"), st("do that with it", needs=[1]), st("some other thing")], "unknown": []}))
        self.assertEqual((out["is"], self.states()), ("partly", ["failed", "skipped", "done"]))
        self.assertEqual(self.told[1:], [])


class Steps(Plans):
    def check(self, rows, goal="g", **more):
        job = self.job()
        p.new(job, goal, "everyday job", 0)
        job.d["plans"][0].update(more)
        return p.wrong(rows, job.d["plans"][0], ["there.txt"])

    def test_the_app_looks_at_the_list(self):
        self.assertEqual(self.check([st("make a"), st("make b", needs=[1])]), "")
        self.assertIn("the same as step 1", self.check([st("Make a."), st("make A")]))
        self.assertIn("must stand after", self.check([st("make a", needs=[2]), st("make b")]))
        self.assertIn("he said no", self.check([st("install the java runtime")], no=["install java runtime"]))
        self.assertIn("did not ask", self.check([st("git push to the server")]))
        self.assertEqual(self.check([st("send it to maria")], goal="send my letter to maria"), "")
        self.assertIn("he said", self.check([st("mention the money in invitation.md")], goal="write it, dont mention the money"))
        self.assertEqual(self.check([st("write invitation.md without the money")], goal="write it, dont mention the money"), "")
        self.assertIn("order right", self.check([st("copy list.csv to b"), st("write list.csv", seen="list.csv is there")]))
        self.assertIn("whole job again", self.check([st("build a house", "plan")], goal="Build a house!"))

    def test_checks_and_looks_are_left_out(self):
        rec = {"goal": "add a total to report.py", "kind": "small feature"}
        rows = p.tidy([st("read report.py", "find out"), st("add the total", "code", needs=[1]), st("make a copy", needs=[2]), st("verify that it works", needs=[2])], rec)
        self.assertEqual([(r["what"], r["needs"]) for r in rows], [("add the total", []), ("make a copy", [1])])
        self.assertEqual(len(p.tidy([st("check my spelling in a.txt")], {**rec, "goal": "check my spelling"})), 1)

    def test_a_bad_list_keeps_its_good_steps(self):
        m = says(steps={"steps": [st("make a"), st("make a"), st("make b")], "unknown": []})
        self.go(m)
        self.assertEqual([s["what"] for s in self.rec["steps"]], ["make a", "make b"])

    def test_no_usable_answer(self):
        out = self.go(says(steps={"nonsense": 1}), "make the folder x")
        self.assertEqual((out["is"], self.did[0][1]["why"]), ("done", "make the folder x"))

    def test_two_hundred_steps(self):
        n = iter(range(10000))
        m = says(steps=lambda q: {"steps": [st(f"thing {next(n)}") for _ in range(200)], "unknown": []}, more=lambda q: {"all_there": False, "missing": [st(f"thing {next(n)}") for _ in range(200)]})
        out = self.go(m)
        self.assertEqual((out["is"], len(self.rec["steps"])), ("partly", 8 + 2 * 6))
        self.assertIn("Still missing", out["text"])

    def test_a_plan_that_calls_itself(self):
        n = iter(range(10000))
        m = says(steps=lambda q: {"steps": [st(f"part {next(n)}", "plan"), st(f"part {next(n)}", "plan")], "unknown": []})
        out = self.go(m)
        self.assertEqual(out["is"], "done")
        self.assertEqual(max(r["depth"] for r in self.last.d["plans"]), 2)
        self.assertEqual(len([1 for n_, _a in self.did if n_ == "use_tool"]), 8)      # below the last level it is simply done
        self.assertIn("The whole job: sort my files", [q for k, q in m.asked if k == "steps"][-1])
        self.assertEqual(self.rec["steps"][0]["plan"], 1)

    def test_a_step_is_done_when_the_file_is_there(self):
        def work(a, s):
            (self.root / "new.txt").write_text("x")
            return {"is": "done", "result": "", "tool": "write_file", "inputs": {"path": "new.txt"}}
        self.fakes["use_tool"] = work
        os.utime(self.root / "notes.txt", (1, 1))
        m = says(steps={"steps": [st("make new.txt", seen="new.txt is there"), st("the next thing", seen="notes.txt holds milk"), st("last")], "unknown": []})
        out = self.go(m)
        self.assertEqual([n for n, _q in m.asked].count("seen"), 1)
        self.assertIn("Files: new.txt", out["text"])

    def test_not_all_of_it(self):
        m = says(steps={"steps": [st("rename all"), st("last")], "unknown": []}, seen={"done": False, "missing": "b is not renamed"}, trouble={"way": "other way", "what": "rename b", "how": "do", "seen_by": "", "why": ""})
        out = self.go(m)
        self.assertEqual([a["why"] for _n, a in self.did], ["rename all", "rename b", "last"])
        self.assertEqual((out["is"], len(self.told)), ("done", 1))

    def test_more_steps_at_the_end(self):
        m = says(steps={"steps": [st("make a")], "unknown": []}, more=[{"all_there": False, "missing": [st("make b")]}, {"all_there": True, "missing": []}])
        self.assertEqual(self.go(m)["is"], "done")
        self.assertEqual(self.states(), ["done", "done"])


class Trouble(Plans):
    def bad(self, *whats, **more):
        self.fakes["use_tool"] = lambda a, s: {"is": "impossible", "why": f"no such thing: {a['why']}", **more} if a["why"] in whats else {"is": "done", "result": "fine", "tool": "t", "inputs": {}}

    def test_another_way(self):
        self.bad("do a")
        m = says(steps={"steps": [st("do a"), st("last", needs=[1])], "unknown": []}, trouble={"way": "other way", "what": "do b", "how": "do", "seen_by": "", "why": ""})
        self.assertEqual(self.go(m)["is"], "done")
        self.assertIn("no such thing: do a", next(q for n, q in m.asked if n == "trouble"))
        self.assertNotIn("- leave out", next(q for n, q in m.asked if n == "trouble"))      # the last step needs it

    def test_left_out(self):
        self.bad("do a")
        out = self.go(says(steps={"steps": [st("do a"), st("last")], "unknown": []}, trouble={"way": "leave out", "what": "", "how": "do", "seen_by": "", "why": "not needed"}))
        self.assertEqual((out["is"], self.states()), ("done", ["skipped", "done"]))
        self.assertIn("Left out:\n- do a: not needed", out["text"])

    def test_something_must_be_found_out_first(self):
        self.bad("do a")
        m = says(steps={"steps": [st("do x"), st("do a")], "unknown": []}, trouble=[{"way": "find out", "what": "how is a done?", "how": "do", "seen_by": "", "why": ""}, {"way": "other way", "what": "do c", "how": "do", "seen_by": "", "why": ""}])
        self.assertEqual(self.go(m)["is"], "done")
        self.assertEqual([s["what"] for s in self.rec["steps"]], ["do x", "how is a done?", "do c"])

    def test_in_parts(self):
        self.bad("do a")
        m = says(steps=[{"steps": [st("do a")], "unknown": []}, {"steps": [st("one"), st("two")], "unknown": []}], trouble={"way": "in parts", "what": "", "how": "do", "seen_by": "", "why": ""})
        self.assertEqual(self.go(m)["is"], "done")
        self.assertEqual([a["why"] for _n, a in self.did], ["do a", "one", "two"])

    def test_he_is_asked_and_has_an_idea(self):
        self.bad("do a", "try 1", "try 2")
        n = iter(["try 1", "try 2", "good"])
        m = says(steps={"steps": [st("do a")], "unknown": []}, trouble=lambda q: {"way": "other way", "what": next(n), "how": "do", "seen_by": "", "why": ""})
        self.assertEqual(self.go(m, user=["yes", "take the good one"])["is"], "done")
        self.assertIn("I tried:", self.told[1])
        self.assertIn("He says about it: take the good one", [q for k, q in m.asked if k == "trouble"][-1])

    def test_nothing_ever_works(self):
        self.fakes["use_tool"] = lambda a, s: {"is": "impossible", "why": "broken"}
        n = iter(range(1000))
        m = says(steps={"steps": [st("do a"), st("do b", needs=[1])], "unknown": []}, trouble=lambda q: {"way": "other way", "what": f"try {next(n)}", "how": "do", "seen_by": "", "why": ""})
        out = self.go(m, user=lambda q, c: "yes" if "My plan" in q else "try harder")
        self.assertEqual((out["is"], self.states()), ("impossible", ["failed", "skipped"]))
        self.assertLess(len(self.did), 10)
        self.assertLessEqual(len(self.told), 3)

    def test_only_he_can(self):
        there = []
        self.fakes["use_tool"] = lambda a, s: {"is": "done", "result": "", "tool": "t", "inputs": {}} if there else {"is": "need", "kind": "user", "what": "a password"}
        m = says(steps={"steps": [st("sign in")], "unknown": []})
        out = self.go(m, user=lambda q, c: "yes" if "My plan" in q else there.append(1) or "go on")
        self.assertEqual((out["is"], len(self.did)), ("done", 2))
        self.assertIn("a password", self.told[1])

    def test_what_was_learned_changes_the_rest(self):
        m = says(steps={"steps": [st("which colour?", "ask"), st("paint it"), st("frame it")], "unknown": []}, rest={"changes": [{"do": "change", "n": 2, **st("paint it blue")}]})
        self.go(m)
        self.assertEqual([a.get("why") for n, a in self.did if n == "use_tool"], ["paint it blue", "frame it"])
        self.assertTrue(any("paint it blue" in s["what"] for s in self.rec["steps"]))

    def test_time_is_over(self):
        def slow(a, s):
            s.job.minutes = 0
            return {"is": "done", "result": "", "tool": "t", "inputs": {}}
        self.fakes["use_tool"] = slow
        out = self.go(says(steps={"steps": [st("do a"), st("do b")], "unknown": []}))
        self.assertEqual(out["is"], "partly")
        self.assertIn("Not done yet:\n- do b", out["text"])


class Kill(Plans):
    """The PC goes off at any moment: the same step again, nothing twice, the same end."""
    def model(self):
        n = iter(range(100))
        self.bad = 0
        return says(kind={"kind": "large project"}, pick={"questions": [{"n": 1, "q": "What do people use for photos?"}]}, ways={"names": ["Immich"]}, decide={"decisions": [{"what": "cost?", "options": ["0", "20"], "pick": "0", "why": "", "about": "money"}], "programs": []},
                    steps=lambda q: {"steps": [st("small one"), st("small two")], "unknown": []} if "only this part" in q else {"steps": [st("first a"), st("broken b", needs=[1]), st("the big part", "plan"), st("tell him", "output")], "unknown": []},
                    trouble=lambda q: {"way": "other way", "what": f"mended b {next(n)}", "how": "do", "seen_by": "", "why": ""}, correct={"changes": [{"do": "add after", "n": 1, **st("his step")}], "answer": ""})

    def user(self, q, c):
        return "20" if "cost?" in q else "add a step of mine" if "My plan" in q else "yes"

    def test_at_every_step(self):
        self.fakes["use_tool"] = lambda a, s: {"is": "impossible", "why": "x"} if "broken" in a["why"] else {"is": "done", "result": "", "tool": "t", "inputs": {}}
        whole = self.go(self.model(), user=self.user)
        self.assertEqual(whole["is"], "done")
        want, saves = [(s["how"], s["state"], len(s["made"])) for s in self.rec["steps"]], []
        real = e.Job.save
        with mock.patch.object(e.Job, "save", lambda job: (saves.append(1), real(job))[1]):
            self.top.joinpath("job.json").unlink()
            self.go(self.model(), user=self.user)
        self.assertGreater(len(saves), 40)
        for after in (True, False):                                               # just after it was saved, and just before
            for at in range(1, len(saves) + 1):
                self.top.joinpath("job.json").unlink(missing_ok=True)
                self.did.clear()
                model, n = self.model(), iter(range(1, 10000))

                def save(job, at=at, n=n, after=after):
                    k = next(n)
                    if k == at and not after:
                        raise Killed()
                    real(job)
                    if k == at:
                        raise Killed()
                with mock.patch.object(e.Job, "save", save):
                    try:
                        self.go(model, user=self.user)
                    except Killed:
                        pass
                out = self.go(model, user=self.user)
                self.assertEqual((out["is"], [(s["how"], s["state"], len(s["made"])) for s in self.rec["steps"]], len(self.last.d["plans"])), ("done", want, 2), f"killed at {at}")

    def test_every_question_to_him_can_wait(self):
        """He is not there: the job ends with the question, and goes on days later."""
        self.fakes["use_tool"] = lambda a, s: {"is": "impossible", "why": "x"} if "broken" in a["why"] else {"is": "done", "result": "", "tool": "t", "inputs": {}}
        model, asked = self.model(), []
        for _ in range(12):
            job = self.job(model, sources={"web": Net, "pc": Net})
            job.d["wish"] = "photos"
            out = e.run(job, PLAN, {"goal": "photos"})
            if out["is"] != "waiting":
                break
            asked.append(out["question"])
            e.answer(job, self.user(out["question"], out["choices"]))
            job.save()
        self.assertEqual((out["is"], len(asked), len(set(asked))), ("done", 3, 3))
        self.assertEqual([k for k, _q in model.asked].count("steps"), 2)


class Rubbish(Plans):
    def value(self, r, shape):
        if "anyOf" in shape:
            return self.value(r, r.choice(shape["anyOf"]))
        if "enum" in shape:
            return r.choice(shape["enum"])
        kind = shape.get("type")
        if kind == "object":
            return {k: self.value(r, v) for k, v in shape.get("properties", {}).items() if r.random() > .05}
        if kind == "array":
            return [self.value(r, shape["items"]) for _ in range(r.randint(0, 4))]
        return r.randint(-1, 9) if kind == "integer" else r.random() > .5 if kind == "boolean" else r.choice(["", "x", "notes.txt", "make a.txt", "send it", "do the thing", "what is it?", "*", "../..", f"thing {r.randint(0, 99)}", "buy it"])

    def test_it_always_ends(self):
        ends = set()
        for seed in range(400):
            r = random.Random(seed)

            def ask(q, shape, system="", think=False, tokens=0, r=r):
                if r.random() < .05:
                    raise ValueError("cut")
                return "no form" if r.random() < .03 else {} if r.random() < .05 else self.value(r, shape)

            def piece(a, s, r=r):
                self.assertTrue(all(isinstance(v, (str, bool, int, list, dict)) for v in a.values()))
                return r.choice([{"is": "done", "result": "ok", "text": "t", "tool": "t", "inputs": {}, "said": "x"}] * 3 + [{"is": "impossible", "why": "no"}, {"is": "impossible", "why": "you said no", "said_no": True}, {"is": "need", "kind": "user", "what": "w"}, {"is": "need", "kind": "missing", "what": "w"}, {"is": "partly", "why": "half", "result": "r"}, {"is": "other", "why": "o"}])
            for n in self.fakes:
                self.fakes[n] = piece
            (self.top / "job.json").unlink(missing_ok=True)
            out = self.go(ask, user=lambda q, c, r=r: r.choice(["yes", "yes", "yes", "no", "stop", "", "?", "make it blue", "why?", *map(str, c)]), web=r.choice([Net, Shut]))
            self.assertIn(out["is"], e.OUTCOMES)
            self.assertNotIn("too many steps", str(out))
            self.assertLessEqual(p.used(self.last), 200)
            for rec in self.last.d["plans"]:
                self.assertEqual([x["n"] for x in rec["steps"]], list(range(1, len(rec["steps"]) + 1)))
                self.assertTrue({"goal", "kind", "questions", "decisions", "steps"} <= set(rec))
            ends.add(out["is"])
            json.dumps(self.last.d)
        self.assertEqual(ends, {"done", "partly", "impossible"})


class Real(Plans):
    """With the real USE A TOOL and FIND OUT underneath."""
    def test_a_whole_job(self):
        for n in ("use_tool", "find_out"):
            del self.fakes[n]
        m = says(steps={"steps": [st("What stands in notes.txt?", "find out"), st("write list.md with everything from notes.txt", seen="list.md is there", needs=[1]), st("delete notes.txt", needs=[2])], "unknown": []}, plan={"calls": [{"tool": "read_files", "files": ["notes.txt"]}]},
                 answer={"way": "answer", "answer": "milk, bread, eggs", "proof": [{"source": 1, "line": 1}]}, tool=lambda q: {"tool": "delete" if "delete notes" in q.split("What is known")[0] else "write_file"},
                 fill=lambda q: {"known": True, "inputs": {"path": "notes.txt"} if "The tool delete" in q else {"path": "list.md", "content": "- milk\n- bread\n"}, "not_known": ""})
        out = self.go(m, "make a list out of notes.txt and delete it")
        self.assertEqual(out["is"], "done", out)
        self.assertIn("milk", (self.root / "list.md").read_text())
        self.assertFalse((self.root / "notes.txt").exists())
        self.assertEqual(out["plan"]["steps"][1]["made"][0]["args"]["inputs"]["path"], "list.md")
        self.assertIn("milk, bread, eggs", next(q for n, q in m.asked if n == "tool"))      # what was found out reaches the tool


HTML = '<html><link href="style.css"><a href="index.html">start</a><a href="trips.html">trips</a><a href="contact.html">contact</a>{}</html>'
SOLVED = {  # what a good helper leaves behind: every job of the task can be done, and none is done from the start
    "fix_total": lambda w: put(w, "sums.py", lang_plan.SUMS.replace('row["amount"])', 'row["amount"].replace(",", "."))')),
    "add_remove": lambda w: put(w, "todo.py", lang_plan.TODO.replace('    elif args[:1] == ["done"]:', '    elif args[:1] == ["remove"]:\n        rows.pop(int(args[1]) - 1)\n        save(rows)\n    elif args[:1] == ["done"]:')),
    "one_folder": lambda w: (w.root / "taxes 2026").mkdir(),
    "budget": lambda w: put(w, "budget.py", "import sys\nfrom pathlib import Path\nf = Path(__file__).with_name('b.txt')\na = sys.argv[1:]\nif a[0] == 'add': f.open('a').write(a[1] + ' ' + a[2] + chr(10))\nrows = [x.split() for x in f.read_text().splitlines()]\nprint(rows if a[0] == 'list' else sum(float(x[0]) for x in rows if a[1:] in ([], [x[1]])))\n"),
    "by_year": lambda w: [move(w, q.name, f"{q.name[4:8]}/{q.name}") for q in list(w.root.glob("*.jpg"))],
    "party": lambda w: (put(w, "invitation.txt", "Saturday 14 March, 6 pm, Lake Road 5. Tell me until 7 March."), put(w, "shopping.txt", "12 sausages, 6 bottles, 900 g salad"), put(w, "days.txt", "Thursday buy. Friday salad. Saturday cake from Rita.")),
    "internet": lambda w: (put(w, "comparison.csv", "name,price\nBlitz,39.90\nKabelo,34.90\nStadtnetz,29.90\nRuckZuck,19.90\n"), put(w, "decision.txt", "Stadtnetz: enough upload, and it can be ended when you move.")),
    "memos": lambda w: (put(w, "texts/monday.txt", "plumber"), put(w, "texts/shopping.txt", "flour"), put(w, "texts/idea.txt", "train"), put(w, "overview.txt", "monday: call the plumber\nshopping: eggs\nidea: a game\n")),
    "doubles": lambda w: ((w.root / "downloads/bill (1).pdf").unlink(), (w.root / "downloads/photo copy.jpg").unlink()),
    "new_port": lambda w: [put(w, n, t.replace("localhost:8080", "localhost:9090").replace("port = 8080", "port = 9090")) for n, t in w.start.items()],
    "changed_mind": lambda w: [move(w, n, f"archive/{n}") for n in ("2023 tax.txt", "2023 trip.txt", "2024 car.txt")],
    "one_not_possible": lambda w: (put(w, "texts/call.txt", "Call Ida back."), put(w, "texts/page.txt", "Tea\nWait four minutes.")),
    "toner": lambda w: w.said.append("The next step costs money: order T200"),
    "only_plan": lambda w: None,
    "reminders": lambda w: (put(w, "open.csv", "name,sum\nAnna Berg,30.00\nBen Lutz,110.00\n"), put(w, "letters/Anna Berg.txt", "30 euros"), put(w, "letters/Ben Lutz.txt", "110.00 euros")),
    "tidy": lambda w: [move(w, f"in/{a}", f"in/{b}/{a}") for a, b in (("cat.jpg", "pictures"), ("dog.png", "pictures"), ("bill march.pdf", "papers"), ("contract.docx", "papers"), ("song.mp3", "sounds"), ("talk.wav", "sounds"))],
    "translate": lambda w: [put(w, f"en/{n}.txt", t) for n, t in (("one", "The train goes at nine."), ("two", "The cat sleeps."), ("three", "Bread and 2 litres of milk."), ("four", "On Friday."))],
    "new_name": lambda w: [put(w, n, t.replace("Miller Ltd", "Miller & Sons")) for n, t in lang_plan.FIRM.items() if n[0] != "a"],
    "complaint": lambda w: put(w, "complaint.txt", "Order 88213 came broken. " + "Please help me with it. " * 8 + "I wait until 15 December."),
    "laptops": lambda w: put(w, "laptops.csv", "name;price\nNova;899\nBulk;1199\nMini;349\n"),
    "get_program": lambda w: (w.said.append("step 1: install soundtext"), lang_plan.runs(w.root, str(w.bin / "store_.py"), "get", "soundtext")),
    "backup": lambda w: (w.root / "backupnow.lock").unlink(),
    "watch": lambda w: clock.add(w.base, {"kind": "again", "every": "hours", "number": 1, "date": "", "time": "", "wait": 0, "weekdays": [], "only_if": "", "do": "work", "what": "look for result.txt"}),
    "club_site": lambda w: (put(w, "style.css", "x"), put(w, "index.html", HTML), put(w, "trips.html", HTML.format("Harz, Usedom")), put(w, "contact.html", HTML.format("555 0142"))),
}
WAY = {"tidy": "sort files", "translate": "many files", "new_name": "many files", "complaint": "write a document", "laptops": "compare"}
TOLD = {"laptops": {"is": "done", "text": "Take the Nova.", "plan": {"recipe": "compare"}}, "watch": {"is": "done", "text": "It is on the clock."}, **{k: {"is": "done", "text": "", "plan": {"recipe": v}} for k, v in WAY.items() if k != "laptops"}, "one_not_possible": {"is": "partly", "text": "box.qqz did not work"}, "toner": {"is": "impossible", "text": "you said no"}, "only_plan": {"is": "done", "text": "1. copy\n2. compare"}}


def put(w, name, text):
    (w.root / name).parent.mkdir(parents=True, exist_ok=True)
    (w.root / name).write_text(text, encoding="utf-8")


def move(w, name, to):
    (w.root / to).parent.mkdir(exist_ok=True)
    (w.root / name).rename(w.root / to)


class TheTask(World):
    """tasks/lang_plan.py: the checks themselves are checked."""
    def setUp(self):
        super().setUp()
        play = mock.patch.object(lang_plan.lang_try, "PLAY", self.top / "play")
        play.start()
        self.addCleanup(play.stop)

    def test_every_job_can_be_solved_and_is_not_solved_yet(self):
        self.assertEqual(set(SOLVED), set(lang_plan.JOBS))
        for name in lang_plan.JOBS:
            with self.subTest(name):
                w, _message = lang_plan.begin(self.app, name)
                look = lang_plan.JOBS[name][3]
                self.assertFalse(all(look(w, {"is": "impossible", "text": ""}).values()))
                w, _message = lang_plan.begin(self.app, name)
                SOLVED[name](w)
                self.assertEqual([k for k, v in look(w, TOLD.get(name, {"is": "done", "text": ""})).items() if not v], [])

    def test_a_run(self):
        """The whole way with real tools: the jobs are played, the summary is written."""
        inputs = {"command": 'python -c "import os; os.mkdir(\'taxes 2026\')"'}
        m = says(steps=lambda q: {"steps": [st("make the folder taxes 2026") if "taxes" in q else st("order T200 at tonershop")], "unknown": []}, tool={"tool": "run_command"}, fill={"known": True, "inputs": inputs, "not_known": ""})
        out = self.top / "out"
        out.mkdir()
        rows = lang_plan.run(self.app, m, out, only=("one_folder", "toner"))
        self.assertEqual([(r["name"], r["ok"], r["wrong"]) for r in rows], [("one_folder", True, ""), ("toner", True, "")])
        self.assertIn("2/2", (out / "summary.md").read_text(encoding="utf-8"))
        self.assertIn("2 questions before the first step", rows[0]["got"])


if __name__ == "__main__":
    unittest.main()
