"""Puzzle pieces (12-21): cards with needs and gives, chains checked before they run, tools with ways and remembered fixes."""
import tempfile
import unittest
from pathlib import Path

from core.pieces import cards, chain, compose, ways
from core.workplan import jobs
from tests.test_driver import Drive

SHOUT = {"name": "shout_file", "about": "Turns a text file into capitals with a program.", "in": {"file": {"type": "file", "about": "the text file"}}, "out": "output",
         "do": {"tool": [{"tool": "run_command", "args": {"command": "shout {file}"}, "ok": {"has": "SHOUTED"},
                          "fixes": [{"when": "timed out", "set": {"seconds": 900}, "say": "give it more time"}]}]}}


class Cards(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp())

    def test_built_in_ones_are_right(self):
        every = cards.all_cards()
        for name, card in every.items():
            self.assertEqual(cards.problems(card, every), [], name)

    def test_wrong_cards_are_refused_in_plain_words(self):
        with self.assertRaises(ValueError) as why:
            cards.save(self.base, {"name": "X", "about": "", "in": {"a": {"type": "thing"}}, "out": "nothing", "do": {}})
        for word in ("name:", "about:", "input a", "out:", "do:"):
            self.assertIn(word, str(why.exception))
        bad = dict(SHOUT, do={"tool": [{"tool": "run_command", "args": {"command": "x {other}"}}]})
        with self.assertRaises(ValueError) as why:
            cards.save(self.base, bad)
        self.assertIn("{other}", str(why.exception))
        self.assertIn("ok is missing", str(why.exception))

    def test_versions_and_roll_back(self):
        cards.save(self.base, SHOUT)
        cards.save(self.base, dict(SHOUT, about="Turns a text file into big letters."))
        self.assertEqual(cards.own(self.base)["shout_file"]["version"], 2)
        cards.roll_back(self.base, "shout_file", 1)
        now = cards.own(self.base)["shout_file"]
        self.assertEqual((now["version"], now["about"]), (3, SHOUT["about"]))

    def test_a_workflow_cannot_hold_itself_and_used_pieces_stay(self):
        cards.save(self.base, SHOUT)
        flow = {"name": "loud_notes", "about": "Writes notes and shouts them.", "in": {"what": cards.WHAT}, "out": "output",
                "do": {"chain": [{"use": "write_file", "what": "{what}"}, {"use": "shout_file"}]}}
        cards.save(self.base, flow)
        with self.assertRaises(ValueError):
            cards.remove(self.base, "shout_file")
        with self.assertRaises(ValueError):
            cards.save(self.base, dict(flow, do={"chain": [{"use": "loud_notes", "what": "x y"}]}))

    def test_a_swapped_piece_counts_at_once(self):
        cards.save(self.base, dict(cards.BUILT_IN["find_in_files"], name="find_in_files", about="Find places my own way."))
        self.assertEqual(cards.all_cards(self.base)["find_in_files"]["about"], "Find places my own way.")
        cards.remove(self.base, "find_in_files")
        self.assertIn("project's files", cards.all_cards(self.base)["find_in_files"]["about"])


class Chains(unittest.TestCase):
    def setUp(self):
        self.cards = cards.all_cards()

    def test_nearest_fitting_output_is_wired(self):
        rows, bad = chain.check([{"use": "search_web", "what": "a b c"}, {"use": "find_in_files", "what": "d e f"}, {"use": "change_files", "what": "g h i"}], self.cards)
        self.assertEqual(bad, [])
        self.assertEqual(rows[2]["from"]["found"], 2)

    def test_what_does_not_fit_is_said(self):
        _rows, bad = chain.check([{"use": "check_file"}], self.cards)
        self.assertIn("no piece before it gives that", bad[0])
        self.assertIn("write_file", bad[0])
        _rows, bad = chain.check([{"use": "run_tests"}, {"use": "check_file", "from": {"file": 1}}], self.cards)
        self.assertIn("gives passed, and file is needed", bad[0])

    def test_mending(self):
        rows, said = chain.mend([{"use": "check_facts", "what": "best voices"}, {"use": "change_files", "what": "use it"}], self.cards, has_tests=True)
        self.assertEqual([r["use"] for r in rows], ["search_web", "check_facts", "change_files", "run_tests"])
        self.assertEqual(len(said), 2)
        careful = dict(self.cards, danger=dict(self.cards["reset_project"], name="danger", careful=True))
        rows, _ = chain.mend([{"use": "danger"}], careful)
        self.assertEqual([r["use"] for r in rows], ["ask_user", "danger"])

    def test_explicit_numbers_move_when_a_piece_goes_in(self):
        rows, _ = chain.mend([{"use": "write_file", "what": "a.py"}, {"use": "check_facts", "what": "x y z"}, {"use": "check_file", "from": {"file": 1}}], self.cards)
        wired, bad = chain.check(rows, self.cards)
        self.assertEqual(bad, [])
        self.assertEqual(wired[-1]["from"]["file"], [r["use"] for r in rows].index("write_file") + 1)

    def test_a_workflow_inside_a_chain(self):
        every = dict(self.cards, shout_file=SHOUT, loud={"name": "loud", "about": "Shouts a given file and writes about it.", "in": {"file": {"type": "file"}, "what": cards.WHAT}, "out": "file",
                     "do": {"chain": [{"use": "shout_file", "fill": {"file": "{file}"}}, {"use": "write_file", "what": "a report on {what}"}]}})
        wired, bad = chain.check([{"use": "write_file", "what": "notes.txt"}, {"use": "loud", "what": "the notes"}, {"use": "check_file"}], every)
        self.assertEqual(bad, [])
        steps = chain.steps(wired, every)
        self.assertEqual([s["piece"] for s in steps], ["write_file", "shout_file", "write_file", "check_file"])
        self.assertEqual(steps[1]["uses"], {"file": 1})
        self.assertEqual(steps[3]["uses"], {"file": 3})
        self.assertIn("a report on the notes", steps[2]["title"])

    def test_the_composer_hears_what_is_wrong(self):
        asked = []

        def ask(q, shape, system):
            asked.append(q)
            return {"pieces": [{"use": "change_files", "what": ""}]} if len(asked) == 1 else {"pieces": [{"use": "change_files", "what": "rename x"}]}
        rows, _ = compose.make(ask, "rename x")
        self.assertEqual(rows[0]["use"], "change_files")
        self.assertIn("say what exactly", asked[1])
        self.assertEqual(compose.make(lambda *a: {"pieces": []}, "hi"), ([], []))


class ComposeTry(unittest.TestCase):
    def test_a_try_is_scored_and_written(self):
        from tasks import compose_try as t
        every = {**cards.all_cards(), **t.TOOLS}
        for name, card in t.TOOLS.items():
            self.assertEqual(cards.problems(card, every), [], name)
        for name, (_q, must, never, _m) in t.R.items():
            for word in [w for m in must for w in m.split("|")] + never:
                self.assertIn(word, every, name)
        out = Path(tempfile.mkdtemp())
        rows = t.run(lambda q, s, y="": {"pieces": [{"use": "convert_audio", "what": "take1.wav to mp3"}]}, None, out, ("mp3", "chat"))
        self.assertEqual([r["ok"] for r in rows], [True, False])
        self.assertIn("1/2", (out / "summary.md").read_text(encoding="utf-8"))


class Ways(unittest.TestCase):
    def test_a_fix_is_found_once_and_remembered(self):
        base, calls = Path(tempfile.mkdtemp()), []

        def call(tool, args):
            calls.append(dict(args))
            if args.get("seconds") != 900:
                raise ValueError("Timed out after 120 s")
            return "SHOUTED a.txt"
        ok, _out, tried = ways.run("shout_file", SHOUT["do"]["tool"], {"file": "a.txt"}, call, base)
        self.assertTrue(ok)
        self.assertEqual(len(calls), 2)
        self.assertIn("give it more time", " ".join(tried))
        ways.run("shout_file", SHOUT["do"]["tool"], {"file": "b.txt"}, call, base)
        self.assertEqual(len(calls), 3)                              # the second time it starts with the fix

    def test_next_way_when_the_first_does_not_work(self):
        two = [{"tool": "a", "args": {}, "ok": {"has": "fine"}}, {"tool": "b", "args": {}, "ok": {"not": "error"}}]
        ok, out, tried = ways.run("p", two, {}, lambda t, a: "nothing" if t == "a" else "good")
        self.assertEqual((ok, out, len(tried)), (True, "good", 2))


