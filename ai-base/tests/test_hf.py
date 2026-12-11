import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from core import hf

DATA = b"x" * 5000


class Fake(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path.startswith("/api/models/"):
            body, status = json.dumps({"sha": "abc", "siblings": [
                {"rfilename": "M-Q4_K_M.gguf", "size": len(DATA)},
                {"rfilename": "../evil.gguf", "size": 1}]}).encode(), 200
        else:
            start = int((self.headers.get("Range") or "bytes=0-")[6:-1])
            body, status = DATA[start:], 206 if start else 200
        self.send_response(status)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class HfTest(unittest.TestCase):
    def setUp(self):
        self.fake = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
        threading.Thread(target=self.fake.serve_forever, daemon=True).start()
        self.old, hf.BASE = hf.BASE, f"http://127.0.0.1:{self.fake.server_address[1]}"
        self.root = Path(tempfile.mkdtemp())

    def tearDown(self):
        hf.BASE = self.old
        self.fake.shutdown()
        self.fake.server_close()

    def test_download_resumes_into_cache_layout(self):
        folder = hf.snapshot_dir(self.root, "org/M", "abc")
        folder.mkdir(parents=True)
        (folder / "M-Q4_K_M.gguf.part").write_bytes(DATA[:2000])
        d = hf.Download()
        d.start(self.root, "org/M", "Q4_K_M")
        d.wait()
        self.assertEqual(d.status["state"], "done", d.status)
        self.assertEqual((folder / "M-Q4_K_M.gguf").read_bytes(), DATA)
        self.assertEqual(d.status["done"], len(DATA))

    def test_bad_names_are_refused(self):
        self.assertEqual(len(hf.repo_info("org/M")["quants"]), 1)
        for bad in ("../x", "a/b/c", "a/..", "x"):
            with self.assertRaises(ValueError):
                hf.repo_info(bad)
