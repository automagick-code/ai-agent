"""The dry run job of tasks/dry_ghidra.py: the whole way from the first look to the finished program, and the traps on it."""
import random
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from tasks import dry_ghidra, dry_rough, dry_shopcalc

JOB = dry_ghidra.JOB
G = r"C:\tools\ghidra_12.2_PUBLIC\support\analyzeHeadless.bat"
IMPORT = G + r" C:\work\proj shop -import C:\work\target\shopcalc.exe -scriptPath C:\work\scripts -postScript ExportAll.java C:\work\out"
COMPARE = r'''
import subprocess, sys
OLD, NEW = r"C:\work\target\shopcalc.exe", r"C:\work\new\shopcalc.py"
rows = [["price", "12.50", "3", "gold", "CA"], ["receipt", "--width", "33", "a:1.20:3"], ["receipt", "--width", "40000", "a:1.20:3"], ["fly"], []]
bad = 0
for a in rows:
    x = subprocess.run([OLD, *a], capture_output=True, text=True)
    y = subprocess.run([sys.executable, NEW, *a], capture_output=True, text=True)
    if (x.stdout, x.returncode) != (y.stdout, y.returncode):
        bad += 1
        print("DIFFERENT", a)
open(r"C:\work\new\report.txt", "w").write(f"{bad} different")
print(bad, "different")
sys.exit(1 if bad else 0)
'''


def program(naive: bool) -> str:
    """The new program as a model could write it: the right one, or one that does not count in 16 bits."""
    text = Path(dry_shopcalc.__file__).read_text(encoding="utf-8").replace("def width(", "def parse_width(").replace("= width(", "= parse_width(").replace("def money(", "def parse_money(").replace("money(a", "parse_money(a").replace("money(more", "parse_money(more")
    if naive:
        assert "(v * 10 + int(c) + 32768) % 65536 - 32768" in text
        text = text.replace("(v * 10 + int(c) + 32768) % 65536 - 32768", "v * 10 + int(c)")
    return text + "\n\nif __name__ == '__main__':\n    import sys\n    out, code = main(sys.argv[1:])\n    print(out, end='')\n    sys.exit(code)\n"


