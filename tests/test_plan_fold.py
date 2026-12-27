"""Fewer steps: what only checks goes into DONE WHEN (core/plan_fold.py), and each set of small steps comes once in a job (core/plan_walk.py)."""
import unittest

from core import plan_cards as pc
from core import plan_parts, plan_text, plan_walk
from core.stack import Stack

GUESS = """PROJECT: Guessing game
1. Write the game in a file called guess_game.py: it picks a random number and says higher or lower. DONE WHEN: guess_game.py is there
2. Make sure Python is available and check its version by running `python --version`. DONE WHEN: the command prints a Python version number
3. Play one whole game yourself to confirm it works, with a fixed seed. DONE WHEN: the run ends with the right number
"""


def cards(text, asked="make me a program"):
    return [c for g in plan_text.plan(text, asked)["goals"] for c in g["cards"]]


def walk(text, asked="make me a program"):
    s = Stack(how=lambda n: pc.how(n, lambda n: ""))
    s.say(asked)
    plan_walk.Walk(s, plan_text.plan(text, asked), lambda *a: {"means": "ok", "wishes": [], "notes": [], "changes": []}, small=True)
    return s


def done(s, times=1):
    for _ in range(times):
        said = s.tool("step_finished", {"step": s.number(s.here), "result": "made and seen"})
    return said


class Fold(unittest.TestCase):
    def test_the_guessing_game_of_12_26(self):
        s = walk(GUESS, "Build a small guessing game in Python: the computer thinks of a number, I guess. Play one whole game yourself to see that it works.")
        self.assertEqual(s.number(s.here), "1.1")     # no small "run it" before the game he asked for
        self.assertIn("python --version", s.here["what"])
        said = done(s)
        self.assertIn("step 1.2", said)
        self.assertIn("Play one whole game yourself to see that it works", said)      # his words stand beside it
        self.assertIn("step 0", done(s))              # four steps before, two now

    def test_checks_go_into_the_step_before(self):
        got = cards("1. Write dice.py that rolls dice. DONE WHEN: it prints numbers\n2. Try it on a few more inputs. DONE WHEN: bad input gives a clear error\n3. Write tests/test_dice.py. DONE WHEN: it is there\n"
                    "4. Run the tests and fix any failures. DONE WHEN: all tests pass\n5. Write README.md. DONE WHEN: it says how to run it\n6. Final check: run the whole program once more. DONE WHEN: all of it works together")
        self.assertEqual([c["title"].split()[1] for c in got], ["dice.py", "tests/test_dice.py", "README.md"])
        self.assertEqual([c["done_when"] for c in got], ["it prints numbers; and bad input gives a clear error", "it is there; and all tests pass", "it says how to run it; and all of it works together"])

    def test_what_stays_a_step(self):
        for text in ("1. Look at the shop and its tests. DONE WHEN: seen\n2. Run the tests and see which fail. DONE WHEN: the error is seen\n3. Mend the cause. DONE WHEN: mended",      # nothing was made before it
                     "1. INSTALL pandoc. DONE WHEN: it starts\n2. Try it on one file and check the pdf. DONE WHEN: one pdf\n3. Convert every file. DONE WHEN: all there",      # one first, then all
                     "1. Write a script that counts. DONE WHEN: there\n2. Run the script on every file and write the list. DONE WHEN: list\n3. Zip them. DONE WHEN: zip",       # that is the work
                     "1. Write it. DONE WHEN: there\n2. Check whether often.md is there; if it is, copy it first. DONE WHEN: safe\n3. Write often.md. DONE WHEN: there"):
            self.assertEqual(len(cards(text)), 3, text)
        self.assertEqual(len(cards("1. Write page.html. DONE WHEN: there\n2. Open page.html in a browser and test it. DONE WHEN: it counts")), 2)      # never less than two
        self.assertEqual(len(cards("1. Check the versions of Python and git. DONE WHEN: noted\n2. Write a.md. DONE WHEN: x\n3. Write b.md. DONE WHEN: x")), 3)
        self.assertEqual(len(cards("1. Check which version of Python is installed. DONE WHEN: noted\n2. Write a.md. DONE WHEN: x\n3. Write b.md. DONE WHEN: x", "which python version is installed? note it")), 3)

    def test_a_test_he_asked_for_stays_once(self):
        plan = "1. Build plants.py. DONE WHEN: there\n2. Try it with one plant. DONE WHEN: listed\n3. Test it with an overdue plant. DONE WHEN: shown as due"
        got = cards(plan, "I want a program for my plants. Plan it, build it, test it.")
        self.assertEqual([c.get("his") for c in got], [None, "test it"])
        self.assertIn("shown as due", got[0]["done_when"])
        self.assertEqual(len(cards(plan + "\n4. Write the README. DONE WHEN: x", "a program for my plants, with tests")), 2)

    def test_numbers_in_the_words_are_mended(self):
        got = cards("1. Write a.py. DONE WHEN: x\n2. Run the tests. DONE WHEN: pass\n3. Write b.py. DONE WHEN: x\n4. Zip what steps 1 and 3 made, see step 2. DONE WHEN: zip of step 3")
        self.assertIn("steps 1 and 2 made, see step 1", got[2]["title"])
        self.assertEqual(got[2]["done_when"], "zip of step 2")

    def test_the_planner_is_told(self):
        self.assertIn("No step only for running the tests", plan_text.system())
        self.assertIn("HE asked for", plan_text.system())


class Sets(unittest.TestCase):
    def test_none_for_reports_counts_and_texts(self):
        for words in ("Report how many files were moved into every folder", "Make a list of all the new files that were converted", "Count all the files that were moved", "Write report.md with all the renamed files"):
            self.assertEqual(plan_parts.parts("run", words), [], words)
        self.assertEqual(plan_text.kind("Write the README: explain how to install and run it"), "write")
        self.assertEqual(plan_text.kind("Write the notes program with three commands"), "coding")
        self.assertTrue(plan_parts.parts("other", "Count the words in all files and rename them so that the number is in the name"))

    def test_each_set_once_in_a_job(self):
        s = walk("1. Rename all 400 photos by date. DONE WHEN: renamed\n2. Delete all the empty folders. DONE WHEN: gone\n3. Note the end. DONE WHEN: x")
        self.assertEqual(s.number(s.here), "1.1.1")
        said = done(s, 4)
        self.assertIn("step 1.2:", said.lower())
        self.assertIn("keep a way back first", said)  # his files are as safe as before
        old = Stack(how=lambda n: pc.how(n, lambda n: ""))
        old.back(s.state())
        self.assertIn("keep a way back first", old.brief())
        self.assertTrue(plan_walk.Walk.back(old, s.walk.state(), None, small=True).had("many"))

    def test_the_steps_of_an_install_on_the_way_come_once(self):
        s = walk("1. INSTALL pandoc. DONE WHEN: it starts\n2. Write the text. DONE WHEN: x\n3. Send it. DONE WHEN: x")
        self.assertTrue(s.walk.had("get_ready"))
        s = walk("1. Write the text. DONE WHEN: x\n2. Send it. DONE WHEN: x")
        self.assertFalse(s.walk.had("get_ready"))
        s.walk.between("Get pandoc ready", "get_ready")
        self.assertTrue(s.walk.had("get_ready"))


if __name__ == "__main__":
    unittest.main()
