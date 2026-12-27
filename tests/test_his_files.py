"""12-27 11:52: the page Roles said "No module named tasks": his copy is made from GitHub without what .gitattributes leaves out. Here the same is left out, and what the pages need must still be there."""
import json
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from core import hf, options

HERE = Path(__file__).resolve().parents[1]


class HisCopy(unittest.TestCase):
    def test_nothing_is_missing(self):
        out = {m[1].split("/")[0] for m in re.finditer(r"(?m)^(\S+) export-ignore", (HERE / ".gitattributes").read_text())}
        self.assertIn("tests", out)
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            for name in ("core", "web", "catalog", "tasks", "version.json"):
                if name not in out:
                    (shutil.copytree if (HERE / name).is_dir() else shutil.copy2)(HERE / name, Path(tmp) / name)
            r = subprocess.run([sys.executable, "-B", "-c", "from web import api, api_bench, idle_tests; assert api_bench.parts()['stack']['names']"], cwd=tmp, capture_output=True, text=True, timeout=60)
            self.assertEqual(r.returncode, 0, r.stderr[-600:])


class Shaky(BaseHTTPRequestHandler):
    hang, seen = 0, []

    def log_message(self, *a):
        pass

    def do_GET(self):
        type(self).seen.append(self.path)
        if "README" in self.path and type(self).hang or type(self).hang > 0:
            type(self).hang -= 1
            return self.connection.close()            # hangs up without a word
        body = b"# Hello" if "README" in self.path else json.dumps({"sha": "abc", "siblings": []}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class Library(unittest.TestCase):
    def setUp(self):
        self.fake = ThreadingHTTPServer(("127.0.0.1", 0), Shaky)
        threading.Thread(target=self.fake.serve_forever, daemon=True).start()
        self.addCleanup(lambda: (self.fake.shutdown(), self.fake.server_close()))
        self.enterContext(mock.patch.object(hf, "BASE", f"http://127.0.0.1:{self.fake.server_address[1]}"))
        self.enterContext(mock.patch.object(hf, "PAUSE", 0))
        self.cache = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def test_it_tries_again(self):
        Shaky.hang = 2
        self.assertEqual(hf.card("a/b", self.cache)["text"], "# Hello")

    def test_a_description_that_did_not_come_is_not_kept(self):
        with mock.patch.object(hf, "readme", side_effect=ValueError("Hugging Face did not answer")):
            got = hf.card("a/b", self.cache)
        self.assertIn("did not answer", got["missed"])
        self.assertEqual(hf.card("a/b", self.cache)["text"], "# Hello")

    def test_an_empty_one_from_before_is_asked_again(self):
        hf.card("a/b", self.cache)
        file = next(self.cache.glob("*.json"))
        file.write_text(json.dumps({**json.loads(file.read_text()), "text": ""}))
        self.assertTrue(hf.card("a/b", self.cache)["old"])


class Renamed(unittest.TestCase):
    def test_his_answer_for_the_box_counts_for_the_sandbox(self):
        self.assertEqual(options.Options({"agent": {"tool.box": "off"}})("tool.sandbox"), "off")


if __name__ == "__main__":
    unittest.main()
