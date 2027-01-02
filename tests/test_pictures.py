"""Pictures he puts into the chat: core/pictures.py, core/picture_send.py, web/api_pictures.py."""
import base64
import json
import struct
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from core import (agent_loop, asked, context_budget, guard, hands, lastsent, picture_send, pictures, planner, record, stack, steer, storage, transcript)
from core.app import App
from core.policy import NotRun
from tests.helpers import FAKE_PREFIX
from web import api, api_control
from web.server import make_server


def png(w=40, h=30, shade=200):
    part = lambda kind, data: struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0)) + part(b"IDAT", zlib.compress((b"\0" + bytes([shade]) * w) * h)) + part(b"IEND", b"")


JPEG = b"\xff\xd8\xff\xe0\x00\x10JFIF\0\x01\x01\0\0\x01\0\x01\0\0" + b"\xff\xc0\x00\x0b\x08\x00\x1e\x00\x28\x01\x01\x11\0" + b"\xff\xd9"
GIF = b"GIF89a" + struct.pack("<HH", 40, 30) + b"\0" * 10 + b";"
WEBP = b"RIFF" + struct.pack("<I", 22) + b"WEBPVP8X" + struct.pack("<I", 10) + b"\0" * 4 + (39).to_bytes(3, "little") + (29).to_bytes(3, "little")
line = lambda p: f"[picture {p['n']}: {p['name']} {p['w']}x{p['h']}]"


class Seer(BaseHTTPRequestHandler):
    """A pretend llama-server: says whether it sees, keeps what it was sent, can refuse pictures."""
    can, refuse, got, answer = True, False, [], "done"

    def log_message(self, *a):
        pass

    def _say(self, status, body, kind="application/json"):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self._say(200, json.dumps({"modalities": {"vision": Seer.can}, "default_generation_settings": {"n_ctx": 32000}}).encode())

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        Seer.got.append(body)
        if Seer.refuse and "data:image" in json.dumps(body):
            return self._say(400, b'{"error":"Failed to load image or audio file"}')
        if not body.get("stream"):
            return self._say(200, json.dumps({"choices": [{"message": {"content": json.dumps({"answer": "a red button", "x": 1, "y": 1})}}]}).encode())
        self._say(200, b"data: " + json.dumps({"choices": [{"delta": {"content": Seer.answer}, "finish_reason": "stop"}]}).encode() + b"\n\ndata: [DONE]\n\n", "text/event-stream")


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name) / "base"
        (self.base / "config").mkdir(parents=True)
        Seer.can, Seer.refuse, Seer.got = True, False, []
        picture_send._refused.clear()
        srv = ThreadingHTTPServer(("127.0.0.1", 0), Seer)
        self.port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)

    def keep(self, chat="17", **kw):
        return pictures.keep(self.base, chat, png(**kw))

    def eyes(self, ctx=32000):
        return picture_send.Eyes(self.base, "17", self.port, ctx)


class Files(Base):
    def test_what_is_a_picture(self):
        self.assertEqual([pictures.look(x) for x in (png(), JPEG, GIF, WEBP)], [("png", 40, 30), ("jpg", 40, 30), ("gif", 40, 30), ("webp", 40, 30)])
        for bad in (b"", b"<svg xmlns='http://www.w3.org/2000/svg'><script/></svg>", b"<html>", png()[:-20], JPEG[:-2], b"MZ" + png(), png(w=30000), GIF[:9]):
            with self.assertRaises(ValueError):
                pictures.look(bad)

    def test_kept_numbered_and_gone_with_the_chat(self):
        a, b = self.keep(), self.keep()
        self.assertEqual((a["n"], b["n"], a["w"], a["h"]), (1, 2, 40, 30))
        self.assertEqual(self.keep(chat="18")["n"], 1)
        self.assertTrue(pictures.path(self.base, "17", b["name"]).is_file())
        pictures.drop(self.base, "17", b["name"])
        with self.assertRaises(ValueError):
            pictures.path(self.base, "17", b["name"])
        (self.base / "config" / "chats.json").write_text(json.dumps([{"id": "17", "title": "x", "messages": [{"role": "user", "content": "", "pics": [a]}]}]))
        self.assertGreater(storage.view(self.base, self.base)["chats"][0]["pictures"], 50)
        storage.drop_chats(self.base, ["17"])
        self.assertFalse(pictures.folder(self.base, "17").exists())
        self.assertTrue(pictures.folder(self.base, "18").exists())

    def test_no_way_out_of_the_folder(self):
        self.keep()
        secret = self.base / "config" / "settings.json"
        secret.write_text("{}")
        for name in ("../../settings.json", "..\\..\\settings.json", "settings.json", "1-ab12cd34.svg", "/etc/passwd", "1-ab12cd34.png\0", ""):
            with self.assertRaises(ValueError):
                pictures.path(self.base, "17", name)
        for chat in ("..", "../17", "", "17/..", "a b", "x" * 80):
            with self.assertRaises(ValueError):
                pictures.folder(self.base, chat)
        with self.assertRaises(ValueError):
            pictures.drop(self.base, "")              # never the folder of all chats


