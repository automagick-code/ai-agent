import tempfile
import unittest
from pathlib import Path

from core.code import tool
from core import memo, goals, items, lessons, longmode, projects, promptbuild


class Access:
    roots = []

    def resolve(self, path):
        return Path(path)


class ProjectTests(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp())

    def chat(self, chat, message, answer=None):
        """What api_agent does for one message."""
        job = goals.open_for(self.base, chat)
        job.request = message
        job.ask = (lambda q, s: answer) if answer else None
        job.on_new_goal = lambda g: goals.remember(self.base, chat, g)
        if not projects.of_goal(job.goal_id):
            projects.choose(job, message)
        if job.needs_goal() or not job.state()["tasks"]:
            job.start(message)
            job.on_new_goal(job.goal_id)
        elif job.project_id:
            projects.move(self.base, job.goal_id, job.project_id)
        return job

    def names(self):
        return [p["name"] for p in projects.listing()]

    def test_new_work_makes_a_project_and_small_talk_does_not(self):
        self.assertIsNone(self.chat("a", "hi", {"project": "", "job": 0, "sure": True}).project_id)
        job = self.chat("a", "build my agent", {"project": "AI agent", "job": 0, "sure": True})
        self.assertEqual(self.names(), ["AI agent"])
        self.assertEqual(projects.of_goal(job.goal_id)["name"], "AI agent")

    def test_memories_stay_in_their_project_unless_everywhere(self):
        a = self.chat("a", "work", {"project": "Alpha", "job": 0, "sure": True})
        items.apply(self.base, {"op": "add", "type": "lesson", "text": "alpha builds with make"}, a.goal_id)
        items.apply(self.base, {"op": "add", "type": "lesson", "text": "always quote paths", "keep": "always"}, a.goal_id)
        b = self.chat("b", "work", {"project": "Beta", "job": 0, "sure": True})
        seen = lessons.note(self.base, None, b.project_id)
        self.assertNotIn("alpha builds", seen)
        self.assertIn("always quote paths", seen)
        self.assertNotIn("alpha builds", str(promptbuild._relevant(b, "alpha builds", "")))
        self.assertIn("alpha builds", str(promptbuild._relevant(a, "alpha builds", "")))
        self.assertEqual(len(lessons.get(self.base)["lessons"]), 2)      # the Memory page still shows both

    def test_open_job_is_picked_up_or_asked_about(self):
        first = self.chat("a", "add dark mode", {"project": "App", "job": 0, "sure": True})
        first.plan(["colours", "button"])
        unsure = self.chat("b", "that night theme", {"project": "App", "job": first.goal_id, "sure": False})
        self.assertNotEqual(unsure.goal_id, first.goal_id)
        self.assertIn("Continue it?", unsure.hint)
        projects.use(unsure, "App", first.goal_id)
        self.assertEqual(goals.open_for(self.base, "b").goal_id, first.goal_id)
        sure = self.chat("c", "finish night theme", {"project": "App", "job": first.goal_id, "sure": True})
        self.assertEqual((sure.goal_id, sure.continuing), (first.goal_id, True))

    def test_switching_leaves_finished_work_where_it_was(self):
        job = self.chat("a", "one", {"project": "One", "job": 0, "sure": True})
        job.plan(["x", "y"])
        old = job.goal_id
        projects.use(job, "Two")
        self.assertEqual(projects.of_goal(old)["name"], "One")
        self.assertEqual(projects.of_goal(job.goal_id)["name"], "Two")

    def test_code_map(self):
        job = self.chat("a", "code", {"project": "Code", "job": 0, "sure": True})
        _s, run, _f = longmode.wrap(job, [], lambda n, a: "", lambda m, s: m)
        folder = self.base / "src"
        folder.mkdir()
        (folder / "m.py").write_text("class A:\n    def go(self):\n        pass\n", encoding="utf-8")
        run("use_project", {"name": "Code", "folder": str(folder)})
        self.assertEqual(projects.folder(job), str(folder))
        said = tool.run(self.base, Access(), {"op": "map"}, projects.folder(job))
        self.assertIn("m.py (3 lines)", said)
        self.assertIn("A.go()", said)

    def test_also_done_keeps_a_task_with_open_subtasks(self):
        job = self.chat("a", "jobs")
        job.plan(["one", "two"])
        job.finish("ok")
        job.split(["two a", "two b"])
        job.finish("a done", ["2"])
        self.assertEqual([t["status"] for t in job.rows()], ["done", "created", "done", "active"])


class NamedIn(unittest.TestCase):
    def test_the_message_that_went_wrong(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            top = Path(folder).resolve()
            (top / "ai-agent/ai-base/tasks").mkdir(parents=True)
            (top / "ai-agent/docs").mkdir()
            (top / "ai-agent/ai-base/tasks/shell_trial.py").write_text("")
            (top / "other/docs").mkdir(parents=True)
            memo.open_db(top)
            number = projects.find_or_make("ai-agent", str(top / "ai-agent"))
            projects.find_or_make("other", str(top / "other"))
            for said in ("In the ai-base folder run the tests.", r"run ..\python3152\python.exe tasks\shell_trial.py please"):
                self.assertEqual(projects.named_in(said), number, said)
            self.assertIsNone(projects.named_in("Write some docs about cats."))