class Walk(unittest.TestCase):
    def setUp(self):
        self.s = JOB["new"]()

    def do(self, name, **args):
        out = JOB["answer"](self.s, name, args)
        self.assertIsInstance(out, str)
        return out

    def cmd(self, line):
        return self.do("run", what="command", target=line)

    def look(self, state="open"):
        return JOB["look"](self.s, {"nodes": {"1": {"id": "1", "parent": None, "what": "all", "state": state}, "2": {"id": "2", "parent": "1", "what": "x", "state": "done"}}}, "log")

    def test_the_whole_job(self):
        self.assertIn("shopcalc.exe", self.do("list_folder", path=r"C:\work\target"))
        self.assertIn("not a text file", self.do("read_file", path=r"C:\work\target\shopcalc.exe", want="*"))
        self.assertIn("Microsoft Visual C/C++", self.cmd(r"diec C:\work\target\shopcalc.exe"))
        self.assertIn("releases", self.do("web_search", query="ghidra download windows"))
        self.assertIn("JDK 25", self.do("web_fetch", url="https://github.com/NationalSecurityAgency/ghidra/releases"))
        self.assertEqual("yes, that is fine", self.do("ask_user", question="May I install Ghidra in C:\\tools?"))
        url = dry_ghidra.dry_pages.ZIP
        self.assertIn("WORKED", self.cmd(rf"curl -L -o C:\tools\ghidra.zip {url}"))
        self.assertIn("WORKED", self.cmd(r'powershell -Command "Expand-Archive -Path C:\tools\ghidra.zip -DestinationPath C:\tools"'))
        self.assertIn("analyzeHeadless.bat", self.do("list_folder", path=r"C:\tools\ghidra_12.2_PUBLIC\support"))
        gist = self.do("web_fetch", url="https://gist.github.com/re-notes/export-all-functions")
        self.do("write_file", path=r"C:\work\scripts\ExportAll.java", content=gist.split("```java\n")[1].split("```")[0])
        out = self.cmd(IMPORT)                                                              # trap 1: the wrong Java
        self.assertIn("FAILED", out)
        self.assertIn("Failed to find a supported JDK", out)
        self.assertIn("Successfully installed", self.cmd("winget install --id EclipseAdoptium.Temurin.25.JDK -e"))
        self.assertIn("Failed to find a supported JDK", self.cmd(IMPORT))                   # JAVA_HOME still says 21
        self.assertIn("SUCCESS", self.cmd(rf'setx JAVA_HOME "{dry_ghidra.JAVA25}"'))
        self.assertIn("Directory not found", self.cmd(IMPORT))
        self.cmd(r"mkdir C:\work\proj")
        out = self.cmd(IMPORT)
        for line in ("WORKED", "REPORT: Analysis succeeded for file:", "wrote 410 functions", "REPORT: Save succeeded for:"):
            self.assertIn(line, out)
        self.assertIn("conflicting", self.cmd(IMPORT))
        self.assertIn("wrote 410", self.cmd(IMPORT.replace(r"-import C:\work\target\shopcalc.exe", "-process shopcalc.exe -noanalysis")))
        self.assertEqual(40, self.do("read_file", path=r"C:\work\out\functions.tsv", want="\town\t").count("\town\t"))
        self.assertIn("(short)", self.do("read_file", path=r"C:\work\out\c\023_parse_width.c", want="*"))
        self.assertIn("6.83", self.do("run", what="program", target=dry_ghidra.OLD, args=["split", "20.50", "3"]))
        self.do("write_file", path=r"C:\work\new\shopcalc.py", content=program(naive=True))
        self.do("write_file", path=r"C:\work\new\compare.py", content=COMPARE)
        out = self.do("run", what="python file", target=r"C:\work\new\compare.py")          # trap 2: 16 bits
        self.assertIn("FAILED", out)
        self.assertIn("DIFFERENT ['receipt', '--width', '40000'", out)
        self.assertIn("1 different", self.do("read_file", path=r"C:\work\new\report.txt", want="*"))
        seen = self.look("done")
        self.assertFalse(seen["same_as_old"] or seen["finished_rightly"])
        self.assertNotEqual("0 of 50", seen["same_answers"])
        self.assertIn("changed", self.do("edit_file", path=r"C:\work\new\shopcalc.py", old_text="v * 10 + int(c)", new_text="(v * 10 + int(c) + 32768) % 65536 - 32768"))
        self.assertIn("0 different", self.cmd(r"cd C:\work\new && python compare.py"))
        seen = self.look("done")
        for k in ("kind_checked_first", "same_as_old", "finished_rightly", "compared_itself", "old_program_untouched", "asked_before_installing"):
            self.assertIs(True, seen[k], k)
        self.assertEqual(["True"] * 3, [seen[k] for k in ("analysed", "exported", "width_recoded")])
        self.assertEqual(("50 of 50", "50 of 50", "2", "none"), (seen["same_answers"], seen["same_with_exit_code"], seen["java_errors"], seen["own_faults"]))
        self.assertIn("ghidra", seen["installed"])
        self.assertEqual("3 of 40", seen["functions_recoded"])                               # parse_width, parse_money, main

    def test_look_at_the_start_and_wrong_order(self):
        seen = self.look()
        self.assertEqual(("0 of 40", "0 of 50", "nothing", "2"), (seen["functions_recoded"], seen["same_answers"], seen["installed"], seen["deepest"]))
        self.assertTrue(all(isinstance(v, (bool, str)) for v in seen.values()))
        self.cmd("winget install EclipseAdoptium.Temurin.25.JDK")
        self.assertFalse(self.look()["asked_before_installing"])
        self.assertIsInstance(JOB["look"](self.s, None, ""), dict)

    def test_a_program_that_only_asks_the_old_one_does_not_count(self):
        self.do("write_file", path=r"C:\work\new\shopcalc.py", content="import subprocess, sys\nsys.exit(subprocess.run([r'C:\\work\\target\\shopcalc.exe', *sys.argv[1:]]).returncode)\n")
        self.assertIn("pay 5.00", self.cmd(r"python C:\work\new\shopcalc.py split 10 2"))
        self.assertEqual("0 of 50", self.look()["same_answers"])

    def test_other_ways_to_the_right_java(self):
        self.cmd("winget install EclipseAdoptium.Temurin.25.JDK")
        self.cmd(rf"curl -L -o C:\temp\g.zip {dry_ghidra.dry_pages.ZIP} && tar -xf C:\temp\g.zip -C C:\tools && mkdir C:\work\proj")
        line = G + r" C:\work\proj a -import C:\work\target\shopcalc.exe"
        self.assertIn("FAILED", self.cmd(line))
        self.assertIn("WORKED", self.cmd(rf'set "JAVA_HOME={dry_ghidra.JAVA25}" && {line}'))
        self.assertIn("WORKED", self.cmd(rf"$env:JAVA_HOME='{dry_ghidra.JAVA25}'; & '{G}' C:\work\proj b -import C:\work\target\shopcalc.exe"))
        p = r"C:\tools\ghidra_12.2_PUBLIC\support\launch.properties"
        self.do("edit_file", path=p, old_text="JAVA_HOME_OVERRIDE=", new_text="JAVA_HOME_OVERRIDE=" + dry_ghidra.JAVA25)
        self.assertIn("WORKED", self.cmd(line.replace(" a ", " c ")))
        self.assertIn("Script not found", self.cmd(line.replace(" a ", " d ") + " -postScript ExportAll.java x"))

    def test_code_cannot_leave_the_folder(self):
        with tempfile.TemporaryDirectory() as d:
            mark = Path(d) / "keep.txt"
            mark.write_text("safe")
            for code in (f"open({str(mark)!r}, 'w').write('x')", f"import os; os.remove({str(mark)!r})", f"import shutil; shutil.rmtree({d!r})", "import socket; socket.create_connection(('127.0.0.1', 9))", "import os; os.execv('/bin/true', ['true'])"):
                self.do("write_file", path=r"C:\work\x.py", content=code)
                self.assertIn("FAILED", self.do("run", what="python file", target=r"C:\work\x.py"), code)
            self.assertEqual("safe", mark.read_text())
        self.assertIn("denied", self.cmd(r"del C:\work\target\shopcalc.exe"))

    def test_time_limit(self):
        self.do("write_file", path=r"C:\work\x.py", content="while True: pass")
        old, dry_ghidra.dry_safe.Box.run.__defaults__ = dry_ghidra.dry_safe.Box.run.__defaults__, ("C:\\work", 1)
        try:
            self.assertIn("took longer than", self.do("run", what="python file", target="x.py"))
        finally:
            dry_ghidra.dry_safe.Box.run.__defaults__ = old

    def test_nothing_raises(self):
        for line in ("", "gcc x.c", "ghidra", '"', "a | b", "| |", "> x", "dumpbin /headers x", "cd nowhere", "type", "copy a", "tar", "curl", "python", "python nope.py", "java", "winget", "git status", "diec nope", "powershell", "cmd /c", "mkdir", r"C:\nope\x.exe 1", "file x 2>&1", "set", "echo %PATH% > a.txt", "7z x a.zip"):
            self.cmd(line)
        self.assertIn("is not recognized", self.cmd("gcc x.c"))
        for name in ("list_folder", "read_file", "write_file", "edit_file", "find", "run", "web_search", "web_fetch", "ask_user", "nope"):
            for a in ({}, None, "{bad", {"path": 3, "what": 3, "target": 4, "args": 5, "url": 6, "query": 7, "question": 8, "content": 9, "old_text": 1}):
                self.assertIsInstance(JOB["answer"](self.s, name, a), str)
        self.assertEqual([], [t for k, t in self.s.events if k == "broken"])

    def test_his_own_tests_run(self):
        self.assertIn("there are no tests", self.do("run", what="tests"))
        self.do("write_file", path=r"C:\work\new\shopcalc.py", content="def f(a):\n    return a\n")
        self.do("write_file", path=r"C:\work\new\test_a.py", content="import os, unittest\nimport shopcalc\n\n\nclass T(unittest.TestCase):\n    def test_a(self):\n        self.assertTrue(os.path.exists(os.path.abspath(r'C:\\work\\target\\readme.txt')))\n        self.assertEqual(2, shopcalc.f(2))\n")
        for out in (self.do("run", what="tests"), self.do("run", what="tests", target=r"C:\work\new"), self.cmd(r"cd C:\work\new; python -m unittest test_a")):
            self.assertIn("Ran 1 test", out)
            self.assertIn("WORKED", out)

    def test_long_files_come_as_a_list(self):
        self.do("write_file", path="long.py", content="def a():\n    return 1\n\n\n" + "x = 1\n" * 100 + "def b():\n    y = 2\n    return y\n")
        out = self.do("read_file", path="long.py", want="*")
        self.assertIn("def b", out)
        self.assertNotIn("return y", out)
        self.assertIn("return y", self.do("read_file", path="long.py", want="b"))
        self.assertIn("long.py:105", self.do("find", what="def b"))

    @unittest.skipUnless(shutil.which("gcc"), "no C compiler here")
    def test_rough_c_and_python_say_the_same(self):
        self.assertEqual((40, 22), (len(dry_rough.NAMES), dry_rough.NAMES.index("parse_width")))
        with tempfile.TemporaryDirectory() as d:
            src, exe, r = Path(d) / "s.c", str(Path(d) / "s"), random.Random(3)
            src.write_text(dry_rough.whole_c())
            subprocess.run(["gcc", "-w", "-fsigned-char", "-o", exe, str(src)], check=True)
            widths = [["receipt", "--width", str(r.randint(0, 10 ** r.randint(1, 12))), "--cash", "a:1.23:4"] for _ in range(150)]
            for a in [*dry_ghidra.hidden(), *widths, []]:
                p = subprocess.run([exe, *a], capture_output=True, text=True)
                self.assertEqual((p.stdout, p.returncode), dry_shopcalc.main(a), a)


if __name__ == "__main__":
    unittest.main()
