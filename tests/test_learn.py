"""Cards and versions, recipes, what is learned from wrong commands, the project sheet, and all of it inside a reply."""
import json
import os
import unittest
from unittest import mock

from core import held
from core import agent_loop, appdb, cards, important, learn, projects, runner, sheet, shell, usage
from core.app import App
from core.desk_fix import Fix
from core.options import Options
from web import api_agent, api_tools

from . import test_tools3


class Base(test_tools3.Base):
    def call(self, tool, /, **args):
        """Like the loop: run, label, write it down."""
        try:
            result, ok = self.desk.execute(tool, args), True
        except ValueError as exc:
            result, ok = f"ERROR: {exc}", False
        return ok, self.desk.label(tool, args, ok, result), self.desk.after(tool, args, ok, result, not ok)


@unittest.skipIf(os.name == "nt", "these commands are written for Linux; see tests/test_windows.py")
class Cards(Base):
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
        cards.add("run_command", "rule", "A good rule to have.", "")
        for _ in range(cards.GOOD):
            cards.note_call("run_command", {}, True, "", None, "c")
        self.assertEqual(cards.find("run_command")[0]["status"], "kept")
        cards.add("run_command", "rule", "A bad rule that breaks things.", "")
        said = []
        for _ in range(cards.BAD):
            said += cards.note_call("run_command", {}, False, "boom", None, "c")
        self.assertIn("took it back", said[0])
        self.assertEqual(cards.find("run_command")[0]["card"]["rules"], ["A good rule to have."])

    def test_the_tool_list_carries_the_rules(self):
        cards.add("run_command", "rule", "Quote every path.", "", 5)
        spec = [{"type": "function", "function": {"name": "run_command", "description": "Run."}}]
        self.assertIn("Quote every path", cards.describe(spec, 5)[0]["function"]["description"])
        self.assertEqual(cards.describe(spec, 6), spec)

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
        self.new(**{"learn.on": False})
        self.assertIn("switched off", self.call("tool", op="change", name="run_command", what="rule", text="Quote every path.")[1])
        self.assertTrue(self.call("tool", op="make", name="abc", about="x", command="echo 1")[0])          # its own switch decides about new tools


class Learned(Base):
    """core/learn.py by itself; with the command desk around it: tests/test_desk_run.py, tests/test_desk_cards.py."""

    def keep(self, old, new, project=1, **more):
        return learn.keep(old, Fix(new, more.pop("to", self.root), "that is its form"), self.root, self.root, project, **more)

    def known(self, command, project=1):
        return [f.text for f in learn.known(command, self.root, self.root, project)]

    def test_which_card(self):
        for command, name in (("frob a | sort", "frob"), ("cd src; python3 -m unittest", "python"), ("npm run build", "npm"), ("git status && npm test", "run"), ("cd src; dir", "run"), ("code .", "run")):
            self.assertEqual(learn.card_of(command), name, command)
        cards.save("say_it", "recipe", {"about": "x", "command": "echo"}, "made", "")
        self.assertEqual(learn.card_of("say_it x"), "run")           # a recipe of that name is left alone

    def test_only_switches_are_about_the_program(self):
        self.assertEqual(self.keep("frob --ouput x a", "frob --output x a"), "every project")
        self.assertEqual(self.keep("python -m unittest -p t.py", "python -m unittest discover -s tests -p t.py"), "this project")
        self.assertEqual(self.keep("frob --lits", "frob --list", worked=False), "this project")
        self.assertEqual(self.keep("frob --lits", "frob --list"), "")          # known here already

    def test_a_folder_and_a_full_path_stay_here(self):
        (self.root / "src").mkdir()
        self.keep("frob low", "frob low", to=self.root / "src")
        self.assertEqual([(f.text, f.cwd) for f in learn.known("frob low", self.root, self.root, 1)], [("frob low", self.root / "src")])
        for project in (1, 2):
            self.assertEqual(self.keep("frob in.txt", "frob /data/in.txt", project), "this project")

    def test_off(self):
        self.assertEqual(self.keep("frob --lits", "frob --list", opt=Options({"agent": {"learn.on": False}})), "")

    def test_see_correct_remove(self):
        self.keep("frob --lits", "frob --list")
        cards.add("run_command", "rule", "Quote every path.", "")
        rows = {r["kind"]: r for r in learn.listing(cards.every(), {})}
        one, rule = rows["correction"], rows["rule"]
        self.assertEqual((one["tool"], one["find"], one["put"], one["where"]), ("frob", "--lits", "--list", "every project"))
        learn.change(one["card"], "fixes", 0, "--list", "--lines")
        self.assertEqual(self.known("frob --lits"), ["frob --lines"])
        with self.assertRaises(ValueError):                          # the page showed something else
            learn.change(one["card"], "fixes", 0, "--list", None)
        learn.change(one["card"], "fixes", 0, "--lines", None)
        learn.change(rule["card"], "rules", 0, "Quote every path.", None)
        self.assertEqual((self.known("frob --lits"), learn.listing(cards.every(), {})), ([], []))
        self.assertEqual(len(cards.versions(one["card"])), 3)        # and every version can be put back


SHEET = {"what": "A small calculator.", "starts": "calc.py", "parts": ["calc.py: adds"], "run": "", "test_folder": "", "test": "python -m unittest discover -s tests",
         "important": [{"path": "calc.py", "why": "does the work"}, {"path": "gone.py", "why": "x"}], "careful": ["Keep it small."], "questions": []}


