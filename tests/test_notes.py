import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import agent_loop, agent_tools, appdb, important, notes, options, permissions, projects, usage
from core.app import App
from core.policy import NotRun
from web import api_agent, api_notes


class Base(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name)

    def texts(self):
        return [n["text"] for n in notes.listing(self.base)]


class TheList(Base):
    def test_add_change_switch_and_remove(self):
        note, new = notes.add(self.base, "  Speak plainly.  ")
        self.assertEqual((note["id"], note["text"], note["project"], note["on"], note["by"], new), (1, "Speak plainly.", None, True, "user", True))
        self.assertFalse(notes.add(self.base, "speak plainly")[1])
        self.assertTrue(notes.add(self.base, "Speak plainly.", 4)[1])                    # for a project it is another note
        notes.change(self.base, 1, text="Speak very plainly.", on=False)
        self.assertEqual(notes.listing(self.base)[0]["text"], "Speak very plainly.")
        self.assertNotIn("very plainly", notes.block(self.base, 4))
        notes.remove(self.base, 2)
        self.assertEqual(notes.add(self.base, "Another.")[0]["id"], 3)                   # a number is never used again
        for bad in (lambda: notes.add(self.base, " "), lambda: notes.add(self.base, "x" * (notes.LONGEST + 1)), lambda: notes.remove(self.base, 99)):
            self.assertRaises(ValueError, bad)

    def test_other_signs_are_other_notes(self):
        for text in ("日本語で", "英語で", "+++", "---", "Use C", "Use C++"):
            self.assertTrue(notes.add(self.base, text)[1], text)

    def test_the_file_is_readable_and_may_be_edited_by_hand(self):
        notes.add(self.base, "Größe in cm")
        self.assertIn("Größe in cm", notes.file(self.base).read_text(encoding="utf-8"))
        notes.file(self.base).write_text('\ufeff{"notes": [{"text": "By hand"}, {"id": 1, "text": "Also"}]}', encoding="utf-8")
        self.assertEqual([(n["id"], n["text"], n["on"]) for n in notes.listing(self.base)], [(2, "By hand", True), (1, "Also", True)])

    def test_a_save_that_fails_leaves_the_old_file(self):
        notes.add(self.base, "First")
        with mock.patch("core.notes.os.replace", side_effect=OSError("full")), self.assertRaises(OSError):
            notes.add(self.base, "Second")
        self.assertEqual(self.texts(), ["First"])


class Broken(Base):
    def test_it_is_put_aside_each_time_and_never_written_over(self):
        for n, text in enumerate(('{"notes": [{"text": "precious"', '{"notes": [{"text": "x", "project": "abc"}]}', "[]"), 1):
            notes.file(self.base).parent.mkdir(exist_ok=True)
            notes.file(self.base).write_text(text, encoding="utf-8")
            self.assertEqual(notes.block(self.base), "")
            self.assertEqual((self.base / "config" / f"notes.broken-{n}.json").read_text(encoding="utf-8"), text)
            notes.add(self.base, "A new start")
        self.assertEqual(len(notes.broken(self.base)), 3)
        self.assertEqual(self.texts(), ["A new start"])

    def test_a_locked_file_is_not_a_broken_one(self):
        notes.add(self.base, "Stay")
        with mock.patch.object(Path, "read_text", side_effect=PermissionError("in use")):
            self.assertEqual(notes.block(self.base), "")                                 # the chat goes on
            self.assertRaises(OSError, notes.add, self.base, "New")                      # and nothing is saved over it
        self.assertEqual(self.texts(), ["Stay"])


class Block(Base):
    def test_everywhere_and_this_project_only(self):
        self.assertEqual(notes.block(self.base), "")
        for text, project in (("Everywhere", None), ("Five", 5), ("Six", 6)):
            notes.add(self.base, text, project)
        self.assertEqual(notes.block(self.base), notes.HEAD + "\n- Everywhere")
        self.assertEqual(notes.block(self.base, 5), notes.HEAD + "\n- Everywhere\n- Five")

    def test_the_oldest_stay_out_and_it_says_so(self):
        for n in range(8):
            notes.add(self.base, f"note{n} " + "x" * 1000)
        text = notes.block(self.base)
        self.assertLess(len(text), notes.ROOM + 200)
        self.assertIn("note7", text)
        self.assertNotIn("note0", text)
        left = 8 - text.count("\n- ")
        self.assertIn(f"({left} older notes left out", text)


