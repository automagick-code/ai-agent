"""12-27, his word: the good information is in what it thinks. What confused it in the night of 12-26 because of OUR words and rules, and the page that finds such places (tasks/confusion.py)."""
import json
import tempfile
import unittest
from pathlib import Path

from core import desk_run, plan_change, plan_parts, plan_walk, record, stack
from tasks import confusion, fake_pc, long_prove, small_jobs, stack_try

CALM = {"means": "ok", "wishes": [], "notes": [], "changes": []}


def planned(n=4, answer=CALM):
    s, asked = stack.Stack(), []
    s.say("four things")
    cards = [{"card": "coding", "title": f"do {i}", "blanks": {}, "done_when": "it works"} for i in range(n)]
    plan_walk.Walk(s, {"goals": [{"goal": "g", "cards": cards}]}, lambda system, text, shape: asked.append(text) or answer)
    return s, asked


class Words(unittest.TestCase):
    def test_nobody_has_answered(self):
        """fake_mp3, fake_labels, ev_said_before: "The user has your answer" was read as an answer of the user, 20 thoughts long."""
        s, _ = planned()
        s.say("how long do i boil an egg?")
        said = s.stopped("Six minutes.")
        self.assertIn("he has not answered", said)
        self.assertNotIn("has your answer", said)

    def test_a_question_with_its_choices_behind_it(self):
        for text in ("What would you like to use instead? (Options I can set up: Scoop or pydub.)", "Which one?\n\n1. Ghidra, free\n2. IDA, expensive", "**Which one shall I take?**"):
            self.assertTrue(stack.asks_him(text), text)
        for text in ("Did it work? Yes, all 9 tests pass.", "Why? Because it was wrong.\n\nI go on now.", "done"):
            self.assertFalse(stack.asks_him(text), text)

    def test_anything_else_is_the_end(self):
        s = stack.Stack()
        s.say("my locker number is 4417, just so you know")
        self.assertEqual(s.stopped("Got it.\n\nIs there something you'd like me to help with?"), "")
        self.assertTrue(s.over)
        s = stack.Stack()
        s.say("convert my songs")
        s.stopped("Do you want them in the same folder?")
        self.assertFalse(s.over)

    def test_which_program(self):
        """dry_ghidra: "HE named this program" stood there though he had named none: 6,000 words about who HE is."""
        none = " ".join(plan_parts.parts("get_ready", "Once you know the tools in C:/tools, get a disassembler. Complete when: it runs", "take this program apart"))
        self.assertNotIn("named", none)
        his = plan_parts.parts("get_ready", "ffmpeg: is it here, else install it. Complete when: it runs", "use ffmpeg to make mp3")
        self.assertTrue(his[0].startswith("Is ffmpeg on this PC already"))
        self.assertIn("ask the user what to take", his[1])
        self.assertNotIn("ask the user", plan_parts.parts("get_ready", "ffmpeg: is it here", "make mp3")[1])

    def test_a_command_of_his_program_is_no_work_on_many_files(self):
        for words in ("Make `python main.py customers` list all customers, sorted by last name", "Make delete /cart/3 remove product 3 from the cart, all of it", "Drop leftover placeholder cards. Remove all of them"):
            self.assertEqual(plan_parts.parts("other", words), [], words)
        self.assertEqual(len(plan_parts.parts("run", "Move all the photos into their folders")), 3)

    def test_a_table_is_shown_as_lines(self):
        """score: 300 lines came joined with "; " and it took them for one line."""
        got = record.inside("\n".join(f"{n}| 2026-01-01|cards|Ann|{n}" for n in range(1, 301)), "results.txt", 300)
        self.assertIn("\n2| 2026-01-01|cards|Ann|2\n", got)
        self.assertIn("300 lines", got)
        self.assertIn("1 def a(x)", record.inside("1| def a(x):\n2|     return x", "a.py", 200))

    def test_not_there_is_an_answer(self):
        """28 times: "FAILED ... What it is: unsure. It can not be mended here" to a look whether something is there."""
        desk = desk_run.Desk(tempfile.mkdtemp(), lambda name, args: (_ for _ in ()).throw(ValueError("exit code 1\nINFO: Could not find files for the given pattern(s).")), lambda n, a: None, yes=lambda q: True)
        self.assertTrue(desk.run("command", "where.exe ffmpeg").ok)


