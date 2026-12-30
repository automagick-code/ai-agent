"""What went wrong in the jobs of the night 12-26, each once."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from core import desk_build, desk_sort, errors, plan_parts, policy, runner
from tests.test_tools3 import Base


class Wrapped(unittest.TestCase):
    def test_the_inside_of_a_powershell_command(self):
        for said, right in ((r'powershell -Command "\$src=\"C:\a\"; Move-Item \$src D:\b"', r'$src="C:\a"; Move-Item $src D:\b'),
                            ("powershell -NoProfile -ExecutionPolicy Bypass -Command \"Get-Item 'C:\\a b' | Format-List Name\"", "Get-Item 'C:\\a b' | Format-List Name"),
                            ("powershell.exe -c 'echo ''hi'''", "echo 'hi'"),
                            ('powershell -Command "python -m pip install x"', "python -m pip install x"),
                            ("powershell -ExecutionPolicy Bypass -File C:\\a.ps1", "powershell -ExecutionPolicy Bypass -File C:\\a.ps1"),
                            ('powershell -Command "echo a"; echo "b"', 'powershell -Command "echo a"; echo "b"')):
            self.assertEqual(desk_build.unwrap(said), right)

    def test_a_trailing_backslash_stays(self):
        self.assertEqual(desk_build.unwrap('powershell -Command "dir C:\\work\\"'), "dir C:\\work\\")


class Opens(unittest.TestCase):
    def test_a_table_is_not_started(self):
        root = Path(tempfile.mkdtemp())
        (root / "use.csv").write_text("a,b")
        (root / "go.py").write_text("print(1)")
        for what, target in (("python file", "use.csv"), ("program", str(root / "use.csv")), ("command", "use.csv"), ("command", "& 'C:\\a b\\use.csv' -c 'x'"), ("command", '"notes.txt"')):
            with self.assertRaisesRegex(ValueError, "screen", msg=target):
                desk_build.build(what, target, (), root, True)
        for what, target in (("python file", "go.py"), ("command", "python go.py use.csv"), ("command", "type use.csv"), ("command", "Get-Content use.csv"), ("command", "git add notes.txt"), ("command", "Start-Process use.csv")):
            desk_build.build(what, target, (), root, True)


class Python(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        (self.root / "shop.py").write_text("def price():\n    return 3\n")

    def start(self, *args):
        got = subprocess.run([sys.executable, "-I", str(desk_build.START), *args], cwd=self.root, capture_output=True, text=True)
        return got.returncode, got.stdout + got.stderr

    def test_code_in_the_command_finds_the_files_beside_it(self):
        self.assertEqual(self.start("-c", "import shop; print(shop.price())"), (0, "3\n"))
        code, said = self.start("-c", "import shop; shop.nothing()")
        self.assertEqual(code, 1)
        self.assertNotIn("desk_start", said)

    def test_a_program_that_asks_gets_its_answers(self):
        import base64
        import os
        from unittest import mock
        from core import desk_run
        (self.root / "ask.py").write_text("print('hello ' + input('name? ') + input())\n")
        ran = {}

        def execute(name, args):
            ran.update(args)
            return "ok"
        desk = desk_run.Desk(self.root, execute, lambda *a: None, yes=lambda q: True, windows=True)
        desk.call("run", {"what": "python file", "target": "ask.py", "typed": ["Tom", "!"]})
        with mock.patch.dict(os.environ, AGENT_TYPED=ran["env"]["AGENT_TYPED"]):
            self.assertEqual(self.start("ask.py"), (0, "name? hello Tom!\n"))
            code = base64.b64encode(b'["python", "ask.py"]').decode()
            self.assertEqual(self.start("--args", code), (0, "name? hello Tom!\n"))
        desk.call("run", {"what": "command", "target": "powershell -", "typed": ["del x"]})
        self.assertNotIn("AGENT_TYPED", ran["env"])
        why = desk_sort.look("python ask.py", "exit code 1 [powershell]\nTraceback (most recent call last):\n  File \"ask.py\", line 1, in <module>\nEOFError: EOF when reading a line", self.root, self.root)
        self.assertIn("typed", why.why)

    def test_it_is_started_that_way(self):
        self.assertIn('desk_start.py" -c "import shop"', desk_build.portable('cd C:\\x; if ($?) { python -c "import shop" }'))
        self.assertIn('desk_start.py" -m unittest', desk_build.portable("python -m unittest"))

    def test_a_module_that_is_not_there(self):
        code, said = self.start("-m", "pytesst")
        self.assertEqual((code, said.strip()), (1, "python: No module named pytesst"))
        why = desk_sort.look("python -m pytest tests -v", "exit code 1 [powershell]\npython: No module named pytest", self.root, self.root)
        self.assertEqual(why.kind, desk_sort.MISSING)
        self.assertIn("what: tests", why.why)

    def test_a_trial_called_test_is_a_program(self):
        (self.root / "test_one.py").write_text("print('one file tried')\n")
        self.assertIn("test_one.py", desk_build.build("python file", "test_one.py", (), self.root, True).text)
        self.assertNotIn("test ", desk_build.build("python file", "test_one.py", (), self.root, True).text.replace("test_one.py", ""))
        self.assertFalse(desk_build.build("python file", "test_one.py", (), self.root, True).tests)


class Answers(unittest.TestCase):
    def test_kept_still_and_nothing_there(self):
        for command in ("Get-Command frobnicate -ErrorAction SilentlyContinue | Format-List Name,Source", "Get-ChildItem C:\\x -Filter frob* -Recurse -ErrorAction SilentlyContinue | Select-Object FullName"):
            self.assertTrue(errors.harmless("run_command", {"command": command}, "exit code 1 [powershell]\n"))
        self.assertFalse(errors.harmless("run_command", {"command": "python x.py"}, "exit code 1 [powershell]\n"))

    def test_a_folder_that_is_there_already(self):
        from tests.test_desk_run import Fake, project
        root = project(Path(tempfile.mkdtemp()))
        fake = Fake(said={"New-Item -ItemType Directory -Path x": "exit code 1 [powershell]\nNew-Item : An item with the specified name x already exists.\n    + FullyQualifiedErrorId : DirectoryExist,Microsoft.PowerShell.Commands.NewItemCommand"})
        from core import desk_run
        said = desk_run.Desk(root, fake, lambda *a: None, yes=lambda q: True, windows=True).run("command", "New-Item -ItemType Directory -Path x")
        self.assertTrue(said.ok, said)
        self.assertIn("there already", said)

    def test_his_program_is_not_swapped_in_silence(self):
        self.assertIn("ask the user what to take", plan_parts.parts("get_ready", "Get frobnicate", "use frobnicate for it")[1])

    def test_small_steps_only_where_they_fit(self):
        self.assertEqual(plan_parts.parts("other", "Make that one change in the non-test source code only, copying the file first. Complete when: all of it is there"), [])
        self.assertEqual(plan_parts.parts("coding", "Look at what is in shop and find the tests and the code they check."), [])
        self.assertEqual(plan_parts.parts("other", "Write the report. DONE WHEN: all files are converted"), [])
        self.assertTrue(plan_parts.parts("other", "Move all the photos into their folders."))
        self.assertTrue(plan_parts.parts("coding", "Write roll.py, a program that rolls dice."))

    def test_who_waits_for_him_does_not_close_the_step(self):
        from core import stack
        for said in ("wrote the question to the user asking what to use", "Could not start any program (waiting on user).", "I'm blocked on your reply", "pending the user's decision",
                     "Still blocked on HE's choice. Need HE to name a program"):
            self.assertTrue(stack.WAITS.search(said), said)
        for said in ("User said 'go on', chose option 1", "it waits 3 seconds between two pages", "the program waits for input"):
            self.assertFalse(stack.WAITS.search(said), said)

    def test_a_program_that_says_no(self):
        root = Path(tempfile.mkdtemp())
        why = desk_sort.look("python C:\\x\\night2\\dice.py 3d", "exit code 1 [powershell]\ndice.py: bad dice spec '3d': use e.g. '3d6'", root, root)
        self.assertEqual(why.kind, desk_sort.PROGRAM)


class Sent(unittest.TestCase):
    def test_half_signs_never_reach_the_server(self):
        import json
        from core import sendable
        value = {"a": "night3\udd0d", "b": "\U0001f600 fine", "c": "C:\\udd0d\\x", "d": "\ud83d end"}
        got = json.loads(sendable.body(value))
        self.assertEqual(got, {"a": "night3\ufffd", "b": "\U0001f600 fine", "c": "C:\\udd0d\\x", "d": "\ufffd end"})

    def test_paths_that_lost_their_backslash(self):
        from core import sendable
        self.assertEqual(sendable.mended({"x": ["C:\\work\trials\\night3\x0cile"]}), {"x": ["C:\\work\\trials\\night3\\file"]})
        self.assertEqual(sendable.mended("a\tb"), "a\tb")

    def test_who_chooses(self):
        from core import plan_cards, plan_text
        text = "PROJECT: Quiz\n\n1. Decide how the questions file will be written. DONE WHEN: it is written down.\n\n2. Build it. DONE WHEN: it runs."
        card = plan_text.plan(text, "a small quiz program")["goals"][0]["cards"][0]
        self.assertEqual((card["card"], plan_cards.picks(card)), ("choose", False))
        self.assertTrue(plan_cards.picks(plan_text.plan(text, "a small quiz program, but show me the options first")["goals"][0]["cards"][0]))


class Going(unittest.TestCase):
    def test_shall_i_go_on_is_no_question(self):
        from core import stack
        for said in ("All right. Want me to continue to the next step, or is there something you'd like me to change?", "Done.\nShall I go on?", "Should I proceed with step 1.3?"):
            self.assertTrue(stack.SHALL.search(said), said)
        for said in ("Which do you prefer, A or B?", "Shall I delete the old ones?", "Should I continue? I think so."):
            self.assertFalse(stack.SHALL.search(said), said)

    def test_robocopy_is_content(self):
        from core import shell
        for command in ("robocopy a b /E", "cd x; robocopy 'a b' c /E", "& robocopy.exe a b"):
            self.assertTrue(shell.ROBOCOPY.search(command), command)
        for command in ("robocopy a b; python x.py", "echo robocopy", "robocopy_log.exe x"):
            self.assertFalse(shell.ROBOCOPY.search(command), command)
        if shell.WINDOWS:
            return
        folder = Path(tempfile.mkdtemp())
        (folder / "robocopy").write_text("#!/bin/sh\necho copied\nexit $1\n")
        (folder / "robocopy").chmod(0o755)
        self.assertIn("no error", shell.run("robocopy 3", folder, path=[str(folder)]))
        with self.assertRaises(ValueError):
            shell.run("robocopy 16", folder, path=[str(folder)])

    def test_a_drawing_that_is_not_saved_is_not_thrown_away(self):
        from unittest import mock
        from core import procs, shell
        job = {"command": "mspaint", "started": 0, "out": Path("x")}
        with mock.patch.dict(shell._jobs, {77: job}), mock.patch.object(shell, "_alive", side_effect=[{1: "a"}, {1: "a"}, {1: "a"}, {}]), mock.patch.object(procs, "windows", return_value=["Untitled - Paint"]), mock.patch.object(procs, "stop") as stop:
            with self.assertRaisesRegex(ValueError, "not saved"):
                shell.program("stop", 77)
            stop.assert_not_called()
            self.assertIn("Stopped", shell.program("stop", 77))
        self.assertFalse(shell.UNSAVED.match("drawing - Paint"))

    def test_a_script_that_moves_his_files_is_the_work(self):
        from core import gates
        gate = gates.Gates(lambda name: "")
        many = "\n".join("Move-Item a b" for _ in range(40))
        self.assertEqual(gate.before("write_file", {"path": "sort.ps1", "content": many}, "other"), "")
        self.assertTrue(gate.before("write_file", {"path": "sort.py", "content": "x = 1\n" * 40}, "other"))
        for wish, held in (("Build a small diary for the command line, a program with tags", False), ("convert these films to mp3", True)):
            gate = gates.Gates(lambda name: "")
            gate.wish = wish
            self.assertEqual(bool(gate.before("write_file", {"path": "a.py", "content": "x = 1\n" * 40}, "other")), held, wish)

    def test_powershell_says_it_in_words(self):
        root = Path(tempfile.mkdtemp())
        why = desk_sort.look("powershell -File C:\\x\\verify.ps1", "exit code 1 [powershell]\nThe argument 'C:\\x\\verify.ps1' to the -File parameter does not exist. Provide", root, root)
        self.assertEqual(why.kind, desk_sort.COMMAND)
        why = desk_sort.look("Get-Content $f.FullName", "exit code 1 [powershell]\nGet-Content : Cannot bind argument to parameter 'Path' because it is null.", root, root)
        self.assertIn("empty", why.why)


class Switches(Base):
    def test_its_own_helper_is_not_important(self):
        from unittest import mock
        from core import important, mine
        path, old = self.put("verify.py"), self.put("old.py")
        mine.note(self.base, [path], ())
        with mock.patch.object(important, "table", return_value={path: "one of the most used code files", old: "one of the most used code files"}):
            self.assertEqual(self.access.important(), {old: "one of the most used code files"})

    def test_change_where_in_a_folder_he_named(self):
        from core import change_where
        path = self.put("far/test_dice.py", "import dice\n")
        look = change_where.Look(self.root / "near", {"what": "dice", "new": "roll", "where": str(path)}, self.access)
        self.assertEqual([p.name for p in look.paths()], ["test_dice.py"])
        with self.assertRaises(ValueError):
            change_where.Look(self.root / "near", {"what": "dice", "new": "roll", "where": "../far"}, self.access)

    def test_find_goes_by_the_switch_of_searching(self):
        from core import agent_tools
        self.assertIsNone(agent_tools.gate(self.access, "find", {"what": "x", "where": "."}))
        self.new(**{"tool.search_files": "off"})
        with self.assertRaises(policy.NotRun):
            agent_tools.gate(self.access, "find", {"what": "x"})

    def test_a_list_says_of_which_folder(self):
        self.put("in/a.txt")
        self.assertRegex(self.do("list_folder", path=str(self.root / "in")), r"^In .*in: 1\na.txt$")
        said = self.do("find_files", name="*", path=str(self.root / "in"))
        self.assertIn("a.txt", said)
        self.assertIn(f"These names begin in {self.root}", said)

    def test_a_file_that_is_not_what_its_name_says(self):
        good, bad = self.put("a.zip"), self.put("b.zip")
        good.write_bytes(b"PK\x03\x04rest"), bad.write_bytes(b"\x1f\x8b\x08\x00rest")
        self.assertEqual(runner._untrue([str(good), str(self.root / "gone.zip"), str(self.put("c.txt"))]), "")
        self.assertIn("inside it is a .gz", runner._untrue([str(good), str(bad)]))

    def test_find_in_a_folder_he_named(self):
        from core import find_text
        self.put("far/a.txt", "a night long")
        (self.root / "near").mkdir()
        self.assertIn("night", find_text.find(self.root / "near", "night", str(self.root / "far")))
        self.assertRaises(ValueError, find_text.find, self.root / "near", "night", "../far")

    def test_a_question_that_rests_on_a_mistake(self):
        from core import roles
        said = roles.read(self.root / "fresh", "Do it all")
        self.assertEqual(said.count(roles.FACTS), 1)
        self.assertNotIn("<facts>", said)
        self.assertIn("write it into the file that was asked for", said)

    def test_libraries_are_his_to_say(self):
        from core import agent_tools
        self.assertTrue(agent_tools.gate(self.access, "run_command", {"command": "python -m pip install fpdf2"}))


if __name__ == "__main__":
    unittest.main()
