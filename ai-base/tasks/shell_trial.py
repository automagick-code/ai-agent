"""Runs the kinds of commands that really went wrong (the saved chats of 12-14) in cmd, in PowerShell and in Auto, and counts.
Changes nothing: it works in a temporary folder.   python tasks/shell_trial.py"""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core import shell  # noqa: E402
from core.options import Options  # noqa: E402

TRIES = ["python --version | head -5", "type a.txt | head -2", "echo one; echo two", "python --version; echo done", "cd . && python --version",
         'python -c "print(1)"', "python -c \"import os; print('a b')\"", 'python -c "print(\\"x\\")"', "ls", "ls -la", "cat a.txt", "rm b.txt", "dir /b", "dir /s /b *.txt",
         "findstr /n one a.txt", "echo a^&b", "python --version 2>nul", "echo %PATH%", "grep one a.txt", "Get-ChildItem | Select-Object -First 1"]

if __name__ == "__main__":
    total = {}
    print(f"{'command':48} cmd   powershell  auto")
    for command in TRIES:
        line = []
        for which in ("cmd", "powershell", "auto"):
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
                for name in ("a.txt", "b.txt"):
                    Path(folder, name).write_text("one\ntwo\nthree\n")
                try:
                    shell.run(command, Path(folder), 30, Options({"agent": {"run.shell": which}}))
                    good = True
                except ValueError:
                    good = False
            total[which] = total.get(which, 0) + good
            line.append("ok " if good else "-  ")
        print(f"{command:48} {line[0]}   {line[1]}         {line[2]}")
    print(f"\nWorked, of {len(TRIES)}: " + ", ".join(f"{k} {v}" for k, v in total.items()))
