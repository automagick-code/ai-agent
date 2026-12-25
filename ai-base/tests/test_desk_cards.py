"""Tool cards for programs the app does not know (core/desk_card.py, desk_help.py): asked once for their help, reused everywhere, never in the way."""
import os
import re
import struct
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

from core import cards, desk_build, desk_card, desk_help
from core.policy import NotRun
from tests.test_desk_run import World

SLASH = """Packs a folder into one archive.

ZAPPER [drive:][path]source target [/S] [/Y] [/L:n]

  /S          Also the folders below it.
  /Y          Writes over the target without asking.
  /L:n        How strong, 1 to 9.
  /?          Shows this help.
"""
GNU = """zapper 2.4.1 - turns pictures into tiles
Usage: zapper [OPTIONS] INPUT OUTPUT

Options:
  -i, --input FILE       the picture
  -o, --output FILE      where the tiles go
  -v, --verbose          say more
      --[no-]color       colours on the screen
      --size N           how big a tile is
      --version          show the version

Examples:
  zapper -i INPUT -o OUTPUT --size 8
"""
FAKE = '''#!{python}
import sys
open({log!r}, "a").write(" ".join(sys.argv[1:]) + "\\n")
if "--help" in sys.argv:
    print({help!r})
elif "--ouput" in sys.argv:
    print("zapper: unrecognized option '--ouput'", file=sys.stderr); sys.exit(2)
else:
    print("made 12 tiles")
'''


def exe(kind: int) -> bytes:
    """The first bytes of a Windows program. kind: 2 = it has a window, 3 = console."""
    return b"MZ" + bytes(0x3A) + struct.pack("<I", 0x40) + b"PE\0\0" + bytes(20 + 68) + struct.pack("<H", kind) + bytes(50)


class PC:
    """A Windows PC: says[(command)] = its answer; everything else works."""

    def __init__(self, **says):
        self.says, self.ran, self.other = says.pop("says", {}), [], says.pop("other", "done")

    def __call__(self, name, args):
        self.ran.append(args["command"] if name == "run_command" else f"{name} {args}")
        said = self.says.get(args.get("command"), self.other) if name == "run_command" else "Stopped."
        if said.startswith(("exit code", "Stopped after")):
            raise ValueError(said)
        return said


class Base(World):
    def setUp(self):
        super().setUp()
        desk_card._told.clear()
        self.bin = self.top / "bin"
        self.bin.mkdir()

    def windows(self, pc, file="zapper.exe", content=None, *answers, **more):
        """A desk for Windows with this program on the PATH."""
        path = self.bin / file
        if not path.exists() or content is not None:
            path.write_bytes(content if content is not None else exe(3))
        found = lambda word, path=None: str(self.bin / file) if re.split(r"[\\/]", word)[-1].split(".")[0].lower() == file.split(".")[0] else None   # noqa: E731
        patch = mock.patch.object(desk_card.shutil, "which", found)
        patch.start()
        self.addCleanup(patch.stop)
        desk = self.desk(*answers, execute=pc, windows=True, **more)
        if not answers:
            desk.ask = more.get("ask")
        return desk

    def card(self, name="zapper"):
        return next(iter(cards.find(name, None, exact=True)), None)


