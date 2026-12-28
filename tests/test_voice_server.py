"""Listening with the model kept in memory (core/voice_server.py), with a pretend whisper-server. What goes wrong falls back to the old way."""
import stat
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from core import voice, voice_server as vs

SERVER = """#!{exe}
import sys, http.server
port = int(sys.argv[sys.argv.index("--port") + 1])
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self): self.send_response(200); self.end_headers()
    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        said = b'{{"error": "bad"}}' if b"BAD" in body else b" heard " + body.split(b'name="audio_ctx"\\r\\n\\r\\n')[1].split(b"\\r\\n")[0] + (b" names" if b'name="prompt"' in body else b"")
        self.send_response(200); self.end_headers(); self.wfile.write(said)
http.server.HTTPServer(("127.0.0.1", port), H).serve_forever()
"""


@unittest.skipIf(sys.platform == "win32", "the pretend program is a script")
class Kept(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(vs.stop)
        vs.stop()
        vs._now["bad"].clear()
        self.exe, self.model = Path(tmp.name) / "whisper-server", Path(tmp.name) / "m.en.bin"
        self.exe.write_text(SERVER.format(exe=sys.executable).replace("\\\\", "\\"))
        self.exe.chmod(self.exe.stat().st_mode | stat.S_IXUSR)
        self.model.write_text("x")
        p = mock.patch.object(vs, "exe", lambda base: self.exe)
        p.start()
        self.addCleanup(p.stop)

    def test_one_program_for_many_sentences(self):
        self.assertEqual(vs.hear("b", b"RIFF", self.model, None, 2).strip(), "heard 512")
        proc = vs._now["proc"]
        self.assertEqual(vs.hear("b", b"RIFF", self.model, None, 12, "Ornith.").strip(), "heard 728 names")
        self.assertIs(vs._now["proc"], proc)
        self.assertEqual(vs.room(28), 0)              # long pieces are read as a whole
        proc.kill()
        proc.wait()
        self.assertIn("heard", vs.hear("b", b"RIFF", self.model, None, 2))      # it was gone: started again

    def test_faults(self):
        self.assertRaises(vs.Away, vs.hear, "b", b"BAD", self.model, None, 2)
        vs.stop()
        self.exe.write_text("#!/bin/false\n")
        self.assertRaises(vs.Away, vs.hear, "b", b"RIFF", self.model, None, 2)
        began = time.monotonic()
        self.assertRaises(vs.Away, vs.hear, "b", b"RIFF", self.model, None, 2)
        self.assertLess(time.monotonic() - began, 1)  # not tried again with each sentence

    def test_quiet_for_long(self):
        vs.hear("b", b"RIFF", self.model, None, 2)
        with mock.patch.object(vs, "IDLE", .1):
            vs._later()
            time.sleep(.4)
        self.assertIsNone(vs._now["proc"])

    def test_the_first_word_does_not_wait(self):
        with mock.patch.object(voice, "models", lambda b: ["small"]), mock.patch.object(voice, "program", lambda b: self.exe), mock.patch.object(voice, "home", lambda b: self.model.parent), mock.patch.dict(voice.MODELS, {"small": ("m.en.bin", 1, "")}):
            voice.warm("b", "small")
        for _ in range(100):
            if vs._now["port"]:
                break
            time.sleep(.05)
        self.assertTrue(vs._now["proc"])


if __name__ == "__main__":
    unittest.main()
