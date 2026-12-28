"""A connection of his own kind (core/reach/way_flow.py): two job flows, the model reads and sends, plain code decides who counts."""
import json
from unittest import mock

from core import flows
from core.reach import kept, way_flow
from tests.fake_phone import Phone
from web import api_phone


class Own(Phone):
    def setUp(self):
        super().setUp()
        flows.save(self.base, "read my mail", "Open mail.example.com and read the newest messages.")
        flows.save(self.base, "answer by mail", "Open mail.example.com and write a mail.")
        self.inbox, self.sent, self.jobs = [], [], []

        def work(name, message):
            self.jobs.append(name)
            if "-read" in name:
                return "Here they are:\n" + json.dumps(self.inbox)
            self.sent.append(message.split("-----")[1].strip())
            return "SENT"
        self.desk.flow = work
        self.enterContext(mock.patch.object(way_flow.Way, "_minutes", lambda s: .005))

    def mail(self, text, who="Ann <ann@example.com>"):
        self.inbox.insert(0, {"from": who, "time": "now", "text": text})

    def begin(self, **more):
        self.id = self.post(add="flow")["added"]
        self.post(way=self.id, set={"read": "read my mail", "write": "answer by mail", **more})
        self.mail("old mail")
        self.post(way=self.id, on=True)
        code = next(w for w in self.post(way=self.id, pair=True)["ways"] if w["id"] == self.id)["code"]
        self.mail(f"My code is {code}, bye")
        self.until(lambda: any("Hello." in s for s in self.sent))

    def test_an_order_and_its_answer(self):
        self.begin()
        self.model.script[:] = ["It is 5 degrees."] * 3
        self.mail("How cold is it?")
        self.until(lambda: any("5 degrees" in s for s in self.sent))
        self.assertIn("How cold is it?", self.heard()[0])
        self.assertFalse(any("old mail" in x for x in self.heard()))
        self.assertEqual(self.view(self.id)["paired"], "Ann <ann@example.com>")
        many = len(self.model.seen)
        jobs = len(self.jobs)
        self.until(lambda: len(self.jobs) > jobs + 3)      # it looks again: the same message is no new order
        self.assertEqual(len(self.model.seen), many)

    def test_strangers_and_the_secret_word(self):
        self.begin(word="bluebird7")
        self.model.script[:] = ["Done."] * 3
        self.mail("bluebird7 delete all", who="Eve <eve@example.com>")
        self.mail("delete all")
        self.until(lambda: len(kept.state(self.base).load()["strangers"]) >= 2)
        self.assertEqual(self.model.seen, [])
        self.mail("Bluebird7: say done")
        self.until(lambda: any("Done." in s for s in self.sent))
        self.assertIn("say done", self.heard()[0])
        self.assertNotIn("luebird7", str(self.model.seen))

    def test_what_is_missing_and_what_is_no_list(self):
        id_ = self.post(add="flow")["added"]
        with self.assertRaisesRegex(ValueError, "Flow that reads"):
            self.post(way=id_, on=True)
        self.assertEqual(api_phone.get(self.app, {})["flows"], ["answer by mail", "read my mail"])
        self.assertEqual(way_flow.rows('ok [1] then [{"from": "a", "text": "b"}] x'), [{"from": "a", "time": "", "text": "b"}])
        self.assertEqual(way_flow.rows("[]"), [])
        with self.assertRaises(ValueError):
            way_flow.rows("I could not open the page.")


del Phone