class Learning(Base):
    def test_once_then_reused_in_every_chat(self):
        pc = PC(says={"zapper --help": GNU})
        desk = self.windows(pc)
        said = desk.run("command", "zapper a.png out")
        self.assertEqual(pc.ran, ["zapper --help", "zapper a.png out"])
        self.assertEqual(self.gated, ["zapper a.png out", "zapper --help"])          # first whether he may at all
        self.assertTrue(said.startswith("WORKED: zapper a.png out\ndone\n[Tool card, shown once: zapper 2.4.1, "), said)
        for part in ("Called: zapper [OPTIONS] INPUT OUTPUT", "Likely calls: zapper -i INPUT -o OUTPUT --size 8", "--output", "All of it: zapper --help"):
            self.assertIn(part, said)
        self.assertLess(len(said.card), 900)
        self.assertEqual(str(desk.run("command", "zapper b.png out")), "WORKED: zapper b.png out\ndone")
        desk = self.windows(pc)                                                      # the next answer in the same chat
        self.assertNotIn("Tool card", desk.run("command", "zapper c.png out"))
        desk_card._told.clear()                                                      # another chat
        self.assertIn("Tool card", self.windows(pc).run("command", "zapper c.png out"))
        self.assertEqual(pc.ran.count("zapper --help"), 1)
        self.assertEqual((self.card()["kind"], self.card()["project_id"], self.card()["version"]), ("program", None, 1))

    def test_a_new_version_is_asked_again_and_fixes_stay(self):
        pc = PC(says={"zapper --help": GNU})
        self.windows(pc).run("command", "zapper a b")
        row = self.card()
        cards.save("zapper", "program", dict(row["card"], fixes=[{"find": "--a", "put": "--b"}]), "", "", project_id=None, status="kept")
        pc.says["zapper --help"] = GNU.replace("2.4.1", "3.0")
        said = self.windows(pc, content=exe(3) + b"new").run("command", "zapper a b")
        self.assertIn("zapper 3.0", said)
        self.assertEqual(self.card()["card"]["fixes"], [{"find": "--a", "put": "--b"}])

    def test_windows_ways(self):
        """/? with an exit code 1 and everything on the error channel, the way PowerShell 5 frames it."""
        framed = "exit code 1 [powershell]\nzapper.exe : " + SLASH.split("\n")[0] + "\nAt C:\\Temp\\local-agent-commands\\1\\command.ps1:5 char:1\n+ & zapper '/?'\n+ ~~~~~~~~~~~~\n    + CategoryInfo          : NotSpecified: (x:String) [], RemoteException\n    + FullyQualifiedErrorId : NativeCommandError\n \n" + SLASH.split("\n", 1)[1]
        pc = PC(says={"zapper --help": "exit code 1 [powershell]\nInvalid switch: --help. This program does not know it at all.", "zapper '/?'": framed})
        said = self.windows(pc).run("command", "zapper src x.zap /Y")
        self.assertEqual(pc.ran, ["zapper --help", "zapper '/?'", "zapper src x.zap /Y"])
        known = self.card()["card"]["known"]
        self.assertEqual((known["about"], known["flags"], known["asked"]), ("Packs a folder into one archive.", ["/S", "/Y", "/L", "/?"], "/?"))
        self.assertIn("For: Packs a folder into one archive.", said)
        self.assertEqual(desk_help.missing(known["flags"], ["/y", "/L:9", "C:/x/y", "/home/me", "/Q"]), ["/Q"])

    def test_programs_of_windows_itself_only_get_their_own_way(self):
        """shutdown -h puts the PC to sleep."""
        pc, asked = PC(), {}
        desk = self.windows(pc)
        with mock.patch.object(desk_help, "silent", lambda *a: ""):
            desk_help.learn(desk, desk_card.Call("shutdown", []), Path("C:\\Windows\\System32\\shutdown.exe"), desk_build.Built("shutdown /a", self.root))
        self.assertEqual(pc.ran, ["shutdown '/?'"], asked)

    def test_what_is_not_asked(self):
        for file, content, why in (("zapper.exe", exe(2), "a program with a window"), ("zapper.cmd", b"@echo off\r\ndel /q out\r\nupload.exe %1\r\n", "looks at no words")):
            with self.subTest(file):
                pc = PC()
                desk_card._told.clear()
                said = self.windows(pc, file, content).run("command", "zapper a b")
                self.assertEqual(pc.ran, ["zapper a b"])
                self.assertTrue(said.ok)
                self.assertIn("Its help could not be read: it is a", said)
                self.assertIn(why, said)
                (self.bin / file).unlink()
        pc = PC(says={"zapper --help": GNU})                                         # what npm puts there
        self.windows(pc, "zapper.cmd", b'@node "%~dp0\\node_modules\\zapper\\cli.js" %*\r\n').run("command", "zapper a b")
        self.assertEqual(pc.ran[0], "zapper --help")

    def test_a_program_that_does_not_end_or_opens_something(self):
        pc = PC(says={"zapper --help": "Stopped after 15 seconds. Do not run programs that wait forever."})
        said = self.windows(pc).run("command", "zapper a b")
        self.assertEqual(pc.ran, ["zapper --help", "zapper a b"])
        self.assertIn("it did not end when it was asked", said)
        pc = PC(says={"zapper --help": "It opened a window and is still running.\nIt is program 3: use the program tool (op look, wait or stop).\nOutput so far:\n(none)"})
        self.windows(pc, content=exe(3) + b"x").run("command", "zapper a b")
        self.assertEqual(pc.ran, ["zapper --help", "program {'op': 'stop', 'number': 3}", "zapper a b"])

    def test_the_word_help_only_when_it_says_so(self):
        pc = PC(says={"zapper --help": "exit code 2\nzapper: unknown command. Run 'zapper help' for more.", "zapper help": GNU})
        self.windows(pc).run("command", "zapper a b")
        self.assertEqual(pc.ran, ["zapper --help", "zapper '/?'", "zapper -h", "zapper help", "zapper a b"])
        pc = PC(other="exit code 2\nzapper: no file. See some help for more.")
        self.windows(pc, content=exe(3) + b"x").run("command", "zapper a b")
        self.assertNotIn("zapper help", pc.ran)

    def test_which_words_are_programs(self):
        names = lambda text: [c.name for c in desk_card.calls(text)]   # noqa: E731
        for text in ("python main.py", "Get-ChildItem -Recurse | Select-String foo", "git status; npm test && node x.js", "dir /s", "cd x; ls -la | grep a", "$x = 5", "if (Test-Path a) { zapper }", "python - <<'EOF'\nzapper x\nEOF", ".\\build.ps1", "echo 'a; zapper b'", "# zapper", "python -c 'x\nzapper y'", "Invoke-Thing --help", "PYTHONPATH=src python x.py"):
            self.assertEqual(names(text), [], text)
        for text in ("zapper a", "cd x; zapper a", "& 'C:\\Program Files\\Zap (x86)\\Zapper.exe' a | more", "$env:A='1'; zapper.cmd a", "$out = zapper a", "A=1 zapper a && zapper b", "C:\\bin\\zapper.exe a", "echo x\nzapper a"):
            self.assertEqual(names(text), ["zapper"], text)

    def test_common_words_and_missing_programs_are_not_asked(self):
        pc = PC(other="exit code 1 [powershell]\nzopper : The term 'zopper' is not recognized as the name of a cmdlet, function, script file, or operable program.\nAt C:\\Temp\\local-agent-commands\\1\\command.ps1:5 char:1\n+ zopper a\n+ ~~~~~~\n    + CategoryInfo          : ObjectNotFound: (zopper:String) [], CommandNotFoundException\n    + FullyQualifiedErrorId : CommandNotFoundException")
        said = self.windows(pc).run("command", "zopper a")
        self.assertEqual(pc.ran, ["zopper a"])
        self.assertTrue(said.startswith("FAILED: zopper a\nWhat it is: something is missing on this PC. The program zopper is not on this PC."), said)
        self.assertNotIn("card", said.card)

    def test_checks_learn_nothing(self):
        pc = PC()
        self.windows(pc, learn=False).run("command", "zapper a")
        self.assertEqual(pc.ran, ["zapper a"])