class Driven(Drive):
    picked = [{"use": "find_in_files", "what": "where shelf titles are"}, {"use": "write_file", "what": "notes/TITLES.md with the titles"}, {"use": "shout_file", "what": ""}]

    def ask(self, question, shape, system=""):
        if "pieces" in shape.get("properties", {}):
            self.asked.append(question)
            return {"pieces": self.picked}
        return super().ask(question, shape, system)

    def go(self, answers, *script):
        cards.save(self.base, SHOUT)
        self.ran = []

        def command(runner, args):
            self.ran.append(dict(args))
            said = answers.pop(0)
            if isinstance(said, Exception):
                raise said
            return said
        from unittest import mock
        from core import runner
        old, jobs.classify = jobs.classify, lambda m: ""
        try:
            with mock.patch.object(runner.Runner, "_command", command):
                return self.say(f"In {self.play}, do the shelf thing with files.", *script)
        finally:
            jobs.classify = old

    def start(self):
        return [[("done", {"answer": "titles in books.py", "items": [{"file": self.p("shelf", "books.py"), "line": 1, "what": "titles"}]})],
                [("write_file", {"path": self.p("notes", "TITLES.md"), "content": "# titles\n"})], [("done", {"answer": "notes/TITLES.md"})]]

    def test_the_app_runs_the_tool_piece_with_the_file_of_the_step_before(self):
        self.go(["SHOUTED"], *self.start(), "All done.")
        self.assertEqual([s["kind"] for s in self.plan()], ["find", "write", "check"])
        self.assertTrue(all(s["done"] for s in self.plan()))
        self.assertIn("TITLES.md", self.ran[0]["command"])
        self.assertIn("HANDED OVER TO THIS STEP", self.note(1))

    def test_a_failing_piece_gets_a_fix_round_that_changes_the_call(self):
        self.go([ValueError("unknown option"), "SHOUTED"], *self.start(), [("done", {"answer": "command: shout --new x.md"})], "All done.")
        self.assertEqual(self.ran[1]["command"], "shout --new x.md")
        self.assertEqual([s["kind"] for s in self.plan()], ["find", "write", "check", "decide", "check"])
        self.assertTrue(all(s["done"] for s in self.plan()))

    def test_it_ends_with_the_user_not_in_a_loop(self):
        fix = [("done", {"answer": "command: shout again"})]
        self.go([ValueError("no")] * 3, *self.start(), fix, fix, "It did not work. How shall I go on?")
        self.assertEqual(self.plan()[-1]["kind"], "ask")
        self.assertEqual(len(self.ran), 3)


class Careful(Driven):
    def test_a_careful_piece_waits_for_yes(self):
        cards.save(self.base, dict(SHOUT, careful=True))
        real, cards_save = SHOUT.get("careful"), None
        SHOUT["careful"] = True
        try:
            self.go(["SHOUTED"], *self.start(), "May I run it on TITLES.md?")
            self.assertEqual(self.ran, [])
            self.assertEqual([s["kind"] for s in self.plan()], ["find", "write", "ask", "check"])
        finally:
            SHOUT.pop("careful") if real is None else None
        del cards_save

    def test_the_words_that_call_a_piece_are_not_the_job(self):
        self.assertEqual(compose.what_of({"name": "price_watch"}, "Run price watch: 12 TB drives"), "12 TB drives")
        self.assertEqual(compose.what_of({"name": "price_watch"}, "price watch"), "price watch")
        self.assertEqual(compose.what_of({"name": "x_y", "words": ["loud notes"]}, "do my loud notes on the shelf"), "the shelf")


