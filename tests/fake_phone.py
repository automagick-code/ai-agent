"""Pretend servers for tests/test_phone_*.py: Telegram's bot service, a mailbox (IMAP) and a server for sending (SMTP), all on this PC. And a Symphony with a pretend model behind them."""
import json
import os
import re
import socketserver
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from core import appdb, home, secret_box
from core.app import App
from core.reach import kept, line, live, outbox, telegram_api, way_telegram
from tests.fake_chat import Model
from web import api, api_phone   # noqa: F401  (api first: it joins the others)

TOKEN = "12345678:AAtoken_token_token_token"
ME, OTHER = 777, 666


class Telegram(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def say(self, code, body):
        raw = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        self.say(200, self.server.files[self.path.rsplit("/", 1)[-1]])

    def do_POST(self):
        s, raw = self.server, self.rfile.read(int(self.headers["Content-Length"]))
        token, name = re.match(r"/bot([^/]+)/(\w+)", self.path).groups()
        if token != TOKEN:
            return self.say(401, {"ok": False, "description": "Unauthorized"})
        if s.trouble:
            code, more = s.trouble.pop(0)
            return self.say(code, {"ok": False, "description": f"error {code}", **more})
        if name in ("sendDocument", "sendPhoto"):
            s.sent.append((name, raw))
            return self.say(200, {"ok": True, "result": {}})
        d = json.loads(raw)
        if name == "getUpdates":
            s.polls.append(d)
            end = time.monotonic() + .1
            while time.monotonic() < end and not any(u["update_id"] >= (d.get("offset") or 0) for u in s.updates):
                time.sleep(.01)
            return self.say(200, {"ok": True, "result": [u for u in s.updates if u["update_id"] >= (d.get("offset") or 0)]})
        if name == "getMe":
            return self.say(200, {"ok": True, "result": {"username": "ann_agent_bot"}})
        if name == "getFile":
            return self.say(200, {"ok": True, "result": {"file_path": f"docs/{d['file_id']}"}})
        s.sent.append((name, d))
        self.say(200, {"ok": True, "result": {}})


class Lines(socketserver.StreamRequestHandler):
    def out(self, text):
        self.wfile.write(text if isinstance(text, bytes) else text.encode() + b"\r\n")


class Imap(Lines):
    """Only what the app asks for."""

    def handle(self):
        s = self.server
        self.out("* OK ready")
        while raw := self.rfile.readline():
            tag, word, *rest = raw.decode().split(None, 2)
            word, rest = word.upper(), rest[0].strip() if rest else ""
            s.log.append(f"{word} {rest}")
            if word == "CAPABILITY":
                self.out("* CAPABILITY IMAP4rev1")
            elif word == "LOGIN" and s.password not in rest:
                self.out(f"{tag} NO wrong")
                continue
            elif word == "SELECT":
                self.out(f"* {len(s.mails)} EXISTS\r\n* OK [UIDVALIDITY 5] ok")
            elif word == "UID" and rest.upper().startswith("SEARCH"):
                low = re.search(r"UID (\d+):", rest)
                hits = [n for n in range(1, len(s.mails) + 1) if not low or n >= int(low[1])] or ([len(s.mails)] if s.mails and low else [])      # like a real one: "9:*" always gives the last
                self.out("* SEARCH " + " ".join(map(str, hits)))
            elif word == "UID":
                n, what = re.match(r"FETCH (\d+) (.*)", rest, re.I).groups()
                mail = s.mails[int(n) - 1]
                if "RFC822.SIZE" in what:
                    self.out(f"* {n} FETCH (UID {n} RFC822.SIZE {len(mail)})")
                else:
                    part = mail.split(b"\r\n\r\n", 1)[0] + b"\r\n\r\n" if "HEADER" in what else mail
                    self.out(f"* {n} FETCH (UID {n} BODY[] {{{len(part)}}}".encode() + b"\r\n" + part + b")\r\n")
            elif word == "LOGOUT":
                self.out("* BYE")
            self.out(f"{tag} OK done")
            if word == "LOGOUT":
                return


class Smtp(Lines):
    def handle(self):
        self.out("220 ready")
        while raw := self.rfile.readline():
            word = raw.decode().split()[0].upper() if raw.strip() else ""
            if word == "DATA":
                self.out("354 go")
                body = b""
                while (row := self.rfile.readline()) != b".\r\n":
                    body += row[1:] if row.startswith(b"..") else row
                self.server.sent.append(body)
            if word == "QUIT":
                return self.out("221 bye")
            self.out("250 ok")


def serve(test, server):
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    test.addCleanup(server.server_close)
    test.addCleanup(server.shutdown)
    return server


class Phone(unittest.TestCase):
    """The app with a pretend model; what is in the script is what the model says."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.top = Path(tmp.name).resolve()
        self.base, self.root = self.top / "app", self.top / "work"
        for p in (self.base / "config", self.root):
            p.mkdir(parents=True)
        self.model = serve(self, ThreadingHTTPServer(("127.0.0.1", 0), Model))
        self.model.script, self.model.seen, self.model.sides = [], [], []
        self.app = App(self.base)
        self.status = {"state": "ready", "port": self.model.server_port, "ctx": 32000, "label": "Fake"}
        self.app.server = SimpleNamespace(status=lambda: self.status, log_path=self.top / "none.log")
        self.app.proxy = SimpleNamespace(server_address=("127.0.0.1", self.model.server_port))
        self.set(**{"learn.on": False, "plan.where": "test", "plan.chat_folder": False})
        self.app.settings.update(folders=[str(self.root)], check_edits=False)
        for p in (mock.patch.object(home, "work", lambda base, trial=False: self.root), mock.patch.object(secret_box, "_crypt", lambda d, lock: bytes(b ^ 90 for b in d)),
                  mock.patch.dict(os.environ, {"LOCAL_AGENT_QUIET": "1"}), mock.patch.object(way_telegram.Way, "WAIT", 0), mock.patch.object(line.Line, "opt", self.fast)):
            self.enterContext(p)
        appdb.open_db(self.base)
        kept.config(self.base).update(note=True)      # who else writes is noted only where he wants it
        outbox._sent.clear()
        self.desk = api_phone.of(self.app)
        self.addCleanup(self.away)

    def fast(self):
        return kept.opt(self.base)

    def away(self):
        lines = list(self.desk.lines.values())
        for x in lines:
            x.close()
        self.desk.lines.clear()
        live.update(on=False, work=0, until=0)
        for x in lines:
            for t in x.threads:
                if t.is_alive():
                    t.join(5)

    def set(self, **values):
        self.app.settings.change(lambda now: {"agent": {**(now.get("agent") or {}), **values}})

    def post(self, **body):
        return api_phone.post(self.app, {"body": body})

    def until(self, what, seconds=15):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if got := what():
                return got
            time.sleep(.02)
        self.fail(f"it did not come; state: {[x.state for x in self.desk.lines.values()]}")

    def view(self, id_):
        return next(w for w in api_phone.get(self.app, {})["ways"] if w["id"] == id_)

    def heard(self):
        """What the model got as his newest message, each time it was asked."""
        return [next(m["content"] for m in reversed(d["messages"]) if m["role"] == "user") for d in self.model.seen]


class OnTelegram(Phone):
    def setUp(self):
        super().setUp()
        self.tg = serve(self, ThreadingHTTPServer(("127.0.0.1", 0), Telegram))
        self.tg.updates, self.tg.sent, self.tg.files, self.tg.trouble, self.tg.polls = [], [], {}, [], []
        self.enterContext(mock.patch.object(telegram_api, "SERVER", f"http://127.0.0.1:{self.tg.server_port}"))
        self.addCleanup(self.away)                    # before the address is the real one again

    def write(self, text="", who=ME, at=None, **more):
        m = {"message_id": len(self.tg.updates) + 1, "from": {"id": who, "first_name": "Ann"}, "chat": {"id": who, "type": "private"}, "date": int(at or time.time()), **({"text": text} if text else {}), **more}
        self.tg.updates.append({"update_id": 100 + len(self.tg.updates), "message": m})

    def press(self, data, who=ME):
        self.tg.updates.append({"update_id": 100 + len(self.tg.updates), "callback_query": {"id": "1", "from": {"id": who}, "data": data, "message": {"message_id": 1, "chat": {"id": who, "type": "private"}}}})

    def texts(self):
        return [d["text"] for name, d in self.tg.sent if name == "sendMessage"]

    def came(self, part):
        return self.until(lambda: next((t for t in self.texts() if part in t), None))

    def buttons(self):
        return self.until(lambda: next((d["reply_markup"]["inline_keyboard"][0] for name, d in reversed(self.tg.sent) if name == "sendMessage" and d.get("reply_markup")), None))

    def begin(self, pair=True):
        self.post(way="telegram", set={"token": TOKEN})
        self.post(way="telegram", on=True)
        if pair:
            self.write(self.code())
            self.came("Hello.")

    def code(self):
        return next(w for w in self.post(way="telegram", pair=True)["ways"] if w["id"] == "telegram")["code"]


