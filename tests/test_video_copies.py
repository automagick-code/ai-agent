"""What is there twice (core/video/copies.py), the page's trash, sorting with undo. No ffmpeg needed."""
import csv
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core import policy, trash, undo
from core.runner import Runner
from core.video import copies, ffmpeg, jobs, shelf, sorting, tool, walk
from tests import video_kit as kit
from web import api_video, api_video_lists


class Copies(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.d.cleanup)
        kit.rest(self)
        self.top = Path(self.d.name).resolve()
        self.v, self.app = self.top / "v", kit.app(self.top)
        self.base = self.app.base

    def put(self, name, data=b"a"):
        path = self.v / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return str(path)

    def test_same_content_other_name_and_same_size_other_content(self):
        big = os.urandom(5_000_000)
        a, b = self.put("one.mp4", big), self.put("deep/down/two.bin", big)
        almost = bytearray(big)
        almost[1_500_000] ^= 1                        # not in one of the three parts that are read first
        self.put("three.mp4", bytes(almost))
        self.put("empty", b""), self.put("empty2", b"")
        got = copies.find(self.base, [self.v])
        self.assertEqual([(g["keep"], g["copies"]) for g in got["groups"]], [(a, [b])])
        self.assertEqual((got["files"], got["extra"], got["empty"]), (5, 5_000_000, 2))
        self.assertEqual(copies.find(self.base, [self.v], videos=True)["groups"], [])

    def test_a_copy_of_a_copy_in_a_subfolder_everything_named_can_go_together(self):
        for name in ("Trip/a.mp4", "Trip/day 2/b.mp4", "Trip/day 2/c.txt"):
            self.put(name, name.encode() * 50)
        shutil.copytree(self.v / "Trip", self.v / "Backup" / "Trip - Copy")
        shutil.copytree(self.v / "Backup", self.v / "stuff" / "Backup (2)")
        self.put("stuff/own.txt", b"only here")
        got = copies.find(self.base, [self.v])
        self.assertEqual((got["folders"][0]["keep"], got["folders"][1]["copies"]), (str(self.v / "Trip"), [str(self.v / "stuff" / "Backup (2)")]))
        before = {Path(p).read_bytes() for p, _s in walk.files([self.v])}
        for f in [c for t in got["folders"] for c in t["copies"]] + [o["folder"] for o in got["only"]]:
            shutil.rmtree(f, ignore_errors=True)
        for c in [c for g in got["groups"] for c in g["copies"]]:
            Path(c).unlink(missing_ok=True)
        left = [p for p, _s in walk.files([self.v])]
        self.assertEqual({Path(p).read_bytes() for p in left}, before)      # nothing is lost
        self.assertEqual(sorted(left), sorted(map(str, (self.v / "Trip/a.mp4", self.v / "Trip/day 2/b.mp4", self.v / "Trip/day 2/c.txt", self.v / "stuff/own.txt"))))

    def test_nothing_is_lost_whatever_the_folders_look_like(self):
        import random
        for seed in range(25):
            r = random.Random(seed)
            root = self.top / f"r{seed}"
            folders = [root]
            for n in range(8):
                folders.append(r.choice(folders) / f"{r.choice(['x', 'copy', 'old', 'z'])}{n}")
            for f in folders:
                f.mkdir(parents=True, exist_ok=True)
                for n in range(r.randint(0, 3)):
                    (f / f"{r.randint(0, 3)}.bin").write_bytes(bytes([r.randint(1, 4)]) * 40)
            for n in range(4):
                a, b = r.choice(folders), r.choice(folders)
                if a != root and a not in (b, *b.parents) and not (b / a.name).exists() and a.is_dir():
                    shutil.copytree(a, b / a.name)
            before = {Path(p).read_bytes() for p, _s in walk.files([root])}
            got = copies.find(self.base, [root])
            for f in [c for t in got["folders"] for c in t["copies"]] + [o["folder"] for o in got["only"]]:
                shutil.rmtree(f, ignore_errors=True)
            for g in got["groups"]:
                self.assertTrue(Path(g["keep"]).is_file(), (seed, g))
                for c in g["copies"]:
                    Path(c).unlink(missing_ok=True)
            self.assertEqual({Path(p).read_bytes() for p, _s in walk.files([root])}, before, seed)
            self.assertEqual(sum(1 for _ in walk.files([root])), len(before), seed)

    @unittest.skipIf(kit.WINDOWS, "links")
    def test_links_are_no_copies(self):
        a = self.put("a.mp4", b"x" * 99)
        os.link(a, self.v / "b.mp4")
        os.symlink(self.v, self.v / "round")
        got = copies.find(self.base, [self.v, self.v / "."])
        self.assertEqual((len(got["groups"]), got["groups"][0]["linked"], got["extra"], got["files"]), (1, True, 0, 2))

    def test_stop_and_go_on_reads_only_what_is_new(self):
        for n in range(4):
            self.put(f"{n}.mp4", b"q" * 3000)
        read, real = [], copies.whole
        def slow(path, stop, grown=lambda n: None):
            read.append(path)
            return real(path, stop, grown)
        with mock.patch.object(copies, "whole", slow):
            with self.assertRaises(ffmpeg.Stopped):
                copies.find(self.base, [self.v], stop=lambda: len(read) == 2)
            copies.find(self.base, [self.v])
            self.assertEqual((len(read), read.count(str(self.v / "0.mp4"))), (5, 1))      # only the one it was stopped in is read again
            os.utime(self.v / "0.mp4", (1, 1))
            copies.find(self.base, [self.v])
        self.assertEqual(len(read), 6)

    def test_the_tool_writes_the_lists_and_deletes_nothing(self):
        a, b = self.put("a.mp4", b"k" * 500), self.put("old/a.mp4", b"k" * 500)
        acc = kit.access(self.app)
        self.assertIsNone(tool.gate(acc, {"op": "copies", "path": str(self.v)}))
        with mock.patch.object(ffmpeg, "find", return_value=""):      # it works without ffmpeg
            said = tool.run(acc, {"op": "copies", "path": str(self.v)})
            self.assertIn("1 of them is an extra copy", said)
            self.assertIn("tool delete", said)
            with self.assertRaisesRegex(ValueError, "Get ffmpeg"):
                tool.run(acc, {"op": "overview", "path": a})
        self.assertTrue(Path(b).is_file())
        with (self.top / "work/videos/copies.csv").open(encoding="utf-8-sig") as f:
            rows = list(csv.reader(f))
        self.assertIn(["file", "1", a, b, "0.0", ""], rows)
        for args, words in (({"op": "look"}, "op is one of"), ({"op": "copies"}, "path is missing"), ({"op": "copies", "path": str(self.v / "no")}, "nothing at"), ({"op": "copies", "path": a}, "needs a folder")):
            with self.assertRaisesRegex(ValueError, words):
                tool.run(acc, args)

    def test_off_means_off(self):
        self.app.settings.change(lambda s: {"agent": {}})
        with self.assertRaises(policy.NotRun):
            tool.gate(kit.access(self.app), {"op": "status"})
        from core import agent_tools
        names = lambda: [s["function"]["name"] for s in agent_tools.specs(kit.access(self.app).modes, kit.access(self.app).opt)]      # noqa: E731
        self.assertNotIn("video", names())
        self.app.settings.change(lambda s: {"agent": {"video.on": True}})
        self.assertIn("video", names())
        with self.assertRaisesRegex(ValueError, "Switch"):
            self.app.settings.change(lambda s: {"agent": {}})
            api_video.act(self.app, {"body": {"do": "copies", "folder": str(self.v)}, "query": {}})

    def press(self, **body):
        api_video.act(self.app, {"body": body, "query": {}})
        jobs.wait(jobs.now, 30)
        return jobs.now

    def test_the_page_puts_copies_into_the_trash_but_never_the_last_one(self):
        a, b, c = self.put("a.mp4", b"k" * 500), self.put("x/a.mp4", b"k" * 500), self.put("x/y/a.mp4", b"k" * 500)
        self.press(do="copies", folder=str(self.v))
        self.assertEqual(api_video_lists.found(self.app, {"query": {}})["groups"][0]["copies"], [b, c])
        job = self.press(do="trash", paths=[b, a])    # a is the original: not on the list of copies, so not touched
        self.assertIn("1 copies are in the trash", job.said)
        self.assertEqual((Path(a).is_file(), Path(b).exists(), len(trash.listing(self.base))), (True, False, 1))
        Path(a).write_bytes(b"j" * 500)               # changed since
        self.assertIn("Left alone", self.press(do="trash", paths=[c]).said)
        self.assertTrue(Path(c).is_file())

    def test_moving_asks_and_comes_back(self):
        a, b = self.put("a.mp4", b"k" * 50), self.put("b.mp4", b"m" * 60)
        plan = sorting.write({"rows": [{"from": a, "to": str(self.v / "K" / "a.mp4"), "why": "k"}, {"from": b, "to": str(self.v / "M" / "b.mp4"), "why": "m"}]}, self.top / "work", "v")
        acc = kit.access(self.app)
        args = {"op": "move", "path": str(plan)}
        self.assertIn("move 2 videos", tool.gate(acc, args)["summary"])
        changes = undo.Changes(self.base, "c1")
        desk = Runner(self.base, acc, changes)
        id_ = copies.identity(self.base, a)
        self.assertIn("Moved 2 of 2", desk.execute("video", args))
        self.assertEqual((Path(a).exists(), (self.v / "K/a.mp4").read_bytes()), (False, b"k" * 50))
        self.assertEqual(shelf.places(self.base, id_), [str(self.v / "K/a.mp4")])
        self.assertIn("Took back", desk.execute("undo", {"op": "back"}))
        self.assertEqual((Path(a).read_bytes(), (self.v / "K/a.mp4").exists(), Path(b).is_file()), (b"k" * 50, False, True))
        self.assertEqual(trash.listing(self.base), [])
        part = next(r["id"] for r in undo.sets(self.base, "c1") if "video move" in r["what"])
        undo.switch(self.base, "c1", part, back=False)      # and once more to the new place
        self.assertTrue((self.v / "K/a.mp4").is_file() and not Path(a).exists())

    def test_a_table_with_faults_moves_nothing(self):
        a, b = self.put("a.mp4"), self.put("b.mp4")
        for rows, words in (([{"from": a, "to": b}], "something at"), ([{"from": a + "x", "to": b + "x"}], "is not there"), ([{"from": a, "to": str(self.v / "n")}, {"from": b, "to": str(self.v / "n")}], "another name"), ([], "nothing in the table")):
            f = self.top / "work" / "t.sort.json"
            f.write_text(json.dumps({"rows": rows}))
            with self.assertRaisesRegex(ValueError, words):
                tool.gate(kit.access(self.app), {"op": "move", "path": str(f)})
        f.write_text('{"rows": [{"from": "C:\\Videos\\new.mp4", "to": "C:\\Videos\\x\\new.mp4"}]}')      # as a small model writes it
        with self.assertRaisesRegex(ValueError, "row 1"):
            sorting.read(f)


if __name__ == "__main__":
    unittest.main()
