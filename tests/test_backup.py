"""Backup and restore: a whole round trip in temp folders, another place, each part alone, and what happens when it goes wrong."""
import json
import os
import shutil
import sqlite3
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from core import appdb, backup, backup_parts, cards, db, home, moved_paths, projects, restore, restore_start, timers


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.top = Path(tmp.name)
        self.out = self.top / "stick"
        self.out.mkdir()
        self.base = self.pc("one")
        self.fill(self.base)

    def pc(self, name: str) -> Path:
        """An app with the places of his: agent, AgentChats, AI-Projects."""
        user = self.top / name
        base = user / "agent"
        for p in (base / "config", user / "AgentChats", user / "AI-Projects"):
            p.mkdir(parents=True)
        (base / "version.json").write_text('{"version": "1.2.3"}')
        (base / "config" / "home.json").write_text(json.dumps({"chats": str(user / "AgentChats"), "work": str(user / "AI-Projects")}))
        return base

    def put(self, path: Path, text) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text if isinstance(text, str) else json.dumps(text), encoding="utf-8")

    def fill(self, base) -> None:
        c, k, w = base / "config", home.kept(base), home.work(base)
        self.put(c / "settings.json", {"folders": [str(w / "Garden")], "agent": {"run.path": f"{w}\n/usr/bin"}, "models_dir": "/not/there"})
        for name in ("model_settings.json", "lessons.json", "outside.json"):
            self.put(c / name, {"a": 1})
        for name in ("copy.json", "browser_line.json", "self_update.json"):      # these never go along
            self.put(c / name, {"own": "one"})
        self.put(c / "tools" / "resize_1.py", "print('one')")
        self.put(k / "chats.json", [{"id": "1", "title": "Garden", "messages": [{"role": "user", "content": f"{w}/Garden is mine"}]}])
        self.put(k / "transcripts" / "1.json", {"history": []})
        self.put(k / "notes.json", {"notes": [{"id": 1, "text": "short answers"}]})
        self.put(k / "undo" / "1" / "5" / "files.json", {"files": [{"path": str(w / "Garden" / "a.txt")}]})
        self.put(k / "undo" / "store" / "x" / "big", "x" * 100)
        self.put(k / "trash" / "index.json", [{"at": str(k / "trash" / "old.json"), "from": str(w / "old.json")}])
        self.put(k / "trash" / "old.json", {"his": str(w)})
        self.put(w / "Garden" / "a.txt", "roses")
        self.put(w / "Garden" / "brain.gguf", "GGUF")
        (w / "Garden" / "empty").mkdir()
        self.put(w / "_workflows" / "weekly.md", "1. do it")
        cards.open_db(base)
        projects.find_or_make("Garden", str(w / "Garden"))
        cards.save("resize", "script", {"file": "resize_1.py"}, "made", "", status="kept")

    def files(self, base) -> dict:
        return {p.relative_to(base.parent).as_posix(): p.read_bytes() for p in base.parent.rglob("*") if p.is_file() and "_restore" not in p.parts and p.name not in ("backup.json", "memory.db")}

    def rows(self, base, sql: str) -> list:
        c = sqlite3.connect(appdb.file(base))
        try:
            return c.execute(sql).fetchall()
        finally:
            c.close()

    def bring(self, base, file, parts, **more):
        restore.prepare(base, file, parts, str(self.out), **more)
        said = restore_start.at_start(base)
        restore_start.confirm(base)
        return said