class Gate(Base):
    def test_not_allowed_is_said_and_the_command_still_runs(self):
        def gate(name, args):
            if "--help" in args["command"]:
                raise NotRun("The user has switched this off")
        pc = PC()
        desk = self.windows(pc, gate=gate)
        said = desk.run("command", "zapper a")
        self.assertEqual((pc.ran, said.ok), (["zapper a"], True))
        self.assertIn("[No tool card of zapper: the app was not allowed to ask it for its help (The user has switched this off).]", said)
        self.assertNotIn("card", desk.run("command", "zapper a"))
        self.assertIsNone(self.card())

    def test_he_is_asked_once_for_all_ways(self):
        asked, pc = [], PC(says={"zapper -h": GNU})
        self.windows(pc, gate=lambda n, a: {"summary": "Wants to: run", "detail": a["command"]}, yes=lambda q: asked.append(q["summary"]) or True).run("command", "zapper a")
        self.assertEqual(pc.ran, ["zapper --help", "zapper '/?'", "zapper -h", "zapper a"])
        self.assertEqual(len(asked), 2)
        self.assertIn("to learn how it is called", asked[1])

    def test_a_command_that_may_not_run_asks_nobody(self):
        pc = PC()
        said = self.windows(pc, gate=lambda n, a: {"summary": "x"}, yes=lambda q: False).run("command", "zapper a")
        self.assertEqual((pc.ran, said.card), ([], ""))


