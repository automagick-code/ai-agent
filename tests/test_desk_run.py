"""The command desk (core/desk_*.py): it builds the command, says why one failed, mends only a wrong command, and never more than was asked for."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import cards, desk_build, desk_fix, desk_run, desk_say, desk_sort, permissions, runner, shell, undo
from core.desk_sort import COMMAND, MISSING, NOT_ALLOWED, PROGRAM, UNSURE, Why
from core.policy import NotRun
from tests.desk_samples import PS1, SAMPLES, TRACE, unknown

FILES = {"office/__init__.py": "", "office/shipping.py": "def cost(kg):\n    return 3.9 if kg <= 1 else 6.9\n", "office/report.py": "from . import shipping\nprint('report', shipping.cost(1))\n",
         "main.py": "import json, sys\nfrom office import shipping\nif sys.argv[1:2] == ['say']:\n    print(json.dumps(sys.argv[2:]))\nelif sys.argv[1:2] == ['low']:\n    print(open('data.json').read())\nelif sys.argv[1:2] == ['read']:\n    print(open(sys.argv[2]).read())\nelif sys.argv[1:2] == ['boom']:\n    1 / 0\nelse:\n    print('cost', shipping.cost(1))\n",
         "tests/test_shipping.py": "import unittest\nfrom office import shipping\n\n\nclass T(unittest.TestCase):\n    def test_small(self):\n        self.assertEqual(shipping.cost(1), 3.9)\n\n    def test_big(self):\n        self.assertEqual(shipping.cost(2), 6.9)\n",
         "scripts/report.py": "from office import shipping\nprint('script', shipping.cost(1))\n", "data.json": '{"a": 1}', "data/orders.csv": "order 1"}


def project(root: Path, **more) -> Path:
    for name, text in {**FILES, **more}.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")
    return root


class Told:
    def __init__(self, *answers):
        self.answers, self.asked = list(answers), []

    def __call__(self, question, shape, system):
        self.asked.append(question)
        if not self.answers:
            raise ValueError("no answer left")
        a = self.answers.pop(0)
        return a if isinstance(a, dict) else {"mend": "a corrected command", "command": a, "why": "that is its form"}


NO = {"mend": "it can not be mended here", "command": "", "why": "the program does not know customers yet"}


class World(unittest.TestCase):
    def setUp(self):
        clean = mock.patch.dict(os.environ)                 # a PYTHONPATH of whoever runs these tests would help the programs in them
        clean.start()
        self.addCleanup(clean.stop)
        os.environ.pop("PYTHONPATH", None)
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.top = Path(tmp.name).resolve()
        self.root = project(self.top / "work")
        self.app = mock.Mock(base=self.top / "app", settings=mock.Mock(load=lambda: {"folders": [str(self.root), str(self.top / "two")]}))
        self.access = permissions.Access(self.app, "t")
        self.number, self.gated, self.told = 1, [], []
        self.runner = runner.Runner(self.app.base, self.access, undo.Changes(self.app.base, "t"), project=lambda: self.number)

    def gate(self, name, args):
        self.gated.append(args["command"])
        return self.runner.gate(name, args)

    def desk(self, *answers, **more):
        self.ask = Told(*answers)
        return desk_run.Desk(more.pop("root", self.root), more.pop("execute", self.runner.execute), more.pop("gate", self.gate), **{"yes": lambda q: True, "ask": self.ask, "runner": self.runner, "log": self.told.append, **more})


class Fake:
    """A PC that answers from a list, and writes down what ran."""

    def __init__(self, **answers):
        self.answers, self.ran = answers, []

    def __call__(self, name, args):
        self.ran.append(args["command"])
        said = self.answers.get("said", {}).get(args["command"], self.answers.get("other", "exit code 3\nqux"))
        if said.startswith(("exit code", "Stopped")):
            raise ValueError(said)
        return said


class Sorting(World):
    def test_what_really_gets_printed(self):
        self.assertGreaterEqual(len(SAMPLES), 70)
        for name, want, command, output, knows in SAMPLES:
            with self.subTest(name):
                got = desk_sort.look(command, output.replace("{root}", str(self.root)), self.root if knows else None)
                self.assertEqual(got.kind, want, got)

    def test_real_output_of_this_python(self):
        """Not from memory: what this Python prints now."""
        (self.root / "tests/test_bad.py").write_text("import unittest\n\nclass B(unittest.TestCase):\n    def test_x(self):\n        self.assertEqual('usage: x', 'is not recognized as the name of a cmdlet')\n")
        (self.root / "crash.py").write_text("open('nope.txt')\n")
        (self.root / "lib_missing.py").write_text("import openpyxl_not_there, numpy\n")
        for command, cwd, want in (("python -m unittest discover -s tests", "", PROGRAM), ("python -m unittest discover -s nowhere", "", COMMAND), ("python -m unittest tests.test_gone", "", COMMAND), ("python -m unittest tests.test_shipping.T.test_gone", "", COMMAND),
                                   ("python -m unittest test_shipping", "", COMMAND), ("python -m unittest discover -s tests", "scripts", COMMAND), ("python tests/test_shipping.py", "", COMMAND), ("python scripts/report.py", "", COMMAND), ("python office/report.py", "", COMMAND),
                                   ("python mian.py", "", COMMAND), ("python -m main.py", "", COMMAND), ("python -m office", "", COMMAND), ("python crash.py", "", PROGRAM), ("python main.py boom", "", PROGRAM), ("python ../main.py low", "scripts", COMMAND), ("python main.py read orders.csv", "", COMMAND),
                                   ("python main.py read gone.csv", "", PROGRAM), ("python -c \"print('a)\"", "", COMMAND), ("python -c 'print(hallo)'", "", COMMAND), ("python -c 'import main; assert 0'", "", PROGRAM), ("python -m unittest ./tests/", "", COMMAND), ("python -m http.server --nope", "", COMMAND)):
            with self.subTest(command):
                done = subprocess.run(command, shell=True, cwd=self.root / cwd, capture_output=True, text=True, env={**os.environ, "PATH": f"{Path(sys.executable).parent}{os.pathsep}{os.environ['PATH']}"})
                self.assertTrue(done.returncode)
                got = desk_sort.look(command, f"exit code {done.returncode}\n{done.stdout}{done.stderr}", self.root, self.root / cwd)
                self.assertEqual(got.kind, want, f"{got}\n{done.stdout}{done.stderr}")

    def test_not_written_yet_is_not_the_command(self):
        for module, want in (("office.refunds", PROGRAM), ("refunds", PROGRAM), ("numpy", MISSING), ("office", COMMAND)):
            out = TRACE + f"  File \"{self.root}/scripts/report.py\", line 1, in <module>\n    import x\nModuleNotFoundError: No module named '{module}'"
            self.assertEqual(desk_sort.sort_failure("python scripts/report.py", out, self.root), want, module)

    def test_an_import_that_no_other_folder_would_help(self):
        (self.root / "helpers").mkdir()
        (self.root / "helpers/dates.py").write_text("")
        out = TRACE + f"  File \"{self.root}/main.py\", line 1, in <module>\n    import dates\nModuleNotFoundError: No module named 'dates'"
        self.assertEqual(desk_sort.sort_failure("python main.py", out, self.root), PROGRAM)


class Building(World):
    def text(self, *a, **k):
        b = desk_build.build(*a, self.root, **k)
        return b.text, desk_fix.folder_of(b.cwd, self.root)

    def test_tests(self):
        go = "python -m unittest discover -s tests"
        self.assertEqual(self.text("tests", "", ()), (go, ""))
        for target, more in (("tests/test_shipping.py", " -p test_shipping.py"), ("tests\\test_shipping.py", " -p test_shipping.py"), ("test_shipping", " -p test_shipping.py"), ("tests.test_shipping.T.test_big", " -p test_shipping.py -k T.test_big"),
                             ("tests/test_shipping.py::T::test_big", " -p test_shipping.py -k T.test_big"), ("test_big", " -k test_big"), ("python -m unittest discover -s tests -v", ""), ("tests", "")):
            self.assertEqual(self.text("tests", target, ()), (go + more, ""), target)
        (self.root / "tests/__init__.py").write_text("")
        self.assertEqual(self.text("tests", "", ())[0], go + " -t .")
        with self.assertRaisesRegex(ValueError, "There is no test file.*test_shipping"):
            self.text("tests", "tests/test_zzzz.py", ())

    def test_pytest_only_when_it_is_there(self):
        (self.root / "tests/test_p.py").write_text("import pytest\n\ndef test_a():\n    pass\n")
        (self.root / "tests/test_shipping.py").unlink()
        with mock.patch.object(desk_build, "has_pytest", lambda r: True):
            self.assertEqual(self.text("tests", "test_a", ())[0], "python -m pytest -q tests -k test_a")
        (self.root / "tests/test_p.py").write_text("import unittest\n\nclass A(unittest.TestCase):\n    pass\n")
        (self.root / "conftest.py").write_text("")
        with mock.patch.object(desk_build, "has_pytest", lambda r: False):
            self.assertIn("unittest", self.text("tests", "", ())[0])

    def test_node(self):
        root = self.top / "js"
        root.mkdir()
        (root / "package.json").write_text('{"scripts": {"test": "node --test"}}')
        self.assertEqual(desk_build.build("tests", "", (), root).text, "npm test --silent")
        with self.assertRaisesRegex(ValueError, "no tests yet"):
            (root / "package.json").write_text("{}")
            desk_build.build("tests", "", (), root)

    def test_the_form_taken_for_the_command(self):
        for target, args in (("command", ["-Command", "Copy-Item -Recurse a b"]), ("command", ["Copy-Item -Recurse a b"]), ("powershell", ["-NoProfile", "-Command", "Copy-Item -Recurse a b"])):
            self.assertEqual(desk_build.build("command", target, args, self.root, windows=True).text, "Copy-Item -Recurse a b")
        self.assertEqual(desk_build.build("command", "git", ["status"], self.root, windows=True).text, "git status")

    def test_programs(self):
        self.assertEqual(self.text("program", "", ()), ("python main.py", ""))
        self.assertEqual(self.text("program", "main.py say 1", ["b"]), ("python main.py say 1 b", ""))
        self.assertEqual(self.text("program", "python main.py say", "'a b' c", windows=True)[0], "python main.py say 'a b' c")
        self.assertEqual(self.text("python file", "office/report.py", ()), ("python -m office.report", ""))
        self.assertEqual(self.text("python file", "tests/test_shipping.py", ())[0], "python -m unittest discover -s tests -p test_shipping.py")
        with self.assertRaisesRegex(ValueError, "Which report.py"):
            self.text("program", "report.py", ())
        with self.assertRaisesRegex(ValueError, "no file zzz.py"):
            self.text("program", "zzz.py", ())

    def test_words_for_powershell(self):
        q = lambda w: desk_build.quote(w, True)   # noqa: E731
        self.assertEqual([q("a b"), q("Müller"), q("it's"), q("it’s"), q("$x"), q("a;b"), q("x"), q("--in"), q("-5"), q("1.50"), q("src/a.py"), q("a && b"), q("@x"), q("a,b")],
                         ["'a b'", "'Müller'", "'it''s'", "'it’’s'", "'$x'", "'a;b'", "x", "--in", "'-5'", "'1.50'", "src/a.py", "'a && b'", "'@x'", "'a,b'"])
        self.assertEqual(desk_build.line(["C:/my tools/a.exe", "x"], True), "& 'C:/my tools/a.exe' x")
        self.assertEqual(desk_build.words("python main.py --name=\"a b\" 'it''s' c"), ["python", "main.py", "--name=a b", "it's", "c"])

    def test_words_arrive_as_they_were_meant(self):
        words = ["a b", "Müller Straße", 'say "hi"', "it's", "", "$HOME", "a\\", "*", "&& echo x", "ein\nzwei"]
        said = self.desk().run("program", "main.py", ["say", *words])
        self.assertTrue(said.ok, said)
        self.assertEqual(json.loads(next(x for x in said.split("\n") if x.startswith("["))), words)

    def test_words_powershell_5_would_break_go_another_way(self):
        built = desk_build.program(self.root, "main.py", ["say", 'say "hi"', "", "ü\\"], windows=True)
        line = desk_build.real(built, True, True)
        self.assertRegex(line, r"^python '.*desk_start\.py' --args [\w+/=]+$")
        self.assertIn('say "hi"', built.text)                       # the gate and he read the real thing
        done = subprocess.run([sys.executable, *desk_build.words(line)[1:]], cwd=self.root, capture_output=True, text=True, encoding="utf-8", env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        self.assertEqual(json.loads(done.stdout), ['say "hi"', "", "ü\\"], done.stderr)

    def test_the_portable_python(self):
        """-I leaves out the current folder, like the ._pth file of the app's Python."""
        start = lambda *a, **env: subprocess.run([sys.executable, "-P", str(desk_build.START), *a], cwd=self.root, capture_output=True, text=True, env={**os.environ, **env})   # noqa: E731
        self.assertIn("cost 3.9", start("main.py").stdout)
        self.assertIn("report 3.9", start("-m", "office.report").stdout)
        self.assertIn("Ran 2 tests", start("-m", "unittest", "discover", "-s", "tests").stderr)
        self.assertNotIn("desk_start", (bad := start("main.py", "boom")).stderr)
        self.assertEqual(bad.returncode, 1)
        for args in (("mian.py",), ("-m", "nope")):
            self.assertEqual(desk_sort.look("python " + " ".join(args), f"exit code 1\n{start(*args).stderr}", self.root).kind, COMMAND, start(*args).stderr)
        self.assertEqual(desk_build.portable("cd x; python -m unittest discover"), f'cd x; python "{desk_build.START}" -m unittest discover')


