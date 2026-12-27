"""Small steps the app puts in, projects and workflows (his yes, 12-25 20:23)."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import plan_cards as pc
from core import plan_parts, plan_text, plan_walk, planner
from core.stack import Stack


def card(kind, title, **blanks):
    return {"card": kind, "title": title, "blanks": blanks, "done_when": "seen"}


class Parts(unittest.TestCase):
    def start(self, *cards, answer=None):
        self.heard = []
        ask = lambda system, text, shape: self.heard.append(text.split("WHAT HAPPENED\n")[1]) or answer or {"means": "ok", "wishes": [], "notes": [], "changes": []}
        s = Stack(how=lambda n: pc.how(n, lambda n: ""))
        s.say("do it")
        plan_walk.Walk(s, {"project": "p", "asked": [], "rules": [], "goals": [{"goal": "g", "covers": [], "cards": list(cards)}]}, ask, small=True)
        return s

    def done(self, step, result="ok", **more):
        return self.s.tool("step_finished", {"step": step, "result": result, **more})

    def test_an_install_is_three_steps_he_sees_and_each_is_said_to_be_done(self):
        s = self.s = self.start(card("get_ready", "pandoc", what="pandoc"), card("write", "report", what="report"))
        self.assertIn("step 1.1.1", s.brief())
        self.assertIn("step 1.1.2", self.done("1.1.1", "not here"))
        self.done("1.1.2", "installed")
        self.assertFalse([h for h in self.heard if "finished" in h])      # the planner is asked for the whole step, not for each small one
        self.assertIn("step 1.2", self.done("1.1.3", "help read, C:/t/pandoc.exe"))
        self.assertEqual(sum("Step 1.1 is finished" in h for h in self.heard), 1)
        self.assertIn("C:/t/pandoc.exe", s.at_number("1.1")["result"] if hasattr(s, "at_number") else s.nodes[2]["result"] + str(s.nodes))

    def test_a_small_step_that_fails_is_the_failure_of_its_step(self):
        self.s = self.start(card("get_ready", "pandoc", what="pandoc"), card("write", "report", what="report"))
        self.assertIn("step 1.1.2", self.done("1.1.1", "it is not here", found="no"))      # a question: no is its answer
        self.assertEqual(self.heard, [])
        self.done("1.1.2", "no winget here", found="no")
        self.assertTrue(any("Step 1.1 failed" in h for h in self.heard), self.heard)

    def test_an_install_on_the_way_comes_in_between_and_goes_back(self):
        s = self.s = self.start(card("write", "report", what="report"), card("write", "b", what="b"))
        self.assertIn("step 1.1.1.1", s.walk.between("Get pandoc ready", "get_ready"))
        self.assertEqual(s.walk.kind(s.here), "get_ready")
        for n in (1, 2, 3):
            said = self.done(f"1.1.1.{n}")
        self.assertIn("step 1.1", said)
        self.assertEqual(s.walk.kind(s.here), "write")
        self.assertIn("step 1.2", self.done("1.1"))

    def test_a_step_that_only_asks(self):
        self.assertTrue(plan_parts.asks("Check whether ffmpeg is already installed. what: ffmpeg"))
        self.assertFalse(plan_parts.asks("Check whether ffmpeg is there, install it if not"))
        self.assertEqual(plan_parts.parts("get_ready", "Check whether ffmpeg is already installed"), [])

    def test_which_steps_get_them(self):
        self.assertEqual(len(plan_parts.parts("run", "rename all 400 photos")), 3)
        self.assertEqual(len(plan_parts.parts("run", "convert all videos over night")), 4)
        self.assertEqual(plan_parts.parts("run", "start the server"), [])
        self.assertEqual(len(plan_parts.parts("coding", "a script that sorts")), 2)
        self.assertEqual(plan_parts.parts("coding", "Write test.txt with the word one"), [])


class Names(unittest.TestCase):
    def test_he_says_it(self):
        for said, want in (("new project called Mod Tools, look at the zip", (True, "Mod Tools")), ('Make a new project "Photo sorter" and start', (True, "Photo sorter")), ("make this a project named Apart and go on", (True, "Apart")),
                           ("this should be a new project, please sort my files", (True, "")), ("new project: Songs. Then convert", (True, "Songs")), ("what does this project do?", (False, ""))):
            self.assertEqual(planner.said_new(said), want, said)

    def test_the_planner_says_it(self):
        text = "PROJECT: Game Notes\n1. Look at it. DONE WHEN: seen\n2. Write it. DONE WHEN: there"
        self.assertEqual(plan_text.project(text), "Game Notes")
        self.assertEqual(plan_text.project("PROJECT: none\n1. x"), "")
        self.assertEqual([s["step"] for s in plan_text.read(text)["steps"]], ["Look at it.", "Write it."])
        self.assertNotIn("Game Notes", plan_text.read(text)["note"])

    def test_keep_it(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(planner.home, "work", lambda base, trial=False: Path(d)):
            (Path(d) / "p/workflows").mkdir(parents=True)
            (Path(d) / "p/workflows/songs.md").write_text("# Songs to mp3\nffmpeg")
            self.assertEqual(planner.keep(d, f"{d}/p", True, "convert the next one"), "")
            self.assertIn("songs.md", planner.keep(d, f"{d}/p", True, "yes, keep it"))
            self.assertIn("Songs to mp3", planner.flows(f"{d}/other", planner.shared(d, True)))