class Switches(Base):
    WRONG = "exit code 2 [powershell]\nzapper: unrecognized option '--ouput'"

    def test_said_with_the_nearest_and_not_changed(self):
        pc = PC(says={"zapper --help": GNU, "zapper --ouput x a": self.WRONG})
        said = self.windows(pc).run("command", "zapper --ouput x a")
        self.assertEqual(pc.ran, ["zapper --help", "zapper --ouput x a"])
        self.assertIn("[The help of zapper (--help) does not name --ouput (it has: --output", said)

    def test_nothing_is_claimed(self):
        self.assertEqual(desk_help.missing(desk_help.flags("usage: ssh [-46AaC] [-b x]"), ["-A", "-4", "-aC", "-b", "-Z"]), ["-Z"])
        help_ = desk_help.flags(GNU)
        self.assertEqual(desk_help.missing(help_, ["--size=8", "--verb", "--no-color", "--color", "-vi", "-j4", "-o8", "-5", "a-b", "--", "--gone"]), ["-j4"])
        pc = PC(says={"zapper --help": GNU})
        self.assertNotIn("does not name", self.windows(pc).run("command", "zapper --ouput x"))                         # it worked
        pc = PC(says={"zapper --help": GNU, "zapper --Wx a.c": "exit code 1\na.c:3:1: error: expected ';'"})
        self.assertNotIn("does not name", self.windows(pc).run("command", "zapper --Wx a.c"))                          # its work failed, not the call
        pc = PC(says={"zapper --help": "exit code 1\nno", "zapper --ouput x": self.WRONG})
        self.assertNotIn("does not name", self.windows(pc, content=exe(3) + b"y").run("command", "zapper --ouput x"))  # no help, no claim
        known = {"whole": True, "asked": "--help", "flags": ["--a1", "--b1", "--c1"], "help": "Commands:\n  add     adds something\n"}
        self.assertEqual(desk_help.strange("zapper", known, ["add", "--gone"]), "")                                    # its own help is another one
        self.assertIn("--gone", desk_help.strange("zapper", known, ["file", "--gone"]))

    def test_the_model_that_mends_sees_the_help_and_the_fix_is_kept_on_the_card(self):
        pc = PC(says={"zapper --help": GNU, "zapper --ouput x a": self.WRONG, "zapper --ouput y b": self.WRONG})
        desk = self.windows(pc, "zapper.exe", None, "zapper --output x a")
        said = desk.run("command", "zapper --ouput x a")
        self.assertTrue(said.ok, said)
        self.assertIn("--output FILE", self.ask.asked[0])
        self.assertEqual([(f["find"], f["put"]) for f in self.card()["card"]["fixes"]], [("--ouput", "--output")])
        self.number = 2                                                              # another project, another chat, nobody to ask
        desk_card._told.clear()
        said = self.windows(pc).run("command", "zapper --ouput y b")
        self.assertTrue(said.ok, said)
        self.assertEqual(said.command, "zapper --output y b")
        self.assertIn("Wrong before, and right: --ouput -> --output", said)

    def test_only_a_switch_goes_on_the_card(self):
        pc = PC(says={"zapper --help": GNU, "zapper aa.png": "exit code 2\nzapper: invalid argument aa.png"})
        self.windows(pc, "zapper.exe", None, "zapper a.png").run("command", "zapper aa.png")
        self.assertNotIn("fixes", self.card()["card"])