class Round(Case):
    def test_all_away_and_back(self):
        before = self.files(self.base)
        got = backup.make(self.base, self.out, list(backup_parts.PARTS))
        self.assertTrue(any("brain.gguf" in m for m in got["missed"]))
        with zipfile.ZipFile(got["file"]) as z:
            names = z.namelist()
        self.assertFalse([n for n in names if any(x in n for x in ("home.json", "copy.json", "browser_line", "self_update", "undo/store", ".gguf"))])
        for path in (self.base / "config", home.kept(self.base), home.work(self.base)):
            shutil.rmtree(path)
        shutil.rmtree(self.base.parent)
        self.base = self.pc("one")                    # installed anew, at the same place
        self.assertIn("put back", self.bring(self.base, got["file"], list(backup_parts.PARTS)))
        now = self.files(self.base)
        gone = {n for n in before if n not in now}
        self.assertEqual(gone, {"agent/config/copy.json", "agent/config/browser_line.json", "agent/config/self_update.json", "AgentChats/undo/store/x/big", "AI-Projects/Garden/brain.gguf"})
        self.assertEqual({n for n in now if now[n] != before.get(n)}, {"agent/config/settings.json"})      # the models folder that is not there
        self.assertTrue((home.work(self.base) / "Garden" / "empty").is_dir())
        self.assertEqual(self.rows(self.base, "SELECT name, root_path FROM projects"), [("Garden", str(home.work(self.base) / "Garden"))])
        self.assertEqual(self.rows(self.base, "SELECT name FROM tool_cards"), [("resize",)])
        self.assertFalse(restore_start.waits(self.base))
        self.assertIn("Back again", backup.store(self.base).load()["said"])

    def test_another_place(self):
        got = backup.make(self.base, self.out, list(backup_parts.PARTS))
        two = self.pc("two")
        look = restore.look(two, got["file"])
        self.assertTrue(look["moved"])
        self.assertEqual((look["projects"], look["version"], look["locked"]), (["Garden"], "1.2.3", False))
        self.bring(two, got["file"], list(backup_parts.PARTS))
        w, k = home.work(two), home.kept(two)
        settings = json.loads((two / "config" / "settings.json").read_text())
        self.assertEqual((settings["folders"], settings["agent"]["run.path"], settings["models_dir"]), ([str(w / "Garden")], f"{w}\n/usr/bin", ""))
        self.assertEqual(self.rows(two, "SELECT root_path FROM projects"), [(str(w / "Garden"),)])
        self.assertEqual(json.loads((k / "undo/1/5/files.json").read_text())["files"][0]["path"], str(w / "Garden" / "a.txt"))
        self.assertEqual(json.loads((k / "trash/index.json").read_text())[0]["at"], str(k / "trash" / "old.json"))
        self.assertIn("one", json.loads((k / "trash/old.json").read_text())["his"])      # his own file: not a letter is changed
        self.assertIn("one", json.loads((k / "chats.json").read_text())[0]["messages"][0]["content"])
        self.assertEqual(home._told(two)["chats"], str(k))

    def test_settings_alone_and_chats_alone(self):
        one = backup.make(self.base, self.out, ["settings"])["file"]
        two = self.pc("two")
        cards.open_db(two)
        cards.save("mine", "recipe", {"command": "x"}, "", "", status="kept")
        cards.save("lost", "script", {"file": "lost_1.py"}, "", "", status="kept")
        self.put(home.kept(two) / "chats.json", [{"id": "9"}])
        self.bring(two, one, ["settings", "chats"])
        self.assertEqual(json.loads((home.kept(two) / "chats.json").read_text()), [{"id": "9"}])
        self.assertTrue((two / "config/tools/resize_1.py").is_file())
        self.assertTrue((home.work(two) / "_workflows/weekly.md").is_file())
        self.assertEqual(sorted(self.rows(two, "SELECT name, status FROM tool_cards")), [("lost", "gone"), ("mine", "kept"), ("resize", "kept")])
        self.assertEqual(self.rows(two, "SELECT count(*) FROM tool_card_versions v JOIN tool_cards t ON t.id=v.card_id WHERE t.name='resize'"), [(1,)])

        three = self.pc("three")
        cards.open_db(self.base)
        self.put(three / "config" / "settings.json", {"mine": 1})
        self.bring(three, backup.make(self.base, self.out, ["chats"])["file"], ["chats"])
        self.assertEqual(json.loads((three / "config/settings.json").read_text()), {"mine": 1})
        self.assertEqual(json.loads((home.kept(three) / "notes.json").read_text())["notes"][0]["text"], "short answers")
        self.assertFalse((home.kept(three) / "undo").exists())

    def test_what_came_later_goes_and_can_come_back(self):
        old = backup.make(self.base, self.out, ["chats", "projects"])["file"]
        k, w = home.kept(self.base), home.work(self.base)
        self.put(k / "chats.json", [{"id": "2"}])
        self.put(k / "roadmap.json", {"later": 1})
        self.put(w / "Garden" / "a.txt", "tulips")
        self.put(w / "New" / "b.txt", "new")
        self.bring(self.base, old, ["chats", "projects"])
        self.assertEqual(((w / "Garden/a.txt").read_text(), (w / "New/b.txt").read_text(), (k / "roadmap.json").exists()), ("roses", "new", False))
        self.assertTrue((k / "undo").is_dir())        # not ticked, not touched
        safety = backup.store(self.base).load()["restored"]["safety"]
        self.assertIn("before restore", safety)
        self.bring(self.base, safety, ["chats", "projects"])
        self.assertEqual(((w / "Garden/a.txt").read_text(), json.loads((k / "roadmap.json").read_text())), ("tulips", {"later": 1}))

    def test_chats_in_the_settings_folder(self):
        """A copy of the app without home.json: the names say what is what, also when they go to a real home."""
        base = self.top / "plain" / "agent"
        self.put(base / "config" / "settings.json", {"a": str(base / "config" / "undo" / "x"), "b": str(base / "config" / "tools" / "y")})
        self.put(base / "config" / "chats.json", [])
        self.put(base / "config" / "waits.json", [{"kind": "time"}])
        self.assertEqual([n for _r, n in backup_parts.tops(base, "settings")], ["settings.json"])
        self.assertEqual([n for _r, n in backup_parts.tops(base, "chats")], ["chats.json", "waits.json"])
        file = backup.make(base, self.out, ["settings", "chats"])["file"]
        two = self.pc("two")
        self.bring(two, file, ["settings", "chats"])
        self.assertEqual(json.loads((two / "config/settings.json").read_text()), {"a": str(home.kept(two) / "undo/x"), "b": str(two / "config/tools/y")})
        self.assertEqual(json.loads((home.kept(two) / "waits.json").read_text()), [])      # nothing goes on by itself
        self.bring(base, file, ["settings"])
        self.assertTrue((base / "config" / "chats.json").is_file())

    def test_old_timers_do_not_ring(self):
        k = home.kept(self.base)
        day = {"id": 1, "what": "prices", "do": "work", "kind": "again", "every": "days", "number": 1, "time": "09:00", "weekdays": [], "on": True, "next": 1000}
        self.put(k / "timers.json", {"rows": [day, {**day, "id": 2, "kind": "once", "every": ""}], "news": [{"id": 1, "chat": "1", "text": "x", "at": 1, "go": "go on"}], "last": 2})
        file = backup.make(self.base, self.out, ["chats"])["file"]
        self.bring(self.base, file, ["chats"])
        self.assertEqual(timers.due(self.base), [])
        rows = {e["id"]: e for e in timers.rows(self.base)}
        self.assertTrue(rows[1]["on"] and rows[1]["next"] > time.time())
        self.assertFalse(rows[2]["on"])
        self.assertNotIn("go", timers.news(self.base)[0])


