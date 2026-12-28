"""The small server of the phone page: its own door on 127.0.0.1, its own short list of answers (page_calls.py). It knows nothing of the app's server, its calls or its key. What comes in passes: right name, not from the open internet, address not shut out, right origin, size, signature."""
from __future__ import annotations

import json
import logging
import os
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

from . import page_calls
from .page_sign import No

log = logging.getLogger("reach")
STATIC = Path(__file__).resolve().parents[2] / "static"
JS, PNG = "text/javascript; charset=utf-8", "image/png"
FILES = {"/": ("phone/index.html", "text/html; charset=utf-8"), **{f"/{n}.js": (f"phone/{n}.js", JS) for n in ("main", "api", "talk", "more")}, "/md.js": ("js/md.js", JS),
         "/phone.css": ("phone/phone.css", "text/css; charset=utf-8"), "/app.webmanifest": ("phone/app.webmanifest", "application/manifest+json"), "/icon-192.png": ("phone/icon-192.png", PNG), "/icon-512.png": ("phone/icon-512.png", PNG)}      # a list of names: nothing is looked for on the disk
HEADS = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "X-Frame-Options": "DENY", "Cross-Origin-Resource-Policy": "same-origin", "Cross-Origin-Opener-Policy": "same-origin",
         "Permissions-Policy": "geolocation=(), camera=(), microphone=()",
         "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' blob:; connect-src 'self'; manifest-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"}
AT_ONCE = 32                                          # calls at the same time; more are turned away


class Handler(BaseHTTPRequestHandler):
    server_version, sys_version, timeout = "page", "", 40      # who sends nothing for so long is cut off

    def log_message(self, *args):
        pass

    def _send(self, status: int, body: bytes, kind: str) -> None:
        self.send_response(status)
        for k, v in {"Content-Type": kind, "Content-Length": str(len(body)), **HEADS}.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, value: dict) -> None:
        self._send(status, json.dumps(value).encode("utf-8"), "application/json; charset=utf-8")

    def _who(self) -> str:
        """The device it comes from, as Tailscale names it."""
        said = str(self.headers.get("X-Forwarded-For") or "")
        return said if re.fullmatch(r"[0-9a-fA-F.:]{3,45}", said) else "a program on this PC"

    def _body(self, most: int) -> bytes:
        said = self.headers.get("Content-Length")
        if self.headers.get("Transfer-Encoding") or not re.fullmatch(r"\d{1,12}", said or ""):
            raise No(411, "How long is it?")
        if int(said) > most:
            raise No(413, f"Too big: at most {most / 1e6:.3g} MB.")
        body = self.rfile.read(int(said))
        if len(body) != int(said):
            raise No(400, "It did not arrive whole.")
        return body

    def _answer(self, method: str):
        srv, way, guard, who = self.server, self.server.way, self.server.way.guard, self._who()
        if way.closed.is_set():
            raise No(503, "Switched off.")
        if self.headers.get("Tailscale-Funnel-Request"):
            guard.keep.stranger(who, "came over the open internet (Tailscale Funnel)")
            raise No(403, "Not over the open internet.")
        if guard.shut(who):
            raise No(429, "Too many wrong tries. Wait a quarter of an hour.")
        hosts = self.headers.get_all("Host") or []
        if len(hosts) != 1 or hosts[0].lower() != srv.host:      # a web page somewhere that points its own name at this address
            guard.wrong(who, "called it by another name")
            raise No(403, "Not here.")
        parts = urlsplit(self.path)
        path = parts.path
        if method == "GET" and path in FILES and not parts.query:
            name, kind = FILES[path]
            return (STATIC / name).read_bytes(), kind
        origin, site = self.headers.get("Origin"), self.headers.get("Sec-Fetch-Site")
        if (origin != srv.origin if method == "POST" or origin else False) or site not in (None, "same-origin"):
            guard.wrong(who, "called from another web page")
            raise No(403, "Not from there.")
        if (method, path) == ("GET", "/hello"):
            return {"word": guard.word}
        if (method, path) == ("POST", "/pair"):
            return guard.pair(who, self._read(self._body(2000)), _phone(str(self.headers.get("User-Agent") or "")))
        call = page_calls.CALLS.get((method, path))
        if call is None:
            raise No(404, "Not found.")
        body = self._body(page_calls.most(way, path)) if method == "POST" else b""
        phone = guard.check(who, method, self.path, self.headers, body)
        got = call(way, dict(parse_qsl(parts.query)), body if path == "/picture" else self._read(body) if method == "POST" else {}, phone)
        return got if isinstance(got, dict) else (got, "application/octet-stream")

    @staticmethod
    def _read(body: bytes) -> dict:
        try:
            got = json.loads(body.decode("utf-8") or "{}")
        except ValueError:
            got = None
        if not isinstance(got, dict):
            raise No(400, "That can not be read.")
        return got

    def _handle(self, method: str) -> None:
        try:
            got = self._answer(method)
            self._send(200, *got) if isinstance(got, tuple) else self._json(200, got)
        except No as exc:
            self._fault(exc.status, {"error": str(exc), **exc.more})
        except ValueError as exc:
            self._fault(400, {"error": str(exc)[:300]})
        except OSError:                               # the phone went away
            self.close_connection = True
        except Exception:
            log.exception("the phone page")
            self._fault(500, {"error": "That did not work. The app's log on the PC says why."})

    def _fault(self, status: int, value: dict) -> None:
        try:
            self._json(status, value)
        except OSError:
            self.close_connection = True

    def do_GET(self) -> None:
        self._handle("GET")

    def do_POST(self) -> None:
        self._handle("POST")


class Server(ThreadingHTTPServer):
    allow_reuse_address = (os.name != "nt")           # on Windows that would let another program listen on the same address
    allow_reuse_port, daemon_threads, request_queue_size = False, True, 32

    def __init__(self, way, port: int, name: str) -> None:
        """name: what Tailscale calls this PC. The address is always 127.0.0.1; there is no way to set another."""
        super().__init__(("127.0.0.1", port), Handler)
        self.way, self.room, self.host = way, threading.BoundedSemaphore(AT_ONCE), f"{name}:{port}"
        self.origin = f"https://{self.host}"
        threading.Thread(target=self.serve_forever, kwargs={"poll_interval": .2}, daemon=True, name="phone-page").start()

    def process_request(self, request, address) -> None:
        if not self.room.acquire(blocking=False):
            return self.shutdown_request(request)
        super().process_request(request, address)

    def process_request_thread(self, request, address) -> None:
        try:
            super().process_request_thread(request, address)
        finally:
            self.room.release()

    def handle_error(self, request, address) -> None:
        """A phone that lost its net is no fault."""

    def close(self) -> None:
        self.shutdown()
        self.server_close()


def _phone(agent: str) -> str:
    return next((name for sign, name in (("iPhone", "iPhone"), ("iPad", "iPad"), ("Android", "Android phone"), ("Windows", "Windows PC"), ("Macintosh", "Mac"), ("Linux", "Linux PC")) if sign in agent), "Phone")