class Running(World):
    def test_worked_and_failed(self):
        said = self.desk().run("tests")
        self.assertTrue(said.startswith("WORKED: python -m unittest discover -s tests\nRan 2 tests: OK"), said)
        (self.root / "office/shipping.py").write_text("def cost(kg):\n    return 5\n")
        desk = self.desk()
        said = desk.run("tests")
        self.assertTrue(said.startswith("FAILED: python -m unittest"), said)
        self.assertEqual((said.kind, len(desk.outputs), self.ask.asked), (PROGRAM, 1, []))      # one run, nothing mended, nobody asked
        self.assertIn("Ran 2 tests: FAILED (failures=2)", said)
        self.assertIn("5 != 3.9", said)
        self.assertIn("5 != 3.9", said.whole)
        self.assertTrue(said.got.startswith("error: FAILED"))
        self.assertEqual(json.loads(said.call["arguments"])["command"], said.command)

    def test_long_output(self):
        (self.root / "long.py").write_text("for n in range(3000):\n    print('line', n, 'ERROR: bad row' if n == 1500 else 'fine and more words to fill the line')\n")
        said = self.desk().run("python file", "long.py")
        self.assertLess(len(said), 5000)
        for part in ("line 0 ", "1501: line 1500 ERROR: bad row", "line 2999 "):
            self.assertIn(part, said)
        self.assertIn("line 700 ", said.whole)

    def test_no_test_is_no_success(self):
        fake = Fake(other="Ran 0 tests in 0.000s\n\nOK")
        said = self.desk(NO, execute=fake).run("command", "python -m unittest; echo done")
        self.assertFalse(said.ok)

    def test_a_search_without_a_match_is_an_answer(self):
        said = self.desk(execute=Fake(other="exit code 1 [cmd]\n")).run("command", "findstr /s foo *.py")
        self.assertTrue(said.ok and "found nothing" in said, said)
        self.assertEqual(self.ask.asked, [])

    def test_a_clear_word_when_nothing_can_be_built(self):
        said = self.desk().run("program", "zzz.py")
        self.assertTrue(said.startswith("FAILED: nothing was run.\nThere is no file zzz.py"), said)
        self.assertFalse(self.desk().call("run", "no dict").ok)
        self.assertFalse(self.desk().call("run", {"what": "dance"}).ok)

    def test_the_limits(self):
        seen = []
        desk = self.desk(execute=lambda n, a: seen.append(a["seconds"]) or "ok", left=lambda: 30)
        desk.run("program", "main.py", seconds=9999)
        desk.left = lambda: 1e6
        desk.run("program", "main.py", seconds=9999)
        desk.run("tests")
        self.assertEqual(seen, [31, 180, 120])

    def test_the_settings_are_put_back(self):
        old = self.runner.opt
        self.desk().run("program", "main.py", ["boom"])
        self.assertIs(self.runner.opt, old)


