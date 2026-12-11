"""Pass-through that shows llama-server's built-in chat at ONE fixed address.

Why: that chat keeps its history and settings per address, and the app picks a new model port on
each load. It also reads server settings only on the first visit, so we write them into the page.
Security: only our own address may call it, so a web page cannot reach the model's tools.
"""
from __future__ import annotations

import gzip
import http.client
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Callable

from . import reqlog

PORT = 8137
DROP_REQUEST = {"host", "origin", "referer", "connection", "accept-encoding", "if-none-match",
                "if-modified-since", "content-length"}
DROP_RESPONSE = {"connection", "keep-alive", "transfer-encoding", "content-length", "content-encoding",
                 "etag", "cache-control", "x-frame-options", "cross-origin-embedder-policy",
                 "cross-origin-opener-policy", "server", "date"}


def inject(html: bytes, values: dict) -> bytes:
    """Adds a script that writes *values* into the chat's saved settings before the chat starts."""
    data = json.dumps(values).replace("<", "\\u003c")
    script = ('<script>try{var k="LlamaUi.config",c=JSON.parse(localStorage.getItem(k)||"{}");'
              f'Object.assign(c,{data});localStorage.setItem(k,JSON.stringify(c));'
              'localStorage.setItem("mode-watcher-mode","dark")}catch(e){}</script>').encode("utf-8")
    at = html.find(b"<head>")
    return script + html if at < 0 else html[:at + 6] + script + html[at + 6:]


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
        if self.path.split("?")[0].endswith(("/sw.js", "/service-worker.js")):
            return self._reply(404, b"Not found.")        # no offline cache: it would keep old settings
        port, values = self.server.target()
        if not port:
            return self._reply(503, b"No model is loaded. Press play on a model first.")
        headers = {k: v for k, v in self.headers.items()
                   if k.lower() not in DROP_REQUEST and not k.lower().startswith("sec-")}
        if "gzip" in self.headers.get("Accept-Encoding", ""):
            headers["Accept-Encoding"] = "gzip"           # some llama-server builds require it for pages
        if self.headers.get("Origin"):
            headers["Origin"] = f"http://127.0.0.1:{port}"
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else None
        item = reqlog.log.begin(self.command, self.path, body)
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=3600)
        status, cancelled = None, False
        try:
            conn.request(self.command, self.path, body=body, headers=headers)
            response = conn.getresponse()
            status = response.status
            self._relay(response, values, item)
        except (OSError, http.client.HTTPException):
            cancelled = status == 200                     # model stopped or the page went away
        finally:
            conn.close()
            reqlog.log.end(item, status, cancelled)

    def _relay(self, response: http.client.HTTPResponse, values: dict, item) -> None:
        zipped = response.getheader("Content-Encoding") == "gzip"
        page = response.status == 200 and "text/html" in (response.getheader("Content-Type") or "")
        self.send_response(response.status)
        for k, v in response.getheaders():
            if k.lower() not in DROP_RESPONSE:
                self.send_header(k, v)
        self.send_header("Cache-Control", "no-store")
        if page:
            html = response.read()
            html = inject(gzip.decompress(html) if zipped else html, values)
            self.send_header("Content-Length", str(len(html)))
            self.end_headers()
            self.wfile.write(html)
            return
        if zipped:
            self.send_header("Content-Encoding", "gzip")
        self.end_headers()                                # HTTP/1.0: closing the connection ends the body
        while chunk := response.read1(65536):
            reqlog.log.feed(item, chunk)
            self.wfile.write(chunk)
            self.wfile.flush()

    do_GET = do_POST = do_PUT = do_DELETE = do_OPTIONS = do_HEAD = _forward


def start(target: Callable[[], tuple[int | None, dict]], port: int = PORT) -> ThreadingHTTPServer:
    """target() returns (model_port_or_None, settings_for_the_chat). Raises OSError if the port is taken."""
    server_class = type("Wrap", (ThreadingHTTPServer,), {"allow_reuse_address": False, "daemon_threads": True})
    srv = server_class(("127.0.0.1", port), Handler)
    srv.target = target
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv
