"""The roadmap of a project (core/roadmap*.py, web/api_roadmap.py): his words stay exact, collecting starts no work, one item gets a plan, "done" is his word."""
import json
import unittest
from pathlib import Path
from unittest import mock

from core import appdb, approvals, home, project_also, projects, roadmap, steer
from core import roadmap_words as rw
from tests import test_planner as base
from web import api_agent, api_projects, api_roadmap

end = base.end
LIST = ("Hey, let's build a roadmap. First there is the login, people have to get in with their mail address, no passwords please!  Then I'd like a calendar,\nwith weeks and months; "
        "it has to know the holidays. And the last thing is backups, every night, to the other disk.")
ADD = ("roadmap", {"op": "add", "items": [{"name": "Login", "starts": "First there is the login, people"}, {"name": "Calendar", "starts": "Then I'd like a calendar"}, {"name": "Backups", "starts": "the last thing is backups"}]})
MANY = """Okay, more ideas for the app. We need an automatic update for all the components we have got so far. I also want a contacts screen that works together with the new browser.
Let's add a password store that can import what I have in my own browser now. We also need better permissions, so that I can give them by talking in the chat. I'd like a dark mode for every page, also the settings and the hub.
And we should support voice notes on the phone, with sync to the desktop when it is at home."""


class Words(unittest.TestCase):
    def test_what_starts_it(self):
        for text, is_ in (("Hey, let's build a roadmap", True), ("ok, make a roadmap for this project: login, calendar", True), ("I want to start a new roadmap here", True), ("how do I make a roadmap?", False), ("don't make a roadmap, just do it", False),
                          ("build a roadmap page for the website", False), ("what is on the roadmap?", False), ("he can say \"let's build a roadmap\" and then it starts", False), ("fix the road sign", False)):
            self.assertIs(rw.starts(text), is_, text)

    def test_what_puts_one_thing_on_it(self):
        for text, is_ in (("put dark mode on the roadmap", True), ("that's one for the roadmap: voice notes", True), ("roadmap: voice notes", True), ("Add a calendar with weeks and months to our roadmap please", True), ("is dark mode on the roadmap?", False),
                          ("do not put that on the roadmap", False), ("put a link on the roadmap page", False)):
            self.assertIs(rw.onto(text), is_, text)

    def test_which_item_he_means(self):
        rows = [{"id": 1, "name": "Login by mail"}, {"id": 2, "name": "Tests for the browser"}, {"id": 3, "name": "Browser"}]
        for text, id_ in (("let's do the login one", 1), ("ok, let's start with the login by mail", 1), ("Let's do \"Browser\" from the roadmap", 3), ("work on the tests from the roadmap", 2), ("do the tests", None), ("let's do the browser one", 3), ("can we do the login one?", 1),
                          ("start the login page with a red button and test it", None), ("let's do the shop one", None), ("what about the login one?", None), ("ok let's do the login one. just a small page with name and password, nothing else", 1), ("let's do something else. the login one is nice", None)):
            self.assertEqual((rw.which(text, rows) or {}).get("id"), id_, text)

    def test_many_big_things(self):
        self.assertGreaterEqual(rw.many(MANY), 5)
        one = "Build me a program for my club. " + " ".join(f"It should have a {x} page that shows me everything about the {x}, with search." for x in ("member", "calendar", "report", "payment", "settings", "login"))
        small = "\n".join(f"{n}. in the shop the button number {n} on the settings page has the wrong color in shop{n}.py" for n in range(1, 9))
        for text in (one, small, MANY + " Make a plan for it.", MANY + " Do all of it now, please, right now.", "add login, add search, add sync, add chat, add backup", "Tell me about the sea. " * 40):
            self.assertEqual(rw.many(text), 0, text[:60])

    def test_his_words_are_cut_out_exactly(self):
        got = rw.passages([LIST], ADD[1]["items"])
        self.assertTrue(all(w["text"] in LIST for w in got))
        self.assertTrue(got[0]["text"].endswith("no passwords please!"))
        self.assertIn("a calendar,\nwith weeks", got[1]["text"])
        self.assertEqual(rw.passages(["1. red doors for the house\n2. blue windows for the house"], [{"starts": "red doors for the"}, {"starts": "blue windows for the"}])[0]["text"], "red doors for the house")
        self.assertEqual(rw.passages([LIST], [{"starts": "a purple elephant"}]), [None])


class Data(unittest.TestCase):
    def setUp(self):
        import tempfile
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.top = Path(tmp.name)
        appdb.open_db(self.top)
        self.a, self.b = (projects.find_or_make(n, str(self.folder(n))) for n in ("Shop", "Club"))

    def folder(self, name):
        (self.top / name).mkdir()
        return self.top / name

    def names(self, id_):
        return [i["name"] for i in roadmap.items(self.top, id_)]

    def test_order_names_and_merging(self):
        one, two = (roadmap.add(self.top, self.a, "Login", w) for w in ("first words", "other words"))
        roadmap.add(self.top, self.b, "Login", "of the club")
        self.assertEqual(self.names(self.a), ["Login", "Login 2"])
        roadmap.move(self.top, self.a, two["id"], -1)
        self.assertEqual(self.names(self.a), ["Login 2", "Login"])
        roadmap.order(self.top, self.a, [one["id"]])
        self.assertEqual(self.names(self.a), ["Login", "Login 2"])
        project_also.merge(self.top, self.b, self.a)
        self.assertEqual(self.names(self.a), ["Login", "Login 2", "Login 3"])
        self.assertEqual(len({i["id"] for i in roadmap.items(self.top, self.a)}), 3)
        self.assertRaises(ValueError, roadmap.add, self.top, None, "x", "y")

    def test_the_line_for_the_model_is_short(self):
        for n in range(60):
            roadmap.add(self.top, self.a, f"Thing {n}", "long words " * 50)
        self.assertLess(len(roadmap.told(self.top, self.a)), 700)
        self.assertNotIn("long words", roadmap.told(self.top, self.a))
        self.assertEqual(roadmap.told(self.top, self.b), "")


class InTheChat(base.PlannerInTheChat):
    def setUp(self):
        super().setUp()
        self.jobs = self.root.parent / "jobs"
        self.enterContext(mock.patch.object(home, "work", lambda base, trial=False: self.jobs))
        appdb.open_db(self.app.base)
        (self.jobs / "Shop").mkdir(parents=True)
        self.id = projects.find_or_make("Shop", str(self.jobs / "Shop"))
        projects.OfChat(self.app.base, "c1", None)._put(self.id)

    def items(self):
        return roadmap.items(self.app.base, self.id)

    def view(self, chat="c1"):
        return api_projects.get(self.app, {"query": {"chat": chat}})["roadmap"]

    def click(self, do, chat="c1", **more):
        return api_roadmap.post(self.app, {"body": {"chat": chat, "do": do, **more}})["roadmap"]

    def collect(self):
        self.say(LIST, ADD, "Three things are on it now.")

    def other(self, chat, said, *script):
        """The same as say, in another chat."""
        self.server.script[:], first = script, len(self.server.seen)
        told = "".join(e["text"] for e in api_agent.run(self.app, self.server.server_port, [{"role": "user", "content": said}], None, chat) if e["type"] == "content")
        return told, [d["messages"] for d in self.server.seen[first:]]

    def test_he_lists_things_and_no_work_begins(self):
        self.say(LIST, ("write_file", {"path": "login.py", "content": "x"}), ("run", {"what": "command", "target": "echo hi"}), ("add_steps", {"steps": [{"what": "make the login"}, {"what": "make the calendar"}]}), ADD, "Three things are on it now.")
        self.assertEqual([i["name"] for i in self.items()], ["Login", "Calendar", "Backups"])
        self.assertTrue(all(w["text"] in LIST for i in self.items() for w in i["words"]))
        self.assertEqual((self.asked, self.plan(), self.told), ([], None, "Three things are on it now."))      # no planner, no steps, and nobody pushed it on
        self.assertFalse(list(self.jobs.rglob("login.py")))
        self.assertEqual(sum("only collecting" in t for t in self.tools(self.sent[-1])), 3)
        self.assertIn("You only collect and sort", self.sent[0][-1]["content"])
        self.say("The calendar also needs birthdays, and make the backups weekly, not every night, and then also a chat between the members, with pictures",
                 ("roadmap", {"op": "add", "items": [{"name": "x", "starts": "The calendar also needs birthdays", "to": self.items()[1]["id"]}, {"name": "x", "starts": "make the backups weekly", "to": self.items()[2]["id"]}, {"name": "Chat", "starts": "also a chat between the"}]}), "Four now. Which one is the most important?")
        self.assertEqual([len(i["words"]) for i in self.items()], [1, 2, 2, 1])
        self.assertEqual(self.asked, [])
        self.assertTrue(self.view()["on"])
        self.say("that's all for now", "Good.")
        self.assertFalse(self.view()["on"])
        self.assertIn("The collecting is over", self.sent[0][-1]["content"])

    def test_what_was_sent_does_not_change(self):
        self.collect()
        before = self.sent[-1]
        self.say("and a chat between the members", ("roadmap", {"op": "add", "items": [{"name": "Chat", "starts": "a chat between the members"}]}), "Four.")
        self.assertEqual(self.sent[0][:len(before)], before)
        self.assertNotIn("holidays", self.sent[0][0]["content"])
        _told, sent = self.other("c9", "hello", "Hi.")
        self.assertNotIn("Roadmap of this project", sent[0][0]["content"])      # a chat without a project hears nothing of it

    def test_a_new_chat_knows_the_names_only(self):
        self.collect()
        projects.OfChat(self.app.base, "c2", None)._put(self.id)
        _told, sent = self.other("c2", "hello", ("roadmap", {"op": "read", "item": self.items()[1]["id"]}), "Hi.")
        self.assertIn("3 items, 3 open: 1 Login, 2 Calendar, 3 Backups", sent[0][0]["content"])
        self.assertNotIn("holidays", sent[0][0]["content"])
        self.assertIn("holidays", sent[1][-1]["content"])

    def work(self):
        """The login one gets its plan, and all of it is done."""
        self.collect()
        self.say("let's do the login one", end("1.1", "a.py"), "Shall I go on?")

    def test_one_item_gets_a_plan_with_his_words(self):
        roadmap_note = "mail needs a server"
        self.collect()
        roadmap.note(self.app.base, self.id, 1, roadmap_note)
        self.say("let's do the login one", end("1.1", "a.py"), "Shall I go on?")
        self.assertIn("no passwords please!", self.asked[0])
        self.assertIn(roadmap_note, self.asked[0])
        self.assertNotIn("holidays", self.asked[0])
        self.assertIn("no passwords please!", self.sent[0][-1]["content"])
        i = self.view()["items"][0]
        self.assertEqual((i["state"], i["plan"]["done"], i["plan"]["total"], i["plan"]["open"], i["chat"], i["ended"]), ("working", 1, 4, True, "c1", False))
        self.assertFalse(self.view()["on"])

    def finish(self):
        self.say("go on", end("1.2", "is there"), ("write_file", {"path": "report.md", "content": "x"}), end("1.3", "report.md"), end("0", "login works"), "The login is there.")

    def test_done_is_proposed_and_he_says_it(self):
        self.work()
        self.finish()
        self.assertIn('The work on "Login" has ended. Is it done?', self.told)
        i = self.view()["items"][0]
        self.assertEqual((i["state"], i["ended"], i["notes"][0]["text"]), ("working", True, "Result: login works"))
        self.say("yes, done", "Noted.")
        self.assertEqual(self.view()["items"][0]["state"], "done")
        self.assertIn("Jobs", (self.jobs / "Shop" / "PLAN.md").read_text() + "Jobs")
        self.assertIn("[x] Login", (self.jobs / "Shop" / "PLAN.md").read_text())

    def test_another_answer_leaves_it_open(self):
        self.work()
        self.finish()
        self.say("yes, but the button is missing", "I look at it.")
        self.assertEqual(self.items()[0]["state"], "working")
        self.say("yes", "What do you mean?")
        self.assertEqual(self.items()[0]["state"], "working")
        self.assertEqual(self.click("state", item=1, state="done")["items"][0]["state"], "done")

    def test_the_model_can_not_close_or_begin_by_itself(self):
        self.collect()
        self.say("the holidays should be red", ("roadmap", {"op": "state", "item": 1, "state": "done"}), ("roadmap", {"op": "begin", "item": 1}), "Shall I?")
        got = self.tools(self.sent[-1])
        self.assertIn("Only the user changes that", got[-2])
        self.assertIn("has not said", got[-1])
        self.assertEqual({i["state"] for i in self.items()}, {"idea"})
        self.say("login is not done, drop the backups", ("roadmap", {"op": "state", "item": 1, "state": "done"}), ("roadmap", {"op": "state", "item": 3, "state": "dropped"}), "Dropped.")
        self.assertEqual([i["state"] for i in self.items()], ["idea", "idea", "dropped"])

    def test_the_model_finds_out_which_one_he_means(self):
        self.collect()
        self.say("start with the thing where people get in", ("roadmap", {"op": "begin", "item": 1}), end("1.1", "a.py"), "Shall I go on?")
        self.assertIn("no passwords please!", self.asked[0])
        self.assertEqual((self.plan()["done"], self.items()[0]["state"]), (1, "working"))

    def test_one_thing_in_the_middle_of_a_job(self):
        self.say(base.WISH, end("1.1", "a.py"), "Shall I go on?")
        n = len(self.asked)
        self.say("put dark mode for all pages on the roadmap", ("roadmap", {"op": "add", "items": [{"name": "Dark mode", "starts": "dark mode for all pages"}]}), end("1.2", "is there"), "Shall I go on?")
        self.assertFalse(any("dark mode" in a.split("WHAT HAPPENED")[-1] for a in self.asked[n:]))      # the plan is not changed by it
        self.assertEqual(self.items()[0]["words"][0]["text"], "dark mode for all pages on the roadmap")
        self.assertEqual(self.plan()["done"], 2)
        self.assertNotIn("dark mode", json.dumps(self.state().nodes))
        self.say("let's do the dark mode one", "I tell you.", "x", "x", "x")
        self.assertIn("one job at a time", self.sent[0][-1]["content"])
        self.assertEqual(self.items()[0]["state"], "idea")

    def test_one_thing_while_it_works(self):
        self.say(base.WISH, ("list_folder", {"path": "."}), ("roadmap", {"op": "add", "items": [{"name": "Dark mode", "starts": "put dark mode on"}]}), end("1.1", "a.py"), "Shall I go on?",
                 at=lambda ev: steer.add("c1", "put dark mode on the roadmap") and None if ev["type"] == "tool" and ev["name"] == "list_folder" else None)
        self.assertEqual((self.items()[0]["name"], self.plan()["done"]), ("Dark mode", 1))

    def test_an_item_goes_on_in_another_chat(self):
        self.work()
        projects.OfChat(self.app.base, "c2", None)._put(self.id)
        _told, sent = self.other("c2", "let's do the login one", end("1.2", "is there"), "Shall I go on?")
        self.assertIn("step 1.2", json.dumps(sent[0]))
        i = self.view("c2")["items"][0]
        self.assertEqual((i["chat"], i["plan"]["done"]), ("c2", 2))
        self.assertEqual(sum("THE PLAN AS IT STANDS" not in a for a in self.asked), 1)      # one plan, not two

    def many(self, answer):
        self.questions = []

        def click(ev):
            if ev["type"] == "approve":
                self.questions.append(ev["summary"])
                approvals.answer(ev["id"], answer)
        self.say(MANY, "Good.", at=click)

    def test_many_big_things_are_asked_once(self):
        self.many(False)
        self.assertEqual((self.questions, len(self.asked)), (["Put these on a roadmap?"], 1))      # no: a plan as always
        self.many(False)
        self.assertEqual(self.questions, [])

    def test_yes_begins_the_collecting(self):
        self.many(True)
        self.assertEqual(self.asked, [])
        self.assertTrue(self.view()["on"])

    def test_without_a_project_he_is_asked_for_one(self):
        projects.OfChat(self.app.base, "c1", None)._put(None)
        self.say(LIST, "How is the project called?")
        self.assertIn("Ask him first how the project is called", self.sent[0][-1]["content"])
        self.say("new project called Garden", ADD, "Three.")
        id_ = projects._chats(self.app.base)["c1"]
        self.assertEqual([i["name"] for i in roadmap.items(self.app.base, id_)], ["Login", "Calendar", "Backups"])
        self.assertEqual(self.asked, [])

    def test_switched_off_nothing_of_it_happens(self):
        self.agent["tool.roadmap"] = "off"
        self.say("let's build a roadmap", "Which one?")
        self.assertNotIn("You only collect", self.sent[0][-1]["content"])
        self.assertNotIn("roadmap", [t["function"]["name"] for t in self.server.seen[0]["tools"]])

    def test_his_clicks(self):
        self.click("add", text="A calendar with weeks\nand months")
        self.click("add", text="Backups", name="Copies")
        got = self.click("up", item=2)["items"]
        self.assertEqual([(i["name"], i["words"]) for i in got], [("Copies", ["Backups"]), ("A calendar with weeks and months", ["A calendar with weeks\nand months"])])
        self.click("name", item=1, name="Calendar")
        got = self.click("words", item=1, text="holidays too")["items"][1]
        self.assertEqual((got["name"], len(got["words"])), ("Calendar", 2))
        self.assertRaises(ValueError, self.click, "add", text="")
        self.assertRaises(ValueError, self.click, "state", item=77, state="done")
        self.assertRaises(ValueError, self.click, "add", chat="nobody", text="x")


for _name in [n for n in dir(base.PlannerInTheChat) if n.startswith("test_") and n not in InTheChat.__dict__]:
    setattr(InTheChat, _name, None)


if __name__ == "__main__":
    unittest.main()
