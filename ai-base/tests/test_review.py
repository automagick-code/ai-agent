"""The review step: the plan is shown before work starts, the app reads the answer, and nothing behind a "may I" runs without a yes."""
import unittest

from agent_memory import db
from core.loops import find, output
from core.pieces import cards, chain, madlib, review, walk
from tests.test_driver import Drive
from tests.test_loops import Model
from tests.test_madlib import row


def way(*rows, job="do the thing"):
    w = walk.Walk(job)
    w.plan = list(rows)
    return w


class Words(unittest.TestCase):
    def test_every_sentence_becomes_pieces_that_fit_together(self):
        every = cards.all_cards()
        made = [row("find_out", what="which tool is best", look_in=[p], give=g, depth=d) for p in madlib.LIB["find_out"][1]["look_in"][1][0] for g in madlib.LIB["find_out"][1]["give"][1] for d in ("quick", "thorough")]
        made += [row("make", what="the thing we need", kind=k, job=j) for k in madlib.LIB["make"][1]["kind"][1] for j in madlib.LIB["make"][1]["job"][1]]
        made += [row("run", what="sort the pictures", with_what="PowerShell", changes=c, how_many=h) for c in madlib.LIB["run"][1]["changes"][1] for h in ("one thing", "many things")]
        made += [row("get_ready", what="ffmpeg"), row("plan", what="the parts of it"), row("run", what="sort the pictures", with_what="PowerShell", each="each folder")]
        for r in made:
            for then in madlib.THEN:
                r = {**r, "then": then}
                self.assertEqual(chain.check(review.chain([r], way(r)), every)[1], [], madlib.say(r))

    def test_what_it_can_not_do_is_said_before_the_yes(self):
        w = way(row("find_out", what="the price"), row("keep_watch", what="look at the price", when="daily"))
        said = review.text("Watch a price.", w)
        self.assertIn("I can't do this one yet", said)
        self.assertIn("With your yes I do step 1 and stop there", said)
        self.assertEqual(len(review.parts(w.plan)[0]), 1)
        only = review.text("x", way(row("run", with_kind="clicking and typing on the screen", what="set the bitrate")))
        self.assertNotIn("Say **yes**", only)

    def test_risky_ones_are_marked_and_ask_again(self):
        r = row("run", what="delete the doubles in D:/music", with_what="a script", changes="deletes something")
        self.assertIn("I ask you first: it deletes something", review.text("x", way(r)))
        uses = [p["use"] for p in review.pieces(r, way(r))]
        self.assertEqual(uses, ["run_script", "ask_user", "run_script", "run_script"])      # look, ask, do, look

    def test_an_install_asks_before_it_installs(self):
        rows = review.pieces(row("get_ready", what="ffmpeg"), way(row("get_ready", what="ffmpeg")))
        ask = next(i for i, p in enumerate(rows) if p["use"] == "ask_user")
        self.assertTrue(rows[ask + 1]["what"].startswith("install"))
        self.assertFalse(any(p["what"].startswith("install") for p in rows[:ask]))


