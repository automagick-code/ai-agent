"""One list "Notes": always, or only when it is about something (core/note_list.py), its page and the tool of the model."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from core import lessons, note_list as nl, notes
from web import api_notes


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)


class List(Base):
    def test_one_list_and_where_it_goes(self):
        a, _ = nl.add(self.base, "Speak plainly.")
        b, new = nl.add(self.base, "Use yt-dlp with --no-mtime.", "download a video, yt-dlp", 4)
        self.assertEqual((a["id"], b["id"], new), ("1", "w1", True))
        self.assertEqual(nl.add(self.base, "use yt-dlp with --no-mtime", "yt-dlp", 4)[1], False)
        self.assertEqual([[n["text"][:5] for n in nl.view(self.base, p)] for p in (None, 4, 5)], [["Speak"], ["Use y"], []])
        self.assertIn("plainly", notes.block(self.base, 4))
        self.assertNotIn("yt-dlp", notes.block(self.base, 4))
        self.assertIn("--no-mtime", lessons.under(self.base, "run yt-dlp", 4)[0])

    def test_two_that_begin_the_same_both_stay(self):
        for end in ("red", "blue"):
            nl.add(self.base, f"The door of the shop in the old town is {end}", "door of the shop")
        self.assertEqual(len(nl.view(self.base)), 2)

    def test_from_always_to_sometimes_and_back(self):
        nl.add(self.base, "Port 80", project=4, by="model")
        n = nl.change(self.base, "1", when="router, port")
        self.assertEqual((n["id"], n["when"], n["project"], n["by"], len(nl.view(self.base))), ("w1", "router, port", 4, "model", 1))
        nl.change(self.base, "w1", on=False)
        n = nl.change(self.base, "w1", when="", project=None)
        self.assertEqual((n["id"], n["when"], n["project"], n["on"], len(nl.view(self.base))), ("2", "", None, False, 1))

    def test_refused_and_nothing_is_lost(self):
        nl.add(self.base, "Keep me")
        for bad in (lambda: nl.change(self.base, "1", when=" , "), lambda: nl.change(self.base, "9", on=True), lambda: nl.change(self.base, "x", on=True), lambda: nl.change(self.base, "1", when="a thing", text="")):
            self.assertRaises(ValueError, bad)
        self.assertEqual([(n["id"], n["text"], n["when"]) for n in nl.view(self.base)], [("1", "Keep me", "")])

    def test_a_proposal(self):
        old = lessons.put(self.base, "Gifs", "make a gif", "--fps 10", "the model")["id"]
        lessons.put(self.base, "Gifs, new", "make a gif", "--rate 10", lessons.LOOKED, waits=True, instead=old)
        first = nl.view(self.base)[0]
        self.assertEqual((first["waits"], first["old"]), (True, "--fps 10"))
        nl.change(self.base, first["id"], text="--rate 12")       # he puts it right: that is a yes
        self.assertEqual([(n["text"], n["waits"]) for n in nl.view(self.base)], [("--rate 12", False)])
        self.assertEqual(lessons.under(self.base, "make a gif", looked=False), ("", []))      # "Learn from mistakes" is off
        self.assertTrue(lessons.under(self.base, "make a gif")[0])

    def test_the_tool(self):
        t = lambda project=None, **a: nl.tool(self.base, a, project)      # noqa: E731
        self.assertIn('Saved as note 1, for all projects: "Call me Sam"', t(op="add", text="Call me Sam"))
        self.assertIn('Saved as note w1, for this project: "x needs --y"', t(5, op="add", text="x needs --y", when="tool x"))
        self.assertIn("for all projects", t(5, op="add", text="winget wants the id in quotes", when="install with winget", where="all"))
        self.assertIn("only when it is about: tool x", t(5, op="list"))
        self.assertNotIn("tool x", t(6, op="list"))
        nl.add(self.base, "His own", "garden")
        self.assertRaisesRegex(ValueError, "not yours", t, op="remove", id="w3")
        self.assertRaisesRegex(ValueError, "no note w1 here", t, 6, op="remove", id="w1")
        self.assertRaisesRegex(ValueError, "no project", t, op="add", text="x", when="y z", where="project")
        self.assertIn("Changed note w1", t(5, op="add", id="w1", text="x needs --z"))
        self.assertIn("Changed note 1", t(op="add", id=1, text="Call me Samuel"))
        self.assertIn("Removed note w1", t(5, op="remove", id="w1"))
        self.assertEqual(len(nl.view(self.base)), 3)


class Page(Base):
    def post(self, **body):
        app = SimpleNamespace(base=self.base)
        with mock.patch.object(api_notes.projects, "get", lambda n: n == 4 and {"id": 4}), mock.patch.object(api_notes.projects, "listing", lambda: [{"id": 4, "name": "Deals"}]), mock.patch.object(api_notes.role_texts, "names", lambda b: [{"id": "coding", "name": "Coding"}]):
            return api_notes.notes_post(app, {"body": body})

    def test_add_change_remove(self):
        d = self.post(add={"text": "For coding", "project": None, "roles": ["coding", "gone"]})
        self.assertEqual((d["notes"][0]["roles"], d["elsewhere"]), (["coding"], 0))
        d = self.post(change={"id": "1", "when": "python", "project": 4})
        self.assertEqual((d["notes"], d["elsewhere"]), ([], 1))
        d = self.post(change={"id": "w1", "on": False}, list=4)
        self.assertEqual([(n["id"], n["on"]) for n in d["notes"]], [("w1", False)])
        self.assertRaises(ValueError, self.post, add={"text": "x", "project": 9})
        self.assertEqual(self.post(remove="w1", list=4)["notes"], [])


if __name__ == "__main__":
    unittest.main()
