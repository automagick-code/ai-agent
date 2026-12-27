"""The edit list, the clip made from it, and the files for DaVinci Resolve."""
import json
import tempfile
import unittest
import xml.dom.minidom
from fractions import Fraction
from pathlib import Path

from core.video import copies, edits, facts, ffmpeg, jobs, render, resolve, shelf, tool
from tests import video_kit as kit


def seconds(text: str) -> Fraction:
    return Fraction(text.rstrip("s"))


class Lists(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.d.cleanup)
        self.top = Path(self.d.name).resolve()
        (self.top / "a.mp4").write_bytes(b"x")

    def test_read_and_written_again(self):
        f = self.top / "x.edit.json"
        f.write_text('{"name": "A: b?", "pieces": [{"source": "a.mp4", "from": "0:01", "to": "0:03.5", "title": "Hi", "transition": "fade"}, {"title": "The end"}]}')
        got = edits.read(f)
        self.assertEqual((got["size"], got["pieces"][0]["to"], got["pieces"][0]["source"]), ("1080p", 3.5, str(self.top / "a.mp4")))
        again = edits.write(got, self.top)
        self.assertEqual((again.name, edits.read(again)["pieces"]), ("A b.edit.json", got["pieces"]))
        self.assertEqual(edits.write(got, self.top).name, "A b (2).edit.json")

    def test_every_fault_is_named(self):
        f = self.top / "x.edit.json"
        for text, words in (("{", "no proper JSON"), ("{}", "needs pieces"), ('{"size": "big", "pieces": [{"title": "a"}]}', "size is"),
                            (json.dumps({"pieces": [{"source": "no.mp4", "to": 3}, {"source": "a.mp4", "from": 5, "to": 4}, {}, {"source": "a.mp4", "from": "soon", "transition": "swirl"}]}), "piece 1: there is no file.*piece 2: to.*piece 3 has neither.*piece 4: transition.*piece 4: from is")):
            f.write_text(text)
            with self.assertRaisesRegex(ValueError, words):
                edits.read(f)
        f.write_text('{"pieces": [{"source": "C:\\Videos\\new.mp4"}]}')      # lone backslashes, as a small model writes them
        with self.assertRaisesRegex(ValueError, "Videos/new.mp4|Videos.new.mp4"):
            edits.read(f)

    def test_names_windows_takes(self):
        for text, want in (("a/b: c?", "a b c"), ("con", "_con"), ("...", "clip"), ("x" * 200, "x" * 80), ("COM1.x", "_COM1.x")):
            self.assertEqual(edits.plain_name(text), want)

    def test_times_of_the_timeline(self):
        got = {"a": {"id": "1-a", "fps": 29.97, "width": 1080, "height": 1920, "length": 20, "sound": "aac", "timecode": "01:00:00:00"}}
        piece = lambda a, b, **k: {"source": "a", "from": a, "to": b, "title": "", "transition": "cut", "seconds": .5, **k}      # noqa: E731
        line = render.timeline({**edits.USUAL, "pieces": [piece(0, 4), piece(5, 9, transition="crossfade", seconds=1), piece(10, 10.2, transition="fade"), piece(1, 2)]}, got)
        self.assertEqual((line["wide"], line["high"], line["fps"], line["frames"]), (1080, 1920, 30, 120 + 90 + 6 - 2 + 30))
        self.assertEqual([(p["at"], p["over"]) for p in line["parts"]], [(0, 0), (90, 30), (208, 2), (214, 0)])
        got["a"]["timecode"] = ""
        self.assertEqual(resolve.start_of("00:01:00;02", Fraction(30000, 1001)), Fraction(1800) / Fraction(30000, 1001))