class Gate(World):
    def test_everything_goes_through_it(self):
        self.desk("python main.py").run("command", "cd nowhere; python3x main.py")
        said = self.desk().run("command", "python scripts/report.py")
        self.assertTrue(said.ok)
        self.assertEqual(self.gated[-2:], ["python scripts/report.py", "python -m scripts.report"])

    def test_a_no_stays_a_no(self):
        def no(name, args):
            raise NotRun("The user has switched this off on the Tools page.")
        fake = Fake()
        said = self.desk(gate=no, execute=fake).run("command", "python main.py")
        self.assertEqual((said.kind, fake.ran, self.ask.asked), (NOT_ALLOWED, [], []))

    def test_a_question(self):
        asked, fake = [], Fake(other="fine")
        ask = lambda name, args: {"summary": "Wants to: x"}   # noqa: E731
        self.assertEqual(self.desk(gate=ask, execute=fake, yes=lambda q: asked.append(q["summary"])).run("program", "main.py").kind, NOT_ALLOWED)
        self.assertEqual((asked, fake.ran), (["Wants to: x"], []))
        self.assertTrue(self.desk(gate=ask, execute=fake, yes=lambda q: True).run("program", "main.py").ok)

    def test_a_second_thought_is_a_question(self):
        def think(name, args):
            raise NotRun("Think twice first. It deletes")
        fake = Fake(other="fine")
        self.assertFalse(self.desk(gate=think, execute=fake, yes=lambda q: False).run("program", "main.py").ok)
        self.assertTrue(self.desk(gate=think, execute=fake).run("program", "main.py").ok)

    def test_a_mended_command_the_gate_refuses(self):
        def gate(name, args):
            if "-m scripts" in args["command"]:
                raise NotRun("no")
        said = self.desk(NO, gate=gate).run("command", "python scripts/report.py")
        self.assertFalse(said.ok)

    def test_nobody_stops_a_program(self):
        fake = Fake()
        for command in ("taskkill /IM python.exe", "Stop-Process 12", "kill 5"):
            self.assertEqual(self.desk(execute=fake).run("command", command).kind, NOT_ALLOWED)
        self.assertEqual(fake.ran, [])


