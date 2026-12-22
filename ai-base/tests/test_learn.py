"""T2-T4: cards and versions, recipes, the learning loop, the project sheet, and all of it inside a reply."""
import json
import os
import unittest
from unittest import mock

from core import agent_loop, cards, important, items, learn, memo, projects, recipes, runner, sheet, shell, toolbox, transcript, undo, usage, longtask
from core.app import App
from core.options import Options
from web import api_agent, api_tools

from . import test_tools3

EMPTY = {"same_aim": True, "difference": "", "where": "only_now", "keep": "nothing", "text": "", "keywords": "", "name": "", "value": "", "find": "", "put": "",
         "keep_first": "", "keep_last": ""}


class Base(test_tools3.Base):
    def ask(self, question, shape):
        self.asked = getattr(self, "asked", []) + [question]
        return dict(EMPTY, **self.answer)

    def call(self, tool, /, **args):
        """Like the loop: run, label, learn."""
        try:
            result, ok = self.desk.execute(tool, args), True
        except ValueError as exc:
            result, ok = f"ERROR: {exc}", False
        return ok, self.desk.label(tool, args, ok, result), self.desk.after(tool, args, ok, result, not ok)


@unittest.skipIf(os.name == "nt", "these commands are written for Linux; see tests/test_windows.py")
class Cards(Base):
    answer = {}

    def test_a_fix_changes_the_command_and_keeps_lines(self):
        one = {"find": "| head -{n}", "put": "", "keep_first": "{n}"}
        command, used, keep = cards.fix("seq 100 | head -5", [one])
        self.assertEqual((command, len(used), keep), ("seq 100", 1, {"first": 5}))
        self.assertEqual(cards.fix("seq 100 | heads", [one])[1], [])
        cards.add("run_command", "fix", one, "no head here")
        ok, said, _ = self.call("run_command", command="seq 100 | head -5")
        self.assertIn("5\n[first 5 of 100 lines]", said)
        self.assertIn("Automatic fix used", said)

    def test_a_fix_that_would_change_good_commands_is_refused(self):
        self.call("run_command", command="echo a; echo b")
        with self.assertRaises(ValueError) as seen:
            cards.add("run_command", "fix", {"find": "; echo", "put": "&& echo"}, "x")
        self.assertIn("a command that worked", str(seen.exception))
        with self.assertRaises(ValueError):
            cards.add("run_command", "fix", {"find": "zzz", "put": "y"}, "x", failed=["abc"])

    def test_versions_and_back(self):
        cards.add("run_command", "rule", "Never use ls here.", "")
        cards.add("run_command", "rule", "Quote every path.", "")
        self.assertIn("already says", cards.add("run_command", "rule", "Quote every path.", ""))
        row = cards.find("run_command")[0]
        self.assertEqual((row["version"], len(row["card"]["rules"])), (2, 2))
        cards.back(row["id"])
        self.assertEqual(cards.find("run_command")[0]["card"]["rules"], ["Never use ls here."])
        cards.add("run_command", "rule", "Something else entirely.", "")
        self.assertEqual(cards.find("run_command")[0]["version"], 3)          # numbers are never used twice
        cards.back(row["id"], 1)
        cards.back(row["id"])
        self.assertEqual(cards.find("run_command"), [])

    def test_on_trial_then_kept_or_taken_back(self):
        opt = Options({"agent": {"learn.good": 2, "learn.bad": 2}})
        cards.add("run_command", "rule", "A good rule to have.", "")
        for _ in range(2):
            cards.note_call("run_command", {}, True, "", None, "c", opt)
        self.assertEqual(cards.find("run_command")[0]["status"], "kept")
        cards.add("run_command", "rule", "A bad rule that breaks things.", "")
        said = []
        for _ in range(3):
            said += cards.note_call("run_command", {}, False, "boom", None, "c", opt)
        self.assertIn("took it back", said[0])
        self.assertEqual(cards.find("run_command")[0]["card"]["rules"], ["A good rule to have."])

    def test_the_tool_list_carries_the_rules(self):
        cards.add("run_command", "rule", "Quote every path.", "", 5)
        spec = [{"type": "function", "function": {"name": "run_command", "description": "Run."}}]
        self.assertIn("Quote every path", cards.describe(spec, 5, Options({}))[0]["function"]["description"])
        self.assertEqual(cards.describe(spec, 6, Options({})), spec)

    def test_settings_and_limits(self):
        cards.add("run_command", "setting", {"name": "GREETING", "value": "hi"}, "")
        self.assertIn("hi there", self.call("run_command", command="echo $GREETING there")[1])
        self.assertIn("bye there", self.call("run_command", command="echo $GREETING there", env={"GREETING": "bye"})[1])
        cards.add("memory", "limit", {"name": "text", "value": 10}, "")
        with self.assertRaises(ValueError) as seen:
            cards.check_limits("memory", {"text": "x" * 20}, None)
        self.assertIn("at most 10", str(seen.exception))


