"""12-27 07:38: a project hidden and shown again, or deleted with everything; and lessons that are revised instead of growing."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from core import appdb, cards, chatstore, home, lessons, notes, project_ask, project_drop, projects, storage, trash


class Drop(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve() / "app"
        self.work = self.base / "Projects"
        for d in (self.base / "config", self.work / "Copies", self.base / "Chats"):
            d.mkdir(parents=True)
        (self.base / "config" / "home.json").write_text(json.dumps({"chats": str(self.base / "Chats"), "work": str(self.work)}))
        (self.work / "Copies" / "a.txt").write_text("x")
        appdb.open_db(self.base)
        cards.open_db(self.base)
        self.access = SimpleNamespace(listed=[], locks=lambda: [])
        (self.base / "elsewhere").mkdir()
        self.id = projects.find_or_make("Copies", str(self.work / "Copies"))
        self.other = projects.find_or_make("Other", str(self.base / "elsewhere"))
        chatstore.save(self.base, [{"id": "1", "title": "mine", "messages": []}, {"id": "2", "title": "his", "messages": []}])
        (home.kept(self.base) / "chat_projects.json").write_text(json.dumps({"1": self.id, "2": self.other}))
        cards.save("run_command", "tool", {"rules": ["global"]}, "x", "", status="kept")
        cards.save("run_command", "tool", {"rules": ["mine"]}, "x", "", status="kept", project_id=self.id)
        notes.add(self.base, "for all")
        notes.add(self.base, "for copies", self.id)

    def told(self, id_):
        d = project_drop.look(self.base, id_, self.access)
        return {"files": d["files"], "chats": len(d["chats"]), "stays": d["stays"]}

    def test_the_question_when_its_chat_is_deleted(self):
        opts = {"plan.ask_project": True, "keep.days": 30}
        self.access.opt = opts.get
        self.assertIsNone(project_ask.look(self.base, "2", self.access))      # his own folder elsewhere: never asked about
        d = project_ask.look(self.base, "1", self.access)
        self.assertEqual((d["name"], d["files"], d["notes"]), ("Copies", 1, 1))
        project_ask.decide(self.base, "1", self.access, True, d)
        self.assertTrue((self.work / "Copies").exists())
        self.assertIsNone(project_ask.look(self.base, "1", self.access))      # kept once: not asked again
        project_ask.save(self.base, self.id, False)
        projects.OfChat(self.base, "3", None)._put(self.id)
        self.assertIsNone(project_ask.look(self.base, "1", self.access))      # another chat uses it
        projects.OfChat(self.base, "3", None)._put(None)
        opts["plan.ask_project"] = False
        self.assertIsNone(project_ask.look(self.base, "1", self.access))
        opts["plan.ask_project"] = True
        (self.work / "Copies" / "b.txt").write_text("y")
        with self.assertRaisesRegex(ValueError, "Something changed"):
            project_ask.decide(self.base, "1", self.access, False, d)
        project_ask.decide(self.base, "1", self.access, False, project_ask.look(self.base, "1", self.access))
        self.assertFalse((self.work / "Copies").exists())
        self.assertIsNone(projects.get(self.id))
        self.assertTrue(trash.listing(self.base) if hasattr(trash, "listing") else True)

    def test_hide_and_show(self):
        project_drop.hide(self.base, self.id)
        self.assertNotIn(self.id, [p["id"] for p in projects.listing()])
        self.assertEqual([r["name"] for r in project_drop.hidden(self.base)], ["Copies"])
        project_drop.show(self.base, self.id)
        self.assertEqual(projects.get(self.id)["root_path"], str(self.work / "Copies"))
        self.assertEqual(project_drop.hidden(self.base), [])
        project_drop.hide(self.base, self.id)
        projects.find_or_make("New", str(self.work / "Copies"))
        with self.assertRaisesRegex(ValueError, "Another project"):
            project_drop.show(self.base, self.id)

    def test_a_hidden_one_is_deleted_with_its_folder(self):
        project_drop.hide(self.base, self.id)
        d = project_drop.look(self.base, self.id, self.access)
        self.assertEqual((d["name"], d["folder"], d["files"], d["stays"]), ("Copies", str(self.work / "Copies"), 1, ""))
        project_drop.delete(self.base, self.id, self.access, self.told(self.id))
        self.assertFalse((self.work / "Copies").exists())
        self.assertEqual(project_drop.hidden(self.base), [])

    def test_a_hidden_one_leaves_a_folder_another_uses(self):
        project_drop.hide(self.base, self.id)
        projects.find_or_make("New", str(self.work / "Copies"))
        project_drop.delete(self.base, self.id, self.access, self.told(self.id))
        self.assertTrue((self.work / "Copies" / "a.txt").exists())

    def test_delete_takes_its_own_things_and_nothing_else(self):
        d = project_drop.look(self.base, self.id, self.access)
        self.assertEqual((d["files"], d["stays"], [c["title"] for c in d["chats"]], d["cards"], d["notes"]), (1, "", ["mine"], 1, 1))
        with self.assertRaisesRegex(ValueError, "working"):
            project_drop.delete(self.base, self.id, self.access, self.told(self.id), ["1"])
        (self.work / "Copies" / "new.txt").write_text("y")
        with self.assertRaisesRegex(ValueError, "changed"):
            project_drop.delete(self.base, self.id, self.access, {"files": 1, "chats": 1, "stays": ""})
        project_drop.delete(self.base, self.id, self.access, self.told(self.id))
        self.assertFalse((self.work / "Copies").exists())
        self.assertEqual(len(trash.listing(self.base)), 1)
        self.assertEqual([c["title"] for c, _o in storage._all(self.base)], ["his"])
        self.assertEqual([c["card"]["rules"] for c in cards.every()], [["global"]])
        self.assertEqual([n["text"] for n in notes.listing(self.base)], ["for all"])
        self.assertEqual([p["id"] for p in projects.listing()], [self.other])
        self.assertEqual(project_drop.hidden(self.base), [])

    def test_a_folder_he_chose_stays(self):
        (self.base / "elsewhere" / "k.txt").write_text("k")
        self.assertIn("not in the app's own place", project_drop.look(self.base, self.other, self.access)["stays"])
        self.assertIn("stays", project_drop.delete(self.base, self.other, self.access, self.told(self.other)))
        self.assertTrue((self.base / "elsewhere" / "k.txt").exists())

    def test_nothing_goes_when_the_folder_is_in_use(self):
        with mock.patch.object(trash, "put", side_effect=PermissionError("open")), self.assertRaisesRegex(ValueError, "in use"):
            project_drop.delete(self.base, self.id, self.access, self.told(self.id))
        self.assertEqual(len(storage._all(self.base)), 2)
        self.assertTrue(projects.get(self.id))


class Revised(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.old = lessons.put(self.base, "Gifs with gifmaker", "make a gif, gifmaker", "--fps 10", "you")["id"]
        lessons.put(self.base, "Backup of photos", "backup photos", "Use robocopy", "you")
        self.bad = [{"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "run_command", "arguments": "gifmaker"}}]}] + [{"role": "tool", "content": "error: no --fps"}] * 3
        self.got = {"cause": lessons.COUNTS[0], "worked": "x", "name": "gifmaker", "known": self.old, "topic": "gifmaker version 3 options", "when": "make a gif", "text": "--rate 10"}

    def look(self, way, **more):
        ask = mock.Mock(return_value={"text": json.dumps({**self.got, **more})})
        return lessons.look_back(self.base, 1, "make a gif", self.bad, way, ask=ask, went=[self.old]), ask

    def test_the_look_back_sees_what_is_there_and_replaces(self):
        _r, ask = self.look("on")
        self.assertIn("--fps 10 [went along in this job", ask.call_args[0][2])
        self.assertEqual({r["id"]: r["text"] for r in lessons.rows(self.base)}, {self.old: "--rate 10", 2: "Use robocopy"})

    def test_ask_first_then_replace(self):
        self.look("ask")
        self.assertIn("--fps 10", lessons.under(self.base, "make a gif")[0])
        p = lessons.view(self.base)[0]
        self.assertEqual((p["waits"], p["old"]), (True, "--fps 10"))
        self.assertEqual(self.look("ask", topic="something else")[0], {})       # one proposal for one lesson
        lessons.change(self.base, p["id"], keep=True)
        self.assertEqual(sorted(r["text"] for r in lessons.rows(self.base)), ["--rate 10", "Use robocopy"])

    def test_it_says_it_already(self):
        self.assertEqual(self.look("on", text="--fps  10")[0], {})

    def test_also_without_the_number(self):
        self.look("on", known=0)
        self.assertEqual(len(lessons.rows(self.base)), 2)

    def test_the_tool_asks_before_it_makes_a_second_one(self):
        new = {"op": "keep", "topic": "gifmaker options", "when": "gifmaker", "text": "--rate"}
        with self.assertRaisesRegex(ValueError, "close to it"):
            lessons.tool(self.base, new)
        lessons.tool(self.base, {**new, "id": self.old})
        self.assertEqual(len(lessons.rows(self.base)), 2)
        lessons.tool(self.base, {**new, "topic": "gifmaker colors", "when": "colors of a gif", "new": True})
        self.assertEqual(len(lessons.rows(self.base)), 3)
        lessons.tool(self.base, {"op": "keep", "topic": "Video cutting", "when": "cut a video", "text": "ffmpeg -ss"})
        self.assertEqual(len(lessons.rows(self.base)), 4)