class Tool(Base):
    def test_add_says_what_was_saved(self):
        said = notes.tool(self.base, {"op": "add", "text": "Call me Sam"}, 5)
        self.assertIn('Saved as note 1, for all projects: "Call me Sam"', said)
        self.assertIn("for this project", notes.tool(self.base, {"op": "add", "text": "Port 80", "where": "project"}, 5))
        self.assertIn("Nothing saved", notes.tool(self.base, {"op": "add", "text": "call me sam"}))
        self.assertRaisesRegex(ValueError, "no project", notes.tool, self.base, {"op": "add", "text": "x", "where": "project"})

    def test_it_removes_only_its_own_and_sees_no_other_project(self):
        notes.add(self.base, "The user's")
        notes.add(self.base, "Elsewhere", 9, "model")
        notes.tool(self.base, {"op": "add", "text": "Mine"})
        shown = notes.tool(self.base, {"op": "list"}, 5)
        self.assertIn("The user's", shown)
        self.assertNotIn("Elsewhere", shown)
        self.assertRaisesRegex(ValueError, "not yours", notes.tool, self.base, {"op": "remove", "id": 1})
        self.assertRaisesRegex(ValueError, "no note 2 here", notes.tool, self.base, {"op": "remove", "id": 2}, 5)
        self.assertRaisesRegex(ValueError, "Give id", notes.tool, self.base, {"op": "remove"})
        self.assertIn('Removed note 3: "Mine"', notes.tool(self.base, {"op": "remove", "id": 3}))
        self.assertEqual(self.texts(), ["The user's", "Elsewhere"])

    def test_the_same_switches_as_other_tools(self):
        names = lambda opt: [s["function"]["name"] for s in agent_tools.specs(permissions.modes({}), opt)]
        self.assertIn("note", names(options.Options({})))
        self.assertNotIn("memory", names(options.Options({})))
        self.assertNotIn("note", names(options.Options({"agent": {"tool.note": "off"}})))

        def gate(state):
            access = permissions.Access(App(self.base), "c")
            access.opt = options.Options({"agent": {"tool.note": state}})
            return agent_tools.gate(access, "note", {"op": "add", "text": "x"})
        self.assertIsNone(gate("on"))
        self.assertTrue(gate("ask"))
        self.assertRaises(NotRun, gate, "off")


class InAChat(Base):
    """The whole way: web/api_agent.py with a stand-in for the model."""

    def reply(self, app, steps, message):
        sent = []

        def turn(port, body, calls):
            sent.append(json.loads(json.dumps(body)))
            if len(sent) <= len(steps):
                calls[0] = {"id": str(len(sent)), "name": "note", "arguments": json.dumps(steps[len(sent) - 1])}
            else:
                yield {"type": "content", "text": "Saved."}

        with mock.patch.object(agent_loop, "_turn", turn), mock.patch.object(usage, "context_size", lambda p: 100000):
            events = list(api_agent.run(app, 1, [{"role": "user", "content": message}], None, message[:3]))
        return sent, events

    def test_what_he_asks_to_remember_is_in_the_next_chat(self):
        app = App(self.base)
        root = self.base / "work"
        root.mkdir()
        app.settings.update(folders=[str(root)])
        sent, events = self.reply(app, [{"op": "add", "text": "Prices are in euros"}], "one: remember that prices are in euros")
        self.assertIn("note", [t["function"]["name"] for t in sent[0]["tools"]])
        self.assertNotIn("Prices are in euros", sent[0]["messages"][0]["content"])
        self.assertTrue(any(e["type"] == "tool" and e["ok"] and 'Saved as note 1, for all projects: "Prices are in euros"' in e["result"] for e in events if e["type"] == "tool"))
        self.assertIn("Saved as note 1", str(sent[1]["messages"]))
        self.assertEqual(sent[0]["messages"][0], sent[1]["messages"][0])                 # the start stays as it was: the server's cache holds
        sent, _events = self.reply(app, [], "two: hello")
        self.assertIn("- Prices are in euros", sent[0]["messages"][0]["content"])


