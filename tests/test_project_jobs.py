"""Red steps, a job that goes on in another chat, workflows on a timer (his go, 12-25 20:45)."""
import json
import unittest
from unittest import mock

from core import home, plan_view, planner, project_jobs, projects, timers
from tests import test_planner as base

end = base.end


class Jobs(base.PlannerInTheChat):
    def setUp(self):
        super().setUp()
        self.jobs = self.root.parent / "jobs"
        self.enterContext(mock.patch.object(home, "work", lambda base, trial=False: self.jobs))

    def test_the_first_step_waits_for_him(self):
        self.agent["plan.begin"] = "wait"
        self.say(base.WISH, ("list_folder", {"path": "."}), "This is the plan. Say go on.")
        self.assertIn("RED", self.sent[0][-1]["content"])
        self.assertIn("RED", self.tools(self.sent[-1])[0])
        self.assertTrue(self.plan()["held"])
        self.say("go on", end("1.1", "a.py"), "Shall I go on?")
        self.assertFalse(self.plan()["held"])
        self.assertEqual(self.plan()["done"], 1)
        self.assertEqual(len(self.asked), 2)          # the plan, and step 1.1 is finished: "go on" is nothing for the planner

    def test_a_red_light_in_the_panel(self):
        self.say(base.WISH, end("1.1", "a.py"), "Shall I go on?")
        self.click("hold", "1.3")
        self.say("yes", end("1.2", "is there"), ("write_file", {"path": "report.md", "content": "x"}), "So far. Say go on.")
        self.assertFalse((self.root / "report.md").exists() or (self.jobs / "report.md").exists())
        self.assertIn("Write report.md", self.plan()["where"])
        self.say("what would it be good for?", "For this and that.")
        self.assertTrue(self.plan()["held"])          # a question of his is no go
        self.click("free", "1.3")
        self.say("go on", ("write_file", {"path": "report.md", "content": "x"}), "Shall I go on?")
        self.assertTrue((self.jobs / "report.md").exists())

    def test_his_own_step_in_a_plan(self):
        self.say(base.WISH, end("1.1", "a.py"), "Shall I go on?")
        self.click("add", what="write a poem")
        self.say("go on", end("1.2", "is there"), ("write_file", {"path": "report.md", "content": "a.py"}), end("1.3", "report.md"), end("2", "roses"), end("0", "all"), "Done.")
        self.assertEqual(self.plan()["done"], self.plan()["total"])

    def test_the_job_goes_on_in_another_chat(self):
        self.say("new project called Songs, " + base.WISH, end("1.1", "only a.py"), "Shall I go on?")
        id_ = projects._chats(self.app.base)["c1"]
        got = project_jobs.jobs(self.app.base, id_)
        self.assertEqual([(j["chat"], j["open"], j["done"]) for j in got], [("c1", True, 1)])
        self.assertIn("only a.py", (self.jobs / "Songs" / "PLAN.md").read_text())
        from web import api_agent
        self.server.script[:], first = [end("1.2", "is there"), "Shall I go on?"], len(self.server.seen)
        for _ in api_agent.run(self.app, self.server.server_port, [{"role": "user", "content": "go on with the project Songs"}], None, "c2"):
            pass
        sent = json.dumps(self.server.seen[first]["messages"])
        self.assertIn("step 1.2", sent)
        self.assertIn("only a.py", sent)
        now = plan_view.shown(self.app.base, "c2")
        self.assertEqual(now["done"], 2)
        self.assertEqual([j["chat"] for j in project_jobs.jobs(self.app.base, id_)], ["c2"])
        self.assertIn("another chat", self.plan()["where"])

    def test_a_workflow_on_a_timer(self):
        from core import appdb
        from web import api_timers
        self.app.get_scan = lambda: {"models": []}
        appdb.open_db(self.app.base)
        flow = self.jobs / "Songs" / "workflows" / "mp3.md"
        flow.parent.mkdir(parents=True)
        flow.write_text("# Songs to mp3")
        projects.find_or_make("Songs", str(self.jobs / "Songs"))
        got = api_timers.post(self.app, {"body": {"add": {"what": "", "workflow": str(flow), "every": "days", "time": "08:00"}}})
        self.assertEqual([w["name"] for w in got["workflows"]], ["mp3"])
        said = {}
        with mock.patch.object(timers, "toast"):
            timers.ring(self.app.base, timers.rows(self.app.base)[0], lambda chat, text: said.update(chat=chat, text=text) or "ok")
        self.assertIn(str(flow), said["text"])
        self.assertIsNotNone(projects._chats(self.app.base).get(said["chat"]))
        self.assertTrue(planner.every_flow(self.app.base))


for _name in [n for n in dir(base.PlannerInTheChat) if n.startswith("test_") and n not in Jobs.__dict__]:
    setattr(Jobs, _name, None)
