"""12-27: two faults seen in the workshop's own tests, read out of what the model thought and did."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from core import agent_tools, desk_build, gates, one_sign, own_words, plan_change, plan_walk, stack, stack_check, textfile, watch

FILE = '''def main(what):
    if what == "visitors":
        print("\\n".join(f"{name} {n}" for name, n in stats.visitors(entries)))
    elif what == "visits":
        print(f"visits: {visits.how_many(entries)}")
    elif what == "csv":
        print(export.table(stats.count(entries)))
'''
WRONG = '    elif what == "visits":\n        print(f"visits: {visits.how_many(entries)})'


class Slip(unittest.TestCase):
    def test_logs_a_quote_left_out(self):
        made, first, _n, said = textfile.replace(FILE, WRONG, WRONG + '\n    elif what == "slow":\n        slow(entries)')
        self.assertIn('print(f"visits: {visits.how_many(entries)}")\n    elif what == "slow":\n        slow(entries)\n    elif what == "csv":', made)
        compile(made, "x", "exec")
        self.assertIn("A sign was wrong", said)
        self.assertEqual(textfile.replace(FILE.replace("\n", "\r\n"), WRONG, WRONG + "\n    # x")[0].count("\r\n"), FILE.count("\n") + 1)

    def test_nothing_is_bent(self):
        for text, old in ((FILE, WRONG.replace("how_many", "how_much")), (FILE + FILE, WRONG), ("a = b(c)\n", "a = b[c]"), ("total = first_price + second_price\n", "total = first_price * second_price / (x)")):
            with self.assertRaises(ValueError):
                textfile.replace(text, old, "x = 1")


class Worn(unittest.TestCase):
    def test_bikes_the_same_question_again_and_again(self):
        card = lambda title, state="": {"card": "choose", "title": title, "blanks": {}, "done_when": "x", "state": state}      # noqa: E731
        say = {"means": "x", "wishes": [], "notes": [], "changes": [{"do": "add_after", "at": "1", "why": "the file is not there", "cards": [card("Which 6.50 row is the tube we take normally")]}]}
        for n, there in ((2, 1), (3, 0)):
            plan = {"goals": [{"goal": "g", "cards": [card("Which 6.50 row is the tube we normally take", "not done") for _ in range(n)] + [card("Fix the tax", "open")]}]}
            new, _wrong = plan_change.put_in(plan, say)
            self.assertEqual(len([c for c in new["goals"][0]["cards"] if not c["state"]]), there)
        say["changes"][0]["cards"] = [card("Look at the 2027 prices")]
        self.assertEqual(len(plan_change.put_in(plan, say)[0]["goals"][0]["cards"]), 5)


class OneSign(unittest.TestCase):
    """logs, 1 of 13 (12-27 06:45): ten things were done, then the last quote of one line was gone and nothing ran any more."""
    WHOLE = "\n".join(["import sys", "", "", "def main(what, entries):", '    if what == "visits":', "        {}", '    elif what == "slow":', "        print(1)", ""])

    def mended(self, line):
        return one_sign.mend(Path("main.py"), self.WHOLE.replace("{}", line))

    def test_the_two_lines_of_the_log(self):
        right = 'print(f"visits: {visits.how_many(entries)}")'
        for wrong in ('print(f"visits: {visits.how_many(entries)})', 'print(f"visits: {visits.how_many(entries})")'):
            text, said = self.mended(wrong)
            self.assertEqual(text, self.WHOLE.replace("{}", right))
            self.assertIn(f"6|         {right}", said)

    def test_what_is_not_clear_stays(self):
        for line in (right := 'print("a")', "x = 'it's'", "x = foo(1, 2", 'raise ValueError(f"no {x}"', "x = = 1"):
            text, said = self.mended(line)
            self.assertEqual((text, said), (self.WHOLE.replace("{}", line), ""), line)
        self.assertEqual(one_sign.mend(Path("a.txt"), "print('")[1], "")
        self.assertTrue(right)

    def test_the_tools_say_it(self):
        root = Path(tempfile.mkdtemp())
        with mock.patch.object(agent_tools, "Access"):
            said = agent_tools._save(root / "main.py", self.WHOLE.replace("{}", 'print(f"visits: {visits.how_many(entries)})'))
        self.assertIn("One sign was wrong in line 6", said)
        self.assertIn("Syntax check: ok", said)

    def test_a_script_broke_the_program(self):
        root = Path(tempfile.mkdtemp())
        (root / "main.py").write_text('print("a)\n', encoding="utf-8")
        look = watch.Watch.__new__(watch.Watch)
        look.before, look.unwatched, look.access = {root: {}}, [], None
        with mock.patch.object(watch.textfile, "short", lambda a, p: p.name):
            self.assertIn("main.py IS BROKEN now: line 1: unterminated", look._say([], [str(root / "main.py")], [], []))
            self.assertNotIn("BROKEN", look._say([], [], [str(root / "main.py")], []))


class HisWords(unittest.TestCase):
    """twelve, 9 of 14 (12-27 00:00): the planner had only the worker's short report on the list, so with_power gave pitches, not names."""
    LIST = ['5. main.py: a new command `python main.py year 2025` that prints the year book of that year. camp/yearbook.py has year_text(year) for it.',
            '6. camp/pitches.py: a function with_power(pitches) that gives the names of the pitches with power, sorted.', '8. camp/prices.py: a dog now costs 4.50 a night, not 3. That is dog_fee(nights).',
            '10. camp/boats.py: a function free_boats(boats) that gives the names of the boats that are not out, in the order of the list.', '11. main.py: a new command `python main.py names` that prints the names of all guests, sorted, one in each line.']
    SAID = 'sending an order of exactly 1 kg should cost 3.90, we ask for more. python main.py customers should list all customers sorted by last name, one in each line, like "1 Bell, Ann". python main.py low should also say how many are left, like "lamp (2 left)".'

    def test_the_line_of_the_list(self):
        for title, n in (("with_power in camp/pitches.py", 1), ("dog_fee in camp/prices.py", 2), ("free_boats in camp/boats.py", 3), ("names command in main.py", 4), ("Task 8 from todo.md (tasks in that file: 3, 8, 11)", 2)):
            self.assertEqual(own_words.beside(title, self.LIST, "please do everything in todo.md, one after the other"), self.LIST[n])
        self.assertEqual(own_words.beside("Make `python main.py customers` list all customers", [], self.SAID), 'python main.py customers should list all customers sorted by last name, one in each line, like "1 Bell, Ann".')
        self.assertEqual(own_words.beside("Run the tests", self.LIST, self.SAID), "")

    def test_it_stands_beside_a_planned_step(self):
        s = stack.Stack()
        s.say("please do everything in todo.md, one after the other")
        s.lists = list(self.LIST)
        card = lambda title: {"card": "coding", "title": title, "blanks": {"what": "a function that filters pitches by power"}, "done_when": "it works"}      # noqa: E731
        asked = []
        walk = plan_walk.Walk(s, {"goals": [{"goal": "todo", "cards": [card("with_power in camp/pitches.py"), card("Clean up")]}]}, lambda *a: asked.append(a[1]) or {"means": "ok", "wishes": [], "notes": [], "changes": []}, small=True)
        self.assertIn("gives the names of the pitches with power, sorted", s.brief())      # also when it stands at a small step of the app
        self.assertIn("counts more", s.brief())
        self.assertEqual(walk.kind(s.here), "coding")


