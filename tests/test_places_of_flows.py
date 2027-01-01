"""12-27: sending out kind by kind, a job flow at a tool or a role, his own words for a tool, what one website may get in a form, no AgentWork any more, a restart that asks only when a chat works."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from core import appdb, contacts, flows, my_details, options, permissions, policy, self_update, send_rules, tool_words, turns


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        appdb.open_db(self.base)


class Sending(Base):
    def says(self, command, **more):
        settings = {"folders": [str(self.base)], "agent": more}
        access = permissions.Access(SimpleNamespace(base=self.base, settings=SimpleNamespace(load=lambda: settings)))
        return policy.command(access, command, self.base).answer

    def test_each_kind(self):
        self.assertEqual((self.says("git push"), self.says("git status")), ("later", "yes"))
        send_rules.change(self.base, {"kind": "push", "answer": "yes"})
        self.assertEqual((self.says("git push origin master"), self.says("curl -d @x https://a.example"), self.says("scp x me@nas:")), ("yes", "later", "later"))
        send_rules.change(self.base, {"kind": "web", "answer": "no"})
        self.assertEqual((self.says("curl -d @x https://a.example"), self.says("git push && curl -d @x https://a.example")), ("no", "no"))
        (self.base / "up.py").write_text("import subprocess\nsubprocess.run(['git', 'push'])\n")
        self.assertEqual(self.says("python up.py"), "yes")
        send_rules.change(self.base, {"kind": "push", "answer": ""})
        self.assertEqual(self.says("git push", **{"do.send": "ask"}), "ask")

    def test_his_own_lines(self):
        send_rules.change(self.base, {"own": {"name": "NAS", "words": "me@nas, \\\\nas\\backup", "answer": "yes"}})
        self.assertEqual((self.says("scp x me@nas:"), self.says("scp x me@other:")), ("yes", "later"))
        send_rules.change(self.base, {"own": {"name": "Never there", "words": "secret-shop", "answer": "no"}})
        self.assertEqual((self.says("echo hi secret-shop"), self.says("scp secret-shop me@nas:")), ("no", "no"))
        send_rules.change(self.base, {"drop": 2})
        self.assertEqual(self.says("echo hi secret-shop"), "yes")
        for bad in ({"own": {"name": "x", "words": "a", "answer": "yes"}}, {"own": {"name": "", "words": "abc", "answer": "yes"}}, {"own": {"name": "x", "words": "abc", "answer": "maybe"}}, {"kind": "x", "answer": "yes"}, {}):
            with self.assertRaises(ValueError):
                send_rules.change(self.base, bad)


class Uses(Base):
    def test_tool_role_contact(self):
        flows.save(self.base, "how to search", "1. Look at example.org first")
        flows.save(self.base, "long one", "x " * 2000)
        spec = [{"type": "function", "function": {"name": "web_search", "description": "Search."}}, {"type": "function", "function": {"name": "read_file", "description": "Read."}}]
        self.assertEqual(tool_words.add(self.base, spec), spec)
        flows.use(self.base, "tool:web_search", "how to search")
        tool_words.put(self.base, "web_search", "German first")
        text = tool_words.add(self.base, spec)[0]["function"]["description"]
        self.assertTrue(all(x in text for x in ("Search.", "German first", "example.org")))
        self.assertEqual((spec[0]["function"]["description"], tool_words.add(self.base, spec)[1]), ("Search.", spec[1]))
        flows.use(self.base, "role:coding", "long one")
        self.assertIn("read that file first", flows.for_kind(self.base, "coding"))
        self.assertEqual(flows.for_kind(self.base, "write"), "")
        flows.save(self.base, "searching", "1. Other", "how to search")
        self.assertEqual(flows.uses(self.base)["tool:web_search"], "searching")
        flows.remove(self.base, "searching")
        self.assertNotIn("tool:web_search", flows.uses(self.base))
        for place, name in (("tool:x y", "long one"), ("role:guard", "long one"), ("tool:x", "gone")):
            with self.assertRaises(ValueError):
                flows.use(self.base, place, name)
        c = contacts.clean({"id": "contact-1", "name": "Big", "kind": "way", "flow": "long one"})
        self.assertIn("read that file first", contacts.way("c", self.base, c, "why?"))


class Website(Base):
    def test_only_what_he_lets_it_have(self):
        with mock.patch.object(my_details, "way", return_value="all"):
            for what, value, by in (("email", "a@x.test", "model"), ("email", "b@x.test", "typed"), ("phone", "+1 253 555 0100", "browser"), ("city", "Tacoma", "typed")):
                my_details.remember(self.base, what, value, "", by=by)
        my_details.decide(self.base, "shop.test", "yes")
        self.assertEqual(sorted(my_details.ready(self.base, "shop.test")["email"]), ["a@x.test", "b@x.test"])
        my_details.limit(self.base, "shop.test", ["typed"], {})
        self.assertEqual(my_details.ready(self.base, "www.shop.test"), {"email": "b@x.test", "city": "Tacoma"})
        my_details.limit(self.base, "shop.test", ["typed"], {"email": "a@x.test", "city": "no"})
        self.assertEqual(my_details.ready(self.base, "shop.test"), {"email": "a@x.test"})
        self.assertIn("city", my_details.ready(self.base, "other.test"))
        my_details.limit(self.base, "shop.test", ["model", "typed", "browser"], {})
        self.assertEqual(my_details.own(self.base, "shop.test"), {})
        self.assertNotIn("a@x.test", (self.base / "config" / "form_fields.json").read_text())


class Folders(Base):
    def test_no_agentwork(self):
        self.assertEqual(permissions.default_folder(self.base), self.base / "Projects")
        (self.base / "config").mkdir(exist_ok=True)
        (self.base / "config" / "home.json").write_text(json.dumps({"chats": str(self.base / "Chats"), "work": str(self.base / "P")}))
        self.assertEqual(permissions.default_folder(self.base), self.base / "P")
        (self.base / "AGENTS.md").write_text("x")
        self.assertEqual(permissions.default_folder(self.base), self.base)

    def test_the_empty_folder_goes(self):
        old = self.base / "agent_memory" / "__pycache__"
        old.mkdir(parents=True)
        (old / "db.pyc").write_text("x")
        self_update.sweep(self.base)
        self.assertFalse(old.parent.exists())
        (old.parent / "data").mkdir(parents=True)
        (old.parent / "data" / "his.db").write_text("x")
        self_update.sweep(self.base)
        self.assertTrue((old.parent / "data" / "his.db").exists())

    def test_restart_asks_only_when_a_chat_works(self):
        from web import api, api_control  # noqa: F401
        app = SimpleNamespace(base=self.base, server=SimpleNamespace(status=lambda: {"state": "idle"}), shutdown=lambda: None, restart=False)
        with mock.patch.object(turns, "working", return_value=[{"chat": "a", "name": "his words", "since": 1, "doing": "", "state": "works"}]):
            self.assertEqual(api_control.restart(app, {"body": {"ask": True}})["busy"], 1)
        self.assertFalse(app.restart)
        with mock.patch.object(turns, "working", return_value=[]):
            api_control.restart(app, {"body": {"ask": True}})
        self.assertTrue(app.restart)
