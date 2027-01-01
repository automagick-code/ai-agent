"""Search, numbered reading, forgiving edits, the database tool, and the advice under a failed command."""
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import agent_tools, errors, permissions, roles, textfile


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve() / "work"
        self.base = self.root
        (self.base / "config" / "transcripts").mkdir(parents=True)
        app = mock.Mock(base=self.base)
        app.settings.load = lambda: {"folders": [str(self.root)]}
        self.access = permissions.Access(app)

    def put(self, name, text, encoding="utf-8"):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode(encoding))
        return path

    def call(self, name, **args):
        return agent_tools.run(self.access, name, args)

    def refuse(self, name, **args):
        with self.assertRaises(ValueError) as seen:
            self.call(name, **args)
        return str(seen.exception)


class Search(Base):
    def test_the_apps_own_chats_are_left_out_unless_asked_for(self):
        self.put("config/chats.json", "where is Restart")
        self.put("main.py", "x = 1\n# Restart here\n")
        out = self.call("search_files", text="restart")
        self.assertIn("main.py:2: # Restart here", out)
        self.assertNotIn("where is", out)
        self.assertIn("Left out", out)
        self.assertIn("where is", self.call("search_files", text="restart", path="config"))

    def test_exact_text_first_then_as_a_pattern(self):
        self.put("a.py", "def save(x):\n    pass\ndef load():\n    save(1)\n")
        self.assertIn("2 matching lines", self.call("search_files", text="save("))
        out = self.call("search_files", text="def save|def load")
        self.assertIn("a.py:1: def save(x):", out)
        self.assertIn("a.py:3: def load():", out)
        self.assertIn("read as a pattern", out)

    def test_file_types_and_lines_around(self):
        self.put("a.py", "one\ntwo\nthree\nfour\n")
        self.put("a.txt", "two\n")
        out = self.call("search_files", text="two", files="*.py", around=1)
        self.assertIn("a.py-1- one\na.py:2: two\na.py-3- three", out)
        self.assertNotIn("a.txt", out)
        self.assertNotIn("four", out)

    def test_one_file_does_not_hide_the_others_and_the_rest_is_named(self):
        self.put("a.txt", "hit\n" * 500)
        self.put("z.py", "hit\n")
        out = self.call("search_files", text="hit")
        self.assertIn("z.py:1: hit", out)
        self.assertIn("of 501 matching lines in 2 files", out)
        self.assertIn("a.txt (", out)

    def test_nothing_found_says_what_was_searched(self):
        self.put("core/agent_loop.py", "def run(): pass\n")
        out = self.call("search_files", text="def agent_loop")
        self.assertIn("in 1 text files", out)
        self.assertIn("Files with that name: core/agent_loop.py", out)

    def test_wrong_path_says_where_it_is(self):
        self.put("core/app.py", "x = 1\n")
        for name, args in (("read_file", {}), ("search_files", {"text": "x"})):
            said = self.refuse(name, path="web/app.py", **args)
            self.assertIn("core/app.py", said)
            self.assertTrue(errors.harmless(name, {}, f"ERROR: {said}"))
        self.put("main.py", "")
        self.assertIn("main.py", self.refuse("read_file", path="mian.py"))


class Reading(Base):
    def test_numbers_and_parts(self):
        self.put("a.py", "\n".join(f"line {n}" for n in range(1, 101)) + "\n")
        out = self.call("read_file", path="a.py", start_line=10, end_line=12)
        self.assertIn("lines 10-12 of 100", out)
        self.assertTrue(out.endswith("10| line 10\n11| line 11\n12| line 12"))
        self.assertIn("only 100 lines", self.call("read_file", path="a.py", start_line=400))

    def test_a_cut_says_where_to_go_on_and_nothing_is_lost(self):
        lines = [f"{n} " + "x" * 200 for n in range(1, 401)]
        self.put("big.txt", "\n".join(lines))
        seen, start = [], 1
        while start:
            out = self.call("read_file", path="big.txt", start_line=start)
            seen += [x.split("| ", 1)[1] for x in out.splitlines() if "| " in x and x[0].isdigit()]
            start = int(out.split("start_line ")[1].split(".")[0]) if "Cut off here" in out else 0
        self.assertEqual(seen, lines)

    def test_powershell_files_can_be_read(self):
        self.put("out.txt", "héllo\r\nthere\r\n", "utf-16")
        self.assertIn("1| héllo\n2| there", self.call("read_file", path="out.txt"))