class LessAsking(unittest.TestCase):
    def job(self, titles):
        s, asked = stack.Stack(), []
        s.say("many things")
        card = lambda t: {"card": "coding", "title": t, "blanks": {}, "done_when": "it works"}      # noqa: E731
        plan_walk.Walk(s, {"goals": [{"goal": "g", "cards": [card(t) for t in titles]}]}, lambda system, text, shape: asked.append(text.split("WHAT HAPPENED\n")[1]) or {"means": "ok", "wishes": [], "notes": [], "changes": []})
        while not s.over:
            s.tool("step_finished", {"step": s.number(s.here), "looked_for": "x", "result": f"did it, number {len(asked)}", "found": "yes"})
        return asked

    def test_the_size_is_asked_until_two_fit(self):
        asked = self.job([f"change number {n}" for n in range(1, 7)] + ["disassemble the whole program", "the end"])
        size = [t for t in asked if "Look only at its size" in t]
        self.assertEqual([t.split()[1] for t in size], ["1.2", "1.3", "1.7"])
        self.assertIn("Every step of the plan is done", asked[-1])
        self.assertIn("Step 1.7 is finished", asked[-1])
        self.assertNotIn("Step 1.8 is finished", "".join(asked))      # the look over everything follows at once and sees its result
        rest = [t for t in asked[:-1] if t not in size]
        self.assertEqual([t.count("is finished. Result") for t in rest], [3, 3])      # it hears of three calm steps in one question
        self.assertNotIn("is finished", "".join(size))

    def test_news_is_told_at_once(self):
        s, asked = stack.Stack(), []
        s.say("many things")
        cards = [{"card": k, "title": f"do {n}", "blanks": {}, "done_when": "it works"} for n, k in enumerate(("write", "write", "look", "write", "write"))]
        walk = plan_walk.Walk(s, {"goals": [{"goal": "g", "cards": cards}]}, lambda system, text, shape: asked.append(text.split("WHAT HAPPENED\n")[1]) or {"means": "ok", "wishes": [], "notes": [], "changes": []})
        close = lambda result: s.tool("step_finished", {"step": s.number(s.here), "looked_for": "x", "result": result, "found": "yes"})      # noqa: E731
        close("wrote it")
        self.assertEqual((asked, len(plan_walk.Walk.back(s, walk.state(), None).held)), ([], 1))      # kept over a restart
        s.walk = walk
        close("wrote it, the index is in it already")
        self.assertEqual(asked[0].count("is finished"), 2)
        close("the file has 12 rows")
        self.assertEqual(len(asked), 2)                # something was found out


