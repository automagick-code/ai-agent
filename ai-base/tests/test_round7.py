"""12-16, third run: a new chat was tied to an old job, junk memories with the wrong reach, overwritten memories, no notes or subtasks by itself."""
import json
import unittest
from pathlib import Path
from unittest import mock

from core import closing, fixups, goals, grounded, items, keeping, lessons, memo, projects, promptbuild, sheet
from core.options import Options
from web import api_tools
from agent_memory import db, memory

from . import test_learn, test_memory_m6, test_tools3

JUNK = ["Running test_windows.py: all 5 tests pass (no failures). The window test pops a MessageBox but shell.run returns after run.window seconds, so it does not hang.",
        "Memory #21 updated: delete no longer freezes/approval-waits (ran immediately). Rest of #21 unchanged.",
        "Full user prompt saved to docs/USER_SESSION_PROMPT_SESSION1.md (durable memory #23).",
        "All 4 tasks done; the file was restored and verified."]
OWN = ["delete/undo mechanics: `delete` sends the file to the app trash; `undo op=back` restores tracked files.",
       "To run a single test file, call recipe run_one_test_file (tool make recipe-maker): name + command + a test value."]
GOOD = ["The app reads ai-base/config/memory.db; agent_memory/data/memory.db is an old empty copy.", "Port 8765 stays taken for some seconds after a restart.",
        "Run tests from the ai-base folder: ..\\python3152\\python.exe -m unittest discover -s tests -t . -v", "The user wants short plain answers.",
        "Tests must be run with the embedded Python, it cannot find modules by dotted name."]


class Gates(test_memory_m6.Base):
    def test_real_examples(self):
        for text in JUNK:
            self.assertTrue(keeping.result(text), text)
        for text in OWN:
            self.assertTrue(keeping.own_tools(text), text)
        for text in GOOD:
            self.assertFalse(keeping.result(text) or keeping.own_tools(text), text)

    def test_reach(self):
        job = self.job()
        self.assertIn("this job only", self.save(JUNK[0], job, keep="always"))
        self.assertIn("this project, not for every project", self.save("The build needs Java 21 installed.", job, keep="always"))
        self.save("always quote paths", job, type="lesson", keep="always")
        self.save("The user wants short plain answers.", job, type="preference", keep="always")
        self.assertEqual([r["scope"] for r in self.live()], ["goal", "project", "global", "global"])

    def test_what_nobody_saw(self):
        seen = "[Files in C:\\Users\\Ghost\\ai-agent: created 1] core/undo.py line 158 def switch"
        self.assertEqual(keeping.unseen("switch is in core/undo.py, line 158, under C:/Users/Ghost/ai-agent", seen), [])
        self.assertEqual(keeping.unseen(r"The repo is in C:\Users\you\source\repos\ai-agent-x", seen), ["/users/you/source/repos/ai-agent-x"])
        self.assertEqual(keeping.unseen(r"It is in C:\Users\you\repos\ai-agent", seen), ["/users/you/repos/ai-agent"])
        self.assertEqual(keeping.unseen("ops.py line 357 does it", seen), ["ops.py", "357"])

    def test_a_memory_is_not_overwritten_by_a_narrower_one(self):
        job = self.job()
        self.save("Run tests from the ai-base folder: python.exe -m unittest discover -s tests -t . -v (use -s tasks for the tasks folder). Never use tests.name.", job, type="tool")
        said = items.apply(self.base, {"op": "update", "id": 1, "text": "From ai-base run one test file with discover -p 'test_windows*'."}, job.goal_id)
        self.assertIn("NOT changed", said)
        self.assertIn("Never use tests.name", self.live()[0]["value"])


