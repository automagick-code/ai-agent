"""Names for chats (core/chat_name.py), and the project that was made for the chat goes along (chat_folder.follow)."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from core import appdb, chat_folder, chat_name, permissions, projects
from core.store import JsonStore


class Name(unittest.TestCase):
    def give(self, said, name, now=""):
        self.asked = []
        return chat_name.give(1, said, "", now, ask=lambda q, shape, system: self.asked.append(q) or {"about": "x", "name": name})

    def test_a_good_one(self):
        said = ["um so I was wondering, the graphics card prices, used ones"]
        self.assertEqual(self.give(said, '"Used RTX 5070 prices."'), "Used RTX 5070 prices")
        self.assertIn("graphics card", self.asked[0])

    def test_nothing_good(self):
        self.assertEqual(self.give(["look at this please"], "New chat"), "")
        self.assertEqual(self.give(["hi"], "Greeting"), "")
        self.assertEqual(self.asked, [])               # one word: nobody is asked
        self.assertEqual(self.give(["a b"], "Slow PC", now="slow pc"), "")
        self.assertLessEqual(len(self.give(["a b"], "word " * 30)), chat_name.MOST)

    def test_a_long_chat(self):
        text = chat_name.material([f"message {n}" for n in range(40)], "", "Old name")
        self.assertIn("message 0\n", text)
        self.assertIn("message 39", text)
        self.assertNotIn("message 20", text)
        self.assertIn("Old name", text)

    def test_before_the_work(self):
        opt = lambda i: True      # noqa: E731
        self.assertEqual(chat_name.at_once(1, "find me used graphics cards", opt, ask=lambda *a: {"name": "Used graphics cards"}), "Used graphics cards")
        self.assertEqual(chat_name.at_once(1, "find me used graphics cards", opt, ask=lambda *a: 1 / 0), "")
        self.assertEqual(chat_name.at_once(1, "find me used graphics cards", lambda i: False), "")


class Folder(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name) / "app"
        self.base.mkdir()
        settings = JsonStore(self.base / "config" / "settings.json", {})
        settings.save({"agent": {"plan.chat_folder": True}})
        (self.base / "config" / "home.json").write_text(json.dumps({"chats": str(self.base / "kept"), "work": str(self.base / "jobs")}))
        appdb.open_db(self.base)
        self.access = permissions.Access(SimpleNamespace(base=self.base, settings=settings), "c1")
        chat_folder.begin(self.base, self.access, "c1", "um so I was thinking about graphics cards", True, name=lambda: "")
        self.row = chat_folder.of(self.base, "c1")

    def test_an_empty_one_moves(self):
        chat_folder.follow(self.base, "c1", "Used graphics cards", True)
        row = chat_folder.of(self.base, "c1")
        self.assertEqual((projects.get(row["project"])["name"], Path(row["folder"]).name), ("Used graphics cards", "Used-graphics-cards"))
        self.assertFalse(Path(self.row["folder"]).exists())
        chat_folder.ready(self.base, "c1")
        self.assertTrue(Path(row["folder"]).is_dir())
        self.assertEqual(projects.get(row["project"])["root_path"], row["folder"])

    def test_with_files_only_the_name(self):
        (Path(self.row["folder"]) / "prices.csv").write_text("x")
        chat_folder.follow(self.base, "c1", "Used graphics cards", True)
        row = chat_folder.of(self.base, "c1")
        self.assertEqual((projects.get(row["project"])["name"], row["folder"]), ("Used graphics cards", self.row["folder"]))

    def test_while_it_works_the_folder_stays(self):
        chat_folder.follow(self.base, "c1", "Used graphics cards", False)
        self.assertEqual(chat_folder.of(self.base, "c1")["folder"], self.row["folder"])

    def test_his_own_name_stays(self):
        projects.rename(self.row["project"], "My cards")
        chat_folder.follow(self.base, "c1", "Used graphics cards", True)
        self.assertEqual(projects.get(self.row["project"])["name"], "My cards")

    def test_named_from_the_start(self):
        chat_folder.begin(self.base, self.access, "c2", "um so the thing with the backup", True, name=lambda: "Photo backup")
        self.assertEqual(Path(chat_folder.of(self.base, "c2")["folder"]).name, "Photo-backup")


if __name__ == "__main__":
    unittest.main()