@unittest.skipUnless(kit.HERE, "ffmpeg is not here")
class Clips(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.d.cleanup)
        kit.rest(self)
        self.top = Path(self.d.name).resolve()
        self.app, self.v = kit.app(self.top), self.top / "v"
        self.a = kit.make(self.v / "a.mp4", 8)
        self.b = kit.make(self.v / "up.mkv", 4, "testsrc2", "180x320", sound="")
        self.job = jobs.Job("x")

    def list_(self, **more):
        return edits.check({"name": "One", "size": "720p", "pieces": [{"source": str(self.a), "from": 1, "to": 3, "title": "It's 100% {ok}: a, b"}, {"source": str(self.b), "from": 0, "to": 2, "transition": "crossfade"},
                                                                     {"source": str(self.a), "from": 5, "to": 6}], **more}, self.v)

    def test_a_clip_with_everything(self):
        shelf.put(self.app.base, copies.identity(self.app.base, self.a), "a.mp4", words={"rows": [[1.5, 2.5, "Hello there."], [5, 7, "And more."]], "done": True})
        for subs in ("file", "inside", "burn"):
            got = render.render(self.app.base, self.list_(subtitles=subs, end="fade"), self.top / "out", self.job)
            f = facts.probe(self.app.base, got["file"])
            self.assertEqual((f["width"], f["height"], f["fps"], f["video"], f["sound"]), (1280, 720, 30.0, "h264", "aac"))
            self.assertAlmostEqual(f["length"], 3 + 2 + 2 - .5 + 1, delta=.05)
            self.assertEqual(bool(got["srt"]), subs == "file")
        self.assertEqual(sorted(p.name for p in (self.top / "out").iterdir()), ["One (2).mp4", "One (3).mp4", "One.mp4", "One.srt"])
        self.assertIn("00:00:03,500 --> 00:00:04,500\nHello there.", (self.top / "out/One.srt").read_text())
        streams = ffmpeg.go([ffmpeg.need(self.app.base, "ffprobe"), "-v", "error", "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(self.top / "out/One (2).mp4")])[0].split()
        self.assertEqual(streams, ["video", "audio", "subtitle"])

    def test_many_cuts_stay_together(self):
        edit = edits.check({"name": "m", "size": "source", "level": False, "pieces": [{"source": str(self.a), "from": n * .21, "to": n * .21 + .1} for n in range(30)]}, self.v)
        got = render.render(self.app.base, edit, self.top / "out", self.job)["file"]
        said = ffmpeg.go([ffmpeg.need(self.app.base, "ffprobe"), "-v", "error", "-count_frames", "-show_entries", "stream=nb_read_frames,duration", "-of", "csv=p=0", got])[0].splitlines()
        self.assertEqual(said[0].split(",")[1], "90")
        self.assertAlmostEqual(float(said[0].split(",")[0]), 3, delta=.02)
        self.assertAlmostEqual(float(said[1].split(",")[0]), 3, delta=.05)

    def test_the_tool_cuts_exactly_fast_and_without_silence(self):
        acc = kit.access(self.app)
        said = tool.run(acc, {"op": "cut", "path": str(self.a), "from": "0:02", "to": "0:03.5", "title": "part"})
        self.assertIn("part.mp4: 0:01, 320x180", said)
        self.assertAlmostEqual(facts.probe(self.app.base, self.top / "work/videos/part.mp4")["length"], 1.5, delta=.05)
        self.assertIn("copied as it is", tool.run(acc, {"op": "cut", "path": str(self.a), "from": "0:02", "to": "0:03.5", "fast": True}))
        with self.assertRaisesRegex(ValueError, "only 0:08 long"):
            tool.run(acc, {"op": "cut", "path": str(self.a), "from": "0:20", "to": "0:30"})
        quiet = kit.make(self.v / "q.mp4", 8, sound="aevalsrc='if(between(t,3,6),0,sin(2764*t)/2)'")
        self.assertIn("silence left out", said := tool.run(acc, {"op": "draft", "path": str(quiet), "quiet": True}))
        path = said.split(" (")[0]
        self.assertEqual([(round(p["from"]), round(p["to"])) for p in edits.read(Path(path))["pieces"]], [(0, 3), (6, 8)])
        self.assertIn("Made", tool.run(acc, {"op": "render", "path": path}))
        self.assertEqual(facts.probe(self.app.base, quiet)["length"], 8)      # the video itself is as it was

    def test_for_resolve(self):
        said = resolve.hand_over(self.app.base, self.list_(), self.top / "out", self.job)
        top = self.top / "out" / "One for Resolve"
        self.assertIn(str(top), said)
        doc = xml.dom.minidom.parse(str(top / "One.fcpxml"))
        clips, sequence = doc.getElementsByTagName("asset-clip"), doc.getElementsByTagName("sequence")[0]
        at = Fraction(0)
        for c in clips:                               # one after the other without a hole
            self.assertEqual(seconds(c.getAttribute("offset")), at)
            at += seconds(c.getAttribute("duration"))
        self.assertEqual((len(clips), at), (4, seconds(sequence.getAttribute("duration"))))
        fade = doc.getElementsByTagName("transition")
        self.assertEqual([(seconds(f.getAttribute("offset")), seconds(f.getAttribute("duration"))) for f in fade], [(Fraction(9, 2), Fraction(1, 2))])
        self.assertEqual(len(list(top.glob("title 01*.mov"))), 1)
        lines = (top / "One.edl").read_bytes().decode("ascii").split("\r\n")
        self.assertIn("003  AX       B     D    015 00:00:00:00 00:00:02:00 00:00:04:15 00:00:06:15", lines)


if __name__ == "__main__":
    unittest.main()
