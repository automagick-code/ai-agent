import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from core import apiproxy, prompts


class Fake(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, body, ctype, encoding=None):
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        if encoding:
            self.send_header("Content-Encoding", encoding)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        self._send(body + b" " + self.headers.get("Origin", "").encode(), "text/plain")


class ProxyTest(unittest.TestCase):
    def setUp(self):
        self.fake = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
        threading.Thread(target=self.fake.serve_forever, daemon=True).start()
        self.port = self.fake.server_address[1]
        self.proxy = apiproxy.start(lambda: self.port, port=0)
        self.url = f"http://127.0.0.1:{self.proxy.server_address[1]}"

    def tearDown(self):
        for s in (self.proxy, self.fake):
            s.shutdown()
            s.server_close()

    def test_post_passes_with_rewritten_origin(self):
        req = urllib.request.Request(self.url + "/x", data=b"abc", headers={"Origin": self.url})
        self.assertEqual(urllib.request.urlopen(req, timeout=5).read(), f"abc http://127.0.0.1:{self.port}".encode())

    def test_other_websites_are_refused(self):
        req = urllib.request.Request(self.url + "/tools", data=b"x", headers={"Origin": "http://evil.example"})
        with self.assertRaises(urllib.error.HTTPError) as err:
            urllib.request.urlopen(req, timeout=5)
        self.assertEqual(err.exception.code, 403)


class PromptTest(unittest.TestCase):
    def test_prompt_falls_back_to_default(self):
        base = Path(tempfile.mkdtemp())
        prompts.save_prompt(base, "", "D")
        self.assertEqual(prompts.read_prompt(base, "a/b::Q4")["text"], "D")
        prompts.save_prompt(base, "a/b::Q4", "mine")
        self.assertTrue(prompts.read_prompt(base, "a/b::Q4")["own"])
        prompts.use_default(base, "a/b::Q4")
        self.assertEqual(prompts.read_prompt(base, "a/b::Q4")["text"], "D")
