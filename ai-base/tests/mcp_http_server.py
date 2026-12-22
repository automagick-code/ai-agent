"""The same server behind a web address, in this process. era: "new", an old date (sessions), or "sse" (the way of 2024-11-05)."""
import base64
import json
import queue
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from tests.mcp_logic import Logic


class Site:
    def __init__(self, era="new", key="", schema=None):
        self.era, self.key, self.sessions, self.heard, self.streams = era, key, set(), [], {}
        self.dropped, self.schema = [], schema
        self.logic = Logic("2024-11-05" if era == "sse" else era, self.tell)
        site = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *_a):
                pass

            def plain(self, code, body=None, **more):
                raw = json.dumps(body).encode() if isinstance(body, (dict, list)) else (body or "").encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json" if isinstance(body, dict) else "text/html")
                self.send_header("Content-Length", str(len(raw)))
                for k, v in more.items():
                    self.send_header(k.replace("_", "-"), v)
                self.end_headers()
                self.wfile.write(raw)

            def stream(self, id_):
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Connection", "close")
                self.end_headers()
                return site.streams.setdefault(id_, queue.Queue())

            def pump(self, line, last=None):
                try:
                    while True:
                        try:
                            message = line.get(timeout=0.2)
                        except queue.Empty:
                            self.wfile.write(b": still here\n\n")
                            self.wfile.flush()
                            continue
                        name = "endpoint" if isinstance(message, str) else "message"
                        self.wfile.write(f"event: {name}\ndata: {message if isinstance(message, str) else json.dumps(message)}\n\n".encode())
                        self.wfile.flush()
                        if last is not None and isinstance(message, dict) and message.get("id") == last:
                            return
                except OSError:
                    site.dropped.append(last)
                    site.logic.cancelled.add(last)

            def do_GET(self):
                if site.era == "new":
                    return self.plain(405)
                line = self.stream("all")
                if site.era == "sse":
                    line.put("/messages?session=1")
                self.pump(line)

            def do_DELETE(self):
                site.sessions.discard(self.headers.get("Mcp-Session-Id"))
                self.plain(200)

            def do_POST(self):
                raw = self.rfile.read(int(self.headers["Content-Length"]))
                message = json.loads(raw)
                site.heard.append((message, dict(self.headers)))
                id_, method = message.get("id"), message.get("method")
                if site.key and self.headers.get("Authorization") != f"Bearer {site.key}":
                    return self.plain(401, {"error": "unauthorized"})
                if site.era == "sse":
                    if self.path != "/messages?session=1":
                        return self.plain(405, "Method Not Allowed")
                    self.plain(202, "Accepted")
                    threading.Thread(target=lambda: (lambda a: a and site.streams["all"].put(a))(site.logic.answer(message)), daemon=True).start()
                    return
                if site.era == "new":
                    wrong = site.headers_wrong(message, self.headers)
                    if wrong:
                        return self.plain(400, {"jsonrpc": "2.0", "id": id_, "error": {"code": -32020, "message": wrong}})
                elif method != "initialize" and self.headers.get("Mcp-Session-Id") not in site.sessions:
                    if not self.headers.get("Mcp-Session-Id"):
                        return self.plain(400, {"jsonrpc": "2.0", "id": None, "error": {"code": -32000, "message": "Bad Request: No valid session ID provided"}})
                    return self.plain(404, {"jsonrpc": "2.0", "id": None, "error": {"code": -32001, "message": "Session not found"}})
                if id_ is None:
                    site.logic.answer(message)
                    return self.plain(202)
                if method in ("tools/call", "subscriptions/listen"):
                    line = self.stream(id_)

                    def work():
                        answer = site.logic.answer(message)
                        if answer:
                            line.put(answer)
                    threading.Thread(target=work, daemon=True).start()
                    return self.pump(line, id_)
                more = {}
                if method == "initialize":
                    site.sessions.add("s1")
                    more = {"Mcp_Session_Id": "s1"}
                answer = site.logic.answer(message)
                if site.schema and method == "tools/list":
                    answer["result"]["tools"] = site.schema
                    answer["result"].pop("nextCursor", None)
                self.plain(400 if "error" in answer and site.era == "new" else 200, answer, **more)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}/" + ("sse" if era == "sse" else "mcp")
        threading.Thread(target=self.server.serve_forever, args=[0.05], daemon=True).start()

    def headers_wrong(self, message, headers):
        meta = (message.get("params") or {}).get("_meta") or {}
        if headers.get("MCP-Protocol-Version") != meta.get("io.modelcontextprotocol/protocolVersion"):
            return "Header mismatch: version"
        if headers.get("Mcp-Method") != message["method"]:
            return "Header mismatch: Mcp-Method"
        name = headers.get("Mcp-Name") or ""
        if name.startswith("=?base64?"):
            name = base64.b64decode(name[9:-2]).decode()
        return "Header mismatch: Mcp-Name" if message["method"] == "tools/call" and name != message["params"]["name"] else ""

    def tell(self, message, about=None):
        if self.era == "sse" or about == "all":
            about = "all"
        if about in self.streams:
            self.streams[about].put(message)

    def close(self):
        self.server.shutdown()
        self.server.server_close()
