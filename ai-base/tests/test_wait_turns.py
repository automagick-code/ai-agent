"""Waiting for something, taking turns, moving steps, learning a program, several projects (his go, 12-25 21:54)."""
import unittest
from datetime import datetime
from unittest import mock

from core import appdb, home, learn_program, plan_view, project_also, project_shelf, project_tools, projects, timers, turns, waits
from tests import test_planner as base

end = base.end


class New(base.PlannerInTheChat):
    def setUp(self):
        super().setUp()
        self.jobs = self.root.parent / "jobs"
        self.jobs.mkdir()
        self.enterContext(mock.patch.object(home, "work", lambda base, trial=False: self.jobs))
        appdb.open_db(self.app.base)
        self.went, self.heard = [], []

    def look(self, now=None):
        return waits.look(self.app.base, lambda c, why: self.went.append((c, why)), lambda c, t: self.heard.append(t), now)

    def item(self, number, chat="c1"):
        return next(i for i in plan_view.shown(self.app.base, chat)["items"] if i["number"] == number)

    def wait(self, number, **more):
        from web import api_waits
        return api_waits.post(self.app, {"body": {"chat": "c1", "item": self.item(number)["id"], **more}})["plan"]

    def test_five_failures_give_the_step_another_way_before_he_has_to_come(self):
        """12-26, the plants: the whole job stopped with "paste this to a helper AI", and "go on" was all it needed."""
        (self.jobs / "a.py").write_text("one = 1\n")
        miss = [("edit_file", {"path": "a.py", "old_text": f"nowhere {n}", "new_text": "x"}) for n in range(5)]
        self.assertIn("Stop trying variations", str(self.say(base.WISH, *miss, end("1.1", "a.py"), "Which colour do you want?")))
        self.assertEqual(self.item("1.1")["stands"], "done")
        many = [("edit_file", {"path": "a.py", "old_text": f"nowhere {n}", "new_text": "x"}) for n in range(40)]
        self.assertLess(len(self.say("blue", *many, "Which one?")), 35)       # not for ever

    def test_a_question_reported_as_not_found_goes_to_him_not_to_the_planner(self):
        name, args = end("1.1", "Still blocked, waiting for the user to name a program")
        said = str(self.say(base.WISH, (name, {**args, "found": "no"}), "Which program?"))
        self.assertIn("the user picks here", said)
        self.assertTrue(self.item("1.1")["stands"] in ("open", "waiting"))

    def test_go_on_to_a_question_means_choose_yourself(self):
        self.say(base.WISH, end("1.1", "I am waiting for your answer: which program?"), "I am waiting for your answer: which program?")
        self.assertIn("leaves the choice to you", str(self.say("go on", "Which one?")))

    # ---------- stop here until ----------
    def test_a_step_waits_for_a_file(self):
        self.say(base.WISH, end("1.1", "a.py"), "Shall I go on?")
        plan = self.wait("1.2", kind="file", file=str(self.jobs / "ready.txt"))
        self.assertIn("this file is there", plan["where"])
        self.look()
        self.assertEqual(self.went, [])
        (self.jobs / "ready.txt").write_text("x")
        self.look()                                   # it may still be written: the second look at the same size counts
        self.assertEqual(self.went, [])
        self.look()
        self.assertEqual(self.went[0][0], "c1")
        self.assertEqual(waits.rows(self.app.base), [])
        self.assertFalse(self.plan()["held"])

    def test_a_later_step_only_turns_green(self):
        self.say(base.WISH, end("1.1", "a.py"), "Shall I go on?")
        self.wait("1.3", kind="command", command="exit 0")
        self.assertTrue(self.item("1.3")["hold"])
        self.look()
        self.assertEqual(self.went, [])
        self.assertFalse(self.item("1.3")["hold"])

    def test_commands_and_times(self):
        self.assertEqual(waits.command(self.app.base, "echo hi", "")[0], True)
        self.assertFalse(waits.command(self.app.base, "exit 3", "")[0])
        now = datetime(2027, 1, 1, 12, 0)
        e = waits.add(self.app.base, "x", 1, {"kind": "time", "time": "09:30"}, now=now)
        self.assertEqual(datetime.fromtimestamp(e["when"]), datetime(2027, 1, 2, 9, 30))
        for bad in ({"kind": "time"}, {"kind": "time", "date": "2020-01-01"}, {"kind": "file"}, {"kind": "x"}, {"kind": "step", "of": "nobody", "step": 1}):
            self.assertRaises(ValueError, waits.add, self.app.base, "x", 1, bad)

    def test_it_waits_for_a_step_of_another_chat(self):
        self.say(base.WISH, end("1.1", "a.py"), "Shall I go on?")
        other = plan_view.load(plan_view.place(self.app.base, "c1"))
        other["items"][1].update(stands="open")
        plan_view.save(plan_view.place(self.app.base, "c9"), other)
        self.assertIn("c9", [t["chat"] for t in waits.targets(self.app.base)])
        self.wait("1.2", kind="step", of="c9", step=other["items"][1]["id"])
        self.look()
        other["items"][1].update(stands="not done")
        plan_view.save(plan_view.place(self.app.base, "c9"), other)
        self.look(), self.look()
        self.assertEqual(len(self.heard), 1)          # told once that it would wait forever
        other["items"][1].update(stands="done")
        plan_view.save(plan_view.place(self.app.base, "c9"), other)
        self.look()
        self.assertEqual(len(self.went), 1)

    def test_he_lets_it_go_before(self):
        self.say(base.WISH, end("1.1", "a.py"), "Shall I go on?")
        self.wait("1.2", kind="command", command="exit 1")
        self.say("go on", end("1.2", "is there"), "Shall I go on?")
        self.look()
        self.assertEqual((self.went, waits.rows(self.app.base)), ([], []))

    def test_the_model_waits_by_itself(self):
        self.agent["keep.trial"] = False
        self.agent["do.commands"] = "yes"
        self.say("start it when the file is there", ("timer", {"op": "wait", "file": str(self.jobs / "f.txt")}), ("list_folder", {"path": "."}), "It waits for f.txt.")
        self.assertIn("WAITING until", self.tools(self.sent[-1])[0])
        self.assertIn("RED", self.tools(self.sent[-1])[1])
        self.look()
        self.assertEqual(self.went, [])
        (self.jobs / "f.txt").write_text("x")
        self.look(), self.look()
        self.assertEqual(self.went[0][0], "c1")

    def test_the_app_goes_on_without_a_page(self):
        import threading
        from web import api_timers, api_waits
        self.say(base.WISH, end("1.1", "a.py"), "Shall I go on?")
        self.server.script[:] = [end("1.2", "is there"), "Shall I go on?"]
        api_waits._seen[0] = 0
        self.app.server.status = lambda: {"port": self.server.server_port, "ctx": self.ctx, "state": "ready"}
        with mock.patch.object(api_timers, "_ready", lambda app: lambda: None):
            api_waits.go(self.app, "c1", "it is so")
            for t in threading.enumerate():
                if t is not threading.current_thread() and "work" in t.name:
                    t.join(20)
        self.assertEqual(self.item("1.2")["stands"], "done")

    # ---------- skip and move ----------
    def test_skip_to_a_step(self):
        self.say(base.WISH, end("1.1", "a.py"), "Shall I go on?")
        self.assertEqual([i["stands"] for i in self.click("skip", "1.3")["items"]], ["open", "done", "not needed", "waiting"])
        self.say("go on", ("write_file", {"path": "report.md", "content": "x"}), end("1.3", "report.md"), end("0", "all"), "Done.")
        self.assertEqual([i["stands"] for i in self.plan()["items"]][1:], ["done", "not needed", "done"])

    def move(self, number, to, where):
        return plan_view.send_fix(self.app.base, "c1", "move", self.item(number)["id"], "", self.item(to)["id"], where)

    def test_dragging(self):
        self.say(base.WISH, end("1.1", "a.py"), "Shall I go on?")
        self.assertRaises(ValueError, self.move, "1.2", "1.2", "under")
        self.click("add", what="write a poem")
        self.assertEqual([i["what"][:5] for i in self.move("2", "1.3", "before")["items"]][3], "write")
        self.say("go on", ("list_folder", {"path": "."}), "Shall I go on?")
        self.assertEqual([(i["number"], i["what"][:7]) for i in self.plan()["items"]][3:], [("1.3", "write a"), ("1.4", "Write r")])
        self.move("1.4", "1.3", "under")
        self.say("go on", end("1.2", "is there"), "Shall I go on?")
        self.assertEqual(self.plan()["items"][-1]["number"], "1.3.1")
        self.say("go on", ("write_file", {"path": "report.md", "content": "x"}), end("1.3.1", "report.md"), end("1.3", "roses"), end("0", "all"), "Done.")
        self.assertEqual(self.plan()["done"], self.plan()["total"])

    def test_he_rewrites_a_step(self):
        self.say(base.WISH, end("1.1", "a.py"), "Shall I go on?")
        send = lambda number, **more: plan_view.send_fix(self.app.base, "c1", "edit", self.item(number)["id"], more.pop("what"), more=more)
        self.assertRaises(ValueError, send, "1.1", what="x")
        self.assertRaises(ValueError, send, "1.3", what=" ")
        now = send("1.3", what="Write poem.md with four lines", done="poem.md is there", kind="write")["items"][3]
        self.assertEqual((now["text"], now["done_when"], now["kind"], now["pending"]), ("Write poem.md with four lines.", "poem.md is there", "write", "you changed it"))
        self.click("hold", "1.3")                     # a second click on the changed one still finds it
        self.say("go on", end("1.2", "is there"), "So far. Say go on.")
        self.assertIn("poem.md with four lines", self.item("1.3")["what"])
        self.assertTrue(self.item("1.3")["hold"])
        self.say("go on", ("write_file", {"path": "poem.md", "content": "a"}), end("1.3", "poem.md"), end("0", "all"), "Done.")
        self.assertEqual(self.plan()["done"], self.plan()["total"])

    def test_it_refuses_a_step(self):
        no = "I did what you wanted. Writing report.md was never part of your request, so I stop here."
        self.answers["The worker stops at step 1.3"] = base.nothing(changes=[{"do": "drop", "at": "1.3", "why": "not asked for", "cards": [], "goal": ""}])
        self.say(base.WISH, end("1.1", "a.py"), end("1.2", "there"), no, end("0", "all"), "Done.")
        self.assertEqual(self.item("1.3")["stands"], "not needed")
        self.assertEqual(self.plan()["where"], "The whole job is finished.")

    def test_it_refuses_and_the_plan_stands(self):
        no = "Writing report.md was never part of your request, so I stop here."
        self.say(base.WISH, end("1.1", "a.py"), end("1.2", "there"), no)
        self.assertTrue(self.plan()["held"])          # he decides, and it was not pushed again
        self.assertEqual(len(self.sent), 3)

    def test_the_step_it_is_at_is_moved(self):
        self.say(base.WISH, end("1.1", "a.py"), "Shall I go on?")
        self.assertEqual(self.item("1.2")["now"], True)
        self.move("1.2", "1.3", "after")
        self.say("go on", ("list_folder", {"path": "."}), end("1.3", "is there"), ("write_file", {"path": "report.md", "content": "x"}), end("1.2", "report"), "Shall I go on?")
        self.assertEqual([i["stands"] for i in self.plan()["items"]][1:], ["done"] * 3)

    # ---------- turns ----------
    def test_one_after_the_other(self):
        first = turns.take("a", "first job", lambda: iter([{"type": "content", "text": "1"}, {"type": "approve", "id": "x"}, {"type": "ping"}, {"type": "content", "text": "2"}]))
        second = turns.take("b", "second job", lambda: iter([{"type": "content", "text": "3"}]))
        self.assertEqual(next(first)["text"], "1")
        self.assertIn("first job", next(second)["text"])
        self.assertEqual(next(first)["type"], "approve")      # he is asked: the other one has the model meanwhile
        self.assertEqual(next(second)["text"], "3")
        self.assertEqual(next(first)["type"], "ping")
        self.assertIn("second job", next(first)["text"])
        self.assertEqual(list(second), [])
        self.assertEqual([e["text"] for e in first], ["2"])
        self.assertEqual(turns.line(), [])

    # ---------- timers without the model ----------
    def test_a_check(self):
        with mock.patch.object(timers, "toast"):
            e = timers.add(self.app.base, {"do": "check", "command": f"cat {self.jobs / 'x.txt'}", "tell": "works", "then": "say hi", "every": "hours"})
            asked = []
            for text in (None, "one", "one"):
                if text:
                    (self.jobs / "x.txt").write_text(text)
                timers.ring(self.app.base, timers.rows(self.app.base)[0], lambda c, t: asked.append(t) or "hi")
            self.assertEqual(len(timers.news(self.app.base)), 1)      # it failed, then it worked, and still works
            self.assertIn("one", asked[0])
        self.assertIn("Check", timers.line(e))
        self.assertRaises(ValueError, timers.add, self.app.base, {"do": "check", "every": "hours"})

    def test_go_on_is_for_the_window_that_has_the_chat(self):
        with mock.patch.object(timers, "toast"):
            timers.tell(self.app.base, "c1", "it is so", "x", go="go on")
        self.assertEqual(timers.news(self.app.base, (), ["c2"]), [])
        self.assertEqual([n.get("go") for n in timers.news(self.app.base, (), ["c1"])], ["go on"])
        self.assertEqual([n.get("go") for n in timers.news(self.app.base, (), ["c1"])], [None])      # once

    # ---------- learn a program ----------
    def test_learn(self):
        for text, want in (("learn Ghidra", "Ghidra"), ("please learn how to use ffmpeg from the web", "ffmpeg"), ("learn the program Paint.NET and use it", "Paint.NET"), ("learn to use Resource Hacker", "Resource Hacker"),
                           ("learn what this does", ""), ("I learned a lot", ""), ("learn from my mistakes", ""), ("learn more about cats", "")):
            self.assertEqual(learn_program.asked(text), want, text)
        self.agent["keep.trial"] = False
        self.say("learn ffmpeg", end("1", "C:/t/ffmpeg.exe 8.0"), "Shall I go on?")
        self.assertEqual(self.plan()["total"], 6)
        manual = self.jobs / "_manuals" / "ffmpeg.md"
        self.assertIn(str(manual), self.plan()["items"][4]["what"])
        manual.write_text("# ffmpeg: converts sound and film\nCommands: ffmpeg.exe, ffprobe\n")
        self.assertEqual(learn_program.of(self.app.base, False, "ffprobe.exe")["path"], str(manual))
        self.assertTrue(learn_program.found_out(self.app.base, False, "ffmpeg", "-b:a and not -ab"))
        self.assertFalse(learn_program.found_out(self.app.base, False, "ffmpeg", "-b:a and not -ab"))
        self.assertIn("converts sound", learn_program.note(self.app.base, False))

    # ---------- projects ----------
    def two(self):
        out = []
        for name in ("One", "Two"):
            top = self.jobs / name
            (top / "workflows").mkdir(parents=True)
            (top / "workflows" / "go.md").write_text(f"# The way of {name}")
            (top / "docs").mkdir()
            (top / "docs" / "a.md").write_text(f"# About {name}")
            out.append(projects.find_or_make(name, str(top)))
        return out

    def test_a_project_knows_what_it_has_and_uses_others(self):
        one, two = self.two()
        for n in range(30):
            (self.jobs / "One" / "docs" / f"x{n}.py").write_text("x")
        self.agent["keep.trial"] = False
        projects.OfChat(self.app.base, "c1", None)._keep(one)
        self.say("also use project Two, what is there?", "This and that.")
        system = self.sent[0][0]["content"]
        for part in ("workflows/go.md: The way of One", "docs/a.md: About One", "30 files", "workflows/go.md: The way of Two", str(self.jobs / "Two")):
            self.assertIn(part, system)
        self.assertEqual(project_also.of(self.app.base, "c1"), [two])
        projects.OfChat(self.app.base, "c2", None)._keep(one)      # another chat of the project has it too
        three = projects.find_or_make("Three")
        projects.OfChat(self.app.base, "c3", None)._keep(two)
        project_also.put(self.app.base, "c3", [three, one])        # what it needs needs something itself; round in a circle does no harm
        self.assertEqual(project_also.of(self.app.base, "c2"), [two, three])

    def test_keep_a_test_project_for_real(self):
        real, test = self.jobs, self.root.parent / "test"
        (test / "Ghidra" / "docs").mkdir(parents=True)
        (test / "Ghidra" / "docs" / "a.md").write_text("# A")
        (test / "_manuals").mkdir()
        (test / "_manuals" / "ghidra.md").write_text("# Ghidra")
        id_ = projects.find_or_make("Ghidra", str(test / "Ghidra"))
        with mock.patch.object(home, "work", lambda base, trial=False: test if trial else real):
            self.assertIn("is real now", project_also.for_real(self.app.base, id_))
            self.assertRaises(ValueError, project_also.for_real, self.app.base, id_)
        self.assertTrue((real / "Ghidra" / "docs" / "a.md").is_file() and (real / "_manuals" / "ghidra.md").is_file())
        self.assertEqual(projects.get(id_)["root_path"], str(real / "Ghidra"))

    def test_a_tool_only_in_one_project(self):
        one, two = self.two()
        self.agent.update({"keep.trial": False, "tool.web_search": "off"})
        project_tools.put(self.app.base, one, "web_search", "on")
        project_tools.put(self.app.base, one, "note", "off")
        self.assertRaises(ValueError, project_tools.put, self.app.base, one, "note", "maybe")
        for chat, there in (("c1", True), ("c2", False)):
            projects.OfChat(self.app.base, chat, None)._keep(one if there else two)
            first = len(self.server.seen)
            self.server.script[:] = ["Hello."]
            from web import api_agent
            list(api_agent.run(self.app, self.server.server_port, [{"role": "user", "content": "hi"}], None, chat))
            names = [t["function"]["name"] for t in self.server.seen[first]["tools"]]
            self.assertEqual(("web_search" in names, "note" in names), (there, not there))

    def test_merge(self):
        one, two = self.two()
        projects.OfChat(self.app.base, "c5", None)._keep(two)
        said = project_also.merge(self.app.base, two, one)
        top = self.jobs / "One"
        self.assertIn("1 files, 1 workflows, 1 chats", said)
        self.assertEqual((top / "workflows" / "go-2.md").read_text(), "# The way of Two")
        self.assertTrue((top / "Two" / "docs" / "a.md").is_file() and (self.jobs / "Two" / "docs" / "a.md").is_file())
        self.assertEqual([p["name"] for p in projects.listing()], ["One"])
        self.assertEqual(projects._chats(self.app.base)["c5"], one)
        self.assertEqual(len([r for r in project_shelf.rows(top) if r["kind"] == "workflow"]), 2)


for _name in [n for n in dir(base.PlannerInTheChat) if n.startswith("test_") and n not in New.__dict__]:
    setattr(New, _name, None)

if __name__ == "__main__":
    unittest.main()
