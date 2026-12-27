"""Kept passwords, made-up ones, and what is remembered for forms."""
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

from core import browser_list, hands, logins, my_details, options, site_rules
from core.store import JsonStore

OPT = options.Options({})


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)


class Passwords(Base):
    def test_made_up(self):
        for _ in range(300):
            text = logins.make(OPT)
            self.assertEqual(len(text), 16)
            self.assertTrue(text[0].isalpha() and any(c.isupper() for c in text) and any(c.islower() for c in text) and any(c.isdigit() for c in text) and text.count("!") == 1, text)
        self.assertEqual(len(logins.make(OPT, "8 to 12 characters, letters and numbers only")), 12)
        self.assertTrue(logins.make(OPT, "8 to 12 characters, letters and numbers only").isalnum())
        self.assertEqual((len(logins.make(OPT, "at least 20 characters")), len(logins.make(OPT, "", 10)), len(logins.make(OPT, "at least 8 characters"))), (20, 10, 16))

    def test_kept_and_found(self):
        logins.put(self.base, "https://www.Shop.test/login", "ann", "one")
        logins.put(self.base, r"C:\Games\Steam.exe", "", "two")
        self.assertEqual([r["name"] for r in logins.view(self.base)], ["shop.test", "steam"])
        self.assertNotIn("sealed", str(logins.view(self.base)))
        self.assertEqual(logins.text_of(logins.find(self.base, "my.shop.test", site=True)), "one")
        for name, site in (("evilshop.test", True), ("shop.test.evil.test", True), ("steamx", False)):
            with self.assertRaisesRegex(ValueError, "keeps no password"):
                logins.find(self.base, name, site=site)
        logins.put(self.base, "shop.test", "bob", "three")
        with self.assertRaisesRegex(ValueError, "ann, bob"):
            logins.find(self.base, "shop.test", site=True)
        self.assertEqual(logins.text_of(logins.find(self.base, "shop.test", "Bob", True)), "three")
        logins.put(self.base, "shop.test", "bob", "four")
        self.assertEqual(len(logins.rows(self.base)), 3)

    def test_new_account(self):
        a = logins.text_of(logins.fresh(self.base, "new.test", "ann@x.test", OPT))
        self.assertEqual(logins.text_of(logins.fresh(self.base, "new.test", "ann@x.test", OPT)), a)      # asked again: not another one
        self.assertNotEqual(logins.text_of(logins.fresh(self.base, "new.test", "ann@x.test", OPT, "at most 10")), a)
        logins.put(self.base, "old.test", "ann", "his own")
        with self.assertRaisesRegex(ValueError, "already keeps"):
            logins.fresh(self.base, "old.test", "ann", OPT)

    def test_into_a_program(self):
        logins.put(self.base, "steam", "", "pass word!")
        h = hands.Hands(SimpleNamespace(program=lambda i: r"C:\x\Steam.exe"), "c", access=SimpleNamespace(base=self.base))
        h.window, h.control = lambda w=None: {"id": 1, "title": "Sign in"}, lambda w, on: {"secret": on == "2"}
        self.assertEqual(h.belongs({"on": "2"})[2]["name"], "steam")
        with self.assertRaisesRegex(ValueError, "no password box"):
            h.belongs({"on": "1"})
        h.d.program = lambda i: r"C:\x\notsteam.exe"                       # only calls itself so in its window
        with self.assertRaisesRegex(ValueError, "keeps no password"):
            h.belongs({"on": "2"})


class Forms(Base):
    def test_off_as_it_comes(self):
        self.assertEqual((OPT("forms.remember"), OPT("forms.list")), ("off", False))

    def test_remembered(self):
        keep = lambda *a: my_details.remember(self.base, *a)      # noqa: E731
        for what, bad in (("zip", "4111 1111 1111 1111"), ("last", "123-45-6789"), ("phone", "4111111111111111"), ("email", "no address"), ("card", "x"), ("first", "")):
            self.assertFalse(keep(what, bad, "a.test"), bad)
        keep("email", "a@x.test", "a.test")
        self.assertEqual(my_details.ready(self.base, "other.test")["email"], "a@x.test")
        keep("email", "b@x.test", "b.test")
        self.assertEqual(my_details.ready(self.base, "other.test")["email"], ["b@x.test", "a@x.test"])
        self.assertEqual(my_details.ready(self.base, "www.a.test")["email"], "a@x.test")
        keep("email", "b@x.test", "a.test")                                # the last one he used there
        self.assertEqual(my_details.ready(self.base, "a.test")["email"], "b@x.test")
        keep("name", "Ann Lee", "")
        self.assertEqual({k: my_details.ready(self.base)[k] for k in ("first", "last")}, {"first": "Ann", "last": "Lee"})
        site_rules.rule(self.base, "bank.test", "never")
        self.assertFalse(keep("email", "c@x.test", "www.bank.test"))
        my_details.forget(self.base, "email", "a@x.test")
        self.assertEqual(my_details.ready(self.base, "c.test")["email"], "b@x.test")
        my_details.forget(self.base)
        self.assertEqual(my_details.rows(self.base), [])

    def test_the_old_form(self):
        (self.base / "config").mkdir()
        (self.base / "config" / "browser_details.json").write_text('{"first": "Ann", "zip": "98101"}')
        self.assertEqual(my_details.ready(self.base), {"first": "Ann", "zip": "98101"})

    def test_the_browsers_list(self):
        file = self.base / "BraveSoftware/Brave-Browser/User Data/Default/Web Data"
        file.parent.mkdir(parents=True)
        db = sqlite3.connect(file)
        db.executescript("""create table address_type_tokens (guid text, type integer, value text, verification_status integer); create table autofill (name text, value text, value_lower text, date_created integer, date_last_used integer, count integer);
          create table credit_cards (name_on_card text); insert into credit_cards values ('SECRET');
          insert into address_type_tokens values ('g', 3, 'Ann', 1), ('g', 35, '98101', 1), ('g', 999, 'odd', 1);
          insert into autofill values ('email', 'ann@x.test', '', 0, 5, 3), ('email', 'typo@x', '', 0, 5, 1), ('comment', 'private words', '', 0, 5, 9), ('user_name', 'annl', '', 0, 6, 2);""")
        db.commit()
        db.close()
        self.assertEqual(browser_list.look(self.base, self.base), {})      # off
        JsonStore(self.base / "config" / "settings.json").update(agent={"forms.list": True})
        self.assertIn("4 new", browser_list.look(self.base, self.base)["said"])
        self.assertEqual(sorted(r["value"] for r in my_details.rows(self.base)), ["98101", "Ann", "ann@x.test", "annl"])
        file.write_bytes(b"not a database, long enough to be looked at" * 50)
        self.assertIn("Close Brave", browser_list.look(self.base, self.base, 0)["said"])
        self.assertLess(time.time() - browser_list.look(self.base, self.base)["at"], 60)


if __name__ == "__main__":
    unittest.main()