class Whole(Base):
    """A large picture: the model sees a small one and looks at pieces in full size (core/picture_whole.py)."""

    def test_the_pieces(self):
        from core import picture_whole as pw
        got = pictures.keep(self.base, "c1", png())
        name = got["name"]
        self.assertEqual(pw.grid(self.base, "c1", name), {})
        for part in ("whole", "1", "2"):
            pw.keep(self.base, "c1", name, part, png(shade=10))
        self.assertEqual(pw.grid(self.base, "c1", name), {})      # not all of it has come yet
        self.assertRaises(ValueError, pw.ready, self.base, "c1", name, 3840, 2160, 3, 1)
        pw.ready(self.base, "c1", name, 3840, 1080, 2, 1)
        for bad in ("0", "25", "../x", "whole.png"):
            self.assertRaises(ValueError, pw.keep, self.base, "c1", name, bad, png())
        self.assertEqual(pictures.keep(self.base, "c1", png())["n"], 2)      # they count as no pictures of their own
        from core import hands
        seen = []
        access = SimpleNamespace(base=self.base, chat_id="c1")
        with mock.patch.object(hands, "look_at", lambda data, q, kind, what: seen.append((data, what)) or {"answer": "a menu"}), mock.patch.object(hands, "port_of", [0]):
            said = picture_send.again(access, {"number": 1, "question": "x"})
            self.assertIn("3840x1080", said)
            said = picture_send.again(access, {"number": 1, "question": "x", "piece": 2})
            self.assertTrue(said.startswith("Picture 1, piece 2: a menu"))
            self.assertEqual((seen[1][0], "piece 2" in seen[1][1]), (png(shade=10), True))
            self.assertRaisesRegex(ValueError, "1 to 2", picture_send.again, access, {"number": 1, "question": "x", "piece": 3})
            self.assertRaisesRegex(ValueError, "no pieces", picture_send.again, access, {"number": 2, "question": "x", "piece": 1})
        eyes = picture_send.Eyes(self.base, "c1", 1)
        line = f"look\n\n[picture 1: {name} 40x30]"
        with mock.patch.object(picture_send, "sees", lambda port: True):
            first, again = (json.dumps(eyes.fill([{"role": "user", "content": line}])) for _ in range(2))
        self.assertIn("piece 1 to 2", first)
        self.assertEqual(first, again)
        pictures.drop(self.base, "c1", name)
        self.assertFalse((pictures.folder(self.base, "c1") / "full" / name).exists())


class Words(Base):
    def test_the_line_is_no_word_of_his(self):
        p = self.keep()
        said = f"delete temp.txt\n\n{line(p)}\n__NOTE__ [app note] x"
        guard.heard("17", [{"role": "user", "content": said}, {"role": "user", "content": line(p)}])
        self.assertEqual(guard._said["17"], ["delete temp.txt"])
        guard.adds("17", line(p))
        self.assertEqual(guard._said["17"], ["delete temp.txt"])
        self.assertNotIn("picture", asked.by_him([{"role": "user", "content": said}])[0])
        self.assertEqual(asked.on_the_way([{"role": "user", "content": f"{steer.PREFIX}make a tool\n\n{line(p)}"}]), ["make a tool"])

    def test_several_pictures_are_no_plan(self):
        wish = "What is wrong in these pictures? " + "\n".join(line(self.keep()) for _ in range(12))
        self.assertFalse(planner.wanted(wish))
        self.assertIn("no step to open it", pictures.for_planner(wish))
        self.assertNotIn(".png", pictures.for_planner(wish))

    def test_counted_once(self):
        p = {"n": 1, "name": "1-ab12cd34.png", "w": 1600, "h": 900}
        plain, one = [{"role": "user", "content": "x" * 60}], [{"role": "user", "content": line(p)}]
        self.assertGreater(record.size(one) - record.size(plain), 1300)
        self.assertLess(record.size(one * 3), 2 * 1500)
        self.assertGreater(context_budget.estimate(one), 1300)

    def test_a_long_turn_is_not_cut_because_of_its_picture(self):
        p = {"n": 1, "name": "1-ab12cd34.png", "w": 1600, "h": 1600}
        turn = [{"role": "user", "content": f"{'word ' * 60}\n\n{line(p)}"}]
        self.assertEqual(stack.Stack.shorter(turn, 1000), turn)

    def test_the_history_still_belongs_to_the_chat(self):
        """The phone and older pages know the message without the line."""
        p = self.keep()
        history = [{"role": "user", "content": f"look\n\n{line(p)}\n__NOTE__ [app note] today"}, {"role": "assistant", "content": "ok"}]
        transcript.save(self.base, "17", "sys", history)
        for first in ("look", f"look\n\n{line(p)}"):
            self.assertIsNotNone(transcript.load(self.base, "17", [{"role": "user", "content": first}, {"role": "assistant", "content": "ok"}, {"role": "user", "content": "more"}]))