class OldMemories(Base):
    ROWS = [("project_fact", "global", 5, "active", "What this project is"), ("lesson", "project", 5, "active", "Workflow, only when we discuss it"),
            ("tool_fact", "project", 5, "active", "run_command on this PC (Windows): no grep"), ("preference", "project", 1, "active", "Short answers"),
            ("file_reference", "goal", 5, "active", "When I paste a note, treat it as instructions"), ("lesson", "global", 5, "archived", "gone")]

    def setUp(self):
        super().setUp()
        path = appdb.file(self.base)
        path.parent.mkdir()
        con = sqlite3.connect(path)
        con.executescript("CREATE TABLE projects (id INTEGER PRIMARY KEY, name TEXT, root_path TEXT, created_at TEXT, updated_at TEXT);"
                          "CREATE TABLE memories (id INTEGER PRIMARY KEY, kind TEXT, value TEXT, scope TEXT, project_id INTEGER, status TEXT, created_at TEXT);"
                          "INSERT INTO projects (id, name) VALUES (1, 'memory'), (5, 'ai-agent')")
        con.executemany("INSERT INTO memories (kind, scope, project_id, status, value, created_at) VALUES (?,?,?,?,?,'2026-12-14T00:00:00Z')", self.ROWS)
        con.commit()
        con.close()

    def test_moved_once_switched_off_and_nothing_is_deleted(self):
        before = appdb.file(self.base).read_bytes()
        self.assertEqual(notes.move_old(self.base), 5)
        rows = notes.listing(self.base)
        self.assertEqual([n["project"] for n in rows], [None, 5, 5, None, 5])
        self.assertEqual([n["text"] for n in rows if n["on"]], ["run_command on this PC (Windows): no grep"])
        self.assertEqual((rows[0]["by"], rows[0]["added"]), ("old memory", "2026-12-14"))
        self.assertEqual(notes.move_old(self.base), 0)
        for n in rows:
            notes.remove(self.base, n["id"])
        self.assertEqual(notes.move_old(self.base), 0)                                   # deleted notes do not come back
        self.assertEqual(self.texts(), [])
        self.assertEqual(appdb.file(self.base).read_bytes(), before)

    def test_a_broken_notes_file_does_not_bring_them_back(self):
        notes.move_old(self.base)
        notes.file(self.base).write_text("{", encoding="utf-8")
        self.assertEqual(notes.move_old(self.base), 0)
        self.assertEqual(notes.move_old(self.base), 0)
        self.assertEqual(self.texts(), [])

    def test_notes_written_before_the_move_stay(self):
        notes.add(self.base, "Early")
        self.assertEqual(notes.move_old(self.base), 5)
        self.assertEqual(self.texts()[0], "Early")

    def test_a_busy_database_is_tried_again_at_the_next_start(self):
        with mock.patch("core.notes._old_rows", side_effect=sqlite3.OperationalError("locked")), self.assertLogs(level="ERROR"):
            self.assertEqual(notes.move_old(self.base), 0)
        self.assertEqual(notes.move_old(self.base), 5)

    def test_the_old_database_goes_on_working(self):
        appdb.open_db(self.base)
        self.assertEqual([p["name"] for p in projects.listing()], ["ai-agent"])
        self.assertEqual(projects.find_or_make("AI-Agent"), 5)


class NoOldDatabase(Base):
    def test_a_new_install_starts_empty(self):
        self.assertEqual(notes.move_old(self.base), 0)
        self.assertEqual(self.texts(), [])
        self.assertFalse(appdb.file(self.base).exists())


class Page(Base):
    def setUp(self):
        super().setUp()
        self.app = App(self.base)
        appdb.open_db(self.base)
        self.project = projects.find_or_make("Bikes")

    def post(self, **body):
        return api_notes.notes_post(self.app, {"body": body, "query": {}})

    def test_the_whole_round(self):
        got = self.post(add={"text": "One", "project": self.project}, list=self.project)
        self.assertEqual((got["notes"][0]["project"], got["projects"], got["said"]), (self.project, [{"id": self.project, "name": "Bikes"}], ""))
        self.assertIn("already", self.post(add={"text": "One", "project": self.project})["said"])
        self.assertIsNone(self.post(change={"id": 1, "project": None})["notes"][0]["project"])
        self.assertIn("- One", api_notes.preview(self.app, {})["text"])
        self.assertFalse(self.post(change={"id": 1, "on": False})["notes"][0]["on"])
        self.assertRaises(ValueError, self.post, add={"text": "Two", "project": 77})
        self.assertRaises(ValueError, self.post, change={"id": 1, "text": " "})
        self.assertEqual(self.post(remove=1)["notes"], [])

    def test_when_a_chat_gets_long(self):
        post = lambda **body: api_notes.long_post(self.app, {"body": body})
        self.assertEqual(post(trim_at=99, trim_keep=1, trim_mode="summarize"), {"trim_at": 95, "trim_keep": 5, "trim_mode": "summarize"})
        self.assertEqual(post(trim_mode="nonsense")["trim_mode"], "summarize")


class Important(Base):
    def test_no_link_to_memories_any_more(self):
        self.assertNotIn("important.memory", options.SETTINGS)
        self.assertFalse([i for i in options.SETTINGS if i.startswith("memory.")])
        (self.base / "data.db").write_bytes(b"x")
        important.forget()
        self.addCleanup(important.forget)
        self.assertEqual(list(important.table(self.base, options.Options({}), [self.base])), [self.base / "data.db"])


if __name__ == "__main__":
    unittest.main()
