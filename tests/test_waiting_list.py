"""Permissions as one page: the list of what waits for him from all chats, a switch of its own for each kind of undo, and emptying the trash."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from core import agent_loop, agent_tools, approvals, cards, held, options, permissions, runner, steer, trash, turns, undo, waiting
from web import api_tools


class Settings:
    def __init__(self, **data):
        self.data = data

    def load(self):
        return dict(self.data)


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base, self.work = Path(tmp.name) / "app", Path(tmp.name) / "work"
        (self.base / "config").mkdir(parents=True)
        self.work.mkdir()
        cards.open_db(self.base)

    def app(self, **agent):
        return SimpleNamespace(base=self.base, settings=Settings(folders=[str(self.work)], agent=agent))


class PlainWords(Base):
    """12-29 20:01, his picture: "{'op': 'wait', 'seconds': 8}" with an Allow beside it said nothing."""
    def setUp(self):
        super().setUp()
        import time

        from core import chatstore
        self.now = time.time()
        chatstore.save(self.base, [{"id": "7", "title": "monitor", "messages": [{"role": "user", "content": "find me a used monitor on newegg", "time": (self.now - 50) * 1000}, {"role": "user", "content": "later", "time": (self.now + 900) * 1000}]}])
        self.blind = "do this with mouse and keyboard (the app can not see what this would press there)"

    def test_his_two_cards(self):
        held.add(self.base, "7", "computer", {"op": "click", "question": "Where is the Condition filter header with the expandable options (New, Used, Recertified)?"}, self.blind)
        held.add(self.base, "timer-3-1", "computer", {"op": "wait", "seconds": 8}, "use the mouse and the keyboard until this reply is finished (moving the mouse or holding Esc stops it)")
        a, b = waiting.rows(self.base)
        self.assertEqual(a["summary"], "It wanted to click on \u201cCondition filter header with the expandable options (New, Used, Recertified)\u201d")
        self.assertEqual(a["asked"], "find me a used monitor on newegg")
        self.assertIn("could not tell which button", a["why"])
        self.assertEqual((b["summary"], b["steps"], b["timed"]), ("It wanted to use the mouse and the keyboard", ["wait 8 seconds"], True))
        for x in (a, b):
            self.assertTrue(x["moment"])
            self.assertNotIn("{", x["summary"] + x["why"] + x["now"] + x["detail"])

    def test_many_steps_of_one_job_are_one_card_and_go_after_a_day(self):
        for n in range(3):
            held.add(self.base, "7", "computer", {"op": "click", "on": f"B{n}", "window": "Notepad"}, self.blind)
        held.add(self.base, "7", "run_command", {"command": "del x.txt"}, "it deletes a file", "del x.txt")
        one, command = sorted(waiting.rows(self.base), key=lambda x: not x["moment"])
        self.assertEqual((one["ids"], one["more"], one["steps"][2]), ([1, 2, 3], 2, "click on \u201cB2\u201d in Notepad"))
        self.assertEqual((command["summary"], command["detail"], command["moment"]), ("It wanted to run a command", "del x.txt", False))
        from core import held_words
        self.assertEqual([x["name"] for x in held._load(self.base)["items"] if not held_words.over(x, self.now + 90000)], ["run_command"])      # what is no moment stays
        self.assertEqual(held.forget(self.base, one["ids"]), 3)
        self.assertEqual(len(waiting.rows(self.base)), 1)


class WithWords(Base):
    """12-28 00:15: "reply to an ask with something like yes, but ..."."""

    def ask(self, **answer):
        question = {"summary": "Wants to: install", "detail": "pip install thing", "wait": 30, "reason": "The page needs it."}
        got = []

        def work():
            got.append((yield from approvals.wait(question)))
            got.append(steer.open_for("7").take())
        gen = turns.take("7", "a job", work)
        ev = next(e for e in gen if e["type"] == "approve")
        self.assertEqual((ev["reason"], waiting.rows(self.base)[0]["reason"]), ("The page needs it.", "The page needs it."))
        approvals.answer(ev["id"], **answer)
        list(gen)
        return got[0], question, got[1]

    def test_yes_with_words_runs_and_the_model_reads_them(self):
        yes, _q, notes = self.ask(allowed=True, note="yes, but only for this project")
        self.assertIs(yes, True)
        self.assertIn("yes, but only for this project", notes[0]["content"])
        own = notes[0]["content"].split("\n__NOTE__")[0].removeprefix(steer.PREFIX)
        self.assertEqual(own, "yes, but only for this project")      # the security bot counts his words only, not what the app wrote beside them

    def test_change_it_first_does_not_run(self):
        yes, q, _ = self.ask(allowed=True, note="take version 2", change=True)
        self.assertIs(yes, False)
        said = agent_loop.refused(q, yes)
        self.assertTrue(said.startswith("NOT RUN: "))
        self.assertIn("take version 2", said)
        self.assertNotIn("Do not retry", said)

    def test_no_with_words_and_without(self):
        yes, q, _ = self.ask(allowed=False, note="use the one that is here")
        self.assertIn("use the one that is here", agent_loop.refused(q, yes))
        yes, q, notes = self.ask(allowed=False)
        self.assertIn("The user denied this", agent_loop.refused(q, yes))
        self.assertEqual(notes, [])

    def test_why(self):
        gen = turns.take("8", "a job", lambda: approvals.wait({"summary": "Wants to: install", "detail": "pip install thing", "wait": 30}))
        ev = next(e for e in gen if e["type"] == "approve")
        approvals._story["8"] = lambda: [{"role": "system", "content": "RULES"}, {"role": "user", "content": "Read the table"}]
        self.addCleanup(approvals._story.pop, "8", None)
        asked = []
        with mock.patch("core.ask_model.asker", lambda port: lambda q, shape, system="": asked.append(q) or {"answer": "Because of the table."}):
            self.assertEqual(approvals.why(ev["id"], 1), "Because of the table.")
            approvals.why(ev["id"], 1, "Is it safe?")
        self.assertIn("Read the table", asked[0])
        self.assertNotIn("RULES", asked[0])
        self.assertIn("Is it safe?", asked[1])
        approvals.answer(ev["id"], False)
        list(gen)
        with self.assertRaises(ValueError):
            approvals.why(ev["id"], 1)


class List(Base):
    def test_a_question_knows_its_chat_and_goes_when_it_is_answered(self):
        work = turns.take("7", "a job", lambda: approvals.wait({"summary": "Push it?", "detail": "git push", "wait": 30}))
        asked = next(e for e in work if e["type"] == "approve")
        try:
            row = waiting.rows(self.base)[0]
            self.assertEqual((row["kind"], row["id"], row["chat"], row["summary"], row["detail"]), ("ask", asked["id"], "7", "Push it?", "git push"))
            approvals.answer(asked["id"], True)
            self.assertEqual(waiting.rows(self.base), [])
        finally:
            work.close()
        self.assertEqual(approvals.waiting(), [])

    def test_what_is_on_his_list_and_red_steps_from_all_chats(self):
        n = held.add(self.base, "1", "run_command", {"command": "git push"}, "it sends something out")
        step = {"id": 4, "parent": None, "number": "1", "level": 0, "what": "Install it", "text": "Install it", "done_when": "", "short": "Install it", "stands": "waiting", "now": False, "path": True, "result": "", "pending": "", "hold": True, "kind": "", "said": []}
        file = self.base / "config" / "stack" / "2.plan.json"
        file.parent.mkdir()
        plan = {"said": ["x"], "items": [step], "running": False, "open": True, "held": True, "where": "", "at": 5, "now": 4}
        file.write_text(json.dumps(plan), encoding="utf-8")
        with mock.patch.object(waiting.home, "kept", lambda base: Path(base) / "config"), mock.patch.object(waiting.plan_view.home, "kept", lambda base: Path(base) / "config"):
            self.assertEqual([(r["kind"], r["chat"]) for r in waiting.rows(self.base)], [("plan", "2"), ("held", "1")])
            held.settle(self.base, n, False, None)
            self.assertEqual([r["kind"] for r in waiting.rows(self.base)], ["plan"])
            with mock.patch.object(waiting.waits, "rows", lambda base: [{"chat": "2", "item": 4}]):      # waits for a file, not for him
                self.assertEqual(waiting.rows(self.base), [])
            file.write_text(json.dumps({**plan, "held": False, "at": 60}), encoding="utf-8")
            self.assertEqual(waiting.rows(self.base), [])


class Undo(Base):
    def desk(self, **agent):
        access = permissions.Access(self.app(**agent), "1")
        return runner.Runner(self.base, access, undo.Changes(self.base, "1"))

    def test_changing_without_copies_deleting_with(self):
        file, desk = self.work / "a.txt", self.desk(**{"keep.change": False})
        file.write_text("old", encoding="utf-8")
        desk.execute("write_file", {"path": str(file), "content": "new"})
        self.assertEqual((file.read_text(encoding="utf-8").strip(), desk.changes.event()), ("new", None))
        self.assertIn("switched undo off for changed files", desk.execute("undo", {"op": "list"}))
        desk.execute("delete", {"path": str(file)})
        self.assertEqual(len(trash.listing(self.base)), 1)
        desk.execute("undo", {"op": "back"})
        self.assertTrue(file.exists())

    def test_deleting_for_good_changing_with_copies(self):
        file, desk = self.work / "a.txt", self.desk(**{"keep.gone": False})
        file.write_text("old", encoding="utf-8")
        desk.execute("write_file", {"path": str(file), "content": "new"})
        self.assertTrue(desk.changes.event())
        self.assertIn("for good", desk.execute("delete", {"path": str(file)}))
        self.assertEqual((file.exists(), trash.listing(self.base)), (False, []))

    def test_a_command_obeys_each_switch(self):
        for off, kept in (({}, {"a.txt", "b.txt"}), ({"keep.change": False}, {"b.txt"}), ({"keep.gone": False}, {"a.txt"}), ({"keep.change": False, "keep.gone": False}, set())):
            (self.work / "a.txt").write_text("a", encoding="utf-8")
            (self.work / "b.txt").write_text("b", encoding="utf-8")
            desk = self.desk(**off)

            def run(*_a, **_k):
                (self.work / "a.txt").write_text("changed", encoding="utf-8")
                (self.work / "b.txt").unlink()
                return runner.shell.Said("ok") if hasattr(runner.shell, "Said") else "ok"
            looking = runner.watch.Watch(desk.access, "x", self.work)
            looking.start()
            run()
            said, lists = looking.finish(desk.changes)
            self.assertEqual({Path(f["path"]).name for f in desk.changes.files}, kept, off)
            self.assertEqual((len(lists["changed"]), len(lists["gone"])), (1, 1))      # the model hears of it in any case
            self.assertEqual("Cannot be undone for" in said, len(kept) < 2, said)

    def test_as_it_comes_both_are_on_and_an_old_choice_goes_on_counting(self):
        opt = options.Options({"agent": {"keep.watch": False, "keep.days": 90, "keep.delete": "bin"}})
        self.assertEqual([opt(i) for i in ("keep.change", "keep.gone", "keep.watch", "keep.days", "keep.delete")], [True, True, False, 90, "bin"])

    def test_the_trash_is_emptied_by_his_button(self):
        for n in "ab":
            (self.work / n).write_text(n, encoding="utf-8")
            trash.put(self.base, self.work / n)
        got = api_tools.trash_post(self.app(), {"body": {"empty": True}})
        self.assertEqual((got["rows"], got["total"], got["said"], trash.listing(self.base)), ([], 0, "2 deleted for good.", []))


class Page(unittest.TestCase):
    def test_one_page_and_no_old_names(self):
        root = Path(__file__).parent.parent
        nav = (root / "static/js/nav.js").read_text(encoding="utf-8")
        for old in ("What it may do", "Undo and trash", '"copies"', '"list"'):
            self.assertNotIn(old, nav)
        texts = str(options.GROUPS) + str(options.PLACES) + str(agent_tools.TOOLS if hasattr(agent_tools, "TOOLS") else "")
        for old in ("tab Trash", "tab My list", "Waits for your click", "page Waiting for you"):
            self.assertNotIn(old, texts)


if __name__ == "__main__":
    unittest.main()