class Closing(test_memory_m6.Base):
    def finish(self, new=(), old=(), steps=6, seen="", finding="done it", **agent):
        asked = []
        job = self.job(ask=lambda q, s: asked.append(q) or {"old": list(old), "new": list(new)})
        job.opt = Options({"agent": agent})
        job.plan(["one", "two"])
        for n in range(steps):
            job.checkpoint("read_file", {"path": f"f{n}"}, True, f"{seen} {n}")
        return closing.review(job, None, finding), asked

    def new(self, text, **more):
        return dict({"type": "fact", "text": text, "keywords": "", "keep": "project", "sure": "high", "replaces": 0, "clashes": 0}, **more)

    def test_a_small_task_is_not_asked_about(self):
        self.assertEqual(self.finish(steps=2)[1], [])
        self.assertEqual(len(self.finish(steps=6)[1]), 1)

    def test_only_what_was_seen_and_is_more_than_a_result(self):
        said, _ = self.finish([self.new("The parser is in core/ghost.py."), self.new("x")], seen="core/parser.py")
        self.assertIn("names what was not seen in this job: core/ghost.py", said)
        self.assertIn("only says how this job went", self.finish([self.new(JUNK[0])], seen="test_windows.py")[0])
        said, _ = self.finish([self.new("The parser starts in core/parser.py and needs Java.")], seen="core/parser.py")
        self.assertIn("Saved as", said)
        self.assertEqual(len([r for r in self.live() if r["scope"] == "project"]), 1)

    def test_the_users_memories_are_safe(self):
        job = self.job()
        self.save("What this project is: a custom local agent for Windows, the code here is the agent.", job, source="user session prompt 2026-12-14")
        _said, asked = self.finish(old=[{"id": 1, "keep": "drop"}], seen="custom local agent for Windows project code")
        self.assertNotIn("custom local agent", asked[0].split("Similar saved items:")[1])
        self.assertEqual(memory.memory_get(1)["status"], "active")

    def test_replacing_keeps_the_old_one(self):
        self.save("The server listens on port 8765 for the window.", self.job(), source="model")
        said, _ = self.finish([self.new("The server listens on port 9000 for the window since the move.", replaces=1)], seen="port 9000 server window", finding="the server listens on another port")
        self.assertIn("replaces #1", said)
        self.assertEqual((memory.memory_get(1)["value"], memory.memory_get(1)["status"]), ("The server listens on port 8765 for the window.", "superseded"))


class NewChat(test_memory_m6.Base):
    def start(self, chat, message, answer):
        job = goals.open_for(self.base, chat)
        job.request, job.ask, job.on_new_goal = message, lambda q, s: answer, lambda g: goals.remember(self.base, chat, g)
        projects.choose(job, message)
        return job

    def test_a_new_message_is_a_new_job_even_if_it_is_like_an_old_one(self):
        old = self.job("App", "old")
        old.plan(["run the windows tests", "make a junk file"])
        like = {"project": "App", "job": old.goal_id, "sure": True}
        new = self.start("new", "Drop memories #60 and #68. Then make a junk file, delete it, bring it back with undo, then run all the tests.", like)
        self.assertIsNone(new.goal_id)
        self.assertEqual((new.project_id, new.hint), (old.project_id, ""))
        for text in ("continue with the junk file job", "Pick that up again please", "finish the tests"):
            self.assertEqual(self.start("c" + text[:3], text, like).goal_id, old.goal_id, text)

    def test_the_note_lists_what_is_done(self):
        job = self.job()
        job.checkpoint("undo", {}, True, "back")
        self.assertIn("do not check it again", promptbuild.block(job, "go", "", True))
        self.assertNotIn("do not check it again", promptbuild.block(job, "go", "", False))


ANSWER = """**FOUND:**
- undo takes back one step, see core/undo.py line 158
- the settings live in core/ghost_settings.py
PARTS:
- Find out how the trash is cleaned
- Find out who calls switch()
NEXT: read core/trash.py"""


