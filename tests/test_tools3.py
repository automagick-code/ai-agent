"""T1: permissions by place, think twice, the user's list, the check before and after a command, trash, clear answers."""
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from core import agent_tools, errors, held, important, kinds, options, permissions, places, runner, shell, trash, undo, watch
from core.policy import NotRun


def setUpModule():
    """The soft no before a question has tests of its own (test_switches.py); here the question comes at once."""
    from unittest import mock as _mock
    from core import asking
    p = _mock.patch.object(asking, "soften", lambda access, name, args, question: question)
    p.start()
    unittest.addModuleCleanup(p.stop)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        top = Path(self.tmp.name).resolve()
        self.base, self.root = top / "app", top / "work"
        self.root.mkdir()
        (self.base / "config").mkdir(parents=True)
        self.settings = {"folders": [str(self.root)]}
        important.forget()
        runner._ran.clear()
        self.new()

    def new(self, **agent):
        self.settings["agent"] = agent
        app = mock.Mock(base=self.base)
        app.settings.load = lambda: self.settings
        self.access = permissions.Access(app, "c")
        self.changes = undo.Changes(self.base, "c")
        self.desk = runner.Runner(self.base, self.access, self.changes)

    def put(self, name, text="x"):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def do(self, tool, /, **args):
        """As the loop does it: the rules first, then the call."""
        question = self.desk.gate(tool, args)
        self.assertIsNone(question)
        return self.desk.execute(tool, args)

    def refuse(self, tool, /, **args):
        with self.assertRaises(NotRun) as seen:
            self.do(tool, **args)
        return str(seen.exception)


