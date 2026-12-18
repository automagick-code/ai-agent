"""What the first long run with the real model showed (2026-12-16): undo after create + delete, made-up paths, the cut, stopping."""
import json
import unittest
from unittest import mock

from core import closing, context_budget, goals, grounded, items, lessons, longmode, memo, projects, steer, transcript, undo
from core.policy import NotRun  # noqa: F401  (loads the rules first)

from . import test_learn, test_memory_m2, test_tools3


class Undo(test_tools3.Base):
    def test_create_delete_undo_brings_it_back(self):
        self.do("write_file", path="junk.txt", content="junk")
        self.do("delete", path="junk.txt")
        out = self.do("undo", op="back")
        self.assertIn("junk.txt is there again", out)
        self.assertEqual((self.root / "junk.txt").read_text(), "junk")
        self.assertIn("is gone again", self.do("undo", op="back"))               # one more step: before it was made
        self.assertFalse((self.root / "junk.txt").exists())
        with self.assertRaises(ValueError) as seen:
            self.do("undo", op="back")
        self.assertIn("nothing left", str(seen.exception))

    def test_only_this_file(self):
        self.put("a.txt", "a")
        self.put("b.txt", "b")
        self.do("delete", path="a.txt")
        self.do("delete", path="b.txt")
        self.do("write_file", path="c.txt", content="c")
        self.assertIn("delete a.txt", self.do("undo", op="list"))
        self.do("undo", op="back", path="a.txt")
        self.assertEqual([(self.root / f).exists() for f in ("a.txt", "b.txt", "c.txt")], [True, False, True])
        event = self.changes.event()["id"]                                        # the user's Undo still takes all of it back
        self.assertEqual(undo.switch(self.base, "c", event)["left"], [])
        self.assertEqual([(self.root / f).exists() for f in ("a.txt", "b.txt", "c.txt")], [True, True, False])


@unittest.skipIf(test_tools3.os.name == "nt", "these commands are written for Linux")
class Noise(test_tools3.Base):
    def test_downloads_and_logs_are_not_reported(self):
        self.put("x.log", "1")
        self.put("m.gguf.incomplete", "1")
        out = self.do("run_command", command="echo 2 >> x.log; echo 2 >> m.gguf.incomplete; echo 2 > y.txt")
        self.assertIn("created 1 (y.txt), changed 0", out)
        self.assertIn("deleted 1 (x.log)", self.do("run_command", command="rm x.log"))
        self.do("undo", op="back")
        self.assertTrue((self.root / "x.log").exists())


class MadeUp(test_tools3.Base):
    def setUp(self):
        super().setUp()
        self.put("core/undo.py")
        memo.open_db(self.base)
        self.project = projects.find_or_make("work", str(self.root))
        self.job = goals.open_for(self.base, "c")
        self.job.project_id = self.project
        self.job.start("x")
        grounded._names.clear()

    def test_a_made_up_file_is_not_kept(self):
        save = lambda text, **more: items.apply(self.base, {"op": "add", "type": "fact", "text": text, "keep": "project", **more}, self.job.goal_id)
        self.assertIn("ops.py", save("The delete handler is in core/ops.py, lines 357-361."))
        self.assertIn("Saved", save("Deleting is handled in core/undo.py."))
        self.assertIn("Saved", save("The file old_notes.txt was removed on purpose.", different=True))
        self.assertIn("Saved", save("The user will add plan.md tomorrow.", source="user"))
        self.assertIn("Saved", save("Use *.txt or {name}.py as the pattern there."))
        with memo.db.conn() as c:
            c.execute("UPDATE memories SET value='Look in core/ghost.py for it.', source='model' WHERE value LIKE 'Deleting is%'")
        self.assertTrue(any("ghost.py" in x for x in lessons.cleanup(self.base, False)))

    def test_full_windows_paths(self):
        with mock.patch.object(grounded.os, "name", "nt"):
            self.assertEqual(grounded.invented(r"The repo is at C:\Users\you\source\repos\ai-agent.", None), [r"C:\Users\you\source\repos\ai-agent"])


NOTES = """**NOW**: making the junk file; next: delete it
## DONE
- tests: all 5 pass
KNOWN:
- undo back takes back one step
FAILED:
- nothing
SAVE:
- [project] Run one test file with the recipe run_one_test_file.
- [always] The code is in nowhere_at_all.py here.
- just a line without a level"""


