import gzip
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from core import chat_options, webwrap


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

    def do_GET(self):
        self._send(gzip.compress(b"<html><head></head><body>hi</body></html>"), "text/html", "gzip")

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        self._send(body + b" " + self.headers.get("Origin", "").encode(), "text/plain")


class WrapTest(unittest.TestCase):
    def setUp(self):
        self.fake = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
        threading.Thread(target=self.fake.serve_forever, daemon=True).start()
        self.port = self.fake.server_address[1]
        self.wrap = webwrap.start(lambda: (self.port, {"systemMessage": "</script>be brief"}), port=0)
        self.url = f"http://127.0.0.1:{self.wrap.server_address[1]}"

    def tearDown(self):
        for s in (self.wrap, self.fake):
            s.shutdown()
            s.server_close()

    def test_page_gets_settings(self):
        page = urllib.request.urlopen(self.url + "/", timeout=5).read()
        self.assertIn(b"LlamaUi.config", page)
        self.assertIn(b"\\u003c/script>be brief", page)

    def test_post_passes_with_rewritten_origin(self):
        req = urllib.request.Request(self.url + "/x", data=b"abc", headers={"Origin": self.url})
        self.assertEqual(urllib.request.urlopen(req, timeout=5).read(), f"abc http://127.0.0.1:{self.port}".encode())

    def test_other_websites_are_refused(self):
        req = urllib.request.Request(self.url + "/tools", data=b"x", headers={"Origin": "http://evil.example"})
        with self.assertRaises(urllib.error.HTTPError) as err:
            urllib.request.urlopen(req, timeout=5)
        self.assertEqual(err.exception.code, 403)


class OptionsTest(unittest.TestCase):
    def test_prompt_falls_back_to_default(self):
        base = Path(tempfile.mkdtemp())
        chat_options.save_prompt(base, "", "D")
        self.assertEqual(chat_options.read_prompt(base, "a/b::Q4")["text"], "D")
        chat_options.save_prompt(base, "a/b::Q4", "mine")
        self.assertTrue(chat_options.read_prompt(base, "a/b::Q4")["own"])
        chat_options.use_default(base, "a/b::Q4")
        self.assertEqual(chat_options.read_prompt(base, "a/b::Q4")["text"], "D")

    def test_colours_follow_style_css(self):
        style = Path(tempfile.mkdtemp()) / "style.css"
        style.write_text(":root { /* c */ --bg: #123456; --accent: #abcdef; }", encoding="utf-8")
        self.assertIn("--surface-page:#123456", chat_options.theme_css(style))
        self.assertIn("--action-primary:#abcdef", chat_options.theme_css(style))
        self.assertIn("--fg-default:", chat_options.theme_css())

    def test_tools_only_in_llama_mode(self):
        s = {"chat_mode": "agent", "tools": ["read_file"]}
        self.assertEqual(chat_options.tool_args(s), [])
        self.assertEqual(chat_options.tool_args(dict(s, chat_mode="llama", tools=["read_file", "bad"])),
                         ["--tools", "read_file"])
