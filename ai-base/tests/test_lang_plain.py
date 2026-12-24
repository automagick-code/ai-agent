"""What the runs of 12-24 showed: the way a command is started, and which work is no programming."""
import unittest

from core import shell
from core.lang.pieces.plan import v1 as plan
from tests.test_lang_recipes import SORT, Ready


class Shell(unittest.TestCase):
    def test_which_shell(self):
        for line, want in (("python a.py 2.50; python a.py sum || exit 0", "powershell"), (".\\backup.ps1 -From a && python b.py", "powershell"), ("a.exe && b.exe", "cmd"), ("if not exist x md x", "cmd"),
                           ("echo \"a;b\" && dir /b", "cmd"), ("python a.py", "powershell")):
            self.assertEqual(shell.choose(line), want, line)

    def test_and_or(self):
        self.assertEqual(shell._and("a && b && c"), "a; if ($?) { b; if ($?) { c } }")
        self.assertEqual(shell._and("a 1; b || exit 0"), "a 1; b; if (-not $?) { exit 0 }")
        self.assertEqual(shell._and("echo 'x || y; z'"), "echo 'x || y; z'")
        self.assertEqual(shell._and("foreach ($i in 1..3) { a; b }"), "foreach ($i in 1..3) { a; b }")


class Plain(Ready):
    def test_groups_he_names(self):
        self.file("in/cat.jpg"), self.file("in/a.pdf"), self.file("in/todo.txt")
        kind = {**SORT, "folder": "in", "by": "kind of file"}
        named = {**kind, "by": "groups", "groups": [{"to": "pictures", "files": ["*.jpg"]}, {"to": "papers", "files": ["*.pdf"]}], "leave": ["todo.txt"]}
        rows = [kind, named]
        out = self.ready("sort files", lambda q: rows.pop(0) if len(rows) > 1 else rows[0], "tidy up in: pictures into in/pictures, papers into in/papers. the todo stays")
        self.assertEqual(out["is"], "done", out)
        self.assertEqual(sorted(self.here()), ["in/papers/a.pdf", "in/pictures/cat.jpg", "in/todo.txt"])

    def test_no_program_for_a_line_in_a_file(self):
        class S:
            pass
        self.file("server.ini", "port = 8080"), self.file("tool.py", "print(1)")
        s = S()
        s.job = self.job(path=self.top / "x.json")
        rows = [{"what": w, "how": "code"} for w in ("In server.ini, change the port from 8080 to 9090", "Write a polite letter into complaint.txt", "Change the port in tool.py", "write a program that adds up list.csv")]
        self.assertEqual([x["how"] for x in plan.no_code(s, rows)], ["do", "output", "code", "code"])


if __name__ == "__main__":
    unittest.main()