class Planner(unittest.TestCase):
    def test_a_question_is_no_news_for_the_plan(self):
        """bikes: his question about a price came back as a step eleven times. trips: the egg took ten steps out."""
        s, asked = planned()
        for text in ("is that price for a tube that we take normal, 6.50?", "how long do i boil an egg if i want it soft?", "sorry quick one, what is the capital of australia? kim asks"):
            s.say(text)
            self.assertIn(text, s.here["said"][-1])   # the worker hears it and answers
        self.assertEqual(asked, [])
        self.assertFalse(s.walk.plan.get("newer"))
        for text in ("can you also make it blue?", "no, the day first in the list. then the name", "about the work, make it half hours"):
            s.say(text)
        self.assertEqual(len(asked), 3)

    def test_one_card_does_not_replace_ten(self):
        plan = {"goals": [{"goal": "trips", "cards": [{"card": "coding", "title": f"do {n}", "blanks": {}, "done_when": "x", "state": "done" if n == 0 else ""} for n in range(11)]}]}
        egg = {"card": "other", "title": "answer the egg question", "blanks": {}, "done_when": "told"}
        new, wrong = plan_change.put_in(plan, {**CALM, "changes": [{"do": "instead", "at": "1", "why": "the egg can be told now", "cards": [egg]}]})
        cards = new["goals"][0]["cards"]
        self.assertEqual([c["title"] for c in cards[:3]], ["do 0", "answer the egg question", "do 1"])
        self.assertFalse(any(c.get("state") == "dropped" for c in cards))
        self.assertIn("10 steps still to do", wrong[0])
        new, _ = plan_change.put_in(plan, {**CALM, "changes": [{"do": "instead", "at": "1", "why": "another way", "cards": [dict(egg, title=f"new {n}") for n in range(6)]}]})
        self.assertEqual(sum(c.get("state") == "dropped" for c in new["goals"][0]["cards"]), 10)


LOG = """# x

## Turn 1 at 1.1 (4000 tokens) +7 s
THINKS: Let me look.

CALL 1: read_file {"path":"a"}

```
error: There is no file or folder a
```

>>> APP: PLANNER: IT MEANS: fine
(nothing changes)


## Turn 2 at 1.1 (4100 tokens) +9 s
THINKS: Wait, the app says the user has my answer. Hmm, that is confusing. I see none.

CALL 2: read_file {"path":"a"}

```
error: There is no file or folder a
[You are at step 1.1. Complete? Then step_finished first.]
```

## Turn 3 at 1.2 (4100 tokens) +3 s
THINKS: Good.

SAYS: Done.
"""


class Page(unittest.TestCase):
    def test_it_finds_the_places(self):
        r = confusion.read(LOG)
        self.assertEqual((r["calls"], r["turns"], len(r["twice"]), r["asked"], r["idle"]), (2, 3, 1, 1, 1))
        self.assertEqual(r["back"], {"read_file: error: There is no file or folder a": 2})
        self.assertEqual(r["steps"][0], ("1.1", 2))
        self.assertEqual(r["seconds"]["1.1"], 16)
        self.assertEqual(r["ours"]["step tag"][0], 1)
        self.assertGreaterEqual(r["doubts"], 4)

    def test_written_beside_the_summary_and_over_all(self):
        logs = Path(tempfile.mkdtemp())
        for day in ("2026-12-27_1", "2026-12-27_2"):
            (logs / "compose" / day).mkdir(parents=True)
            (logs / "compose" / day / "x.md").write_text(LOG, encoding="utf-8")
            (logs / "compose" / day / "summary.md").write_text("# no", encoding="utf-8")
            confusion.write(logs / "compose" / day)
        page = (logs / "compose" / "2026-12-27_2" / "confusion.md").read_text(encoding="utf-8")
        self.assertIn("that is confusing", page)
        self.assertIn("2x read_file", page)
        top = (logs / "confusion_top.md").read_text(encoding="utf-8")
        self.assertIn("last 2 runs", top)
        self.assertIn("| 4 | read_file: error: There is no file", top)
        self.assertEqual(confusion.write(Path(tempfile.mkdtemp())), {})


class Small(unittest.TestCase):
    def test_each_can_be_done_and_tells_right_from_wrong(self):
        for name, job in small_jobs.JOBS.items():
            with self.subTest(name):
                self.assertEqual(long_prove.prove(job), [])
        self.assertTrue(set(small_jobs.JOBS) <= set(stack_try.REAL) and "conf_one_song" in stack_try.FAKE)

    def test_the_song(self):
        root = Path(tempfile.mkdtemp())
        job = small_jobs.ONE_SONG
        from tasks import playroom
        playroom.put(root, job["files"])
        w = fake_pc.World(job, root, None)
        self.assertFalse(fake_pc.look(w, job, "", [])["the mp3 is there"])
        w.has.add("ffmpeg")
        w.execute("run_command", {"command": "ffmpeg -i music/slow/evening.wav -b:a 192k music/slow/evening.mp3"})
        got = fake_pc.look(w, job, "", [])
        self.assertTrue(got["the mp3 is there"] and got["with 192k"] and got["the wav too"])

    def test_it_counts_how_it_went(self):
        m = small_jobs.measure(confusion.read(LOG), {"nodes": [{"state": "done"}, {"state": "skipped"}, {"state": "done", "card": "goal"}]}, ["install: x", "Which one?"], "about 6 minutes, Canberra")
        self.assertEqual((m["turns"], m["same"], m["back"], m["asks"], m["left_out"], m["opened"]), (3, 1, 2, 1, 1, 2))
        self.assertTrue(all(small_jobs.count(small_jobs.SIDE, m).values()))
        self.assertFalse(small_jobs.count(small_jobs.SIGNS, m)["nothing twice"])
        self.assertEqual(json.loads(json.dumps(m))["said"], "about 6 minutes, Canberra")


if __name__ == "__main__":
    unittest.main()