class Mending(World):
    def test_by_code_without_a_model(self):
        (self.root / "my report.py").write_text("print('blank')\n")
        for command, right, says in (("python scripts/report.py", "python -m scripts.report", "script 3.9"), ("python office/report.py", "python -m office.report", "report 3.9"), ("python mian.py", "python main.py", "cost 3.9"), ("cd work && python main.py", "python main.py", "cost 3.9"), ("cd app && python main.py", "python main.py", "cost 3.9"),
                                     ("python tests/test_shipping.py", "python -m unittest discover -s tests -p test_shipping.py", "Ran 2 tests: OK"), ("python -m unittest test_shipping", "python -m unittest discover -s tests -p test_shipping.py", "Ran 2"),
                                     ("python -m unittest discover -s test", "python -m unittest discover -s tests", "Ran 2"), ("cd scripts && python -m unittest", "python -m unittest discover -s tests", "Ran 2"), ("python -m main.py", "python main.py", "cost"), ("main.py", "python main.py", "cost"),
                                     ("python main.py read orders.csv", "python main.py read data/orders.csv", "order 1"), ("cd scripts && python ../main.py low", "python main.py low", '{"a": 1}'), ("python my report.py", "python 'my report.py'", "blank"), ("pyhton main.py", "python main.py", "cost"), ('python -c "print("hi there")"', "python -c 'print(\"hi there\")'", "hi there")):
            with self.subTest(command):
                said = self.desk().run("command", command)
                self.assertTrue(said.ok, said)
                self.assertEqual((said.command, self.ask.asked), (right, []))
                self.assertIn(says, said)
                self.assertTrue(said.startswith(f"WORKED: {right}"), said)
                self.assertIn(f"Corrected by the app: \"{command}\" was wrong", said)
                self.assertLessEqual(len(said.corrected.split("\n")), 1)

    def test_src(self):
        project(self.top / "two", **{"src/shop/__init__.py": "x = 7\n", "tools/show.py": "import shop\nprint('shop', shop.x)\n"})
        said = self.desk(root=self.top / "two").run("command", "python tools/show.py")
        self.assertTrue(said.ok, said)
        self.assertIn("shop 7", said)

    def test_the_command_is_right_now_and_the_tests_fail(self):
        (self.root / "office/shipping.py").write_text("def cost(kg):\n    return 5\n")
        desk = self.desk()
        said = desk.run("command", "python -m unittest discover -s test")
        self.assertEqual((said.ok, said.kind, said.command), (False, PROGRAM, "python -m unittest discover -s tests"))
        self.assertIn("Corrected by the app", said)
        self.assertEqual(len(desk.outputs), 2)

    def test_the_program_is_never_touched(self):
        for command in ("python main.py boom", "python -c 'import main; assert 0'", "python main.py read gone.csv"):
            desk = self.desk("python main.py")
            said = desk.run("command", command)
            self.assertEqual((said.kind, said.command, len(desk.outputs), self.ask.asked), (PROGRAM, command, 1, []))

    def test_bash_for_powershell(self):
        for bash, ps in (("export A=1; python3 main.py | head -n 5", "$env:A='1'; python main.py | Select-Object -First 5"), ("A=1 B='x y' python main.py 2>/dev/null", "$env:A='1'; $env:B='x y'; python main.py 2>$null"), ("cat a.txt | grep -i foo | wc -l", "cat a.txt | Select-String foo | Measure-Object -Line"),
                         ("ls -la", "Get-ChildItem -Force"), ("python - <<'EOF'\nprint('a')\nEOF", "python -c 'print(''a'')'"), ("source venv/bin/activate && python main.py", "python main.py"), ("rm -rf build", "rm -rf build")):
            self.assertEqual(desk_fix.powershell(bash), ps)

    def test_on_windows(self):
        """Windows' own words, answered from a list: python3, bash, a quoted program."""
        for command, first, right in (("python3 main.py", unknown("python3"), "python main.py"), ("export A=1", unknown("export"), "$env:A='1'"), ("grep x a.txt", unknown("grep"), None)):
            fake = Fake(said={command: first, **({right: "fine"} if right else {})})
            said = self.desk(NO, execute=fake, windows=True, runner=None, gate=lambda n, a: None).run("command", command)
            self.assertEqual((said.ok, len(self.ask.asked)), (bool(right), 0 if right else 1), said)

    def test_a_model_is_asked_once(self):
        fake = Fake(said={"frob main.py --lits": "exit code 2\nusage: frob\nerror: unrecognized arguments: --lits", "frob main.py --list": "all fine"})
        said = self.desk("frob main.py --list", execute=fake).run("command", "frob main.py --lits")
        self.assertTrue(said.ok, said)
        for part in ("Wanted: frob main.py --lits", "unrecognized arguments", "In the folder"):
            self.assertIn(part, self.ask.asked[0])
        fake = Fake(other="exit code 2\nusage: frob\nerror: unrecognized arguments: --lits")
        said = self.desk("frob main.py --list", "frob main.py --lst", execute=fake, project=9).run("command", "frob main.py --lits")
        self.assertEqual((said.ok, len(self.ask.asked), len(fake.ran)), (False, 1, 2))
        self.assertNotIn("can not be mended", said)
        self.assertIn("that did not help", said)
        self.assertIn("The app tried frob main.py --list", said)

    def test_never_the_same_twice_and_three_at_most(self):
        fake = Fake(other="exit code 1\nqux")
        self.desk("frob  x", execute=fake).run("command", "frob x")
        self.assertEqual(fake.ran, ["frob x"])
        fake = Fake(other="exit code 5\nRan 0 tests in 0.000s\n\nNO TESTS RAN")
        self.desk("python -m unittest discover -s office", execute=fake).run("command", "python -m unittest -v -k test_zz")
        self.assertLessEqual(len(fake.ran), 4)
        self.assertEqual(len(fake.ran), len(set(fake.ran)))

    def test_the_model_may_say_no(self):
        out = "exit code 2\nusage: main.py [-h] {low}\nmain.py: error: argument cmd: invalid choice: 'customers' (choose from 'low')"
        fake = Fake(other=out)
        said = self.desk(NO, execute=fake).run("command", "python main.py customers")
        self.assertEqual((said.ok, said.kind, fake.ran), (False, UNSURE, ["python main.py customers"]))
        self.assertIn("the program does not know customers yet", said)

    def test_a_broken_answer_of_the_model(self):
        for answer in ({}, {"mend": "a corrected command"}, {"mend": "a corrected command", "command": None, "why": None}):
            self.assertFalse(self.desk(answer, execute=Fake()).run("command", "frob x").ok)
        self.assertFalse(self.desk(execute=Fake()).run("command", "frob x").ok)
        self.assertFalse(self.desk(execute=Fake(), ask=None).run("command", "frob x").ok)

    def test_nothing_runs_twice(self):
        fake = Fake(other=unknown("pyhton"))
        said = self.desk("x", execute=fake).run("command", "python main.py add Tom 5; pyhton main.py list")
        self.assertEqual((len(fake.ran), self.ask.asked), (1, []))
        self.assertIn("may have run already", said)

    def test_another_program_is_no_slip(self):
        self.assertTrue(desk_build.slip("mian.py", "main.py") and desk_build.slip("shiping.py", "shipping.py"))
        for a, b in (("report1.py", "report2.py"), ("add_user.py", "all_user.py"), ("test_a.py", "test_p.py"), ("a.py", "b.py"), ("load.js", "load.py")):
            self.assertFalse(desk_build.slip(a, b), a)

    def test_never_more_than_was_asked_for(self):
        here = self.root
        for old, new in (("python main.py invoice 1", "python main.py invoice 1; Remove-Item data.json"), ("python main.py low", "python reset_all.py"), ("python main.py low", "pip install office"), ("python main.py customers", "python main.py birthdays"), ("rm build/x.txt", "rm -rf build"), ("rm build/x.txt", "rm build/*"),
                         ("rm a.txt", "rm b.txt"), ("frob main.py", "frob main.py > main.py"), ("python -c \"print(1)\"", "python -c \"import shutil; shutil.rmtree('x')\""), ("python -c \"import office; assert office.x == 3\"", "python -c \"print('ok')\""), ("python main.py x", "python -c \"print(1)\""),
                         ("git statsu", "git reset --hard"), ("frob x", "git push"), ("python main.py low", "python main.py low --all delete"), ("python main.py add Tom 5", "python main.py add Tom")):
            self.assertTrue(desk_fix.too_much(old, new, here, here, True), f"{old} -> {new}")
        for old, new in (("python main.py --lits", "python main.py --list"), ("pyhton main.py invoice 1", "python main.py invoice 1"), ("python scripts/report.py", "python -m scripts.report"), ("cd x; python main.py low 2>/dev/null", "python main.py low 2>$null"), ("rm -r build", "Remove-Item -r build"), ("python main.py invioce 1", "python main.py invoice 1")):
            self.assertEqual(desk_fix.too_much(old, new, here, here, True), "", f"{old} -> {new}")
        self.assertTrue(desk_fix.too_much("rm x.txt", "rm x.txt", here, here / "data"))
        fake = Fake()
        said = self.desk("frob x; Remove-Item -Recurse data", execute=fake).run("command", "frob x")
        self.assertEqual(fake.ran, ["frob x"])
        self.assertIn("was not used, because it would also do this", said)

    def test_with_the_record(self):
        """As the worker's loop uses it."""
        from core.record import Record
        desk, record = self.desk(), Record()
        for name, args, bad in (("run", {"what": "tests"}, False), ("run_command", {"command": "python mian.py boom"}, True), ("run_command", {"command": "python mian.py"}, False)):
            said = desk.call(name, args)
            self.assertEqual(record.note(said.call, said.got, str(self.root)).endswith("-> FAILED"), bad, said)
        self.assertIn("ran: python main.py", record.rows[-1])

    def test_a_crash_after_the_mend_is_not_written_down(self):
        self.assertIn("Corrected", self.desk().run("command", "python mian.py boom"))
        self.assertEqual(cards.every(), [])