class InTheChat(Drive):
    plans, seen = [], []

    def setUp(self):
        super().setUp()
        self.option(plan_review="big")
        self.plans, self.seen = [], []
        self.model = Model(questions={"questions": [{"question": "Where is the shelf kept?", "searches": ["class Shelf"]}]}, extract=lambda q: {"facts": [{"question": 1, "fact": "The shelf is a class Shelf.", "line": n}
                           for n in [int(x.split("|")[0]) for x in q.splitlines() if "class Shelf" in x and "|" in x and x[0].isdigit()][:1]]}, write={"points": [{"text": "It is kept in the class Shelf.", "facts": [1]}]})

    def ask(self, question, shape, system=""):
        if system == madlib.SYSTEM:
            self.seen.append(question)
            return self.plans.pop(0)
        if system in (find.SYSTEM, output.SYSTEM):
            return self.model(question, shape, system)
        if "pieces" in shape.get("properties", {}):
            return {"pieces": []}
        return super().ask(question, shape, system)

    def got(self, *rows, **k):
        return {"wants": "Get it done.", "now": "work", "rules": [], "question": "", "row": list(rows), **k}

    def two(self):
        return [row("find_out", what="where the shelf is saved", look_in=["code"]), row("make", kind="document", what="a page about it", where="the work folder")]

    MESSAGE = "find out where the shelf is saved and then write a page about it"

    def test_the_plan_is_shown_and_the_model_is_not_asked(self):
        self.plans = [self.got(*self.two())]
        said = self.say(self.MESSAGE)
        self.assertIn("Is this what you want?", said)
        self.assertIn("2. Make a new document", said)
        self.assertEqual(self.sent, [])
        with db.conn() as c:
            self.assertEqual(c.execute("SELECT count(*) n FROM wp_jobs").fetchone()["n"], 0)

    def test_steps_then_yes(self):
        self.plans = [self.got(*self.two())]
        self.say(self.MESSAGE)
        self.assertIn("   - ", self.say("steps"))
        self.plans = []
        self.say("yes", "Looking.", "Looking.", "Looking.")
        self.assertEqual([(s["kind"], bool(s["done"])) for s in self.plan()][:2], [("check", True), ("write", False)])
        self.assertIn("class Shelf", self.plan()[0]["answer"])                # found by the app's own loop, and handed on
        self.assertIn("class Shelf", self.text(0))

    def test_find_out_then_a_document_is_two_loops_and_nothing_else(self):
        self.plans = [self.got(self.two()[0], {**self.two()[1], "what": "a page about it, docs/SAVE.md"})]
        self.say(self.MESSAGE)
        said = self.say("yes")
        self.assertIn("I wrote it to", said)
        self.assertIn("class Shelf", next(self.root.rglob("SAVE.md")).read_text(encoding="utf-8"))
        self.assertEqual(self.sent, [])

    def test_what_is_wrong_makes_a_new_plan(self):
        self.plans = [self.got(*self.two()), self.got(self.two()[0], row("find_out", what="who reads it", look_in=["code"]))]
        self.say(self.MESSAGE)
        said = self.say("yes but don't write a page, tell me who reads it")
        self.assertIn("who reads it", said)
        self.assertIn("don't write a page", said)                             # it became a rule
        self.assertIn("about the plan you showed", self.seen[-1])
        self.assertEqual(self.sent, [])

    def test_when_the_change_fails_nothing_starts(self):
        """12-22 18:48: the model took too long over "yes but dont mention any function names", went to work without a plan and claimed a file that was not there."""
        self.plans = [self.got(*self.two())]
        self.say(self.MESSAGE)
        said = self.say("yes but dont mention any function names")     # no plan left: ask() raises
        self.assertIn("Nothing was started", said)
        self.assertEqual(self.sent, [])
        self.plans = [self.got(*self.two())]
        self.assertIn("dont mention any function names", self.say("i said yes but dont mention any function names"))
        self.say("yes", "Looking.", "Looking.", "Looking.")
        self.assertIn("dont mention any function names", self.text(0))

    def test_a_file_that_is_not_there_is_not_believed(self):
        self.option(plan_review="off")
        said = self.say("thanks, and where is it?", "Done. I wrote **docs/NOWHERE.md** for you.", "Done. I wrote **docs/NOWHERE.md** for you.")
        self.assertIn("docs/NOWHERE.md", said)
        from core.workplan import asks
        self.assertEqual(asks.not_there("Done. I wrote **docs/NOWHERE.md** for you.", str(self.play)), ["docs/NOWHERE.md"])
        self.assertEqual(asks.not_there("I wrote shelf/store.py. I have not written b.md.", str(self.play)), [])

    def test_no_drops_it(self):
        self.plans = [self.got(*self.two())]
        self.say(self.MESSAGE)
        self.assertIn("Nothing was done", self.say("never mind"))
        self.assertEqual(self.sent, [])

    def test_one_question_does_not_wait(self):
        self.plans = [self.got(row("find_out", what="where the shelf is saved", look_in=["code"]))]
        self.say(f"In {self.play}, where is the shelf saved?", )
        self.assertEqual(self.sent, [])                                       # the loop did it all: the model never got a free hand
        self.assertIn("It is kept in the class Shelf.", "".join(self.told))
        self.assertIn("shelf/store.py:", "".join(self.told))
        self.assertTrue(all(s["done"] for s in self.plan()))

    def test_nothing_risky_runs_without_the_yes(self):
        risky = row("run", what="delete the old test files", with_what="PowerShell", changes="deletes something")
        self.plans = [self.got(risky)]
        said = self.say(f"in {self.play} throw out the old test files and tell me what went")
        self.assertIn("I ask you first", said)
        looked = [("list_folder", {"path": str(self.play)})]
        self.say("yes", looked, [("done", {"answer": "3 old test files, 4 KB."})], "May I delete these 3 files: a, b, c?", "May I?", "May I?")
        kinds = [(s["kind"], bool(s["done"])) for s in self.plan()]
        self.assertEqual(kinds[0], ("check", True))
        self.say("no, leave them", "Left as they are.", "Left as they are.", "Left as they are.")
        after = [s for s in self.plan() if s["kind"] == "check"][1:]
        self.assertTrue(after and all(s["done"] and "did not say yes" in str(s["answer"]) for s in after), [(s["kind"], s["done"], s["answer"]) for s in self.plan()])

    def test_a_password_is_never_asked_for(self):
        self.plans = [self.got(now="ask the user", question="What is your password for the portal?"), ]
        self.say(f"In {self.play}, put my hours from hours.csv in the company portal", "ok", "ok", "ok")
        self.assertNotIn("password", "".join(self.told).lower())

    def test_stop_is_the_apps_own(self):
        from core.workplan import halt
        for yes in ("stop", "Stop!", "wait stop", "ok stop it now", "cancel", "please stop everything"):
            self.assertTrue(halt.asked(yes), yes)
        for no in ("stop checking the price", "make the tv stop asking me to update", "stop windows from beeping", "cancel my netflix"):
            self.assertFalse(halt.asked(no), no)
        self.plans = [self.got(*self.two())]
        self.say(self.MESSAGE)
        self.assertIn("nothing was started", self.say("stop"))
        self.assertIn("Nothing of this chat is running", self.say("stop"))
        self.plans = [self.got(*self.two())]
        self.say(self.MESSAGE)
        self.say("yes", "Looking.", "Looking.", "Looking.")                   # find out is done, the page is not
        n = len(self.sent)
        said = self.say("stop")
        self.assertIn("**Not done:** Write the file", said)
        self.assertIn("**Done:** Find out", said)
        self.assertEqual(len(self.sent), n)
        self.say("continue", "Looking.", "Looking.", "Looking.")
        self.assertGreater(len(self.sent), n)

    def test_the_model_is_told_what_can_not_be_done(self):
        self.plans = [self.got(*self.two())]
        self.say(self.MESSAGE)
        self.assertIn("can NOT do these yet", self.seen[-1])
        self.assertIn("no timer yet", self.seen[-1])

    def test_what_is_a_question(self):
        from core.workplan.reviewed import a_question
        for yes in ("why do cats knead blankets", "how long do i boil eggs", "whats the difference between a proxy and a vpn"):
            self.assertTrue(a_question(yes), yes)
        for no in ("how are you today my friend", "what did you change", "lol nice one mate thanks", "why is that"):
            self.assertFalse(a_question(no), no)

    def test_off_is_off(self):
        self.option(plan_review="off")
        self.say(f"In {self.play}, where is the shelf saved?", "a", "a", "a")
        self.assertEqual(self.seen, [])



for _name in [n for n in dir(Drive) if n.startswith("test") and n not in vars(InTheChat)]:
    setattr(InTheChat, _name, None)                   # its own tests run in test_driver.py
del Drive