@unittest.skipIf(os.name == "nt", "these commands are written for Linux; see tests/test_windows.py")
class Sheet(Base):
    def setUp(self):
        super().setUp()
        self.put("calc.py", "def add(a, b):\n    return a + b\n")
        self.put("tests/test_calc.py", "import unittest\nclass T(unittest.TestCase):\n    def test_a(self):\n        pass\n")
        self.put("README.md", "# Calc")
        appdb.open_db(self.base)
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
        self.assertEqual(cards.find("tests_work", self.project["id"]), [])      # 12-26: no tool is made by the way
        self.assertIn("A small calculator", sheet.note(self.base, self.project["id"], Options({})))
        self.assertEqual(sheet.note(self.base, None), "")
        self.assertEqual(sheet.important(self.base), {self.root / "calc.py": "does the work"})
        self.assertIn("does the work", self.access.why_important(self.root / "calc.py"))
        self.assertEqual(sheet.stale(made), "")
        (self.root / "calc.py").unlink()
        self.assertIn("calc.py", sheet.stale(made))

    def test_size_limit(self):
        self.assertIn("size limit", sheet.shorten("a b c\nd e f\ng h i", 5))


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
        self.app.settings.update(folders=[str(self.root)], check_edits=False)
        important.forget()
        runner._ran.clear()

    def reply(self, steps, message, chat="c", before=()):
        sent = []

        def turn(port, body, calls):
            sent.append(json.loads(json.dumps(body)))
            step = steps[len(sent) - 1] if len(sent) <= len(steps) else None
            if step:
                calls[0] = {"id": f"{chat}{len(before)}{len(sent)}", "name": step[0], "arguments": json.dumps(step[1])}
            else:
                yield {"type": "content", "text": "I am done."}

        with mock.patch.object(agent_loop, "_turn", turn), mock.patch.object(usage, "context_size", lambda p: 100000):
            events = list(api_agent.run(self.app, 1, [*before, {"role": "user", "content": message}], None, chat))
        json.dumps(events)                  # what the page gets must be sendable
        return sent, events

    def test_a_whole_job(self):
        appdb.open_db(self.base)
        projects.find_or_make("calc", str(self.root))
        job = "Please look at calc.py in this project and clean up whatever is not needed there any more."
        sent, events = self.reply([
            ("run_command", {"command": "rm data.db"}),                                                 # important: think twice
            ("run_command", {"command": "rm data.db", "why": "It is an empty test file."}),
            ("run_command", {"command": "git push"}),                                                   # the soft no: it may ask, and does not
            ("run_command", {"command": "ecko hello calc"})],
            job)
        said = [m["content"] for m in sent[-1]["messages"] if m["role"] == "tool"]
        self.assertIn("call 1: NOT RUN]", said[0])
        self.assertIn("call 2: WORKED]", said[1])
        self.assertIn("deleted 1 (data.db)", said[1])
        self.assertIn("call 3: NOT RUN]\nThe user has this switched off: Send out", said[2])
        self.assertIn("call 4: FAILED]", said[3])
        self.assertEqual([e for e in events if e["type"] == "approve"], [])
        self.assertNotIn("fix: run_command", json.dumps(sent[-1]["messages"]))                # held back is not a fault
        changed = [e for e in events if e["type"] == "changed"][-1]
        # the next message: what the user allowed is told, and the tool list has not moved
        held.add(self.base, "c", "run_command", {"command": "git push"}, "Send out")
        req = {"body": {"id": 1, "ok": False}}
        api_tools.held_post(self.app, req)
        before = [{"role": "user", "content": job}, {"role": "assistant", "content": "I am done."}]
        sent2, _events = self.reply([], "go on", before=before)
        self.assertEqual(json.dumps(sent2[0]["tools"]), json.dumps(sent[0]["tools"]))
        self.assertIn("The user said no", json.dumps(sent2[0]["messages"]))
        self.assertEqual(sent2[0]["messages"][0], sent[0]["messages"][0])
        # a new chat knows a rule of the user
        cards.add("run_command", "rule", "Use echo, there is no ecko.", "")
        sent3, _events = self.reply([], job, chat="d")
        self.assertIn("there is no ecko", json.dumps(sent3[0]["tools"]))
        api_agent.undo_post(self.app, {"body": {"chat": "c", "id": changed["id"]}})
        self.assertEqual((self.root / "data.db").read_text(), "d" * 100)

    def test_the_page(self):
        data = api_tools.page(self.app, {"query": {}, "body": {}})
        json.dumps(data)
        names = {t["name"] for t in data["tools"]}
        self.assertLessEqual({"run_command", "undo", "program", "tool", "find_files", "note"}, names)
        data = api_tools.save(self.app, {"body": {"set": {"do.install": "yes", "run.seconds": 60, "tool.web_fetch": "off"}}})
        self.assertEqual(next(a for a in data["acts"] if a["id"] == "do.install")["value"], "yes")
        self.assertEqual(self.app.settings.load()["agent"], {"do.install": "yes", "run.seconds": 60, "tool.web_fetch": "off"})
        self.assertIn("version 1", api_tools.card_add(self.app, {"body": {"op": "change", "name": "run_command", "what": "rule", "text": "Quote every path."}})["said"])
        card = cards.find("run_command")[0]
        self.assertEqual(api_tools.card_get(self.app, {"query": {"id": str(card["id"])}})["versions"][0]["who"], "user")
        one = api_tools.page(self.app, {})["learned"][0]
        api_tools.card_post(self.app, {"body": {"id": one["card"], "op": "one", "part": one["part"], "at": 0, "was": one["put"], "now": None}})
        self.assertEqual(api_tools.page(self.app, {})["learned"], [])
        self.assertEqual(api_tools.trash_get(self.app, {})["rows"], [])
        self.assertIsInstance(api_tools.sheets(self.app, {})["projects"], list)


if __name__ == "__main__":
    unittest.main()
