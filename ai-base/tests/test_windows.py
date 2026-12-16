"""What only Windows can show: PowerShell and cmd, programs left running, and a window nobody clicks. Skipped elsewhere."""
import os
import tempfile
import time
import unittest
from pathlib import Path

from core import places, procs, shell
from core.options import Options

from . import test_tools3


@unittest.skipUnless(os.name == "nt", "only on Windows")
class Windows(test_tools3.Base):
    def sh(self, command, **args):
        return self.do("run_command", command=command, **args)

    def test_both_ways_of_writing(self):
        here = Path(tempfile.gettempdir())
        for command, want in (("echo hi", "hi"), ("echo one && echo two", "two"), ("Write-Output (1+2)", "3"), ("$a = 5; echo $a; echo $a", "5\n5"),
                              ("echo %OS%", "Windows"), ('python -c "print(6*7)"', "42"), ("cd /d %TEMP% && cd", here.name)):
            self.assertIn(want.lower(), shell.run(command, here).lower(), command)

    def test_failing_is_noticed(self):
        here = Path(tempfile.gettempdir())
        for command in ("exit 3", 'python -c "raise SystemExit(4)"', "no_such_program_here", "Get-Item no_such_file_here", "dir /b no_such_file_here"):
            with self.assertRaises(ValueError, msg=command):
                shell.run(command, here)
        shell.run('python -c "import sys; sys.stderr.write(\'only a remark\')"', here)

    def test_files_and_undo(self):
        self.put("a.txt", "one")
        out = self.sh("Set-Content b.txt new; Remove-Item a.txt")
        self.assertIn("created 1 (b.txt)", out)
        self.assertIn("deleted 1 (a.txt)", out)
        from core import undo
        undo.switch(self.base, "c", self.changes.event()["id"])
        self.assertEqual((self.root / "a.txt").read_text(), "one")
        self.assertFalse((self.root / "b.txt").exists())

    def test_a_window_is_reported_and_can_be_closed(self):
        opt = Options({"agent": {"run.window": 3}})
        started = time.monotonic()
        said = shell.run("Add-Type -AssemblyName System.Windows.Forms; [System.Windows.Forms.MessageBox]::Show('Really do it?', 'A test')", self.root, 40, opt)
        self.assertEqual(said.state, "running")
        self.assertLess(time.monotonic() - started, 30)
        self.assertIn("A test", said)
        self.assertIn("Really do it?", said)
        self.assertIn("Stopped", shell.program("stop"))

    def test_programs_and_places(self):
        self.assertIn(os.getpid(), procs.family(os.getpid()))
        self.assertEqual(places.system(os.environ["SystemRoot"]), "windows")
        self.assertIsInstance(places.installed(), list)


if __name__ == "__main__":
    unittest.main()