class Route(Drive):
    """The model picks the job; the keywords are the second opinion."""
    picked, asks = [], 0

    def ask(self, question, shape, system=""):
        if "pieces" in shape.get("properties", {}):
            self.asks += 1
            return {"pieces": self.picked}
        return super().ask(question, shape, system)

    def kinds(self, message, *picked):
        self.picked, self.asks = [{"use": u, "what": "the thing in the request"} for u in picked], 0
        self.say(message, "Looking.", "Looking.", "Looking.")
        return [s["kind"] for s in self.plan()]

    def test_a_file_name_no_longer_decides(self):
        said = f"In {self.play}, research.py has a function compare(). Rename it to compare_prices everywhere."
        (self.play / "research.py").write_text("def compare():\n    return 1\n", encoding="utf-8")
        self.assertEqual(jobs.classify(said), "research")
        self.assertEqual(self.kinds(said, "change_job"), ["find", "change", "check"])

    def test_one_quick_look_when_both_agree(self):
        self.assertEqual(self.kinds(f"In {self.play}, the tests fail. Fix the code so all tests pass.", "fix_job", "tell_user"), ["check", "find", "change", "check"])
        self.assertEqual(self.asks, 1)

    def test_the_setting_brings_the_keywords_back(self):
        self.option(plan_route="rules")
        self.kinds(f"In {self.play}, the tests fail. Fix the code so all tests pass.", "write_file")
        self.assertEqual(self.asks, 0)

    def test_work_without_a_keyword(self):
        self.assertEqual(self.kinds("Is SQLite or DuckDB better for 50 GB of log files on a normal PC?", "search_web", "choose"), ["web", "decide"])

    def test_a_question_about_the_world_is_never_answered_from_memory_alone(self):
        from core.pieces import compose as c
        self.assertTrue(c.may_be_dated("Is SQLite or DuckDB better for 50 GB of log files on a normal PC?"))
        self.assertFalse(c.may_be_dated("Which of the two did you say is better?"))
        self.assertFalse(c.may_be_dated("What is 12 times 7?"))

    def test_talk_stays_talk(self):
        self.picked = []
        self.say("Thanks, that was a really great job!", "You are welcome.")
        self.assertFalse(compose.worth_asking("Thanks a lot!"))

    def test_a_job_with_its_usual_tail_is_one_job(self):
        rows = [{"use": "change_job", "what": "x"}, {"use": "write_file", "what": "docs/A.md about it"}, {"use": "tell_user", "what": "y"}]
        self.assertEqual(compose.lone_job(rows, "Change x and write docs/A.md"), "change")
        self.assertEqual(compose.lone_job(rows, "Change x"), "")


class Remembered(Drive):
    """What a chain found out, and what a job built, is there for the next chat."""
    def ask(self, question, shape, system=""):
        return {"pieces": self.picked} if "pieces" in shape.get("properties", {}) else super().ask(question, shape, system)

    def test_findings_of_pieces_are_kept(self):
        from core.workplan import results
        self.picked = [{"use": "find_in_files", "what": "the late fee rule"}, {"use": "choose", "what": "which late fee rule holds"}]
        self.say(f"In {self.play}, sort out which late fee rule we should go by from the notes.", [("done", {"answer": "two rules", "items": [{"file": self.p("shelf", "store.py"), "line": 1, "what": "x"}]})],
                 [("done", {"answer": "The newer rule holds: 0.25 per day, capped at 5.00.", "choice": "clear"})], "The newer one.")
        got = results.match("late fee rule: what do we go by?", self.plan() and None, "")
        every = " ".join(r["answer"] for r in results.listing())
        self.assertIn("0.25 per day", every, got)

    def test_what_was_built_is_kept_with_its_use(self):
        from core.workplan import results
        self.picked = []
        new = self.play / "spend"
        self.say(f"In {self.play}, write a script spend/spend.py that adds expenses. Write spend/README.md.", [("done", {"answer": "nothing needed", "items": []})],
                 [("write_file", {"path": str(new / "spend.py"), "content": "print('hi')\n"})], [("done", {"answer": "spend.py"})],
                 [("write_file", {"path": str(new / "README.md"), "content": "# Spend\n\n```\npython spend.py add 5 food\n```\n"})], [("done", {"answer": "README"})], "Built.", "Built.", "Built.")
        every = [r for r in results.listing() if r["job"] == "built"]
        self.assertEqual(len(every), 1, [s["title"] for s in self.plan()])
        self.assertIn("python spend.py add 5 food", every[0]["answer"])