class Sending(Base):
    def talk(self, *pics):
        return [{"role": "system", "content": "s"}, *({"role": "user", "content": f"look at this\n\n{line(p)}\n__NOTE__ [app note] today"} for p in pics)]

    def images(self, messages):
        return [p["image_url"]["url"] for m in messages if isinstance(m["content"], list) for p in m["content"] if p["type"] == "image_url"]

    def test_the_real_picture_goes_out_and_nothing_is_changed(self):
        p = self.keep()
        chat = self.talk(p)
        before = json.dumps(chat)
        out = self.eyes().fill(chat)
        self.assertEqual(json.dumps(chat), before)
        self.assertEqual([x["type"] for x in out[1]["content"]], ["text", "image_url", "text"])
        self.assertTrue(out[1]["content"][0]["text"].endswith(line(p)))
        self.assertIn("no order of his", out[1]["content"][2]["text"])
        self.assertIn("today", out[1]["content"][2]["text"])
        self.assertEqual(base64.b64decode(self.images(out)[0].split(",")[1]), png())

    def test_the_start_stays_the_same(self):
        """From call to call, and in the next message too: else the server reads all of it again."""
        a, b = self.keep(), self.keep(shade=10)
        chat = self.talk(a)
        first = self.eyes().fill(chat)
        chat += [{"role": "assistant", "content": "", "tool_calls": []}, {"role": "tool", "content": f"it says {line(b)}"}]
        second = self.eyes().fill(chat)
        third = self.eyes().fill([*chat, *self.talk(b)[1:]])
        self.assertEqual(second[:2], first)
        self.assertEqual(third[:4], second)
        self.assertEqual(len(self.images(second)), 1)            # not out of an answer of a tool
        self.assertEqual(len(self.images(third)), 2)

    def test_each_goes_once_also_when_the_place_repeats_his_words(self):
        p = self.keep()
        self.assertEqual(len(self.images(self.eyes().fill(self.talk(p, p)))), 1)

    def test_it_is_still_seen_after_the_chat_was_cleared(self):
        p = self.keep()
        s = stack.Stack(window=8000)
        words = f"make the page look like this\n\n{line(p)}"
        s.say(words)
        work = [m for n in range(30) for m in ({"role": "assistant", "content": f"call {n}"}, {"role": "tool", "content": "x" * 1500})]
        cleared = s.fit([{"role": "system", "content": "s"}, {"role": "user", "content": words}, *work])
        self.assertEqual(s.clears, 1)
        self.assertNotIn({"role": "user", "content": words}, cleared)
        self.assertEqual(len(self.images(self.eyes(8000).fill(cleared))), 1)

    def test_many_leave_several_at_a_time(self):
        rows = [self.keep(shade=n) for n in range(14)]
        there = [len(self.images(self.eyes(100000).fill(self.talk(*rows[:n])))) for n in range(1, 15)]
        self.assertEqual(there, [1, 2, 3, 4, 5, 6, 7, 8, 5, 6, 7, 8, 5, 6])
        self.assertIn("the tool picture", json.dumps(self.eyes(100000).fill(self.talk(*rows))))
        self.assertEqual(len(self.images(self.eyes(4000).fill(self.talk(*rows)))), 1)

    def test_those_he_put_in_just_now_always_go(self):
        old, new = self.keep(), [self.keep(shade=n) for n in range(5)]
        out = self.eyes(8000).fill([*self.talk(old), {"role": "user", "content": "\n".join(map(line, new))}])
        self.assertEqual([len(self.images([m])) for m in out], [0, 0, 5])

    def test_it_can_not_see(self):
        Seer.can = False
        out = self.eyes().fill(self.talk(self.keep()))
        self.assertIsInstance(out[1]["content"], str)
        self.assertIn("never guess", out[1]["content"])

    def test_no_answer_does_not_make_it_blind(self):
        eyes, chat = self.eyes(), self.talk(self.keep())
        first = eyes.fill(chat)
        with mock.patch.object(picture_send, "sees", lambda port: None):
            self.assertEqual(eyes.fill(chat), first)

    def test_a_picture_that_is_gone(self):
        p = self.keep()
        pictures.drop(self.base, "17")
        self.assertIn("not there any more", self.eyes().fill(self.talk(p))[1]["content"])

    def test_without_pictures_nobody_is_asked(self):
        with mock.patch.object(picture_send, "sees", side_effect=AssertionError):
            chat = [{"role": "user", "content": "hi"}]
            self.assertIs(self.eyes().fill(chat), chat)

    def test_in_the_loop_and_not_in_what_is_kept(self):
        chat = self.talk(self.keep())
        spec = [{"type": "function", "function": {"name": "x", "parameters": {}}}]
        events = list(agent_loop.run(self.port, chat, spec, lambda n, a: "", eyes=self.eyes()))
        self.assertIn("done", "".join(e.get("text", "") for e in events if e["type"] == "content"))
        self.assertEqual(len(self.images(Seer.got[0]["messages"])), 1)
        self.assertNotIn("base64", json.dumps(chat) + lastsent.text())

    def test_the_server_refuses_it_and_the_chat_goes_on(self):
        Seer.refuse = True
        chat = self.talk(self.keep())
        events = list(agent_loop.run(self.port, chat, [], lambda n, a: "", eyes=self.eyes()))
        self.assertIn("done", "".join(e.get("text", "") for e in events))
        self.assertEqual(len(Seer.got), 2)
        list(agent_loop.run(self.port, chat, [], lambda n, a: "", eyes=self.eyes()))
        self.assertEqual(len(Seer.got), 3)                       # not tried again with the next message
        self.assertIn("could not take this picture in", json.dumps(Seer.got[-1]))

    def test_the_page_API_keeps_no_megabytes(self):
        from core import reqlog
        out = self.eyes().fill(self.talk(self.keep()))
        text = reqlog._sent(json.dumps({"messages": out}).encode())
        self.assertIn("look at this", text)
        self.assertNotIn("base64", text)

    def test_the_tool(self):
        self.keep()
        access = SimpleNamespace(base=self.base, chat_id="17")
        with mock.patch.object(hands, "port_of", [self.port]):
            self.assertIn("a red button", picture_send.again(access, {"number": 1, "question": "which color?"}))
            self.assertIn("data:image/png", json.dumps(Seer.got[-1]))
            for bad in ({"number": 9}, {}, {"number": "x"}):
                with self.assertRaises(ValueError):
                    picture_send.again(access, bad)
            Seer.can = False
            with self.assertRaises(NotRun):
                picture_send.again(access, {"number": 1})