@unittest.skipIf(os.name == "nt", "these commands are written for Linux; see tests/test_windows.py")
class Recipes(Base):
    answer = {}

    def test_make_needs_to_work_once(self):
        ok, said, _ = self.call("tool", op="make", name="Say It", about="Says a word.", command="echo said {word}", test={"word": "x"})
        self.assertTrue(ok, said)
        self.assertIn("said x", said)
        self.assertIn("said hello", self.call("tool", op="use", name="say_it", inputs={"word": "hello"})[1])
        self.assertIn("Missing in inputs: word", self.call("tool", op="use", name="say_it")[1])
        self.assertIn("may not hold", self.call("tool", op="use", name="say_it", inputs={"word": "a; rm -rf x"})[1])
        ok, said, _ = self.call("tool", op="make", name="broken", about="Fails.", command="exit 3")
        self.assertFalse(ok)
        self.assertIn("Not saved", said)
        self.assertIn("say_it", self.call("tool", op="find", text="says word")[1])
        self.assertIn("version 1", self.call("tool", op="look", name="say_it")[1])

    def test_a_recipe_follows_the_same_rules(self):
        cards.save("pusher", "recipe", {"about": "x", "command": "git push"}, "made", "")
        with self.assertRaises(test_tools3.NotRun):
            self.desk.gate("tool", {"op": "use", "name": "pusher"})

    def test_scripts(self):
        code = "import argparse\np = argparse.ArgumentParser()\np.add_argument('--name')\nprint('hello ' + p.parse_args().name)\n"
        ok, said, _ = self.call("tool", op="make", name="greet", about="Greets.", code=code, inputs={"name": "who"})
        self.assertTrue(ok, said)
        self.assertIn("hello Ann Lee", self.call("tool", op="use", name="greet", inputs={"name": "Ann Lee"})[1])
        self.assertIn("not valid Python", self.call("tool", op="make", name="bad", about="Bad.", code="def (")[1])
        self.assertFalse(self.call("tool", op="make", name="read_file", about="x", command="echo")[0])

    def test_switched_off(self):
        self.new(**{"learn.recipe": "no"})
        self.assertIn("switched off", self.call("tool", op="make", name="abc", about="x", command="echo 1")[1])