class Wrong(Case):
    def test_it_breaks_in_the_middle_and_all_is_as_before(self):
        file = backup.make(self.base, self.out, list(backup_parts.PARTS))["file"]
        self.put(self.base / "config" / "settings.json", {"now": 1})
        self.put(home.work(self.base) / "Garden" / "a.txt", "tulips")
        before = self.files(self.base)
        restore.prepare(self.base, file, list(backup_parts.PARTS), str(self.out))
        self.assertEqual(self.files(self.base), before)      # getting ready changes nothing
        real, count = os.rename, [0]

        def rename(a, b):
            count[0] += 1
            if count[0] == 12:
                raise OSError("the drive is gone")
            return real(a, b)
        with mock.patch.object(restore_start.os, "rename", rename), self.assertLogs(level="ERROR"):
            self.assertIn("as it was before", restore_start.at_start(self.base))
        self.assertGreater(count[0], 12)
        self.assertEqual(self.files(self.base), before)
        self.assertIn("the drive is gone", backup.store(self.base).load()["wrong"])
        self.assertFalse(restore_start.waits(self.base))

    def test_a_power_cut_and_an_app_that_does_not_come_up(self):
        file = backup.make(self.base, self.out, ["settings", "chats"])["file"]
        self.put(self.base / "config" / "settings.json", {"now": 1})
        before = self.files(self.base)
        for at in (0, 3, 9, 14, None):                # after so many moves the power is gone; None: all done, but it did not come up
            restore.prepare(self.base, file, ["settings", "chats"], str(self.out))
            real, count = os.rename, [0]

            def rename(a, b, real=real, count=count, at=at):
                if count[0] == at:
                    raise KeyboardInterrupt
                count[0] += 1
                return real(a, b)
            with mock.patch.object(restore_start.os, "rename", rename):
                try:
                    restore_start.at_start(self.base)
                except KeyboardInterrupt:
                    pass
            if at is None:
                self.assertNotEqual(self.files(self.base), before)
                self.assertTrue(restore_start.failed(self.base))
            self.assertIn("as it was before", restore_start.at_start(self.base))
            self.assertEqual(self.files(self.base), before, at)

    def test_files_that_are_no_good(self):
        good = backup.make(self.base, self.out, ["settings", "chats"])["file"]
        with zipfile.ZipFile(good) as z:
            rows = {n: z.read(n) for n in z.namelist()}

        def build(name: str, change) -> str:
            new = dict(rows)
            change(new)
            with zipfile.ZipFile(self.top / name, "w") as z:
                for n, data in new.items():
                    z.writestr(n, data)
            return str(self.top / name)
        before = self.files(self.base)
        for n, name in enumerate(("chats/../../evil.txt", "settings/config/home.json", "settings/evil.txt", "chats/C:/evil.txt", "chats/a\\..\\..\\evil", "chats//evil", "chats/nul.txt", "chats/CHATS.json")):
            with self.subTest(name), self.assertRaisesRegex(ValueError, "does not belong"):
                restore.prepare(self.base, build(f"evil{n}.zip", lambda d, name=name: d.update({name: b"x"})), ["settings", "chats"], str(self.out))
        with self.assertRaisesRegex(ValueError, "not whole"):
            restore.prepare(self.base, build("short.zip", lambda d: d.pop("chats/notes.json")), ["chats"], str(self.out))
        with self.assertRaisesRegex(ValueError, "Nothing was changed"):
            restore.prepare(self.base, build("bad.zip", lambda d: d.update({"chats/memory.db": b"y" * len(d["chats/memory.db"])})), ["chats"], str(self.out))
        for file, why in ((self.top / "no.zip", "not there"), (self.base / "version.json", "no backup"), (build("x.zip", lambda d: d.pop("manifest.json")), "no backup of"), (build("new.zip", lambda d: d.update({"manifest.json": d["manifest.json"].replace(b'"format": 1', b'"format": 2')})), "newer")):
            with self.assertRaisesRegex(ValueError, why):
                restore.look(self.base, str(file))
        data = bytearray(Path(good).read_bytes())
        data[200] ^= 255                              # one broken byte
        (self.top / "hurt.zip").write_bytes(data)
        with self.assertRaises(ValueError):
            restore.prepare(self.base, str(self.top / "hurt.zip"), ["settings", "chats"], str(self.out))
        self.assertEqual(self.files(self.base), before)
        self.assertFalse(restore_start.waits(self.base))
        self.assertFalse(any(p.name.startswith("evil") and p.suffix == ".txt" for p in self.top.rglob("*")))

    def test_stop_and_no_safety_no_restore(self):
        with self.assertRaises(backup.Stopped):
            backup.make(self.base, self.out, ["chats"], stop=lambda: True)
        self.assertEqual(list(self.out.iterdir()), [])
        file = backup.make(self.base, self.out, ["chats"])["file"]
        with mock.patch.object(backup, "make", side_effect=ValueError("no room")), self.assertRaisesRegex(ValueError, "safety backup.*no room"):
            restore.prepare(self.base, file, ["chats"], str(self.out))
        self.assertFalse(restore_start.waits(self.base))
        restore.prepare(self.base, file, ["chats"], str(self.out))
        restore.cancel(self.base)
        self.assertFalse(restore_start.waits(self.base))

    def test_folders(self):
        for folder in ("", "relative", str(self.top / "none"), str(self.base), str(self.base / "config"), str(home.kept(self.base))):
            with self.subTest(folder), self.assertRaises(ValueError):
                backup.good_folder(self.base, folder)
        self.assertEqual(backup.good_folder(self.base, f'"{self.out}"'), self.out)