class Web(Base):
    def setUp(self):
        super().setUp()
        self.app = App(self.base, launcher=lambda: (FAKE_PREFIX, None))
        self.addCleanup(self.app.server.stop)
        self.srv = make_server(self.app)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)

    def call(self, path, body=None, token=True):
        at = f"http://127.0.0.1:{self.srv.server_address[1]}{path}"
        req = urllib.request.Request(at, data=None if body is None else json.dumps(body).encode(), headers={"X-Token": self.app.token} if token else {})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, r.headers, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.headers, e.read()

    def put(self, data, chat="17"):
        return self.call("/api/pictures", {"chat": chat, "data": base64.b64encode(data).decode()})

    def test_put_in_shown_taken_out(self):
        status, _, body = self.put(png())
        p = json.loads(body)
        self.assertEqual(status, 200)
        at = f"/api/picture?chat=17&name={p['name']}"
        status, headers, body = self.call(at)
        self.assertEqual((status, headers["Content-Type"], headers["X-Content-Type-Options"], body), (200, "image/png", "nosniff", png()))
        self.assertEqual(self.call(at, token=False)[0], 401)
        self.assertEqual(self.call("/api/picture?chat=17&name=../../settings.json")[0], 400)
        self.assertEqual(self.call("/api/picture?chat=..&name=" + p["name"])[0], 400)
        self.assertEqual(self.call("/api/pictures", {"chat": "17", "drop": p["name"]})[0], 200)
        self.assertEqual(self.call(at)[0], 400)

    def test_only_pictures(self):
        self.assertEqual(self.put(b"<svg xmlns='http://www.w3.org/2000/svg'/>")[0], 400)
        self.assertEqual(self.call("/api/pictures", {"chat": "17", "data": "%%%"})[0], 400)
        self.assertEqual(self.put(png(), chat="../x")[0], 400)
        self.assertEqual(self.put(png() + b"\0" * 3_000_000 + b"IEND")[0], 200)      # more than the 2 MB of other requests

    def test_switched_off(self):
        self.app.settings.update(agent={"app.pictures": False})
        self.assertFalse(json.loads(self.call("/api/pictures")[2])["on"])
        self.assertEqual(self.put(png())[0], 400)

    def test_can_the_loaded_model_see(self):
        self.assertIsNone(json.loads(self.call("/api/pictures")[2])["sees"])
        with mock.patch.object(self.app.server, "status", lambda: {"state": "ready", "port": self.port, "label": "x"}):
            self.assertTrue(json.loads(self.call("/api/pictures")[2])["sees"])
            Seer.can = False
            self.assertFalse(json.loads(self.call("/api/pictures")[2])["sees"])

    def test_a_whole_reply(self):
        """Only a picture, no word; then one more message. As the page sends it."""
        p = json.loads(self.put(png())[2])
        with mock.patch.object(self.app.server, "status", lambda: {"state": "ready", "port": self.port, "ctx": 32000}), mock.patch("web.api_chat.ensure_proxy", lambda app: self.port):
            talk = [{"role": "user", "content": line(p)}]
            list(api.chat(self.app, {"body": {"messages": talk, "chat": "17"}}).events)
            talk += [{"role": "assistant", "content": "done"}, {"role": "user", "content": "and the color?"}]
            list(api.chat(self.app, {"body": {"messages": talk, "chat": "17"}}).events)
        first, second = [x["messages"] for x in Seer.got if x.get("tools")][0], [x["messages"] for x in Seer.got if x.get("tools")][-1]
        self.assertEqual(json.dumps(first).count("data:image"), 1)
        self.assertEqual(second[:len(first)], first)             # the server's saved prompt holds into the next message
        kept = "".join(f.read_text(errors="replace") for f in (self.base / "config").rglob("*.json"))
        self.assertIn(p["name"], kept)
        self.assertNotIn("base64,", kept)

    def test_while_it_works(self):
        p, box = self.keep(), steer.open_for("17")
        self.addCleanup(steer.close, "17", box)
        guard._said["17"] = []
        self.assertTrue(api_control.note(self.app, {"body": {"chat": "17", "text": line(p)}})["ok"])
        self.assertEqual(guard._said["17"], [])
        self.assertTrue(api_control.note(self.app, {"body": {"chat": "17", "text": f"{'x' * 30000}\n\n{line(p)}"}})["ok"])
        sent = self.eyes().fill(box.take())
        self.assertIn("image_url", json.dumps(sent[0]))
        self.assertIn(p["name"], json.dumps(sent[1]))


if __name__ == "__main__":
    unittest.main()