class Rules(Base):
    def test_kinds_of_commands(self):
        for command, kind in (("git push origin main", "send"), ("git commit -m x", "commit"), ("git reset --hard", "discard"),
                              ("python -m pip install x", "packages"), ("winget install x", "install"), ("schtasks /create /tn a", "admin"),
                              (r"reg add HKCU\a", "registry"), ("taskkill /im a.exe", "stop"), ("shutdown /s", "power"), ("curl -O http://a", "download"),
                              ("curl -X POST http://a", "send"), ("python a.py", None), ("git status", None), ("git log --format=%h", None)):
            acts = set(kinds.look(command, self.root)[0]) - {"scripts", "delete"}
            self.assertEqual(acts, {kind} if kind else set(), command)

    def test_scripts_are_read_too(self):
        self.put("a.py", 'import subprocess\nsubprocess.run(["git", "push"])\nopen("C:/Windows/x.ini", "w")\n')
        acts, touched = kinds.look("python a.py", self.root)
        self.assertIn("send", acts)
        self.assertIn(("C:/Windows/x.ini", "change"), [(p, w) for p, w, _l in touched])

    def test_what_a_line_does_to_a_path(self):
        way = lambda command: [w for _p, w, _l in kinds.look(command, self.root)[1]]
        self.assertEqual(way(r'"C:\Program Files\Git\git.exe" log > out.txt'), ["read"])
        self.assertEqual(way(r"copy C:\Windows\a.ini b.ini"), ["read"])
        self.assertEqual(way(r"copy b.ini C:\Windows\a.ini"), ["change"])
        self.assertEqual(way(r"echo x > C:\Windows\a.ini"), ["change"])
        self.assertEqual(way(r"del C:\Windows\a.ini"), ["delete"])
        self.assertEqual(way(r"type C:\Windows\a.ini"), ["read"])
        self.assertEqual(way(r"cd C:\Windows && del a"), ["read"])

    def test_places(self):
        for path, kind in ((r"C:\Windows\System32\a.dll", "windows"), (r"C:\Program Files\X\a.exe", "programs"), (r"D:\SteamLibrary\steamapps\common\G\a", "programs"),
                           (r"C:\Users\Me\AppData\Roaming\X\s.json", "userdata"), (r"C:\Users\Me\Saved Games\X\1.sav", "userdata"), (r"C:\Users\Me\a.txt", "")):
            self.assertEqual(places.system(path), kind, path)
        for path, yes in (("/x/.env", True), ("/x/.env.example", False), ("/u/.ssh/config", True), ("/x/keyboard.py", False), ("/x/server.pem", True)):
            self.assertEqual(places.secret(path), yes, path)

    def test_what_is_off_is_asked(self):
        ask = lambda name, **args: self.desk.gate(name, args)["summary"]      # noqa: E731
        self.assertIn("Install or uninstall programs", ask("run_command", command="winget install x"))
        self.assertIn("Windows' own files", ask("run_command", command=r"del C:\Windows\a.ini"))
        self.put(".env", "KEY=1")
        self.assertIn("Keys and passwords", ask("read_file", path=".env"))
        self.assertIn("Keys and passwords", ask("run_command", command="type .env"))

    def test_think_twice_then_it_runs(self):
        self.put("data.db", "x" * 50)
        said = self.refuse("delete", path="data.db")
        self.assertIn("a database", said)
        self.assertIn("why", said)
        self.refuse("delete", path="data.db")                       # the same again without a reason
        self.do("delete", path="data.db", why="It was a test copy.")
        self.assertFalse((self.root / "data.db").exists())
        self.assertEqual(held.listing(self.base)["log"][0]["reason"], "It was a test copy.")

    def test_a_reason_before_the_warning_does_not_count(self):
        self.put("data.db")
        self.refuse("delete", path="data.db", why="because")

    def test_rewriting_is_a_change_emptying_is_a_delete(self):
        self.put("data.db", "x" * 5000)
        self.do("write_file", path="data.db", content="y" * 4800)
        self.assertIn("like deleting", self.refuse("write_file", path="data.db", content="y"))

    def test_a_folder_with_something_important_in_it(self):
        self.put("d/keep.db")
        self.assertIn("keep.db", self.refuse("delete", path="d"))
        self.assertIn("keep.db", self.refuse("run_command", command="rm -r d/keep.db"))
        self.assertIn("keep.db", self.refuse("run_command", command="cd d; del keep.db"))

    def test_later_goes_on_the_list_and_runs_when_allowed(self):
        self.assertEqual([self.desk.gate("run_command", {"command": "git push"})["hold"]() for _ in range(2)], [1, 1])         # once on the list
        item = held.settle(self.base, 1, True, lambda item: "pushed " + item["args"]["command"])
        self.assertEqual(item["state"], "done")
        self.assertIn("pushed git push", undo.news(self.base, "c"))
        with self.assertRaises(ValueError):
            held.settle(self.base, 1, True, lambda item: "")

    def test_locked_by_the_user(self):
        self.put("mine.txt")
        self.new(**{"important.lock": "mine.txt"})
        self.assertIn("locked", self.refuse("write_file", path="mine.txt", content="y"))
        self.assertIn("1|", self.do("read_file", path="mine.txt"))

    def test_every_tool_can_be_switched(self):
        self.new(**{"tool.web_search": "off", "tool.delete": "ask"})
        self.assertNotIn("web_search", [s["function"]["name"] for s in agent_tools.specs(self.access.modes, self.access.opt)])
        self.refuse("web_search", query="x")
        self.put("a.txt")
        self.assertIn("use delete", self.desk.gate("delete", {"path": "a.txt"})["summary"])

    def test_settings_are_checked(self):
        self.assertEqual(options.change({}, {"run.seconds": "30", "do.install": "no", "tool.x": "off"}), {"run.seconds": 30, "tool.x": "off"})
        for bad in ({"run.seconds": 1}, {"do.install": "maybe"}, {"nonsense": 1}, {"file.windows.eat": "yes"}):
            with self.assertRaises(ValueError):
                options.change({}, bad)
        self.assertEqual(options.Options({"agent": {"run.seconds": "broken"}})("run.seconds"), 120)