class HisCommand(unittest.TestCase):
    """forty, 40 of 42 (12-27 08:32): `python main.py year 2025` broke and the worker closed."""
    def test_a_crash_of_his_own_command_comes_back_once(self):
        root, ran = Path(tempfile.mkdtemp()), []
        (root / "main.py").write_text("x = 1\n", encoding="utf-8")
        ok, crash = SimpleNamespace(ok=True, whole="fine", kind=""), SimpleNamespace(ok=False, whole="Traceback (most recent call last):\n  File \"main.py\", line 1\ncamp.journal.JournalError: line 183 is of a kind that is not known here", kind="program")
        now = [crash]
        check = stack_check.Checks(root, lambda what, target="", args=(): ran.append(target) or (now[0] if what == "command" else ok))
        node = {"id": 7, "parent": None, "what": "please do everything in todo.md", "asked": "please do everything in todo.md\n" + HisWords.LIST[0]}
        check.begin(node)
        check.call("run", {"what": "command", "target": "python main.py year 2025"}, "error: FAILED: python main.py year 2025\nJournalError", False)
        self.assertTrue(check.check(node)[0], "nothing was changed yet: he may just have looked")
        check.call("edit_file", {"path": "main.py"}, "Saved", True)
        fine, name, text = check.check(node)
        self.assertEqual((fine, name), (False, "the command"))
        self.assertIn("line 183", text)
        self.assertTrue(check.check(node)[0], "only once")
        check.told, now[0] = [], ok
        self.assertTrue(check.check(node)[0])
        check.told, now[0] = [], crash
        self.assertTrue(check.check({**node, "asked": "main.py: a new command `python main.py year 20256`"})[0])


class PythonItself(unittest.TestCase):
    """forty 12-27: "There is no file python in the project", twice the same, and "what is one of: ..."."""
    def test_it_is_clear_what_was_meant(self):
        root = Path(tempfile.mkdtemp())
        (root / "main.py").write_text("print(1)\n", encoding="utf-8")
        for what, target, args in (("python file", "python", ["-c", "print(2)"]), ("python file", "-c", ["print(2)"]), ("program", r"C:\Python\python.exe", ["-c", "print(2)"])):
            self.assertEqual(desk_build.build(what, target, args, root).words[-2:], ["-c", "print(2)"])
        self.assertEqual(desk_build.build("python command", 'python -c "print(2)"', [], root, windows=False).text, 'python -c "print(2)"')
        self.assertEqual(desk_build.build("python file", "main.py", ["-c", "x"], root).words[-3:], ["main.py", "-c", "x"])
        with self.assertRaises(ValueError):
            desk_build.build("dance", "main.py", [], root)


class OwnProgram(unittest.TestCase):
    """logs 12-27: main.py of his own program was held back, "nobody has looked whether there is one that does this"."""
    def test_a_file_that_is_there(self):
        root = Path(tempfile.mkdtemp())
        (root / "main.py").write_text("x\n", encoding="utf-8")
        gate = gates.Gates(lambda n: "")
        for wish, name, held in (("convert my logs", "main.py", False), ("convert my logs", "own.py", True), ("figure out how to take this program apart", "own.py", True), ("fix my program", "own.py", False)):
            gate.told, gate.wish = set(), wish
            self.assertEqual("NOT WRITTEN" in gate.before("write_file", {"path": str(root / name), "content": "a = 1\n" * 40}, "other"), held, (wish, name))
