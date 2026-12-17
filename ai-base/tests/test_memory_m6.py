"""One check before every save, the right level, the date, look-up by number, and finding the project."""
import datetime
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import alike, goals, items, lessons, longmode, memo, projects, promptbuild, recall, today
from web import api_edit, api_memory
from agent_memory import db, memory  # core.memo makes it findable

LONG = ("When reviewing a big spec vs a big codebase, map each spec section to a code module explicitly rather than "
        "eyeballing - the report is only credible if the gaps are concrete and grounded in files I actually read.")
SHORT = ("When reviewing a big spec vs a big codebase, map each spec section to a code module explicitly - the report is "
         "only credible if gaps are concrete and grounded in files actually read.")


class Base(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp())

    def job(self, project="App", chat="c", ask=None):
        job = goals.open_for(self.base, chat)
        memo.open_db(self.base)
        job.project_id = projects.find_or_make(project) if project else None
        job.request, job.ask = "go", ask
        job.start("go")
        return job

    def save(self, text, job=None, **args):
        return items.apply(self.base, dict({"op": "add", "type": "fact", "text": text}, **args), job.goal_id if job else None)

    def live(self):
        with db.conn() as c:
            return [dict(r) for r in c.execute("SELECT * FROM memories WHERE status='active' ORDER BY id")]


class Alike(unittest.TestCase):
    def check(self, a, b):
        x, y = alike.parts(a), alike.parts(b)
        return alike.same(x, y), alike.close(x, y) > 0

    def test_a_copy_in_other_words(self):
        self.assertEqual(self.check(LONG, SHORT), (True, True))
        self.assertTrue(self.check("Run the tests from ai-base. (2026-12-16)", "run the tests from ai-base")[0])

    def test_what_differs_in_one_thing_is_never_a_copy(self):
        for a, b in (("the server uses port 8765 for the local window", "the server uses port 8766 for the local window"),
                     ("do not delete the big Models folder on drive C", "delete the big Models folder on drive C"),
                     ("save every nightly backup on the blue drive before updating", "save every nightly backup on the red drive before updating"),
                     ("the window process starts the model server process first", "the model server process starts the window process first"),
                     ("always use cmd syntax when running project commands", "always use PowerShell syntax when running project commands")):
            self.assertEqual(self.check(a, b), (False, True), a)

    def test_other_subjects_are_left_alone(self):
        self.assertEqual(self.check("the server uses port 8765", "the user likes short answers"), (False, False))


class Saving(Base):
    def test_type_and_level_do_not_hide_a_copy(self):
        job = self.job()
        self.save(LONG, job, type="lesson")
        self.assertEqual(self.save(SHORT, job, type="fact", keep="always"), "Already saved as #1.")           # a fact from one project is not for every project
        self.assertEqual([r["scope"] for r in self.live()], ["project"])

    def test_a_close_match_must_be_settled_first(self):
        job = self.job()
        self.save("the server uses port 8765 for the local window", job)
        new = "the server uses port 8766 for the local window"
        said = self.save(new, job)
        self.assertIn("NOT saved yet", said)
        self.assertIn("#1 [fact]", said)
        self.assertEqual(len(self.live()), 1)
        self.assertIn("Saved as #2", self.save(new, job, different=True))
        self.assertIn("replaces #1", self.save("the server uses port 8767 for the local window", job, replaces=1))

    def test_the_app_lets_the_model_settle_it_and_loses_nothing(self):
        job = self.job()
        old, new = "the server uses port 8765 for the local window", "the server uses port 8766 for the local window"
        self.save(old, job)
        for verdict, count, value in (("same", 1, old), ("newer", 1, new)):
            items.apply(self.base, {"type": "fact", "text": new}, job.goal_id, items.decider(lambda q, s: {"verdict": verdict, "id": 1}))
            self.assertEqual((len(self.live()), self.live()[0]["value"]), (count, value))

        def broken(question, shape):
            raise OSError("no model")
        items.apply(self.base, {"type": "fact", "text": old + " only"}, job.goal_id, items.decider(broken))
        self.assertEqual(len(self.live()), 2)

    def test_other_projects_do_not_get_in_the_way(self):
        self.save("tests run with python -m unittest", self.job("One", "a"))
        self.assertIn("Saved", self.save("tests run with python -m unittest", self.job("Two", "b")))

    def test_update_says_what_was_lost(self):
        job = self.job()
        self.save("On this PC grep is missing. The live database is ai-base/config/memory.db. Python starts from the root folder.", job)
        said = items.apply(self.base, {"op": "update", "id": 1, "text": "Use search_files, grep is missing."}, job.goal_id)
        self.assertIn("NOT changed: the new text would lose", said)
        self.assertIn("On this PC grep is missing", self.live()[0]["value"])
        self.assertIn("It used to say: On this PC", items.apply(self.base, {"op": "update", "id": 1, "text": "Use search_files, grep is missing.", "different": True}, job.goal_id))
        self.assertNotIn("used to say", items.apply(self.base, {"op": "update", "id": 1, "text": "Use search_files; grep is missing here."}, job.goal_id))

    def test_moving_a_memory_from_a_chat_without_a_project_keeps_its_project(self):
        self.save("a fact about the app", self.job("App", "a"))
        before = self.live()[0]["project_id"]
        items.apply(self.base, {"op": "update", "id": 1, "keep": "project"}, self.job(None, "b").goal_id)
        self.assertEqual(self.live()[0]["project_id"], before)

    def test_notes_typed_by_the_user_go_through_it_too(self):
        app = mock.Mock(base=self.base)
        app.settings.load = lambda: {}
        lessons.add_note(self.base, "my notes live in D:/Notes")
        self.assertIn("Already saved as #", api_memory.memory_post(app, {"body": {"add_note": "My notes live in D:/Notes."}})["said"])