class Editing(Base):
    def test_exact_and_shows_the_result(self):
        path = self.put("a.py", "def f():\r\n    return 1\r\n")
        out = self.call("edit_file", path="a.py", old_text="    return 1", new_text="    x = 2\n    return x")
        self.assertEqual(path.read_bytes(), b"def f():\r\n    x = 2\r\n    return x\r\n")
        self.assertIn("2|     x = 2\n3|     return x", out)
        self.assertIn("Syntax check: ok", out)

    def test_wrong_spacing_still_fits_and_keeps_the_files_own(self):
        path = self.put("a.py", "class A:\n    def f(self):\n        if 1:\n            return 1\n")
        out = self.call("edit_file", path="a.py", old_text="def f(self):\n    if 1:\n        return 1   ",
                        new_text="def f(self):\n    if 2:\n        return 3")
        self.assertEqual(path.read_text(), "class A:\n    def f(self):\n        if 2:\n            return 3\n")
        self.assertIn("Only the spacing", out)

    def test_different_structure_is_not_guessed(self):
        path = self.put("a.py", "if a:\n    b()\nc()\n")
        said = self.refuse("edit_file", path="a.py", old_text="if a:\n    b()\n    c()", new_text="x")
        self.assertIn("nothing was changed", said)
        self.assertIn("3| c()", said)
        self.assertEqual(path.read_text(), "if a:\n    b()\nc()\n")

    def test_copied_line_numbers_are_taken_off(self):
        path = self.put("a.py", "a = 1\nb = 2\n")
        self.call("edit_file", path="a.py", old_text="1| a = 1\n2| b = 2", new_text="1| a = 1\n2| b = 3")
        self.assertEqual(path.read_text(), "a = 1\nb = 3\n")

    def test_several_places_are_named(self):
        self.put("a.py", "x = 1\ny = 2\nx = 1\n")
        self.assertIn("lines 1, 3", self.refuse("edit_file", path="a.py", old_text="x = 1", new_text="x = 2"))

    def test_no_match_shows_what_is_there(self):
        self.put("a.py", "import os\n\ndef total(items):\n    return sum(items)\n")
        said = self.refuse("edit_file", path="a.py", old_text="def total(values):\n    return sum(values)", new_text="x")
        self.assertIn("3| def total(items):", said)

    def test_old_encodings_survive(self):
        path = self.put("a.txt", "caf\u00e9 one\n", "cp1252")
        self.call("edit_file", path="a.txt", old_text="one", new_text="two")
        self.assertEqual(path.read_bytes(), "caf\u00e9 two\n".encode("cp1252"))
        path = self.put("b.txt", "\ufeffone\r\n")
        self.call("edit_file", path="b.txt", old_text="one", new_text="two")
        self.assertEqual(path.read_bytes(), "\ufefftwo\r\n".encode())

    def test_broken_code_is_reported_at_once(self):
        self.put("a.py", "x = 1\n")
        out = self.call("edit_file", path="a.py", old_text="x = 1", new_text="x = (1")
        self.assertIn("SYNTAX CHECK FAILED", out)
        self.assertIn("already broken", self.call("edit_file", path="a.py", old_text="x = (1", new_text="y = (1"))
        self.assertIn("SYNTAX CHECK FAILED", self.call("write_file", path="b.json", content="{a: 1}"))
        self.assertIn("it had 1 lines before", self.call("write_file", path="a.py", content="x = 1\ny = 2\n"))

    def test_last_line_without_an_end(self):
        path = self.put("a.txt", "one\r\n  two words")
        self.call("edit_file", path="a.txt", old_text="two  words".replace("  ", " ") + " ", new_text="three words")
        self.assertEqual(path.read_bytes(), b"one\r\n  three words")


class Database(Base):
    def setUp(self):
        super().setUp()
        c = sqlite3.connect(self.root / "m.db")
        c.execute("CREATE TABLE memories (id INTEGER, kind TEXT, scope TEXT, project_id INTEGER)")
        c.execute("INSERT INTO memories VALUES (18, 'fact', 'global', 5)")
        c.commit()
        c.close()

    def test_values_carry_their_column(self):
        self.assertIn("memories (1 rows): id INTEGER, kind TEXT", self.call("query_database", path="m.db"))
        out = self.call("query_database", path="m.db", sql="SELECT id, kind, scope, project_id FROM memories")
        self.assertIn("1. id=18 | kind=fact | scope=global | project_id=5", out)

    def test_it_can_only_read(self):
        before = (self.root / "m.db").read_bytes()
        for sql in ("DELETE FROM memories", "UPDATE memories SET id=1", "DROP TABLE memories", "PRAGMA journal_mode=WAL",
                    "ATTACH DATABASE 'new.db' AS n", "VACUUM INTO 'copy.db'", "CREATE TABLE x (a)"):
            self.refuse("query_database", path="m.db", sql=sql)
        self.refuse("query_database", path="m.db", sql="SELECT 1; DELETE FROM memories")
        self.assertEqual(before, (self.root / "m.db").read_bytes())
        self.assertEqual([p.name for p in self.root.glob("*.db")], ["m.db"])

    def test_wrong_names_bring_the_real_ones(self):
        said = self.refuse("query_database", path="m.db", sql="SELECT type FROM items")
        self.assertIn("memories (1 rows): id INTEGER", said)
        self.put("x.txt", "hello")
        self.assertIn("not a SQLite", self.refuse("query_database", path="x.txt"))

    def test_many_rows_say_so(self):
        c = sqlite3.connect(self.root / "m.db")
        c.executemany("INSERT INTO memories (id) VALUES (?)", [(n,) for n in range(300)])
        c.commit()
        c.close()
        self.assertIn("Only the first 100 rows", self.call("query_database", path="m.db", sql="SELECT id FROM memories"))