@unittest.skipIf(os.name == "nt", "these commands are written for Linux; see tests/test_windows.py")
class Commands(Base):
    def sh(self, command, **args):
        return self.do("run_command", command=command, **args)

    def test_it_says_what_changed_and_undo_works(self):
        self.put("a.txt", "one")
        self.put("b/c.txt", "two")
        out = self.sh("echo new > n.txt && echo more >> a.txt && rm -r b")
        for part in ("created 1 (n.txt)", "changed 1 (a.txt)", "deleted 1 (b/c.txt)"):
            self.assertIn(part, out)
        event = self.changes.event()
        self.assertEqual(len(event["files"]), 3)
        back = undo.switch(self.base, "c", event["id"])
        self.assertEqual(back["left"], [])
        self.assertEqual(((self.root / "a.txt").read_text(), (self.root / "b/c.txt").read_text(), (self.root / "n.txt").exists()), ("one", "two", False))
        undo.switch(self.base, "c", event["id"], back=False)
        self.assertEqual(((self.root / "a.txt").read_text(), (self.root / "b/c.txt").exists(), (self.root / "n.txt").read_text()), ("onemore\n", False, "new\n"))
        undo.switch(self.base, "c", event["id"])
        self.assertEqual((self.root / "b/c.txt").read_text(), "two")

    def test_big_files_are_saved_from_deleting_without_a_copy(self):
        self.new(**{"keep.copy": 1})
        big = self.put("model.gguf")
        big.write_bytes(b"m" * 3_000_000)
        self.assertIn("deleted 1", self.sh("rm model.gguf"))
        store = self.base / "config" / "undo" / "store"
        self.assertLess(sum(p.stat().st_size for p in store.rglob("*") if p.is_file()), 1_000_000)
        undo.switch(self.base, "c", self.changes.event()["id"])
        self.assertEqual(big.stat().st_size, 3_000_000)
        self.assertEqual(list((self.base / "config" / "undo" / "links").glob("*")), [])
        self.sh("echo x >> model.gguf")
        self.assertEqual(list((self.base / "config" / "undo" / "links").glob("*")), [])        # nothing stays behind

    def test_a_failed_command_also_says_what_it_did(self):
        with self.assertRaises(ValueError) as seen:
            self.sh("echo a > a.txt; exit 3")
        self.assertIn("exit code 3", str(seen.exception))
        self.assertIn("created 1 (a.txt)", str(seen.exception))

    def test_the_same_command_again(self):
        self.put("a.txt")
        self.desk.label("run_command", {}, True, self.sh("rm a.txt"))
        with self.assertRaises(ValueError) as seen:
            self.sh("rm a.txt")
        self.assertIn("exactly this before: call 1", str(seen.exception))
        self.assertIn("deleted 1 (a.txt)", str(seen.exception))

    def test_its_own_files(self):
        self.sh("echo a > junk.py")
        self.assertEqual(places.kind(self.access, self.root / "junk.py"), "mine")
        self.put("yours.py")
        self.assertEqual(places.kind(self.access, self.root / "yours.py"), "project")
        self.do("delete", path="junk.py")
        self.assertEqual(places.kind(self.access, self.root / "junk.py"), "project")

    def test_checkpoints(self):
        self.put("a.txt", "0")
        self.do("write_file", path="a.txt", content="1")
        self.do("undo", op="checkpoint", name="before")
        self.do("write_file", path="a.txt", content="2")
        self.sh("echo 3 > a.txt; echo x > b.txt")
        self.assertIn("before", self.do("undo", op="list"))
        self.do("undo", op="back", name="before")
        self.assertEqual((self.root / "a.txt").read_text(), "1")
        self.assertFalse((self.root / "b.txt").exists())
        self.do("write_file", path="a.txt", content="4")
        undo.switch(self.base, "c", self.changes.event()["id"])                 # the user's Undo takes the whole reply back
        self.assertEqual((self.root / "a.txt").read_text(), "0")

    def test_labels(self):
        label = lambda ok, result, **args: self.desk.label("run_command", args, ok, result).splitlines()[0]
        self.assertEqual(label(True, "x"), "[run_command, call 1: WORKED]")
        self.assertEqual(label(False, "ERROR: exit code 2\nboom"), "[run_command, call 2: FAILED]")
        self.assertEqual(label(False, "NOT RUN: off"), "[run_command, call 3: NOT RUN]")
        self.assertIn("nothing to find", label(False, "ERROR: exit code 1 [cmd]\n\n[Files in /x: created 0, changed 0, deleted 0.]", command="dir | findstr zz"))
        self.assertFalse(errors.harmless("run_command", {"command": "python a.py"}, "ERROR: exit code 1\n"))

    def test_background_and_programs(self):
        out = self.sh("echo up; sleep 30", background=True)
        self.assertIn("It is program", out)
        self.assertIn("STILL RUNNING", self.desk.label("run_command", {}, True, out))
        self.assertIn("Stopped", self.do("program", op="stop"))
        with self.assertRaises(ValueError) as seen:
            self.sh("sleep 30", seconds=1)
        self.assertIn("background true", str(seen.exception))

    def test_environment(self):
        self.new(**{"run.env": "A=1\nB=2", "run.path": str(self.root / "bin")})
        self.put("bin/hello", "#!/bin/sh\necho hi $A $B $C\n").chmod(0o755)
        self.assertIn("hi 1 3 4", self.sh("hello", env={"B": "3", "C": "4"}))

    def test_not_watched_is_said(self):
        self.new(**{"keep.files": 100})
        for n in range(120):
            self.put(f"f{n}")
        self.assertIn("NOT checked", self.sh("echo a"))

    def test_the_apps_own_folder_is_left_out(self):
        self.settings["folders"] = [str(self.base.parent)]
        self.new()
        (self.base / "config" / "x.json").write_text("{}")
        self.assertNotIn("x.json", self.sh("echo a"))
        store = self.base / "config" / "undo" / "store"
        self.assertNotIn("x.json", "".join(p.read_text() for p in store.rglob("list.json")))
        for more in ({"command": f"rm {self.base / 'config' / 'x.json'}"}, {"command": "rm x.json", "cwd": str(self.base / "config")}):
            self.assertEqual(self.desk.gate("run_command", more)["about"][0][0], "do.self")
        self.assertTrue((self.base / "config" / "x.json").exists())


