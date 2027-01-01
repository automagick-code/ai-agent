"""HTTP layer: static files, host + token checks, JSON routes, streaming.

Security: only answers requests addressed to 127.0.0.1/localhost on our own port (blocks DNS
rebinding), and every /api call needs the per-run token that only our own page can read.
"""
from __future__ import annotations

import json
import logging
import mimetypes
import os
import secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from core import which_copy
from . import api, api_ext


def _version(base) -> bytes:
    return str(which_copy.version(base).get("version") or "").encode()

STATIC = Path(__file__).resolve().parent.parent / "static"
mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("text/css", ".css")
log = logging.getLogger("web")


class Handler(BaseHTTPRequestHandler):
    server_version = "LocalShell/1"

    def log_message(self, *args):
        pass

    @property
    def app(self):
        return self.server.app

    def _send(self, status: int, body: bytes, ctype: str, more: dict | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for name, value in (more or {}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, value: dict) -> None:
        self._send(status, json.dumps(value).encode("utf-8"), "application/json; charset=utf-8")

    def _host_ok(self) -> bool:
        port = self.server.server_address[1]
        return (self.headers.get("Host") or "").lower() in (f"127.0.0.1:{port}", f"localhost:{port}")

    def _authorized(self, query: dict) -> bool:
        token = self.headers.get("X-Token") or (query.get("t") or [""])[0]  # query form is for sendBeacon
        return secrets.compare_digest(token.encode("utf-8"), self.app.token.encode("utf-8"))

    def _read_text(self, most: int) -> str:
        length = int(self.headers.get("Content-Length") or 0)
        if length > most:
            raise ValueError("Request is too large.")
        try:
            return self.rfile.read(length).decode("utf-8") if length > 0 else ""
        except UnicodeDecodeError:
            raise ValueError("Invalid JSON request.") from None

    def _read_json(self, most: int = 2_000_000) -> dict:
        text = self._read_text(most)
        if not text:
            return {}
        try:
            value = json.loads(text)
        except ValueError:
            raise ValueError("Invalid JSON request.") from None
        if not isinstance(value, dict):
            raise ValueError("Expected a JSON object.")
        return value

    def _static(self, relative: str) -> None:
        root = STATIC.resolve()
        path = (root / relative).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            return self._json(404, {"error": "Not found."})
        ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        self._send(200, path.read_bytes(), ctype + ("; charset=utf-8" if ctype.startswith("text/") or "javascript" in ctype else ""))

    def _index(self) -> None:
        page = (STATIC / "index.html").read_bytes().replace(b"__TOKEN__", self.app.token.encode()).replace(b"__VERSION__", _version(self.app.base)).replace(b"__NAME__", which_copy.title(self.app.base).encode()).replace(b"__KIND__", b"workshop" if which_copy.workshop(self.app.base) else b"yours")
        self._send(200, page, "text/html; charset=utf-8")

    def _stream(self, stream: api.Stream) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache, no-transform")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True
        try:
            for event in stream.events:
                self.app.presence.ping()         # never shut down in the middle of a reply
                self.wfile.write(b"data: " + json.dumps(event).encode("utf-8") + b"\n\n")
                self.wfile.flush()
        except ValueError as exc:  # model-side failure: tell the page
            try:
                self.wfile.write(b"data: " + json.dumps({"type": "error", "message": str(exc)}).encode() + b"\n\n")
            except OSError:
                pass
        except OSError:
            pass  # the page went away; closing the generator also closes the model request
        finally:
            stream.events.close()

    def _ext(self, method: str, path: str) -> None:
        try:
            text = self._read_text(4_000_000) if method == "POST" else ""
            got = api_ext.answer(self.app, path, self.headers, text) if method == "POST" else None
            if got is None:
                return self._json(403, {"error": "Not allowed."})
            self._send(200, got[0].encode("utf-8"), "application/json; charset=utf-8", {"X-App-Sign": got[1]})
        except ValueError as exc:
            self._json(400, {"error": str(exc)})
        except OSError:                                    # his browser was closed while it waited
            self.close_connection = True

    def _handle(self, method: str) -> None:
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query)
        if not self._host_ok():
            return self._json(403, {"error": "Unexpected host."})
        path = parsed.path
        if method == "GET" and path in ("/", "/workshop"):
            return self._index()
        if method == "GET" and path.startswith("/static/"):
            return self._static(path[len("/static/"):])
        if path.startswith("/ext/"):                       # the extension in his browser, with a key of its own
            return self._ext(method, path)
        if method == "GET" and path == "/favicon.ico":
            self.send_response(204)
            return self.end_headers()
        route = api.ROUTES.get((method, path))
        if route is None:
            return self._json(404, {"error": "Not found."})
        if not self._authorized(query):
            return self._json(401, {"error": "Missing or wrong token. Reload the page."})
        try:
            body = self._read_json(30_000_000 if path in ("/api/pictures", "/api/voice", "/api/voice/race", "/api/chats", "/api/chats/old") else 2_000_000) if method == "POST" else {}
            result = route(self.app, {"query": {k: v[0] for k, v in query.items()}, "body": body})
        except api.ApiError as exc:
            return self._json(exc.status, {"error": str(exc)})
        except (ValueError, TypeError, OSError) as exc:
            return self._json(400, {"error": str(exc)})
        except Exception as exc:  # never kill the connection thread silently
            log.exception("route failed: %s %s", method, path)
            return self._json(500, {"error": f"Internal error: {exc}"})
        if isinstance(result, api.Stream):
            return self._stream(result)
        if isinstance(result, api.File):
            return self._send(200, result.body, result.kind, {"X-Content-Type-Options": "nosniff", "Content-Security-Policy": "default-src 'none'"})
        self._json(200, result)

    def do_GET(self) -> None:
        self._handle("GET")

    def do_POST(self) -> None:
        self._handle("POST")


class Server(ThreadingHTTPServer):
    allow_reuse_address = (os.name != "nt")
    request_queue_size = 64      # the default of 5 can refuse bursts of requests on Windows


def make_server(app, host: str = "127.0.0.1", port: int = 0) -> ThreadingHTTPServer:
    srv = Server((host, port), Handler)
    srv.daemon_threads = True
    srv.app = app
    api_ext.ready(app, srv.server_address[1])
    return srv
