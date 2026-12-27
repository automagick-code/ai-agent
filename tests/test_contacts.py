"""Contacts: his own list of whom the agent can ask, with a key or with instructions of his (core/contacts.py)."""
import unittest

from core import contacts, outside, outside_plan, site_rules
from tests import fake_outside as fake, test_outside, test_outside_chat, test_planner

WAY = {"name": "Web friend", "kind": "way", "way": "Open https://ask.test and paste it.", "site": "https://www.ask.test/new", "first": "Answer short."}


def load_tests(loader, tests, pattern):
    return unittest.TestSuite(c(n) for c in (Book, InTheChat, Plan) for n in vars(c) if n.startswith("test_"))


class Book(test_outside.Outside):
    def test_a_list_of_his_own(self):
        self.assertEqual(contacts.specs(self.base), [])
        got = self.post(op="contact", contact=WAY)["contacts"]
        self.assertEqual([(c["id"], c["site"], c["why"]) for c in got], [("contact-1", "ask.test", "")])
        got = self.post(op="contact", contact={"name": "Big one", "kind": "key", "service": "openrouter", "model": "maker/paid"})["contacts"]
        self.assertIn("switched off", got[1]["why"])
        self.assertIn("Web friend", contacts.specs(self.base)[0]["function"]["description"])
        self.assertNotIn("Big one", contacts.specs(self.base)[0]["function"]["description"])
        fake.ready(self.base, rows=(("openrouter", "x:free"),))
        self.assertIn("cost money", api(self)["contacts"][1]["why"])
        self.post(op="contact", contact={"id": "contact-2", "paid": True, "first": "Be exact."})
        self.assertEqual([c["name"] for c in contacts.ready(self.base)], ["Web friend", "Big one"])
        for bad in ({"name": ""}, {"name": "web friend"}, {"name": "x", "kind": "way", "way": "y", "site": "127.0.0.1"}, {"name": "x", "service": "nobody"}):
            self.assertRaises(ValueError, self.post, op="contact", contact=bad)
        self.assertEqual(contacts.find(self.base, "the big one")["id"], "contact-2")
        self.assertRaisesRegex(ValueError, "Web friend, Big one", contacts.find, self.base, "nobody")

    def test_as_the_helper(self):
        fake.ready(self.base)
        self.post(op="contact", contact={"name": "Big one", "service": "openrouter", "model": "maker/two:free", "first": "Be exact."})
        self.post(op="role", role="helper", on=True, line=[{"service": "contact-1"}, {"service": "openrouter", "model": "maker/one:free"}])
        rows = outside.line(self.base, "helper")
        self.assertEqual([(r["service"]["id"], r["model"], r.get("first")) for r in rows], [("openrouter", "maker/two:free", "Be exact."), ("openrouter", "maker/one:free", None)])
        self.assertIn("maker/two:free", self.ask()["said"])
        self.assertEqual(len(self.post(op="contact_drop", id="contact-1")["roles"][0]["line"]), 1)

    def test_his_yes_to_a_text_sends_only_that_text_there_and_once(self):
        c = contacts.clean({**WAY, "id": "contact-1", "site": "ask.test"})
        said = contacts.way("c1", self.base, c, "How do I\nmend this?")
        self.assertIn("Open https://ask.test and paste it.", said)
        self.assertIn("ask.test", site_rules.listed(self.base, "c1"))
        d = {"fields": [["Ask", "How do I mend this?"]]}
        why = ["this sends or posts something"]
        self.assertTrue(contacts.sends("c1", "ask.test", d, why))
        for chat, host, fields, r, more in (("c2", "ask.test", d["fields"], why, {}), ("c1", "evil.test", d["fields"], why, {}), ("c1", "ask.test", [["Ask", "Something else"]], why, {}), ("c1", "ask.test", d["fields"], why + ["this may cost money"], {}),
                                            ("c1", "ask.test", d["fields"] + [["More", "secret"]], why, {}), ("c1", "ask.test", d["fields"], why, {"secrets": 1}), ("c1", "ask.test", d["fields"], [], {})):
            self.assertFalse(contacts.sends(chat, host, {"fields": fields, **more}, r))
        contacts.sent("c1")
        self.assertFalse(contacts.sends("c1", "ask.test", d, why))


def api(test):
    return test_outside.api_outside.get(test.app, None)


class InTheChat(test_outside_chat.Helper):
    ASK = ("ask_contact", {"name": "web friend", "question": "How do I mend this? My password is hunter2"})

    def test_asked_by_name(self):
        outside.change(self.app.base, {"op": "contact", "contact": WAY})
        last = self.say("ask web friend how to mend this", self.ASK, "Done.", at=self.press(True))
        self.assertEqual(len(self.shown), 1)
        self.assertIn("LEAVES YOUR PC", self.shown[0]["summary"])
        self.assertTrue(self.shown[0]["detail"].startswith("Answer short.\n\nHow do I mend this?"))
        self.assertNotIn("hunter2", self.shown[0]["detail"])
        self.assertIn("paste it", self.tools(last)[-1])
        self.assertIn(self.shown[0]["detail"], self.tools(last)[-1])

    def test_his_no_and_one_with_a_key(self):
        fake.ready(self.app.base)
        outside.change(self.app.base, {"op": "contact", "contact": {"name": "Web friend", "service": "openrouter", "model": "maker/two:free"}})
        last = self.say("ask web friend how to mend this", self.ASK, "Fine.", at=self.press(False))
        self.assertIn("NOT RUN", self.tools(last)[-1])
        self.assertEqual(self.srv.got, [])
        last = self.say("ask web friend again", self.ASK, "Fine.", at=self.press(True))
        self.assertIn("Get-Content log.txt", self.tools(last)[-1])
        self.assertIn("NOT the user", self.tools(last)[-1])

    def test_two_at_once(self):
        fake.ready(self.app.base)
        for name in ("Ann", "Bob"):
            outside.change(self.app.base, {"op": "contact", "contact": {"name": name, "service": "openrouter", "model": f"maker/{name.lower()}:free"}})
        last = self.say("ask ann and bob how to mend this", ("ask_contact", {"name": "Ann and Bob", "question": "How do I mend this?"}), "Both say the same.", at=self.press(True))
        self.assertIn("Ask Ann and Bob?", self.shown[0]["summary"])
        self.assertEqual(sorted(g["body"]["model"] for g in self.srv.got), ["maker/ann:free", "maker/bob:free"])
        self.assertIn("## Bob", self.tools(last)[-1])

    def test_the_helper_with_instructions(self):
        fake.ready(self.app.base)
        outside.change(self.app.base, {"op": "contact", "contact": WAY})
        outside.change(self.app.base, {"op": "role", "role": "helper", "line": [{"service": "contact-1"}]})
        last = self.give_up_with(self.press(True))
        told = next(m for m in last if m["role"] == "user" and "Web friend" in m["content"])["content"]
        for word in ("[check]", "paste it", "Answer short.", "still at step 1"):
            self.assertIn(word, told)
        self.assertEqual(self.srv.got, [])

    def give_up_with(self, at):
        end = test_outside_chat.end
        return self.say("take care of the shop", test_outside_chat.STEPS, *[end("1", f"no way {n}", "no") for n in range(3)], end("1", "it worked"), "Shall I go on?", at=at)


class Plan(test_outside_chat.Architect):
    def test_an_architect_with_instructions_is_asked_first_by_the_local_model(self):
        fake.ready(self.app.base, role="architect")
        outside.change(self.app.base, {"op": "contact", "contact": WAY})
        outside.change(self.app.base, {"op": "role", "role": "architect", "line": [{"service": "contact-1"}]})
        self.say(test_planner.WISH, "Shall I go on?", at=self.press(True))
        first = self.sent[0][-1]["content"]
        self.assertIn('ask the contact "Web friend"', first)
        self.assertIn("A plan is made for this", first)
        self.assertEqual((self.srv.got, outside_plan.by_way), ([], {}))


if __name__ == "__main__":
    unittest.main()
