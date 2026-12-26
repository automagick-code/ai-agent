"""What went wrong in the jobs of the night 12-26, each once."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from core import desk_build, desk_sort, errors, plan_parts, policy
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

    def test_it_is_started_that_way(self):
        self.assertIn('desk_start.py" -c "import shop"', desk_build.portable('cd C:\\x; if ($?) { python -c "import shop" }'))
        self.assertIn('desk_start.py" -m unittest', desk_build.portable("python -m unittest"))

    def test_a_module_that_is_not_there(self):
        code, said = self.start("-m", "pytesst")
        self.assertEqual((code, said.strip()), (1, "python: No module named pytesst"))
        why = desk_sort.look("python -m pytest tests -v", "exit code 1 [powershell]\npython: No module named pytest", self.root, self.root)
        self.assertEqual(why.kind, desk_sort.MISSING)
        self.assertIn("unittest", why.why)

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

    def test_his_program_is_not_swapped_in_silence(self):
        self.assertIn("ask him", plan_parts.parts("get_ready", "Get frobnicate")[0])


class Switches(Base):
    def test_find_goes_by_the_switch_of_searching(self):
        from core import agent_tools
        self.assertIsNone(agent_tools.gate(self.access, "find", {"what": "x", "where": "."}))
        self.new(**{"tool.search_files": "off"})
        with self.assertRaises(policy.NotRun):
            agent_tools.gate(self.access, "find", {"what": "x"})

    def test_libraries_are_his_to_say(self):
        from core import agent_tools
        self.assertTrue(agent_tools.gate(self.access, "run_command", {"command": "python -m pip install fpdf2"}))


if __name__ == "__main__":
    unittest.main()
