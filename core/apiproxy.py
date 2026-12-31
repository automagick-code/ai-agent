"""Pass-through that gives the model ONE fixed address for other programs, and records requests
for the API page. Only programs on this computer may call it; web pages are refused.
"""
from __future__ import annotations

import http.client
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Callable

from . import asker, reqlog

PORT = 8137
DROP_REQUEST = {"host", "origin", "referer", "connection", "accept-encoding", "if-none-match",
                "if-modified-since", "content-length", asker.HEADER.lower()}
DROP_RESPONSE = {"connection", "keep-alive", "transfer-encoding", "content-length", "content-encoding",
                 "server", "date"}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args) -> None:
        pass

    def _own(self) -> bool:
        port = self.server.server_address[1]
        hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
        origin = self.headers.get("Origin")
        return (self.headers.get("Host") in hosts
                and (origin is None or origin in {"http://" + h for h in hosts})
                and self.headers.get("Sec-Fetch-Site") != "cross-site")

    def _reply(self, status: int, body: bytes, ctype: str = "text/plain; charset=utf-8") -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _forward(self) -> None:
        if not self._own():
            return self._reply(403, b"Not allowed.")
        port = self.server.target()
        if not port:
            return self._reply(503, b"No model is loaded. Press play on a model first.")
        headers = {k: v for k, v in self.headers.items()
                   if k.lower() not in DROP_REQUEST and not k.lower().startswith("sec-")}
        if self.headers.get("Origin"):
            headers["Origin"] = f"http://127.0.0.1:{port}"
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else None
        item = reqlog.log.begin(self.command, self.path, body, asker.read(self.headers.get(asker.HEADER)))
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=3600)
        status, cancelled = None, False
        try:
            conn.request(self.command, self.path, body=body, headers=headers)
            response = conn.getresponse()
            status = response.status
            self._relay(response, item)
        except (OSError, http.client.HTTPException):
            cancelled = status == 200                     # model stopped or the page went away
        finally:
            conn.close()
            reqlog.log.end(item, status, cancelled)

    def _relay(self, response: http.client.HTTPResponse, item) -> None:
        self.send_response(response.status)
        for k, v in response.getheaders():
            if k.lower() not in DROP_RESPONSE:
                self.send_header(k, v)
        self.end_headers()                                # HTTP/1.0: closing the connection ends the body
        while chunk := response.read1(65536):
            reqlog.log.feed(item, chunk)
            self.wfile.write(chunk)
            self.wfile.flush()

    do_GET = do_POST = do_PUT = do_DELETE = do_OPTIONS = do_HEAD = _forward


def start(target: Callable[[], int | None], port: int = PORT) -> ThreadingHTTPServer:
    """target() returns the model's port, or None. Raises OSError if the port is taken."""
    server_class = type("Proxy", (ThreadingHTTPServer,), {"allow_reuse_address": False, "daemon_threads": True})
    srv = server_class(("127.0.0.1", port), Handler)
    srv.target = target
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv
