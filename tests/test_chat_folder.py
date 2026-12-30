"""Every chat its own folder (core/chat_folder.py): when one is made, what goes with the chat, and above all what stays."""
import json
import os
import unittest
from pathlib import Path
from unittest import mock

from core import appdb, chat_folder, chatstore, home, mine, notes, permissions, project_also, projects, steer, timers, trash
from tests import test_stack_chat as base
from web import api_agent, api_chat_folder, api_projects


class Folder(base.Chat):
    def setUp(self):
        super().setUp()
        self.top = self.root.parent
        self.jobs, self.kept = self.top / "AI-Projects", self.top / "AgentChats"
        (self.app.base / "config" / "home.json").write_text(json.dumps({"chats": str(self.kept), "work": str(self.jobs)}))
        self.agent.update({"plan.chat_folder": True, "app.names": False})
        self.folders = []
        self.app.settings.load = lambda: {"folders": [str(self.root), *self.folders], "check_edits": False, "agent": self.agent}
        appdb.open_db(self.app.base)

    def access(self, chat="c1"):
        return permissions.Access(self.app, chat)

    def begin(self, chat="c1", said="sort my holiday photos", result=True):
        """A chat with one file for him and one helper, both made by the model."""
        chat_folder.begin(self.app.base, self.access(chat), chat, said, True)
        folder = Path(chat_folder.of(self.app.base, chat)["folder"])
        self.put(folder / "_helpers" / "try.py")
        if result:
            self.put(folder / "list.txt")
        return folder

    def put(self, path, made=True):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x")
        if made:
            mine.note(self.app.base, [path])
        return path

    def look(self, chat="c1"):
        return api_chat_folder.get(self.app, {"query": {"chat": chat}})

    def leave(self, chat="c1", keep=False):
        d = self.look(chat)
        return api_chat_folder.post(self.app, {"body": {"chat": chat, "leave": {"goes": d["goes"], "files": d.get("files")}, "keep": keep}})["said"]

    def stays(self, folder, why, chat="c1"):
        """Nothing of it goes, and he is told why."""
        d = self.look(chat)
        self.assertEqual(d["goes"], "nothing", d)
        self.assertIn(why, d["why"])
        before = sorted(p for p in self.top.rglob("*") if "AgentChats" not in p.parts)
        self.leave(chat)
        self.assertEqual(sorted(p for p in self.top.rglob("*") if "AgentChats" not in p.parts), before)
        self.assertEqual(trash.listing(self.app.base), [])


class Begin(Folder):
    def test_a_new_chat_gets_one_and_works_in_it(self):
        self.say("Sort my holiday photos by year, and then tell me", ("write_file", {"path": "years.txt", "content": "2020"}), ("write_file", {"path": "_helpers/a.py", "content": "x = 1"}), "Done.")
        folder = self.jobs / "Sort-my-holiday-photos-by-year-and-then"
        self.assertTrue((folder / "years.txt").is_file() and (folder / "_helpers" / "a.py").is_file(), list(self.jobs.rglob("*")))
        system = self.sent[0][0]["content"]
        self.assertIn(f"This chat has a folder of its own: {folder}", system)
        self.say("thanks", "You are welcome.")
        self.assertEqual(self.sent[0][0]["content"], system)          # what was sent does not change
        d = self.look()
        self.assertEqual((d["goes"], d["files"], d["helpers"], d["results"]), ("all", 2, 1, ["years.txt"]))

    def test_none_is_made(self):
        self.agent["plan.chat_folder"] = False
        self.say("sort my photos", "Done.")
        self.assertEqual((self.look()["own"], projects.listing()), (False, []))
        self.agent["plan.chat_folder"] = True
        self.say("and now the songs", "Done.")                        # a chat that has begun already
        self.assertFalse(self.look()["own"])
        for chat, said in ((f"{timers.MARK}1-2", "ring"), ("c9", f"look at {self.root / 'main.py'}")):
            projects.find_or_make("shop", str(self.root))
            list(api_agent.run(self.app, self.server.server_port, [{"role": "user", "content": said}], None, chat))
            self.assertIsNone(chat_folder.of(self.app.base, chat), said)

    def test_two_of_one_name_never_share(self):
        (self.jobs / "sort-my-holiday-photos").mkdir(parents=True)
        one, two = self.begin(), self.begin("c2")
        self.assertEqual((one.name, two.name), ("sort-my-holiday-photos-2", "sort-my-holiday-photos-3"))
        self.assertEqual(self.begin("c3", "../../..").parent, self.jobs)

    def test_the_list_shows_only_his(self):
        self.begin(), self.begin("c2")
        chatstore.save(self.app.base, [{"id": "c1"}, {"id": "c2"}])
        names = lambda chat: [p["name"] for p in api_projects.get(self.app, {"query": {"chat": chat}})["projects"]]
        self.assertEqual((names("c1"), names("x")), (["sort my holiday photos"], []))
        chat_folder.save(self.app.base, "c2", True)
        self.assertEqual(names("x"), ["sort my holiday photos-2"])


class Leave(Folder):
    def test_all_of_it_goes_to_the_trash_and_can_come_back(self):
        folder = self.begin()
        other = self.begin("c2")
        self.assertIn("trash", self.leave())
        self.assertFalse(folder.exists())
        self.assertTrue((other / "list.txt").is_file())
        self.assertEqual((self.look()["own"], projects._chats(self.app.base).get("c1"), len(projects.listing())), (False, None, 1))
        trash.back(self.app.base, trash.listing(self.app.base)[0]["at"])
        self.assertTrue((folder / "list.txt").is_file() and (folder / "_helpers" / "try.py").is_file())

    def test_he_keeps_it(self):
        folder = self.begin()
        self.leave(keep=True)
        self.assertTrue((folder / "list.txt").is_file() and (folder / "_helpers" / "try.py").is_file())
        self.assertTrue(chat_folder.of(self.app.base, "c1")["saved"])

    def test_saved_stays(self):
        folder = self.begin()
        api_chat_folder.post(self.app, {"body": {"chat": "c1", "save": True}})
        self.stays(folder, "saved")

    def test_a_file_the_app_does_not_know_stays_and_the_helpers_go(self):
        folder = self.begin()
        self.put(folder / "his photo.jpg", made=False)
        self.assertEqual((self.look()["goes"], self.look()["strange"]), ("helpers", ["his photo.jpg"]))
        self.leave()
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ["his photo.jpg", "list.txt"])

    def test_a_strange_file_among_the_helpers(self):
        folder = self.begin()
        self.put(folder / "_helpers" / "his.txt", made=False)
        self.stays(folder, "his.txt")

    def test_a_folder_he_opened(self):
        folder = self.begin()
        self.folders = [str(folder)]
        self.stays(folder, "opened")
        self.folders = [str(folder / "_helpers")]
        self.stays(folder, "saved")                                   # the first time has kept it for good

    def test_one_he_opened_inside(self):
        folder = self.begin()
        self.folders = [str(folder / "_helpers")]
        self.stays(folder, "opened")

    def test_something_locked(self):
        folder = self.begin()
        self.agent["important.lock"] = str(folder / "list.txt")
        self.stays(folder, "locked")

    def test_shared_with_another_chat(self):
        folder = self.begin()
        projects.OfChat(self.app.base, "c2", None)._keep(chat_folder.of(self.app.base, "c1")["project"])
        self.stays(folder, "another chat")

    def test_used_by_another_project(self):
        folder = self.begin()
        self.begin("c2")
        project_also.put(self.app.base, "c2", [chat_folder.of(self.app.base, "c1")["project"]])
        self.stays(folder, "another chat or project")

    def test_a_timer_and_a_note_need_it(self):
        folder = self.begin()
        timers.add(self.app.base, {"what": "x", "do": "work", "in_minutes": 5}, "c1", str(folder))
        self.stays(folder, "timer")
        two = self.begin("c2")
        notes.add(self.app.base, "blue is best", project=chat_folder.of(self.app.base, "c2")["project"])
        self.stays(two, "notes", "c2")

    def test_the_chat_moved_to_another_project(self):
        folder = self.begin()
        projects.OfChat(self.app.base, "c1", None)._put(projects.find_or_make("shop", str(self.root)))
        self.stays(folder, "not the project of this chat")
        self.assertTrue((self.root / "main.py").exists())

    def test_the_record_names_a_folder_elsewhere(self):
        """Whatever stands in the file: only straight in AI-Projects or trials/work."""
        for place in (self.root, self.jobs, self.jobs / "_workflows", self.jobs / "a" / "b", self.top):
            place.mkdir(parents=True, exist_ok=True)
            id_ = projects.find_or_make("odd", str(place))
            projects.OfChat(self.app.base, "c1", None)._put(id_)
            chat_folder._put(self.app.base, "c1", {"project": id_, "folder": str(place), "saved": False})
            self.stays(place, "own place")

    @unittest.skipIf(os.name == "nt", "a link needs admin there")
    def test_links(self):
        folder = self.begin()
        (folder / "_helpers" / "out").symlink_to(self.root)
        self.stays(folder, "link")
        two = self.begin("c2")
        two.rename(self.top / "real")
        two.symlink_to(self.top / "real")
        self.stays(two, "link", "c2")
        three = self.begin("c3")
        self.jobs.rename(self.top / "moved")
        self.jobs.symlink_to(self.top / "moved")
        self.stays(three, "", "c3")

    def test_a_junction_counts_as_a_link(self):
        folder = self.begin()
        self.put(folder / "sub" / "a.txt")
        with mock.patch.object(os.path, "isjunction", lambda p: Path(p).name == "sub", create=True):
            self.stays(folder, "link")

    def test_it_changed_after_he_was_asked(self):
        folder = self.begin()
        shown = self.look()
        self.put(folder / "new.txt")
        with self.assertRaises(ValueError):
            api_chat_folder.post(self.app, {"body": {"chat": "c1", "leave": {"goes": shown["goes"], "files": shown["files"]}}})
        self.assertTrue((folder / "new.txt").is_file())

    def test_in_use_or_on_another_disk_it_stays_whole(self):
        folder = self.begin()
        for what in (mock.patch.object(trash.os, "replace", side_effect=PermissionError(13, "in use")), mock.patch.object(trash, "_same_disk", lambda a, b: False)):
            with what, self.assertRaises(ValueError):
                self.leave()
            self.assertTrue((folder / "list.txt").is_file() and self.look()["own"])

    def test_while_it_works(self):
        self.begin()
        box = steer.open_for("c1")
        self.addCleanup(steer.close, "c1", box)
        with mock.patch.object(api_chat_folder.time, "sleep"), mock.patch.object(api_chat_folder.time, "monotonic", side_effect=[0, 1, 99, 99]), self.assertRaises(ValueError):
            api_chat_folder.post(self.app, {"body": {"chat": "c1", "leave": {"goes": "all", "files": 2}}})
        self.assertTrue(self.look()["own"])

    def test_a_chat_without_one(self):
        self.assertEqual(self.look("old"), {"own": False, "goes": "nothing", "project": None})
        self.assertEqual(api_chat_folder.post(self.app, {"body": {"chat": "old", "leave": {}}})["said"], "")