class Shells(unittest.TestCase):
    def test_each_command_runs_where_it_was_written_for(self):
        for command, where in ((r"cd C:\x && python a.py", "cmd"), ("dir /b", "cmd"), ("echo %PATH%", "cmd"), ('"C:\\a b\\x.exe" -v', "cmd"), ("ls", "powershell"),
                               ("Get-ChildItem | select -first 3", "powershell"), ("python -m unittest", "powershell"), ("$env:A=1; python a.py && echo", "powershell")):
            self.assertEqual(shell.choose(command), where, command)
        self.assertEqual(shell.choose("ls", "cmd"), "cmd")
        self.assertEqual(shell._and('a "&&" && b && c'), 'a "&&"; if ($?) { b; if ($?) { c } }')


class Trash(Base):
    def test_same_folders_and_a_date_in_the_name(self):
        path = self.put("sub/deep/a.txt", "hello")
        at = trash.put(self.base, path)
        self.assertTrue(str(at.parent).endswith(str(path.parent.relative_to(path.anchor))))
        self.assertRegex(at.name, r"^a\.\d{4}-\d\d-\d\d_\d{6}\.txt$")
        self.assertEqual(trash.back(self.base, str(at)), str(path))
        self.assertEqual(path.read_text(), "hello")
        self.assertEqual(trash.listing(self.base), [])

    def test_old_ones_and_too_many_go(self):
        for n in range(3):
            trash.put(self.base, self.put(f"{n}.txt", "x" * 1000))
        rows = trash.listing(self.base)
        rows[0]["time"] = time.time() - 40 * 86400
        trash._save(self.base, rows)
        self.assertEqual(trash.tidy(self.base, 30, 1e9, 0), 1)
        self.assertFalse(Path(rows[0]["at"]).exists())
        self.assertEqual(trash.tidy(self.base, 30, 1500, 1e18), 0)          # the last day is never touched
        rows = [dict(r, time=r["time"] - 2 * 86400) for r in trash.listing(self.base)]
        trash._save(self.base, rows)
        self.assertEqual(trash.tidy(self.base, 30, 1500, 0), 1)
        self.assertEqual(len(trash.listing(self.base)), 1)
        self.assertEqual(trash.tidy(self.base, 30, 1e9, 1e18), 1)           # the disk is nearly full

    def test_a_deleted_folder_comes_back_whole(self):
        self.put("d/a.txt", "1")
        self.put("d/e/b.txt", "2")
        self.do("delete", path="d")
        self.assertFalse((self.root / "d").exists())
        event = self.changes.event()["id"]
        undo.switch(self.base, "c", event)
        self.assertEqual((self.root / "d/e/b.txt").read_text(), "2")
        undo.switch(self.base, "c", event, back=False)
        self.assertFalse((self.root / "d").exists())
        undo.switch(self.base, "c", event)
        self.assertEqual((self.root / "d/a.txt").read_text(), "1")


class Finding(Base):
    def test_find_files_and_replace_all(self):
        self.put("a/one.py", "x = 1\ny = x\nx = 3\n")
        self.put("b/Two.PY")
        self.assertIn("a/one.py", self.do("find_files", name="ONE"))
        out = self.do("find_files", name="*.py")
        self.assertIn("2 found", out)
        self.assertIn("Nothing is called", self.do("find_files", name="zzz"))
        self.assertIn("3 place(s)", self.do("edit_file", path="a/one.py", old_text="x", new_text="z", all=True))
        self.assertEqual((self.root / "a/one.py").read_text(), "z = 1\ny = z\nz = 3\n")


if __name__ == "__main__":
    unittest.main()


class WebAddressAsFile(Base):
    def test_read_file_with_a_web_address_says_so(self):
        """12-20 task llama_settings: 10 URLs went into read_file and came back "There is no file or folder C:\\...\\https:\\..."."""
        try:
            said = str(self.desk.execute("read_file", {"path": "https://huggingface.co/foo/bar"}))
        except Exception as exc:
            said = str(exc)
        self.assertIn("is a web address, not a file", said)
        self.assertIn("web_fetch", said)

    def test_web_fetch_with_a_file_address_says_so(self):
        try:
            said = str(self.desk.execute("web_fetch", {"url": "file:///C:/x/help.txt"}))
        except Exception as exc:
            said = str(exc)
        self.assertIn("is not a web address", said)