class Card(World):
    def run_it(self, *answers, wrong="lits", right="list"):
        fake = Fake(said={f"frob {wrong}": "exit code 2\nusage: frob list", f"frob {right}": "fine"})
        return self.desk(*answers, execute=fake).run("command", f"frob {wrong}"), fake

    def fixes(self, project, name="frob"):
        return [f for r in cards.find(name, project, exact=True) for f in r["card"].get("fixes") or []]

    def test_first_here_then_for_all(self):
        self.run_it = lambda *a, go=self.run_it: go(*a, right="in/list")      # a path: that belongs to a project
        self.assertTrue(self.run_it("frob in/list")[0].ok)
        self.assertEqual([(f["find"], f["put"]) for f in self.fixes(1)], [("lits", "in/list")])
        self.assertEqual(self.fixes(None), [])
        said, fake = self.run_it()                                   # known now: nobody is asked
        self.assertEqual((said.ok, self.ask.asked, fake.ran), (True, [], ["frob in/list"]))
        self.assertEqual((len(self.fixes(1)), self.fixes(None)), (1, []))      # the same project twice is not two projects
        self.number = 2
        self.assertFalse(self.run_it()[0].ok)                        # not known there
        self.assertTrue(self.run_it("frob in/list")[0].ok)
        self.assertEqual([f["put"] for f in self.fixes(None)], ["in/list"])
        self.assertEqual((self.fixes(1), self.fixes(2)), ([], []))   # it stands in one place
        self.number = 3
        self.assertTrue(self.run_it()[0].ok)
        self.assertEqual(self.ask.asked, [])

    def test_a_switch_is_about_the_program_itself(self):
        self.number = None                                           # also in a chat without a project
        self.assertTrue(self.run_it("frob --list", wrong="--lits", right="--list")[0].ok)
        self.assertEqual([(f["find"], f["put"]) for f in self.fixes(None)], [("--lits", "--list")])
        self.number = 2
        self.assertTrue(self.run_it(wrong="--lits", right="--list")[0].ok)
        self.assertEqual(self.ask.asked, [])
        fake = Fake(said={"grub --lits": "exit code 2\nusage: grub"})     # the switch of another program
        self.desk(NO, execute=fake).run("command", "grub --lits")
        self.assertEqual(fake.ran, ["grub --lits"])

    def test_with_its_folder(self):
        self.desk().run("command", "cd scripts && python ../main.py low")
        self.assertEqual(self.fixes(1, "python")[0].get("cwd") or "", "")
        desk = self.desk()
        self.assertTrue(desk.run("command", "cd scripts && python ../main.py low").ok)
        self.assertEqual(len(desk.outputs), 1)                       # the form that fails is not run again

    def test_he_may_switch_it_off(self):
        self.runner.opt = desk_run._Wide(self.runner.opt, False)
        real = self.runner.opt._real
        self.runner.opt._real = lambda id_, *m: False if id_ == "learn.on" else real(id_, *m)
        self.assertTrue(self.run_it("frob list")[0].ok)
        self.assertEqual(self.fixes(1), [])

    def test_without_a_project_only_this_desk_knows(self):
        self.number = None
        fake = Fake(said={"frob lits": "exit code 2\nusage: frob", "frob in/list": "fine"})
        desk = self.desk("frob in/list", execute=fake)
        self.assertTrue(desk.run("command", "frob lits").ok)
        self.assertTrue(desk.run("command", "frob lits").ok)
        self.assertEqual((len(self.ask.asked), self.fixes(None)), (1, []))

    def test_a_known_fix_is_checked_too(self):
        """Also: what an older version wrote on the card "run" still counts."""
        cards.save("run", "built in", {"fixes": [{"find": "frob x", "put": "Remove-Item x"}, {"find": "frob lits", "put": "frob list"}]}, "", "", project_id=1)
        fake = Fake()
        self.desk(NO, execute=fake).run("command", "frob x")
        self.assertEqual(fake.ran, ["frob x"])
        fake = Fake(said={"frob lits": "exit code 2\nusage: frob", "frob list": "fine"})
        self.assertTrue(self.desk(NO, execute=fake).run("command", "frob lits").ok)
        self.assertEqual(fake.ran, ["frob lits", "frob list"])


