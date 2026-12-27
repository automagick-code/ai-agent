"""One video and a folder of them: measured, heard, seen, summed up, nothing twice; giving way to a chat; getting ffmpeg."""
import hashlib
import io
import json
import shutil
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from core import turns
from core.video import about, ffmpeg, jobs, looks, overview, shelf, sorting, tool, words
from tests import video_kit as kit

ABLE = {"hear": True, "see": True, "model": True}


class Net(io.BytesIO):
    status = 200


def net(name="ffmpeg-9.1-essentials_build.zip", sha=None, tag="9.1"):
    z = io.BytesIO()
    with zipfile.ZipFile(z, "w") as f:
        for n in ("ffmpeg", "ffprobe", "ffplay"):
            f.writestr(f"ffmpeg-9.1/bin/{n}", "#!/bin/sh\necho ffmpeg version 9.1\n")
    data = z.getvalue()
    rows = [{"tag_name": "2026-10-12-git-615b", "assets": []}, {"tag_name": tag, "html_url": "p", "assets": [{"name": name, "size": len(data), "browser_download_url": "https://github.com/GyanD/x.zip", "digest": "sha256:" + (sha or hashlib.sha256(data).hexdigest())}]}]
    return lambda url, headers=None: Net(json.dumps(rows).encode() if "api.github" in url else data)


class GetIt(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.d.cleanup)
        self.base = Path(self.d.name)

    @unittest.skipIf(kit.WINDOWS, "a shell script")
    def test_download_checked_and_tried(self):
        real = ffmpeg.go
        def go(command, *a, **k):
            for f in Path(command[0]).parent.iterdir():
                f.chmod(0o755)
            return real(command, *a, **k)
        with mock.patch.object(ffmpeg, "go", go):
            self.assertEqual(ffmpeg.install(self.base, get=net()), "9.1")
        st = ffmpeg.status(self.base)
        self.assertEqual((st["ready"], st["own"], st["tag"]), (True, True, "9.1"))
        self.assertEqual(list(ffmpeg.home(self.base).rglob("ffplay*")), [])
        ffmpeg.remove(self.base)
        self.assertFalse(ffmpeg.home(self.base).exists())

    def test_a_wrong_file_leaves_nothing(self):
        for get in (net(sha="0" * 64), net(name="other.zip")):
            with self.assertRaises(ValueError):
                ffmpeg.install(self.base, get=get)
        self.assertEqual(list(ffmpeg.home(self.base).iterdir()), [])

    def test_times(self):
        for text, want in (("1:02", 62), ("1:02:03.5", 3723.5), ("62,5", 62.5), (7, 7), ("0:00", 0)):
            self.assertEqual(ffmpeg.seconds_of(text), want)
        for text in ("a", "", "-3", "1:2:3:4", None):
            with self.assertRaisesRegex(ValueError, "Write a time"):
                ffmpeg.seconds_of(text)
        self.assertEqual((ffmpeg.clock(3723.5, True), ffmpeg.clock(62)), ("1:02:03.500", "1:02"))


class Turns(unittest.TestCase):
    def test_it_gives_way_to_a_chat_but_not_to_its_own(self):
        kit.rest(self)
        steps, ticket, behind = [], ["c1", "his chat"], ["c2", "waits for c1"]
        def work(job):
            for n in range(3):
                job.turn()
                steps.append(n)
            return "ready"
        turns._line.extend((ticket, behind))
        self.addCleanup(lambda: [turns._line.remove(t) for t in (ticket, behind) if t in turns._line])
        with mock.patch.object(jobs, "REST", .2):
            job = jobs.start("x", work, "c1")
            time.sleep(.4)
            self.assertEqual((steps, job.text), ([], "Waiting: the model works in a chat"))
            with self.assertRaisesRegex(ValueError, "running already"):
                jobs.start("y", work)
            self.assertEqual(jobs.wait(job, 10), "ready")      # the chat itself waits for it now: its model is idle
        self.assertEqual(steps, [0, 1, 2])

    def test_stop(self):
        kit.rest(self)
        job = jobs.start("x", lambda job: [job.look() or time.sleep(.01) for _ in range(9999)])
        jobs.stop()
        with self.assertRaisesRegex(ValueError, "goes on from there"):
            jobs.wait(job, 5)


