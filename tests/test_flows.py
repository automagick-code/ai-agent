"""Job flows, the places a web search goes to, forms website by website, Save in the browser's question, and a settings file that is busy for a moment."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from core import agent_web, appdb, flows, logins, my_details, projects, save_bubble, search_chain
from core.store import JsonStore


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        appdb.open_db(self.base)


class Flows(Base):
    def test_kept_changed_named(self):
        flows.save(self.base, "weekly report", "1. Open sales.csv")
        flows.save(self.base, "backup", "1. Copy it")
        with self.assertRaisesRegex(ValueError, "already"):
            flows.save(self.base, "backup", "other")
        self.assertIn("weekly report.md", flows.under(self.base, "Do the job flow \"weekly report\"."))
        self.assertEqual([f["name"] for f in flows.named(self.base, "do the flow backup now")], ["backup"])
        for said in ("make a backup of my files", "a weekly look at the report", ""):
            self.assertEqual(flows.named(self.base, said), [], said)
        flows.save(self.base, "monthly report", "1. Open all", "weekly report")
        self.assertEqual(sorted(f["name"] for f in flows.listing(self.base)), ["backup", "monthly report"])
        flows.remove(self.base, "backup")
        self.assertEqual(len(flows.listing(self.base)), 1)
        for name in ("../../x", "a/b", "..\\y"):
            flows.save(self.base, name, "x")
        self.assertTrue(all(Path(f["path"]).parent == flows.folder(self.base) for f in flows.listing(self.base)))
        for name, text in (("", "x"), ("..", "x"), ("y", " ")):
            with self.assertRaises(ValueError):
                flows.save(self.base, name, text)

    def test_a_copy_of_his_own(self):
        folder = self.base / "p"
        (folder / "workflows").mkdir(parents=True)
        (folder / "workflows" / "weekly.md").write_text("1. Open it", encoding="utf-8")
        projects.find_or_make("Shop", str(folder))
        theirs = next(f for f in flows.listing(self.base) if f["name"] == "weekly")
        self.assertFalse(theirs["own"])
        self.assertEqual([flows.copy(self.base, theirs["path"]) for _ in range(2)], ["weekly (my copy)", "weekly (my copy 2)"])
        mine = next(f for f in flows.listing(self.base) if f["name"] == "weekly (my copy)")
        self.assertTrue(mine["own"])
        self.assertEqual([f["name"] for f in flows.named(self.base, "Do the job flow \"weekly (my copy)\".")], ["weekly (my copy)"])
        self.assertEqual([f["name"] for f in flows.named(self.base, "Do the job flow \"weekly\".")], ["weekly"])
        flows.save(self.base, mine["name"], "1. Mine", mine["name"])
        self.assertEqual((folder / "workflows" / "weekly.md").read_text(encoding="utf-8"), "1. Open it")
        with self.assertRaises(ValueError):
            flows.copy(self.base, str(folder / "secret.txt"))

    def test_additions(self):
        flows.add(self.base, "coding", "Keep my comments.")
        self.assertEqual(next(k for k in flows.kinds(self.base) if k["id"] == "coding")["adds"], "Keep my comments.")
        flows.add(self.base, "coding", "")
        self.assertEqual(flows.adds(self.base), {})
        with self.assertRaises(ValueError):
            flows.add(self.base, "nothing", "x")

    def test_project_off_the_list(self):
        folder = self.base / "p"
        folder.mkdir()
        id_ = projects.find_or_make("Old one", str(folder))
        projects.retire(id_, "Old one (taken off the list)")
        self.assertNotIn(id_, [p["id"] for p in projects.listing()])
        self.assertTrue(folder.is_dir())


class Places(Base):
    def setUp(self):
        super().setUp()
        agent_web.setup(self.base)

    def names(self, on=True):
        return [p["name"] for p in search_chain.places() if p["on"] or not on]

    def test_order_on_off_own(self):
        usual = self.names()
        search_chain.change({"order": ["Bing", *[n for n in usual if n != "Bing"]]})
        self.assertEqual(self.names()[0], "Bing")
        search_chain.change({"name": "Bing", "on": False})
        self.assertNotIn("Bing", self.names())
        self.assertIn("Bing", self.names(False))
        self.assertNotIn("Bing", [r[0] for r in search_chain._sources(None)])
        search_chain.change({"add": {"name": "Mine", "url": "https://searx.example.com"}})
        self.assertEqual(self.names()[0], "Mine")
        for bad in ({"name": "Mine", "url": "https://x.example"}, {"name": "B", "url": "file:///etc/passwd"}, {"name": "", "url": "https://x.example"}):
            with self.assertRaises(ValueError):
                search_chain.change({"add": bad})
        search_chain.change({"drop": "Mine"})
        self.assertNotIn("Mine", self.names(False))
        search_chain.change({"usual": True})
        self.assertEqual(sorted(self.names()), sorted(usual))

    def test_own_place_is_asked(self):
        from core import search_sources
        reply = mock.MagicMock()
        reply.__enter__.return_value.read.return_value = json.dumps({"results": [{"url": "https://a.example/x", "title": "A", "content": "text"}]}).encode()
        with mock.patch("urllib.request.urlopen", return_value=reply) as ask:
            self.assertEqual(search_sources.own("https://searx.example.com/")("red shoes")[0]["url"], "https://a.example/x")
        self.assertEqual(ask.call_args[0][0].full_url, "https://searx.example.com/search?q=red+shoes&format=json")


class Forms(Base):
    def test_website_by_website(self):
        JsonStore(self.base / "config" / "settings.json").update(options={"forms.remember": "model"})
        self.assertEqual(my_details.says(self.base, "shop.test"), "")
        self.assertTrue(my_details.typed(self.base, "email", "ann@x.test", "www.shop.test"))
        self.assertFalse(my_details.typed(self.base, "city", "Tacoma", "www.shop.test"))            # asked once
        self.assertEqual(my_details.rows(self.base), [])
        my_details.decide(self.base, my_details.waiting(self.base)[0]["site"], "yes")
        self.assertEqual({r["value"] for r in my_details.rows(self.base)}, {"ann@x.test", "Tacoma"})
        my_details.typed(self.base, "email", "b@x.test", "other.test")
        my_details.decide(self.base, "other.test", "never")
        self.assertFalse(my_details.typed(self.base, "email", "b@x.test", "other.test"))
        self.assertEqual((my_details.waiting(self.base), len(my_details.rows(self.base))), ([], 2))


class Passwords(Base):
    def test_change_and_for_him(self):
        logins.put(self.base, "shop.test", "ann", "one")
        logins.put(self.base, "steam", "ann", "two")
        id_ = logins.rows(self.base)[0]["id"]
        logins.edit(self.base, id_, "shop.test", "anna", "")
        self.assertEqual((logins.show(self.base, id_), logins.rows(self.base)[0]["user"]), ("one", "anna"))
        logins.edit(self.base, id_, "shop.test", "anna", "three")
        self.assertEqual(logins.for_him(self.base, "www.shop.test"), [{"user": "anna", "text": "three"}])
        self.assertEqual((logins.for_him(self.base, "evilshop.test"), logins.for_him(self.base, "steam"), logins.sites(self.base)), ([], [], ["shop.test"]))

    def test_save_is_pressed_only_there(self):
        def desk(program, rows):
            done = []
            return done, SimpleNamespace(small_windows=lambda w, h: [1], program=lambda w: program, controls=lambda w: rows, act=lambda w, b, t: done.append(b["name"]) or True)
        ask, save, never = {"name": "Save password?", "type": "Text"}, {"name": "Save", "type": "Button"}, {"name": "Never", "type": "Button"}
        brave = r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe"
        done, d = desk(brave, [ask, never, save])
        self.assertTrue(save_bubble.press(d, .05, lambda s: None))
        self.assertEqual(done, ["Save"])
        for program, rows in ((brave, [{"name": "Save address?", "type": "Text"}, save]), (brave, [ask, never]), (r"C:\x\notepad.exe", [ask, save])):
            done, d = desk(program, rows)
            self.assertFalse(save_bubble.press(d, .02, lambda s: None))
            self.assertEqual(done, [])


class Store(Base):
    def test_busy_is_not_broken(self):
        s = JsonStore(self.base / "a.json", {"x": 1})
        s.update(x=2)
        real, n = Path.read_text, []

        def busy(me, *a, **k):
            if me == s.path and len(n) < 3:
                n.append(1)
                raise PermissionError("busy")
            return real(me, *a, **k)
        with mock.patch.object(Path, "read_text", busy), mock.patch("time.sleep"):
            self.assertEqual(s.load()["x"], 2)
        self.assertFalse((self.base / "a.bad").exists())
        with mock.patch.object(os, "replace", side_effect=[PermissionError(), os.replace(self.base / "a.json", self.base / "a.json")]), mock.patch("time.sleep"):
            s.save({"x": 3})
