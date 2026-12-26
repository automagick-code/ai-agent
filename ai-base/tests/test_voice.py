"""Speaking to the model (core/voice.py): the download is checked, the sound becomes text and is not kept."""
import hashlib
import io
import json
import os
import tempfile
import unittest
import wave
import zipfile
from pathlib import Path
from unittest import mock

from core import voice


def sound(rate=16000, seconds=1):
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(rate)
        w.writeframes(b"\1\0" * rate * seconds)
    return out.getvalue()


class Voice(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name) / "app"
        (self.base / "runtime").mkdir(parents=True)
        z = io.BytesIO()
        with zipfile.ZipFile(z, "w") as f:
            f.writestr("Release/whisper-cli.exe", "x")
        self.zip, self.model = z.getvalue(), b"m" * 100

    def web(self, url, headers=None):
        sha = lambda b: hashlib.sha256(b).hexdigest()
        if "api.github" in url:
            got = json.dumps([{"tag_name": "v1", "assets": [{"name": voice.PROGRAM, "browser_download_url": "https://github.com/a/b.zip", "size": len(self.zip), "digest": "sha256:" + sha(self.zip)}]}]).encode()
        elif "/api/models/" in url:
            got = json.dumps([{"path": "ggml-small.en.bin", "size": 100, "lfs": {"oid": self.wrong or sha(self.model)}}]).encode()
        else:
            got = self.zip if "github.com" in url else self.model
        return io.BytesIO(got)

    wrong = ""

    def test_it_is_fetched_checked_and_listens(self):
        ran = []
        with mock.patch.object(voice, "_run", lambda c, w: ran.append(c) or " Hello there. [BLANK_AUDIO]\n (soft music) go on\n"):
            self.assertFalse(voice.status(self.base)["ready"])
            voice.install(self.base, "small", get=self.web)
            self.assertTrue(voice.status(self.base)["ready"])
            self.assertEqual(voice.hear(self.base, sound()), "Hello there. go on")
            self.assertIn("en", ran[-1])
            for bad in (b"abc", sound(8000), sound(seconds=601)):
                self.assertRaises(ValueError, voice.hear, self.base, bad)
        self.assertEqual([p for p in os.listdir(voice.home(self.base)) if p.startswith(".")], [])

    def test_a_wrong_file_is_thrown_away(self):
        self.wrong = "0" * 64
        with mock.patch.object(voice, "_run", lambda c, w: ""):
            self.assertRaises(ValueError, voice.install, self.base, "small", get=self.web)
        self.assertEqual(voice.models(self.base), [])


if __name__ == "__main__":
    unittest.main()