class More(Case):
    def test_a_database_that_is_being_written(self):
        c = sqlite3.connect(appdb.file(self.base))
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("INSERT INTO projects (name) VALUES ('fresh')")
        c.commit()                                    # stands only in the -wal file now
        file = backup.make(self.base, self.out, ["chats"])["file"]
        c.close()
        with zipfile.ZipFile(file) as z:
            self.assertFalse([n for n in z.namelist() if n.endswith(("-wal", "-shm"))])
            (self.top / "x.db").write_bytes(z.read("chats/memory.db"))
        c = sqlite3.connect(self.top / "x.db")
        self.assertIn(("fresh",), c.execute("SELECT name FROM projects").fetchall())
        c.close()

    def test_only_its_own_backups_go(self):
        for n in range(4):
            (self.out / f"Symphony auto backup 2026-12-0{n + 1} 120000.zip").touch()
        for name in ("Symphony backup 2020-01-01 120000.zip", "Symphony workshop auto backup 2020-01-01 120000.zip", "photos.zip"):
            (self.out / name).touch()
        self.assertEqual(backup.tidy(self.base, self.out, 2), 2)
        self.assertEqual(sorted(p.name for p in self.out.iterdir()), ["Symphony auto backup 2026-12-03 120000.zip", "Symphony auto backup 2026-12-04 120000.zip", "Symphony backup 2020-01-01 120000.zip", "Symphony workshop auto backup 2020-01-01 120000.zip", "photos.zip"])

    def test_no_backup_inside_of_a_backup(self):
        w = home.work(self.base)
        first = Path(backup.make(self.base, w, ["projects"])["file"])
        with zipfile.ZipFile(backup.make(self.base, w, ["projects"])["file"]) as z:
            self.assertFalse([n for n in z.namelist() if first.name in n])

    def test_windows_paths(self):
        m = moved_paths.Moved({"app": r"C:\Users\ann\agent", "chats": r"C:\Users\ann\AgentChats", "work": r"C:\Users\ann\AI-Projects"}, {"app": r"D:\sym", "chats": r"D:\u\AgentChats", "work": r"D:\u\AI-Projects"})
        for a, b in ((r"c:\users\ANN\AI-Projects\Garden\x", r"D:\u\AI-Projects\Garden\x"), ("C:/Users/ann/AI-Projects/x", "D:/u/AI-Projects/x"), (r"C:\Users\ann\AI-Projects2", r"C:\Users\ann\AI-Projects2"), ("see C:/Users/ann/agent", "see C:/Users/ann/agent"), (r"C:\Users\ann\agent", r"D:\sym")):
            self.assertEqual(m.text(a), b)

    def test_after_some_days_the_old_state_goes(self):
        file = backup.make(self.base, self.out, ["settings"])["file"]
        self.bring(self.base, file, ["settings"])
        old = next((self.base / "config/_restore").glob("old-*"))
        restore_start.at_start(self.base)
        self.assertTrue(old.is_dir())
        old.rename(old.with_name("old-20200101-120000"))
        restore_start.at_start(self.base)
        self.assertEqual(list((self.base / "config/_restore").glob("old-*")), [])
        self.assertEqual([n for _r, n in backup_parts.tops(self.base, "settings") if "_restore" in n], [])


if __name__ == "__main__":
    unittest.main()