@unittest.skipIf(os.name == "nt", "these commands are written for Linux; see tests/test_windows.py")
class Loop(Base):
    def test_failed_then_worked_asks_once_and_keeps_a_fix(self):
        self.answer = {"keep": "fix", "where": "this_tool_everywhere", "difference": "headd is not a program here", "find": "| headd -{n}", "keep_first": "{n}"}
        self.assertFalse(self.call("run_command", command="seq 50 | headd -3; exit 1")[0])
        ok, _said, learned = self.call("run_command", command="seq 50")
        self.assertIn("automatic fix", learned)
        self.assertEqual(len(self.asked), 1)
        self.assertIn("headd", self.asked[0])
        ok, said, _ = self.call("run_command", command="seq 50 | headd -3")
        self.assertTrue(ok)
        self.assertIn("[first 3 of 50 lines]", said)

    def test_something_unrelated_does_not_ask(self):
        self.answer = {}
        self.call("run_command", command="nonsense_program --version")
        self.call("run_command", command="echo hello")
        self.assertFalse(hasattr(self, "asked"))

    def test_the_same_python_and_folder_is_not_the_same_aim(self):
        where = r"C:\\Users\\Me\\app"
        one = {"command": r"..\\py\\python.exe -m unittest tests.test_windows -v", "cwd": where, "seconds": 120}
        self.assertFalse(learn.alike(one, {"command": r"..\\py\\python.exe tasks\\shell_trial.py", "cwd": where, "seconds": 120}))
        self.assertTrue(learn.alike(one, {"command": r"..\\py\\python.exe -m unittest discover -s tests -p test_windows.py", "cwd": where}))

    def test_a_job_thing_becomes_a_memory_not_a_rule(self):
        self.answer = {"keep": "checklist", "where": "this_kind_of_job", "text": "Program does not start: look at the folder, then PATH, then the version.", "keywords": "start run"}
        self.call("run_command", command="badprog build project")
        learned = self.call("run_command", command="echo build project")[2]
        self.assertIn("kind of job", learned)
        self.assertEqual(cards.find("run_command"), [])
        memo.open_db(self.base)
        with memo.db.conn() as c:
            self.assertEqual(c.execute("SELECT kind, scope FROM memories WHERE value LIKE 'Program does not start%'").fetchone()[:], ("lesson", "global"))

    def test_a_recipe_must_be_the_command_that_worked(self):
        self.answer = {"keep": "recipe", "where": "this_project", "name": "run_it", "text": "Runs it.", "value": "echo run {what}"}
        self.call("run_command", command="ecko run tests")
        self.assertIn("run_it", self.call("run_command", command="echo run tests")[2])
        self.assertIn("run more", self.call("tool", op="use", name="run_it", inputs={"what": "more"})[1])
        self.assertFalse(learn._came_from("rm -rf /", "echo run tests"))

    def test_a_fix_that_does_not_fit_becomes_a_rule(self):
        self.answer = {"keep": "fix", "where": "this_tool_everywhere", "difference": "The program is called echo.", "text": "Use echo, there is no ecko.", "find": "something else", "put": "x"}
        self.call("run_command", command="ecko run tests")
        self.assertIn("rule: Use echo", self.call("run_command", command="echo run tests")[2])

    def test_later_goes_on_the_users_list(self):
        self.new(**{"learn.rule": "later"})
        self.answer = {"keep": "rule", "where": "this_tool_everywhere", "text": "Use echo, there is no ecko."}
        self.call("run_command", command="ecko run tests")
        self.assertIn("number 1", self.call("run_command", command="echo run tests")[2])
        self.assertEqual(cards.find("run_command"), [])

    def test_off_or_broken_never_hurts(self):
        self.new(**{"learn.on": False})
        self.call("run_command", command="ecko run tests")
        self.assertEqual(self.call("run_command", command="echo run tests")[2], "")
        self.new()
        self.desk.learner.ask = mock.Mock(side_effect=OSError("no model"))
        self.call("run_command", command="ecko run tests")
        self.assertIn("question failed", self.call("run_command", command="echo run tests")[2])


SHEET = {"what": "A small calculator.", "starts": "calc.py", "parts": ["calc.py: adds"], "run": "", "test_folder": "", "test": "python -m unittest discover -s tests",
         "important": [{"path": "calc.py", "why": "does the work"}, {"path": "gone.py", "why": "x"}], "careful": ["Keep it small."], "questions": []}