class Stock(test_memory_m6.Base):
    def stocked(self, answer=ANSWER, plan=True, **agent):
        job = self.job()
        job.opt, job.ctx, job.since = Options({"agent": agent}), 100000, 8
        if plan:
            job.plan(["understand undo", "report"])
        job.ask_here = lambda m, s, q: answer
        return job, closing.stock(job, [{"role": "user", "content": "go"}, {"role": "tool", "tool_call_id": "1", "content": "core/undo.py\n158| def switch("}], [])

    def test_notes_and_subtasks_come_by_themselves(self):
        job, said = self.stocked()
        self.assertIn("Noted: undo takes back one step", said)
        self.assertNotIn("ghost_settings", said)                                   # it never saw that
        self.assertEqual([(t["num"], t["status"]) for t in job.rows()], [("1", "created"), ("1.1", "active"), ("1.2", "created"), ("2", "created")])
        self.assertTrue(any("core/undo.py" in x for x in items.branch(job.goal_id)))
        job.finish("cleaned after 30 days")
        job.finish("the Undo link and the undo tool")
        self.assertEqual(next(t["title"] for t in job.rows() if t["status"] == "active"), "understand undo")      # back at the top

    def test_deeper_and_then_no_further(self):
        job, _said = self.stocked(**{"memory.deep": 2})
        job.ask_here = lambda m, s, q: "PARTS:\n- look at a\n- look at b"
        self.assertEqual(closing.stock(job, [], []), "")
        job.opt = Options({})
        self.assertIn("1.1.1. [NOW] look at a", closing.stock(job, [], []))

    def test_without_a_list_it_makes_one_and_empty_answers_do_nothing(self):
        job, _said = self.stocked(plan=False)
        self.assertEqual(len(job.rows()), 2)
        for answer in ("FOUND:\n- nothing\nPARTS:\n- none\nNEXT: go on", "I will read the file now.", ""):
            job, said = self.stocked(answer)
            self.assertEqual((said, len(job.rows())), ("", 2))
        self.assertEqual(len(self.stocked(**{"memory.split": False})[0].rows()), 2)


class CleanUp(test_memory_m6.Base):
    def test_reasons_moves_and_repairs(self):
        job = self.job()
        for n, text in enumerate([JUNK[0], OWN[0], GOOD[0], "The build needs Java 21 installed."]):
            memory.memory_write("project_fact", f"k{n}", text, scope="global", project_id=job.project_id)
        found = lessons.cleanup(self.base, False)
        self.assertEqual(len(found), 4)
        self.assertIn("only says how one job went", found[0])
        self.assertTrue(found[-1].startswith("MOVE"))
        lessons.cleanup(self.base, True)
        self.assertEqual({r["scope"] for r in self.live()}, {"project"})
        self.assertEqual(len(self.live()), 2)
        (self.base / "config" / "memory_fixes.json").write_text(json.dumps([{"id": 1, "restore": True}, {"id": 3, "drop": True, "starts": "The app"}, {"id": 4, "starts": "other", "drop": True},
                                                                              {"id": 4, "text": "The build needs Java 25 installed."}]))
        self.assertEqual(fixups.run(self.base), 3)
        self.assertEqual([r["id"] for r in self.live()], [1, 4])
        self.assertIn("Java 25", memory.memory_get(4)["value"])
        self.assertEqual(fixups.run(self.base), 0)


class Page(test_learn.InAReply):
    def test_try_it(self):
        ask = lambda text: api_tools.try_it(self.app, {"body": {"text": text}})
        self.assertEqual(ask("winget install x")["answer"], "No")
        self.assertEqual(ask("git push")["answer"], "Put on my list")
        self.assertEqual(ask("echo hi")["why"], ["No rule holds it back."])
        self.assertEqual(ask(str(self.root / "data.db"))["ways"]["delete"], "Think twice")
        self.app.settings.update(agent={"important.lock": str(self.root)})                    # a whole folder
        self.assertEqual(ask(str(self.root / "calc.py"))["ways"], {"read": "Yes", "change": "No", "delete": "No"})

    test_a_whole_job = test_nobody_answers = test_the_page = test_a_chat_without_a_project_joins_the_one_it_works_in = None


class Suites(test_tools3.Base):
    def test_the_app_finds_the_commands_itself(self):
        body = "import unittest\n\n\nclass T(unittest.TestCase):\n    def test_a(self):\n        self.assertTrue(True)\n" + "# " + "x" * 200 + "\n"
        self.put("pack/__init__.py", "")
        self.put("pack/tests/__init__.py", "")
        self.put("pack/tests/test_p.py", body)
        self.put("plain/tests/test_q.py", body)
        found = {x["name"]: x for x in sheet.suites(self.root)}
        self.assertEqual(Path(found["pack"]["folder"]), self.root)
        self.assertTrue(found["pack"]["all"].endswith("-s pack/tests -t ."))
        self.assertTrue(found["plain"]["one"].endswith("-s tests -p {file}"))
        for x in found.values():
            self.assertIn("OK", self.do("run_command", command=x["one"].replace("{file}", x["try"]), cwd=x["folder"]))


if __name__ == "__main__":
    unittest.main()