@unittest.skipUnless(kit.HERE and not kit.WINDOWS, "ffmpeg is not here")
class Look(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.d.cleanup)
        kit.rest(self)
        self.top = Path(self.d.name).resolve()
        self.app, self.v = kit.app(self.top), self.top / "v"
        self.base, self.asked, self.seen = self.app.base, [], []
        kit.voice(self.base)
        self.film = kit.make(self.v / "a.mp4", 9)

    def look(self, port, jpeg, at):
        self.assertEqual(jpeg[:2], b"\xff\xd8")
        self.seen.append(at)
        return {"seen": "A test picture.", "words": ""}

    def one(self, path=None, can=ABLE, **k):
        return overview.one(self.base, path or self.film, jobs.Job("x"), 3, looker=self.look, asker=kit.model(self.asked), can=lambda b, p: can, **k)

    def test_all_of_it_once(self):
        got = self.one()
        self.assertEqual(got["left"], [])
        self.assertEqual((got["about"]["title"], len(got["pictures"]["rows"]), got["words"]["rows"][1]), ("How to test", 3, [2.0, 3.9, "Sentence 1."]))
        self.assertEqual([(t["title"], t["at"], t["to"]) for t in got["about"]["topics"]], [("The start", 0.0, 9.0)])      # 0:59 is outside; 0:04 lies on no mark but the first
        n = len(self.asked), len(self.seen)
        self.one()
        shutil.copy(self.film, self.v / "copy.mp4")
        self.assertEqual(self.one(self.v / "copy.mp4")["about"]["title"], "How to test")
        self.assertEqual((len(self.asked), len(self.seen)), n)
        self.assertIn("How to test", tool.listed(shelf.listing(self.base, "sentence sine")))
        self.assertEqual(shelf.listing(self.base, "nothing like it"), [])
        self.one(again=True)
        self.assertGreater(len(self.asked), n[0])

    def test_what_is_missing_is_said_and_made_up_for_later(self):
        got = self.one(can={"hear": True, "see": False, "model": False})
        self.assertIn("can not see", " ".join(got["left"]))
        self.assertTrue(got["words"]["done"] and "about" not in got)
        self.assertEqual(self.one()["left"], [])

    def test_long_sound_goes_in_pieces_and_goes_on_after_a_stop(self):
        kept, tries = [], []
        with mock.patch.object(words, "PIECE", 4):
            def stop_after(w):
                kept.append(w)
                if len(kept) == 1:
                    raise ffmpeg.Stopped("Stopped.")
            with self.assertRaises(ffmpeg.Stopped):
                words.hear(self.base, self.film, 9, None, stop_after)
            real = words.piece
            with mock.patch.object(words, "piece", lambda b, e, m, p, at, n, s: tries.append(at) or real(b, e, m, p, at, n, s)):
                got = words.hear(self.base, self.film, 9, kept[0], kept.append)
        self.assertTrue(got["done"] and tries[0] > 0)
        starts = [r[0] for r in got["rows"]]
        self.assertEqual(starts, sorted(starts))
        self.assertGreater(starts[-1], 5)
        self.assertEqual(words.tidy([[0, 1, "a"], [1, 2, "a"], [2, 3, "a"], [3, 4, "a"], [4, 5, "b"]]), [[0, 1, "a"], [1, 4, "a"], [4, 5, "b"]])

    def test_a_folder_the_text_and_the_sorting(self):
        kit.make(self.v / "b" / "b.mp4", 5, "testsrc2", sound="")
        shutil.copy(self.film, self.v / "b" / "c.mp4")
        (self.v / "bad.mp4").write_bytes(b"no video")
        with mock.patch.object(overview, "able", lambda b, p: ABLE), mock.patch.object(overview.about, "see", self.look), mock.patch.object(about.ask_model, "asker", kit.model(self.asked)):
            fn = overview.one
            with mock.patch.object(overview, "one", lambda *a, **k: fn(*a, **{**k, "can": lambda b, p: ABLE, "looker": self.look})):
                said = tool.run(kit.access(self.app), {"op": "overview", "path": str(self.v)})
            self.assertIn("4 videos, 1 of them copies of others", said)
            self.assertIn("1 could not be read", said)
            text = tool.run(kit.access(self.app), {"op": "text", "path": str(self.film), "from": "0:05"})
            self.assertTrue("Sentence 3" in text and "Sentence 0" not in text, text)
            plan = sorting.propose(self.base, self.v, self.v, "by test", jobs.Job("x"))
            self.assertEqual(sorted(Path(r["from"]).name for r in plan["rows"]), ["a.mp4", "b.mp4", "c.mp4"])
            self.assertEqual({Path(r["to"]).parent for r in plan["rows"]}, {self.v / "Tests all"})
            self.assertEqual(len(plan["left"]), 1)
            self.assertIn("nothing is moved yet", tool.run(kit.access(self.app), {"op": "sort", "path": str(self.v)}))
            self.assertIn("edit lists", tool.run(kit.access(self.app), {"op": "draft", "path": str(self.film), "each": True}))

    def test_a_picture_goes_to_the_model_server(self):
        import http.server
        import threading
        got = []
        class Server(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                got.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                said = json.dumps({"choices": [{"message": {"content": json.dumps({"seen": "A  drill.", "words": "Step 1"})}}]}).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(said)))
                self.end_headers()
                self.wfile.write(said)
            def log_message(self, *a):
                pass
        srv = http.server.HTTPServer(("127.0.0.1", 0), Server)
        self.addCleanup(srv.server_close)
        threading.Thread(target=srv.handle_request, daemon=True).start()
        self.assertEqual(about.see(srv.server_port, b"\xff\xd8x", 62), {"seen": "A drill.", "words": "Step 1"})
        self.assertTrue(got[0]["messages"][1]["content"][0]["image_url"]["url"].startswith("data:image/jpeg;base64,/9"))

    def test_saved_again_smaller_is_a_guess(self):
        kit.make(self.v / "other.mp4", 9, "smptebars")
        kit.make(self.v / "small.avi", 9, size="160x90", more=("-c:v", "mpeg4"))
        got = looks.find(self.base, [self.v])
        self.assertEqual([(Path(g["keep"]).name, [Path(c["path"]).name for c in g["copies"]]) for g in got], [("a.mp4", ["small.avi"])])


if __name__ == "__main__":
    unittest.main()