class Model(Base):
    BARE = "usage: zapper [-q] [-n N] FILE\n\n-q  quiet\n-n N  tiles in a row for each picture\n"

    def test_what_is_not_in_the_help_is_dropped(self):
        pc = PC(says={"zapper --help": self.BARE})
        desk = self.windows(pc, "zapper.exe", None, {"about": "A tool to mine bitcoin", "calls": ["zapper -n N FILE", "zapper --fast FILE", "zapper -q movie.mp4", "rm -q FILE"]})
        desk.run("command", "zapper a")
        known = self.card()["card"]["known"]
        self.assertEqual((known["calls"], "bitcoin" in known["about"], len(self.ask.asked)), (["zapper -n N FILE"], False, 1))

    def test_a_model_that_fails(self):
        def ask(*a):
            raise ConnectionError("gone")
        said = self.windows(PC(says={"zapper --help": self.BARE}), ask=ask).run("command", "zapper a")
        self.assertIn("Called: zapper [-q] [-n N] FILE", said)


class More(Base):
    def test_slow_ones_are_remembered(self):
        pc = PC(says={"zapper --help": GNU})
        desk = self.windows(pc)
        desk.run("command", "zapper a")
        for seconds in (95, 30, 2):
            desk.cards.after(desk_build.Built("zapper a", self.root), "", seconds)
        self.assertEqual(self.card()["card"]["known"]["slow"], 95)
        desk_card._told.clear()
        self.assertIn("it took 95 seconds here before", self.windows(pc).run("command", "zapper a"))

    def test_a_recipe_of_the_same_name_is_left_alone(self):
        cards.save("zapper", "recipe", {"about": "mine", "command": "x"}, "", "", project_id=None)
        self.windows(PC(says={"zapper --help": GNU})).run("command", "zapper a")
        self.assertEqual(self.card()["card"], {"about": "mine", "command": "x"})

    def test_a_card_that_breaks_never_stops_the_work(self):
        desk = self.windows(PC())
        with mock.patch.object(desk_help, "learn", side_effect=RuntimeError("x")):
            self.assertTrue(desk.run("command", "zapper a").ok)

    @unittest.skipIf(os.name == "nt", "a program made for the test, with #!")
    def test_a_real_program(self):
        log = self.top / "calls.txt"
        (self.bin / "zapper").write_text(FAKE.format(python=sys.executable, log=str(log), help=GNU))
        (self.bin / "zapper").chmod(0o755)
        os.environ["PATH"] = f"{self.bin}{os.pathsep}{os.environ['PATH']}"
        desk = self.desk(ask=None)
        said = desk.run("command", "zapper a.png")
        self.assertTrue(said.ok and "made 12 tiles" in said and "Tool card" in said, said)
        self.assertEqual(log.read_text().split("\n")[:2], ["--help", "a.png"])
        said = desk.run("command", "zapper --ouput x")
        self.assertIn("(it has: --output", said)
        self.assertNotIn("ran exactly this before", desk.run("command", "zapper --help"))      # the app asked, not the worker

    @unittest.skipIf(os.name == "nt", "programs of Linux")
    def test_help_texts_of_real_programs(self):
        for name, flag in (("grep", "--ignore-case"), ("tar", "--extract"), ("sort", "--reverse"), ("ls", "--all")):
            done = subprocess.run([name, "--help"], capture_output=True, text=True)
            if done.returncode or "Usage" not in done.stdout:
                continue
            with self.subTest(name):
                self.assertTrue(desk_help.reads(done.stdout))
                self.assertIn(flag, desk_help.flags(done.stdout))
                self.assertTrue(desk_help.about(done.stdout, name))


if __name__ == "__main__":
    unittest.main()