class Advice(unittest.TestCase):
    def test_next_move(self):
        def say(command, result):
            return errors.advise("run_command", {"command": command}, "ERROR: exit code 1\n" + result)

        self.assertIn("query_database", say('python -c "import sqlite3"', "SyntaxError: bad"))
        self.assertIn("write_file", say('..\\python3152\\python.exe -c "print(1"', "SyntaxError: '(' was never closed"))
        self.assertIn("search_files", say("grep x y", "'grep' is not recognized as an internal or external command"))
        self.assertIn("cannot see ai_base", say("python a.py", "ModuleNotFoundError: No module named 'ai_base'"))
        self.assertIn("list_folder", say("python b.py", "python: can't open file 'b.py'"))
        self.assertEqual(say("tool", "odd"), "")

    def test_only_ways_that_are_there(self):
        """What he switched off, or what is not on this PC, is never the next way."""
        def say(command, result, *have):
            return errors.advise("run_command", {"command": command}, "ERROR: exit code 1\n" + result, have)
        unknown = "'{0}' is not recognized as an internal or external command".format
        self.assertIn("Use find.", say("grep x", unknown("grep"), "find", "run"))      # the name it has at the command desk
        self.assertIn("Use Select-String.", say("grep x", unknown("grep"), "run"))
        self.assertIn("switched off by the user", say("rm x", unknown("rm"), "run"))
        for tool, command, result in (("query_database", 'python -c "import sqlite3"', "x"), ("write_file", 'python -c "print(1"', "SyntaxError"), ("list_folder", "python b.py", "can't open file 'b.py'"), ("search_files", "python a.py", "No module named 'x'")):
            self.assertIn(tool, say(command, result, tool))
            self.assertNotIn(tool, say(command, result, "run"))
            self.assertTrue(say(command, result, "run"))
        with mock.patch.object(errors.shutil, "which", lambda w: "C:/curl.exe" if w == "curl" else None):
            self.assertIn("curl is here", say("wget x", unknown("wget")))
            said = say("ffmpeg x", unknown("ffmpeg"))
            self.assertIn("not found on this PC", said)
            self.assertNotIn("curl", say("yarn x", unknown("yarn")) + said)
        self.assertNotIn("search again", errors.advise("web_fetch", {}, "x", ["web_fetch"]))
        for have, there in ((None, True), ({"run"}, False)):
            watch, said = errors.Watch(have), ""
            for _ in range(3):
                watch.result("run_command", {"command": "a"}, False)
                said += "".join(m["content"] for m in watch.messages())
            self.assertEqual("search the web" in said, there)
        watch = errors.Watch({"read_file", "find"})
        for n in range(3):
            watch.result("run_command", {"command": "a"}, False)
            watch.clear()
        said = watch.messages()[0]["content"]
        self.assertIn("find to find, read_file to read.", said)

    def test_failing_scripts_with_rewrites_in_between_are_noticed(self):
        watch, said = errors.Watch(), []
        for n in range(3):
            watch.result("run_command", {"command": f"python try{n}.py"}, False)
            said += watch.messages()
            watch.clear()                         # it rewrote the script
        self.assertEqual(len(said), 1)
        self.assertIn("3 commands in a row have failed", said[0]["content"])
        self.assertEqual(watch.messages(), [])
        watch.result("run_command", {"command": "ok"}, True)
        self.assertEqual(watch.streak, 0)


class Roles(unittest.TestCase):
    def test_only_the_old_built_in_lines_change(self):
        base = Path(tempfile.mkdtemp())
        old = next(x for x in roles.OLD_LINES if "findstr" in x)
        roles.save(base, "Do it all", f"My own rule.\n{old}\nAnother.")
        text = roles.read(base, "Do it all")
        self.assertNotIn("findstr", text)
        self.assertIn("search_files", text)
        self.assertTrue(text.startswith("My own rule.") and text.endswith("Another."))


if __name__ == "__main__":
    unittest.main()