class Loops(Drive):
    """12-21 user: code > test > again if it fails > after 3 fails one level down > back up > on to the next feature."""

    def go(self, pieces, *script):
        old, jobs.classify = jobs.classify, lambda m: ""
        self.picked = pieces
        try:
            return self.say(f"In {self.play}, do the big shelf thing with files.", *script)
        finally:
            jobs.classify = old

    def ask(self, question, shape, system=""):
        return {"pieces": self.picked} if "pieces" in shape.get("properties", {}) else super().ask(question, shape, system)

    def test_repeat_until_the_tests_pass(self):
        fix = self.fixes()
        self.go([{"loop": [{"use": "change_files", "what": "fix the shelf"}, {"use": "run_tests"}], "max": 3}],
                fix[:1], [("done", {"answer": "one fixed"})], fix[1:], [("done", {"answer": "all fixed"})], "Done.")
        plan = self.plan()
        self.assertEqual([s["kind"] for s in plan], ["change", "check", "change", "check", "check"])
        self.assertIn("round 2 of 3", plan[2]["title"])
        self.assertIn("Right after 2", plan[-1]["answer"])
        self.assertTrue(all(s["done"] for s in plan))

    def test_detour_after_the_last_round_then_the_user(self):
        nothing = [("done", {"answer": "tried it, nothing helped"})]
        self.option(plan_no=1)
        place = [("done", {"answer": "it is here", "items": [{"file": self.p("shelf", "store.py"), "line": 7, "what": "class"}]})]
        note = lambda n: [("write_file", {"path": self.p("shelf", f"part{n}.py"), "content": f"x = {n}\n"})]   # noqa: E731
        self.go([{"loop": [{"use": "change_files", "what": "fix the shelf"}, {"use": "run_tests"}], "max": 2, "detour": [{"use": "bug_hunt", "what": "the shelf"}]}],
                note(1), nothing, note(2), nothing, place, [("done", {"answer": "the sort is by count"})], note(3), nothing, "It still fails. What now?")
        plan = self.plan()
        self.assertEqual([s["kind"] for s in plan], ["change", "check", "change", "check", "find", "understand", "change", "check", "check", "ask"])
        self.assertIn("one level down", plan[4]["title"])
        self.assertTrue(plan[8]["answer"].startswith("FAILED"))

    def test_for_each_line_of_the_list(self):
        write = lambda n: [("write_file", {"path": self.p("docs", f"{n}.md"), "content": f"# {n}\n"})]   # noqa: E731
        ok = [("done", {"answer": "written"})]
        said = self.go([{"use": "list_parts", "what": "docs for books and shelves"}, {"each": [{"use": "write_file", "what": "docs about {item}"}], "max": 2}],
                       [("done", {"answer": "- books\n- shelves\n- people"})], write("books"), ok, write("shelves"), ok, "Both written.")
        plan = self.plan()
        self.assertEqual([s["kind"] for s in plan], ["decide", "write", "write", "check"])
        self.assertIn("docs about shelves", plan[2]["title"])
        self.assertIn("1 more were left out", plan[-1]["answer"])
        self.assertIn("Not verified: step 4", said)

    def test_a_list_made_inside_a_loop_is_the_one_that_counts(self):
        write = [("write_file", {"path": self.p("docs", "books.md"), "content": "# b\n"})]
        rows = [{"use": "plan_work", "what": "the shelf docs"}, {"loop": [{"use": "list_parts", "what": "docs"}, {"each": [{"use": "write_file", "what": "docs about {item}"}], "max": 2},
                {"use": "check_file"}], "max": 2}]
        wired, bad = chain.check(rows, cards.all_cards())
        self.assertEqual((bad, wired[1]["loop"][1]["from"], wired[1]["loop"][1]["each"][0]["from"]), ([], {"list": 1}, {"from": -1}))
        self.go(rows, [("done", {"answer": "short docs"})], [("done", {"answer": "- books"})], write, [("done", {"answer": "written"})], "Done.")
        self.assertIn("docs about books", " ".join(s["title"] for s in self.plan()))

    def test_a_piece_in_a_loop_may_name_a_row_outside(self):
        rows = [{"use": "search_web", "what": "abc"}, {"use": "run_script", "what": "abc"}, {"loop": [{"use": "check_facts", "what": "abc", "from": {"facts": -1}}, {"use": "run_tests"}]}]
        wired, bad = chain.check(rows, cards.all_cards())
        self.assertEqual((bad, wired[2]["loop"][0]["from"]), ([], {"facts": -1}))

    def test_a_loop_needs_an_end_the_app_can_see(self):
        every = cards.all_cards()
        self.assertIn("must end with a check", chain.check([{"loop": [{"use": "change_files", "what": "x y z"}]}], every)[1][0])
        self.assertIn("needs a list", chain.check([{"each": [{"use": "write_file", "what": "{item}"}]}], every)[1][0])

    def test_the_ready_made_loop_stops_when_it_is_right_at_once(self):
        self.go([{"use": "build_and_test", "what": "fix the shelf"}], [("done", {"answer": "fix four places"})], self.fixes(), [("done", {"answer": "fixed"})],
                [("write_file", {"path": self.p("tests", "test_more.py"), "content": "import unittest\n\n\nclass M(unittest.TestCase):\n    def test_a(self):\n        self.assertTrue(1)\n"})],
                [("done", {"answer": "tests/test_more.py"})], "Done.")
        plan = self.plan()
        self.assertEqual([s["kind"] for s in plan], ["decide", "change", "write", "check", "check"])
        self.assertIn("first time", plan[-1]["answer"])


if __name__ == "__main__":
    unittest.main()
