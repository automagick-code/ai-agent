"""Security, Connections and Trusted connections: nothing becomes allowed from outside without a click of his, each connection has its own rules, and a key never goes to another address."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from core import options, other_backend, outside, outside_keys, permissions, policy, runner, undo
from core.reach import kept, may, outbox, own, tool
from tests import fake_outside, fake_phone
from web import api_backend, api_outside, api_phone


class Trusted(fake_phone.Phone):
    def gate(self, chat, name, **args):
        access = permissions.Access(self.app, chat)
        run = runner.Runner(self.base, access, undo.Changes(self.base, chat))
        try:
            with may.from_outside(chat):
                return "ask" if run.gate(name, args) else ""
        except policy.NotRun:
            return "no"

    def all_yes(self):
        self.set(**{f"do.{a[0]}": "yes" for a in options.ACTS}, **{f"file.{p[0]}.{w}": "yes" for p in options.PLACES for w in options.WAYS}, **{"answers.smart": False})

    def rows(self):
        return {w["id"]: w for w in api_phone.get(self.app, {})["ways"]}

    def test_as_it_comes_and_the_old_shared_values(self):
        self.assertEqual((self.rows(), kept.opt(self.base, "telegram")("phone.may.commands")), ({}, "ask"))
        self.set(**{"phone.may.commands": "no", "phone.quiet_from": "21:00"})
        self.post(add="telegram")
        self.assertEqual(kept.opt(self.base, "telegram")("phone.may.commands"), "no")
        self.assertEqual(kept.opt(self.base, "telegram")("phone.quiet_from"), "21:00")
        self.assertFalse(self.rows()["telegram"]["on"])
        for hard in own.HARD:
            self.assertEqual(kept.opt(self.base, "telegram")(hard), "no")

    def test_one_loosened_leaves_the_other_alone(self):
        self.post(add="telegram"), self.post(add="telegram"), self.post(add="mail")
        self.assertEqual(set(self.rows()), {"telegram", "telegram-2", "mail"})
        self.all_yes()
        self.post(way="telegram", start="all")
        secret = {"path": str(self.root / ".env")}
        self.assertEqual([self.gate(f"phone-{w}-1", "read_file", **secret) for w in ("telegram-2", "mail")], ["no", "no"])
        self.assertNotEqual(self.gate("phone-telegram-1", "read_file", **secret), "no")
        self.assertEqual([self.rows()[w]["start"] for w in ("telegram", "telegram-2", "mail")], ["all", "careful", "careful"])
        self.assertEqual(self.app.settings.load().get("agent", {}).get("phone.may.secrets"), None)

    def test_only_messages_does_nothing_where_permissions_say_allow(self):
        self.post(add="telegram")
        self.all_yes()
        self.assertEqual(self.gate("phone-telegram-1", "run_command", command="echo hi"), "")
        self.post(way="telegram", start="talk")
        self.assertEqual(self.gate("phone-telegram-1", "run_command", command="echo hi"), "no")
        self.assertEqual(self.gate("phone-telegram-1", "write_file", path=str(self.root / "a.txt"), content="x"), "no")
        self.assertFalse(may.event({"summary": "Load a model for this?"}, kept.opt(self.base, "telegram")))

    def test_a_removed_one_allows_nothing_and_leaves_nothing(self):
        self.post(add="telegram")
        self.post(way="telegram", set={"token": fake_phone.TOKEN})
        self.post(way="telegram", start="all")
        outbox.put(self.base, "x", to="telegram")
        self.post(way="telegram", remove=True)
        self.assertEqual((self.rows(), kept.there(self.base, "telegram", "token"), outbox.waiting(self.base)), ({}, False, 0))
        self.assertEqual(self.gate("phone-telegram-1", "read_file", path=str(self.root / ".env")), "no")
        self.assertEqual(self.gate("phone-telegram-1", "setting", op="set", id="do.install", value="no"), "no")
        self.assertEqual(self.post(add="telegram")["added"], "telegram-2")      # never the number of an old one
        with self.assertRaises(ValueError):
            self.post(way="telegram", on=True)

    def test_files_go_by_the_rule_of_where_they_go(self):
        self.post(add="telegram"), self.post(add="mail")
        self.post(way="telegram", option={"phone.files_out": "yes"}), self.post(way="mail", option={"phone.files_out": "no"})
        kept.configure(self.base, "telegram", on=True), kept.configure(self.base, "mail", on=True)
        path = self.root / "a.txt"
        path.write_text("x")
        access = permissions.Access(self.app, "c1")
        with mock.patch.object(tool, "on", lambda: True):
            kept.config(self.base).update(first="mail")
            with self.assertRaises(policy.NotRun):
                tool.gate(access, {"op": "file", "path": str(path)})
            kept.config(self.base).update(first="telegram")
            tool.gate(access, {"op": "file", "path": str(path)})
            tool.run(access, {"op": "file", "path": str(path)})
        self.assertEqual(kept.state(self.base).load()["outbox"][0]["to"], "telegram")

    def test_strangers_are_noted_only_when_he_wants_it(self):
        kept.config(self.base).update(note=False)
        kept.State(self.base, "telegram").stranger("eve", "x")
        self.assertEqual(kept.state(self.base).load()["strangers"], [])
        self.post(note=True)
        kept.State(self.base, "telegram").stranger("eve", "x")
        self.assertEqual(len(kept.state(self.base).load()["strangers"]), 1)

    def test_wrong_settings_and_the_same_bot_twice(self):
        self.post(add="telegram"), self.post(add="telegram")
        for bad in ({"do.install": "yes"}, {"phone.may.money": "maybe"}, {"tool.phone": "on"}):
            with self.assertRaises(ValueError):
                self.post(way="telegram", option=bad)
        self.post(way="telegram", set={"token": fake_phone.TOKEN})
        with self.assertRaisesRegex(ValueError, "already"):
            self.post(way="telegram-2", set={"token": fake_phone.TOKEN})


class Services(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.app = SimpleNamespace(base=Path(tmp.name))
        (self.app.base / "config").mkdir()
        fake_outside.start(self)

    def post(self, **b):
        return {s["id"]: s for s in api_outside.post(self.app, {"body": b})["services"]}

    def test_a_ready_one_moves_and_its_key_stays_behind(self):
        fake_outside.ready(self.app.base)
        self.assertTrue(self.post(op="edit", service="openrouter", name="My router")["openrouter"]["key"])
        got = self.post(op="edit", service="openrouter", name="My router", url="https://else.test/v1")["openrouter"]
        self.assertEqual((got["name"], got["key"], got["on"], outside_keys.key(self.app.base, "openrouter")), ("My router", False, False, ""))
        self.assertFalse(outside.free(got, "maker/one:free"))
        with self.assertRaises(ValueError):
            self.post(op="edit", service="openrouter", url="http://else.test/v1")

    def test_removed_and_added_again(self):
        fake_outside.ready(self.app.base)
        self.assertNotIn("openrouter", self.post(op="drop", service="openrouter"))
        self.assertEqual(outside.line(self.app.base, "helper"), [])
        self.assertEqual(api_outside.get(self.app, {})["missing"], [{"id": "openrouter", "name": "OpenRouter"}])
        got = self.post(op="back", service="openrouter")["openrouter"]
        self.assertEqual((got["on"], got["key"], got["url"]), (False, False, outside.FIXED["openrouter"][1]))


class Setups(Services):
    test_a_ready_one_moves_and_its_key_stays_behind = test_removed_and_added_again = None

    def test_key_and_address_belong_together(self):
        base, key = self.app.base, lambda: other_backend._key(other_backend.store(base).load())
        self.assertEqual(other_backend.mode(base), "all")
        other_backend.put(base, {"address": "http://127.0.0.1:1", "key": "one-key", "model": "m", "mode": "server"})
        other_backend.keep(base, "First")
        other_backend.put(base, {"address": "http://127.0.0.1:2"})
        self.assertEqual(key(), "")
        with mock.patch.object(api_backend, "get", lambda app, req: other_backend.view(app.base)):
            self.app.server = SimpleNamespace(status=lambda: {})
            shown = api_backend.post(self.app, {"body": {"load": "First"}})
            self.assertEqual((shown["address"], shown["mode"], key()), ("http://127.0.0.1:1", "server", "one-key"))
            self.assertNotIn("key", shown["kept"][0])
            other_backend.put(base, {"key": "other"})
            api_backend.post(self.app, {"body": {"sealed": "x", "model": "n"}})
            self.assertEqual(key(), "other")
            self.assertEqual(api_backend.post(self.app, {"body": {"drop": "First"}})["kept"], [])


if __name__ == "__main__":
    unittest.main()