@unittest.skipIf(os.name == "nt", "these commands are written for Linux; see tests/test_windows.py")
class Sheet(Base):
    def setUp(self):
        super().setUp()
        self.put("calc.py", "def add(a, b):\n    return a + b\n")
        self.put("tests/test_calc.py", "import unittest\nclass T(unittest.TestCase):\n    def test_a(self):\n        pass\n")
        self.put("README.md", "# Calc")
        memo.open_db(self.base)
        self.project = projects.get(projects.find_or_make("calc", str(self.root)))

    def make(self, run=None, **agent):
        def ask(question, shape):
            self.question = question
            return json.loads(json.dumps(SHEET))
        return sheet.make(self.base, self.project, ask, Options({"agent": agent}), 8000, run)

    def test_made_tried_and_used(self):
        def run(command, folder):
            return True, shell.run(command, folder)
        made = self.make(run)
        for part in ("# Calc", "calc.py", "Tests were found"):
            self.assertIn(part, self.question)
        self.assertIn("discover -s tests (works)", made["text"])   # 12-21: plain unittest or the unittest_here runner
        self.assertNotIn("gone.py", made["text"])
        self.assertEqual(cards.find("tests_work", self.project["id"])[0]["kind"], "recipe")
        self.assertIn("A small calculator", sheet.note(self.base, self.project["id"], Options({})))
        self.assertEqual(sheet.note(self.base, self.project["id"], Options({"agent": {"sheet.make": "off"}})), "")
        self.assertEqual(sheet.important(self.base), {self.root / "calc.py": "does the work"})
        self.assertIn("does the work", self.access.why_important(self.root / "calc.py"))
        self.assertEqual(sheet.stale(made), "")
        (self.root / "calc.py").unlink()
        self.assertIn("calc.py", sheet.stale(made))

    def test_size_limit(self):
        self.assertIn("size limit", sheet.shorten("a b c\nd e f\ng h i", 5))

    def test_a_memory_the_sheet_already_says_is_not_sent_twice(self):
        from core import recall
        made = self.make()
        items.apply(self.base, {"op": "add", "type": "fact", "text": "Keep it small.", "keep": "always"}, None, items.keep_both)
        items.apply(self.base, {"op": "add", "type": "fact", "text": "Keep the calculator tests green always.", "keep": "always"}, None, items.keep_both)
        found = [r["value"] for r in recall.search(memo.open_db(self.base), "keep small calculator", skip=made["text"])]
        self.assertEqual(found, ["Keep the calculator tests green always."])