class Helpers(Folder):
    def clean(self):
        return api_chat_folder.post(self.app, {"body": {"chat": "c1", "clean": True}})

    def test_only_the_helpers_go(self):
        folder = self.begin()
        chat_folder.save(self.app.base, "c1", True)
        self.assertEqual(api_projects.get(self.app, {"query": {"chat": "c1"}})["helpers"], {"files": 1, "why": ""})
        self.clean()
        self.assertEqual([p.name for p in folder.iterdir()], ["list.txt"])
        self.assertEqual(len(trash.listing(self.app.base)), 1)

    def test_a_folder_of_his_or_a_strange_file(self):
        folder = self.begin()
        self.put(folder / "_helpers" / "his.txt", made=False)
        self.assertRaises(ValueError, self.clean)
        self.put(self.root / "_helpers" / "a.py")
        projects.OfChat(self.app.base, "c1", None)._put(projects.find_or_make("shop", str(self.root)))
        self.assertRaises(ValueError, self.clean)
        self.assertTrue((self.root / "_helpers" / "a.py").is_file() and (folder / "_helpers" / "his.txt").is_file())


for _name in [n for n in dir(base.Chat) if n.startswith("test_")]:      # they run in tests/test_stack_chat.py
    setattr(Folder, _name, None)

if __name__ == "__main__":
    unittest.main()