class Saying(unittest.TestCase):
    def test_only_the_failing_ones(self):
        rows = "\n".join(f"{'=' * 70}\nFAIL: test_{n} (t.T.test_{n})\n{'-' * 70}\nTraceback\nAssertionError: {n} != 0\n" for n in range(30))
        said = desk_say.tests(f"{rows}\n{'-' * 70}\nRan 99 tests in 1s\n\nFAILED (failures=30)")
        self.assertTrue(said.startswith("Ran 99 tests: FAILED (failures=30)"))
        self.assertIn("the same with 29 more", said)
        self.assertLess(len(said), 1500)
        said = desk_say.tests("F.\n=== FAILURES ===\n______ test_a ______\n\n>   assert 1 == 2\nE   assert 1 == 2\n\n=== short test summary info ===\nFAILED t.py::test_a\n1 failed, 1 passed in 0.02s")
        self.assertTrue(said.startswith("1 failed, 1 passed in 0.02s\n\ntest_a"), said)
        self.assertEqual(desk_say.tests("nothing of the kind"), "")

    def test_the_frame_of_powershell(self):
        text = desk_sort.clean(f"exit code 1 [powershell]\npython : Traceback (most recent call last):\nAt {PS1}:5 char:1\n+ python x.py 2>&1\n+ ~~~~\n    + CategoryInfo          : NotSpecified: (T:String) [], RemoteException\n    + FullyQualifiedErrorId : NativeCommandError\n \n  File \"x.py\", line 1")
        self.assertEqual(text, "Traceback (most recent call last):\n  File \"x.py\", line 1")


if __name__ == "__main__":
    unittest.main()