@unittest.skipIf(os.name == "nt", "these commands are written for Linux; see tests/test_windows.py")
class InAReply(unittest.TestCase):
    """The real loop and the real app, only the model is played."""

    def setUp(self):
        import tempfile
        from pathlib import Path
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        top = Path(self.tmp.name).resolve()
        self.base, self.root = top / "app", top / "calc"
        self.base.mkdir()
        (self.root / "tests").mkdir(parents=True)
        (self.root / "calc.py").write_text("x = 1\n")
        (self.root / "data.db").write_text("d" * 100)
        self.app = App(self.base)
        self.app.settings.update(folders=[str(self.root)], long_task=True, check_edits=False, agent={"plan.on": False})
        important.forget()
        runner._ran.clear()

    def reply(self, steps, message, chat="c", before=(), answers=None):
        sent, asked = [], []

        def turn(port, body, calls):
            sent.append(json.loads(json.dumps(body)))
            step = steps[len(sent) - 1] if len(sent) <= len(steps) else None
            if step:
                calls[0] = {"id": f"{chat}{len(before)}{len(sent)}", "name": step[0], "arguments": json.dumps(step[1])}
            else:
                yield {"type": "content", "text": "I am done."}

        def ask(question, shape):
            asked.append(question)
            if "project" in shape["properties"] and "job" in shape["properties"]:
                return {"project": "calc", "job": 0, "sure": True}
            if "what" in shape["properties"]:
                return json.loads(json.dumps(SHEET))
            return dict(EMPTY, **(answers or {}))

        with mock.patch.object(agent_loop, "_turn", turn), mock.patch.object(usage, "context_size", lambda p: 100000), \
                mock.patch.object(api_agent.closing, "asker", lambda port: ask):
            events = list(api_agent.run(self.app, 1, [*before, {"role": "user", "content": message}], None, chat))
        json.dumps(events)                  # what the page gets must be sendable
        return sent, events, asked

    def test_a_whole_job(self):
        projects.memo.open_db(self.base)
        projects.find_or_make("calc", str(self.root))
        job = "Please look at calc.py in this project and clean up whatever is not needed there any more."
        sent, events, asked = self.reply([
            ("run_command", {"command": "rm data.db"}),                                                 # important: think twice
            ("run_command", {"command": "rm data.db", "why": "It is an empty test file."}),
            ("run_command", {"command": "git push"}),                                                   # on the list
            ("run_command", {"command": "ecko hello calc"}), ("run_command", {"command": "echo hello calc"})],
            job, answers={"keep": "rule", "where": "this_tool_everywhere", "text": "Use echo, there is no ecko."})
        self.assertIn("A small calculator", sent[0]["messages"][0]["content"])                 # the sheet is there from the first call on
        said = [m["content"] for m in sent[-1]["messages"] if m["role"] == "tool"]
        self.assertIn("call 1: NOT RUN]", said[0])
        self.assertIn("call 2: WORKED]", said[1])
        self.assertIn("deleted 1 (data.db)", said[1])
        self.assertIn("call 3: NOT RUN]\nSend out", said[2])
        self.assertIn("call 4: FAILED]", said[3])
        self.assertIn("Learned: run_command, version 1", said[4])
        self.assertEqual([e for e in events if e["type"] == "approve"], [])
        self.assertTrue([e for e in events if e["type"] == "tool" and e["name"] == "learning"])
        self.assertNotIn("fix: run_command", json.dumps(sent[-1]["messages"]))                # held back is not a fault
        changed = [e for e in events if e["type"] == "changed"][-1]
        # the next message: what the user allowed is told, and the tool list has not moved
        req = {"body": {"id": 1, "ok": False}}
        api_tools.held_post(self.app, req)
        before = [{"role": "user", "content": job}, {"role": "assistant", "content": "I am done."}]
        sent2, _events, _asked = self.reply([], "go on", before=before)
        self.assertEqual(json.dumps(sent2[0]["tools"]), json.dumps(sent[0]["tools"]))
        self.assertIn("The user said no", json.dumps(sent2[0]["messages"]))
        self.assertEqual(sent2[0]["messages"][0], sent[0]["messages"][0])
        # a new chat knows the rule
        sent3, _events, _asked = self.reply([], job, chat="d")
        self.assertIn("there is no ecko", json.dumps(sent3[0]["tools"]))
        api_agent.undo_post(self.app, {"body": {"chat": "c", "id": changed["id"]}})
        self.assertEqual((self.root / "data.db").read_text(), "d" * 100)

    def test_a_chat_without_a_project_joins_the_one_it_works_in(self):
        projects.memo.open_db(self.base)
        number = projects.find_or_make("calc", str(self.root))
        items.apply(self.base, {"op": "add", "type": "tool", "tool": "x", "text": "Run the calc tests with discover.", "keep": "project"}, None, items.keep_both)
        with mock.patch.object(projects, "choose", lambda job, message: None):
            sent, _events, _asked = self.reply([("read_file", {"path": "calc.py"})], "hello there, show me the tests of it")
        self.assertIn("now belongs to project calc", json.dumps(sent[1]["messages"]))
        self.assertEqual(api_agent.goals.open_for(self.base, "c").project_id, number)

    def test_nobody_answers(self):
        self.app.settings.update(agent={"plan.on": False, "do.commands": "ask", "answers.wait": 5, "sheet.make": "off"})
        with mock.patch.object(agent_loop.approvals.threading.Event, "wait", lambda self, t=None: False):
            sent, events = self.reply_ask()
        self.assertIn("on their list now (number 1)", json.dumps(sent[-1]["messages"]))

    def reply_ask(self):
        self.app.settings.update(long_task=False)
        from core import live
        with mock.patch.object(live, "call", lambda label, fn, *a: _now(fn, *a)):
            sent, events, _ = self.reply([("run_command", {"command": "echo hi"})], "run it")
        return sent, events

    def test_the_page(self):
        data = api_tools.page(self.app, {"query": {}, "body": {}})
        json.dumps(data)
        names = {t["name"] for t in data["tools"]}
        self.assertLessEqual({"run_command", "undo", "program", "tool", "find_files", "memory"}, names)
        data = api_tools.save(self.app, {"body": {"set": {"do.install": "yes", "run.seconds": 60, "tool.web_fetch": "off"}}})
        self.assertEqual(next(a for a in data["acts"] if a["id"] == "do.install")["value"], "yes")
        self.assertEqual(self.app.settings.load()["agent"], {"plan.on": False, "do.install": "yes", "run.seconds": 60, "tool.web_fetch": "off"})
        self.assertIn("version 1", api_tools.card_add(self.app, {"body": {"op": "change", "name": "run_command", "what": "rule", "text": "Quote every path."}})["said"])
        card = cards.find("run_command")[0]
        self.assertEqual(api_tools.card_get(self.app, {"query": {"id": str(card["id"])}})["versions"][0]["who"], "user")
        self.assertEqual(api_tools.trash_get(self.app, {})["rows"], [])
        self.assertIsInstance(api_tools.sheets(self.app, {})["projects"], list)


def _now(fn, *args):
    return fn(*args)
    yield


if __name__ == "__main__":
    unittest.main()