class Learned(Base):
    def finish(self, job, **args):
        _s, run, _f = longmode.wrap(job, [], lambda n, a: "", lambda m, s: m)
        return run("finish_task", dict({"finding": "ok"}, **args))

    def test_learned_is_filed_once_by_the_question(self):
        asked = []

        def ask(question, shape):
            asked.append(question)
            return {"old": [], "new": [{"type": "lesson", "text": "the two spec files are identical", "keywords": "spec",
                                        "keep": "goal", "sure": "high", "replaces": 0, "clashes": 0}]}
        job = self.job(ask=ask)
        job.plan(["one", "two"])
        self.finish(job, learned="The two spec files are identical copies.")
        self.assertIn("The two spec files are identical copies.", asked[0])
        self.assertIn("DIFFERENT job", asked[0])
        self.assertEqual([(r["value"], r["scope"]) for r in self.live()], [("the two spec files are identical", "goal")])

    def test_nothing_is_saved_when_the_user_said_so(self):
        job = self.job()
        job.no_save = True
        job.plan(["one"])
        self.finish(job, learned="something")
        self.assertEqual(self.live(), [])


class Dates(Base):
    def test_the_model_is_told_the_date(self):
        job = self.job()
        sent = promptbuild.build(job, [{"role": "user", "content": "go"}])
        self.assertIn(f"{datetime.date.today():%Y-%m-%d}", sent[-1]["content"])

    def test_a_date_that_has_not_come_is_pointed_out(self):
        later = (datetime.date.today() + datetime.timedelta(days=5)).isoformat()
        self.assertIn(f"{later} has not come yet", self.save(f"files read {later}: a.py and b.py"))
        self.assertEqual(today.ahead("read 2020-01-01, version 2026-99-99"), "")


class Looking(Base):
    def test_by_number(self):
        job = self.job()
        self.save("grep is missing on this PC", job)
        self.save("an old thing about windows", job)
        items.apply(self.base, {"op": "drop", "id": 2}, job.goal_id)
        other = self.job(None, "x")
        for text in ("32", "#1", "1", "memory #1", "what does memory 1 say"):
            said = items.apply(self.base, {"op": "search", "text": text}, other.goal_id)
            self.assertIn("There is no #32" if text == "32" else "#1 [fact] grep is missing", said)
        self.assertIn("NOT in use: archived", items.apply(self.base, {"op": "search", "text": "#2"}, job.goal_id))

    def test_a_chat_without_a_project_still_finds_the_others(self):
        self.save("grep is missing on this PC", self.job("App", "a"))
        said = items.apply(self.base, {"op": "search", "text": "grep"}, self.job(None, "b").goal_id)
        self.assertIn("From other projects", said)
        self.assertIn("[project App]", said)

    def test_two_copies_never_come_together(self):
        job = self.job()
        for text in (LONG, SHORT):                                # as older versions saved them
            memory.memory_write("lesson", text[:200], text, project_id=job.project_id)
        found = recall.search(memo.bucket(), "reviewing a spec against the codebase", job.project_id)
        self.assertEqual(len(found), 1)
        self.assertEqual(recall.search(memo.bucket(), "reviewing a spec", job.project_id, skip=f"x\n- #9 [lesson] {LONG}"), [])
        said = lessons.cleanup(self.base, False)
        self.assertEqual(len(said), 1)
        self.assertIn("#1 says the same", said[0])
        lessons.cleanup(self.base, True)
        self.assertEqual([r["id"] for r in self.live()], [1])

    def test_the_page_gets_number_source_and_repeats(self):
        job = self.job()
        for text in (LONG, SHORT):
            memory.memory_write("lesson", text[:200], text, project_id=job.project_id, source="spec review")
        rows = api_edit._view(mock.Mock(base=self.base))["items"]
        self.assertEqual([(r["id"], r["like"]) for r in rows], [(1, None), (2, 1)])
        self.assertIn("spec review", rows[0]["find"])


class WhichProject(Base):
    def test_the_folder_is_filled_in_and_a_path_settles_it(self):
        root = self.base / "ai-agent"
        (root / "agent_memory" / "tests").mkdir(parents=True)
        job = goals.open_for(self.base, "c")
        memo.open_db(self.base)
        number = projects.find_or_make("AI agent")
        projects.find_or_make("Other")
        projects.adopt(self.base, root)
        self.assertEqual(projects.get(number)["root_path"], str(root))
        job.ask = lambda q, s: {"project": "", "job": 0, "sure": False}
        for text in ("Two tests in agent_memory/tests fail.", r"look at agent_memory\tests", f"open {root / 'agent_memory'}"):
            job.project_id, job.hint = None, ""
            projects.choose(job, text)
            self.assertEqual((job.project_id, job.hint), (number, ""), text)
        job.project_id = None
        projects.choose(job, "either/or, and/or tests fail")
        self.assertIsNone(job.project_id)
        self.assertIn("Unsure which project", job.hint)


if __name__ == "__main__":
    unittest.main()
