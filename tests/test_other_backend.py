"""12-27 09:09: the model server of another program (core/other_backend.py), against small servers of our own; and typing letter by letter."""
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

from core import chat, clipboard, hands, other_backend as ob, pagepics, program_rules, secret_box, shared_model, usage
from core.server import ModelServer
from core.store import JsonStore
from tests.test_hands import Fake
from web import api, api_backend


class Studio(BaseHTTPRequestHandler):
    """Like a program that wants a key and knows only /v1."""
    llama = False

    def log_message(self, *a):
        pass

    def _out(self, status, data, kind="application/json"):
        raw = data if isinstance(data, bytes) else json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if self.headers.get("Authorization") != "Bearer secret":
            return self._out(401, {})
        if self.path == "/v1/models":
            return self._out(200, {"data": [{"id": "maker/Big-1"}, {"id": "small"}]})
        if self.path == "/props" and self.server.llama:
            return self._out(200, {"default_generation_settings": {"n_ctx": 77777}, "total_slots": 3, "modalities": {"vision": True}})
        if self.path == "/v1/props" and getattr(self.server, "unsloth", False):
            return self._out(200, {"default_generation_settings": {"n_ctx": 66666}})
        self._out(404, {})

    def do_POST(self):
        self.server.got = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self._out(200, b'data: {"choices":[{"delta":{"content":"hello"}}]}\n\ndata: [DONE]\n\n', "text/event-stream")


class Backend(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), Studio)
        self.srv.llama = False
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        self.at = f"http://127.0.0.1:{self.srv.server_address[1]}"
        for name, fn in (("seal", lambda t: "x" + t[::-1]), ("open_", lambda t: t[1:][::-1])):
            p = mock.patch.object(secret_box, name, fn)
            p.start()
            self.addCleanup(p.stop)
        self.app = NS(base=self.base, server=ModelServer(lambda: ([], None), self.base / "l.log"), settings=JsonStore(self.base / "s.json", {"starred": ""}), proxy=None)

    def tearDown(self):
        if (r := ob._live.pop(str(self.base), None)):
            r.srv.shutdown()
            r.srv.server_close()

    def test_all_the_way(self):
        with self.assertRaisesRegex(ValueError, "key"):
            ob.look(self.base, self.at)
        self.assertEqual(ob.look(self.base, self.at + "/v1/", "secret"), {"models": ["maker/Big-1", "small"], "llama": False})
        ob.put(self.base, {"address": self.at, "key": "secret", "ctx": 50000, "on": True})
        self.assertNotIn("secret", (self.base / "config" / "other_backend.json").read_text())
        self.assertNotIn("secret", json.dumps(ob.view(self.base)))
        where = self.base / "shared"
        self.assertEqual(shared_model.step(self.app, where), "outside")
        st = self.app.server.status()
        self.assertEqual((st["state"], st["label"], st["ctx"]), ("ready", "Big-1", 50000))
        said = [e for e in chat.stream_chat(st["port"], [{"role": "user", "content": "hi"}]) if e["type"] == "content"]
        self.assertIn("hello", json.dumps(said))
        self.assertEqual(self.srv.got["model"], "maker/Big-1")
        self.assertNotIn("id_slot", self.srv.got)
        self.assertEqual(usage.context_size(st["port"]), 50000)
        self.assertFalse(pagepics.can_see(st["port"]))
        # the workshop gets it from the file of his copy
        told = json.loads(next(where.glob("model-yours.json")).read_text())
        self.assertEqual(told["model"]["port"], st["port"])
        self.assertTrue(shared_model._answers(st["port"]))
        with self.assertRaises(api.ApiError):
            api.load(self.app, {"body": {"quant": "a::b"}})
        ob.put(self.base, {"on": False})
        self.app.server.lend(None)
        self.assertNotEqual(shared_model.step(self.app, where), "outside")

    def test_a_llama_server_tells_its_size_itself(self):
        self.srv.llama = True
        ob.put(self.base, {"address": self.at, "key": "secret", "on": True})
        shared_model.step(self.app, self.base / "shared")
        port = self.app.server.status()["port"]
        self.assertEqual((usage.context_size(port), pagepics.can_see(port)), (77777, True))
        list(chat.stream_chat(port, [{"role": "user", "content": "hi"}]))
        self.assertIn("id_slot", self.srv.got)

    def test_unsloth_leaves_the_tools_to_us(self):
        self.srv.unsloth = True
        ob.put(self.base, {"address": self.at, "key": "secret", "on": True})
        shared_model.step(self.app, self.base / "shared")
        port = self.app.server.status()["port"]
        self.assertEqual(usage.context_size(port), 66666)
        list(chat.stream_chat(port, [{"role": "user", "content": "hi"}]))
        self.assertIs(self.srv.got["enable_tools"], False)
        self.assertNotIn("id_slot", self.srv.got)

    def test_it_goes_away(self):
        ob.put(self.base, {"address": self.at, "key": "secret", "on": True})
        shared_model.step(self.app, self.base / "shared")
        ob.store(self.base).update(address="http://127.0.0.1:1")
        ob._live[str(self.base)].checked["at"] = 0
        self.assertIn("does not answer", shared_model.step(self.app, self.base / "shared"))
        self.assertEqual(self.app.server.status()["state"], "idle")
        self.assertIn("Nothing answers", ob.view(self.base)["why"])

    def test_only_near(self):
        with mock.patch.object(ob.socket, "getaddrinfo", lambda *a: [(2, 1, 6, "", ("8.8.8.8", 80))]):
            with self.assertRaisesRegex(ValueError, "network"):
                ob.clean("https://api.example.com/v1")
        for bad in ("file:///c:/x", "http://a@127.0.0.1", ""):
            with self.assertRaises(ValueError):
                ob.clean(bad)
        self.assertEqual(ob.clean("127.0.0.1:1234/v1"), "http://127.0.0.1:1234")
        with self.assertRaises(ValueError):
            ob.put(self.base, {"on": True})

    def test_no_web_page_gets_through(self):
        port = ob.relay(self.base).port
        for more in ({"Host": "evil.example"}, {"Sec-Fetch-Site": "cross-site"}):
            with self.assertRaises(urllib.error.HTTPError) as got:
                urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}/props", headers=more), timeout=5)
            self.assertEqual(got.exception.code, 403)

    def test_the_page(self):
        with mock.patch("web.api_control.autoload"), mock.patch("web.api_chat.ensure_proxy", return_value=8137), mock.patch.object(shared_model, "_last", {"his": 0, "wants": 0, "on": False}):
            d = api_backend.post(self.app, {"body": {"address": self.at, "key": "secret", "on": True}})
            self.assertEqual((d["on"], d["mine"], d["model"]), (True, "http://127.0.0.1:8137/v1", "maker/Big-1"))
            self.assertFalse(api_backend.post(self.app, {"body": {"on": False}})["on"])


class Letters(unittest.TestCase):
    def test_by_program_and_by_word(self):
        with tempfile.TemporaryDirectory() as tmp:
            base, d = Path(tmp), Fake()
            d.program = lambda i: r"C:\x\putty.exe"
            filled = []
            d.act = lambda w, c, text: filled.append(text) or True
            access = NS(base=base, opt=lambda k: {"typist.speed": 30, "typist.style": "even", "typist.enter": "shift"}.get(k), project=None)
            with mock.patch.object(hands.his_hands, "of", lambda *a: None):
                h = hands.Hands(d, "q", sleep=lambda s: None, way="any", access=access)
                h.do({"op": "type", "window": "notes", "on": "name", "text": "ab"})
                self.assertEqual(filled, ["ab"])                             # through Windows, at once
                self.assertIn("letter by letter", h.do({"op": "type", "window": "notes", "on": "name", "text": "ab", "letters": True}))
                program_rules.put_letters(base, r"C:\x\PuTTY.exe", True)
                with mock.patch.object(clipboard, "paste", lambda: "from clip"):
                    said = h.do({"op": "type", "window": "notes", "on": "name", "clipboard": True})
                self.assertIn("letter by letter from the clipboard", said)
                self.assertEqual("".join(x for x in d.log if isinstance(x, str)), "abfrom clip")
                self.assertNotIn("from clip", said)
                d.log.clear()
                h.do({"op": "type", "window": "notes", "text": "a\nb", "speed": 9, "style": "human"})
                self.assertEqual(d.log, ["a", (16, True), (13, True), (13, False), (16, False), "b"])
                h.do({"op": "type", "window": "notes", "text": "\n", "new_line": "space"})
                self.assertEqual(d.log[-1], " ")
                rests = []
                h.sleep = rests.append
                h.do({"op": "type", "window": "notes", "text": "abcdefgh", "style": "100 - 300"})
                self.assertTrue(all(.1 <= r <= .3 for r in rests[-9:-1]), rests)
                h.sleep = lambda s: None
                with self.assertRaises(ValueError):
                    h.do({"op": "type", "window": "notes", "text": "x", "style": "funny"})
                program_rules.put_letters(base, "putty", False)
                self.assertEqual(program_rules.letters(base), [])