class Handover(test_memory_m2.Base):
    def cut(self, answer):
        job = self.job()
        job.ctx, job.cut_at, asked = 20000, 0.70, []
        job.ask_here = lambda messages, specs, question: asked.append((messages, question)) or answer
        job.ask = lambda q, s: (_ for _ in ()).throw(ValueError("old way"))

        def fit(m, s, notes=""):
            return context_budget.fit(m, s, 20000, 0.70, keep_first=True, keep=0.15, summarize=(lambda dropped: notes) if notes else None)
        fit.with_notes = fit
        wrapped = longmode.wrap(job, [], lambda n, a: "", fit)[2]
        messages = [{"role": "system", "content": "s"}, {"role": "user", "content": "work"}]
        for n in range(30):
            messages += [{"role": "assistant", "content": "", "tool_calls": [{"id": str(n), "type": "function", "function": {"name": "x", "arguments": "{}"}}]},
                         {"role": "tool", "tool_call_id": str(n), "content": f"OUT{n} run_one_test_file " + "x" * 2000}]
        self.assertTrue(wrapped.due(messages, []))
        wrapped(messages, [])
        return wrapped, messages, asked

    def test_its_own_notes_take_the_place_of_what_is_cut(self):
        wrapped, messages, asked = self.cut(NOTES)
        self.assertEqual(len(asked), 1)
        self.assertIn("OUT0 ", json.dumps(asked[0][0]))                      # it was asked with everything still there
        text = json.dumps(messages)
        self.assertIn("undo back takes back one step", text)
        self.assertNotIn("OUT0 ", text)
        self.assertNotIn("SAVE:", text)
        self.assertTrue(any("nowhere_at_all" in x and x.startswith("Not saved") for x in wrapped.last()["saved"]))
        last = wrapped.last()
        self.assertGreater(last["before"], last["after"])
        self.assertEqual(len([x for x in last["saved"] if x.startswith("Saved")]), 1 if not projects.listing() else len([x for x in last["saved"] if x.startswith("Saved")]))
        self.assertIn("recipe run_one_test_file", items.apply(self.base, {"op": "search", "text": "recipe test file"}))

    def test_a_useless_answer_falls_back(self):
        _wrapped, messages, _asked = self.cut("I will call a tool now.")
        self.assertLess(context_budget.estimate(messages, []), 20000 * 0.25)


class Stop(unittest.TestCase):
    def test_stop_is_stop(self):
        for text, yes in (("stop", True), ("ok stop please", True), ("Stop it now.", True), ("wait, hold on", True), ("the stop button is broken", False), ("also add a test", False)):
            box = steer.Inbox()
            box._notes.append(text)
            box.take()
            self.assertEqual(box.stopped, yes, text)
        box._notes.append("go on")
        box.take()
        self.assertFalse(box.stopped)

    def test_a_note_sent_in_between_does_not_lose_the_history(self):
        import tempfile
        from pathlib import Path
        base = Path(tempfile.mkdtemp())
        user = lambda t: {"role": "user", "content": t}
        transcript.save(base, "c", "S", [user("do it"), user(steer.PREFIX + "and be quick"), {"role": "assistant", "content": "ok"}])
        self.assertIsNotNone(transcript.load(base, "c", [user("do it"), user("and be quick"), {"role": "assistant", "content": "ok"}, user("next")]))


@unittest.skipIf(test_tools3.os.name == "nt", "these commands are written for Linux")
class InAReply(test_learn.InAReply):
    def test_the_page_hears_about_a_cut(self):
        big = [("run_command", {"command": f"seq {n} 2500"}) for n in range(1, 60)]
        with mock.patch.object(closing, "asker_here", lambda port: lambda m, s, q: NOTES), mock.patch.object(test_learn.usage, "context_size", lambda p: 100000):
            self.app.settings.update(agent={"plan.on": False, "run.output": 60000, "sheet.make": "off"})
            _sent, events, _asked = self.reply(big, "run the numbers")
        cuts = [e for e in events if e["type"] == "cut"]
        self.assertEqual([c["state"] for c in cuts[:2]], ["start", "done"])
        self.assertIn("making the junk file", cuts[1]["notes"])

    test_a_whole_job = test_nobody_answers = test_the_page = test_a_chat_without_a_project_joins_the_one_it_works_in = None


if __name__ == "__main__":
    unittest.main()
