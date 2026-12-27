"""A model server for the chat with tools: it says what stands in a script."""
import json
from http.server import BaseHTTPRequestHandler


class Model(BaseHTTPRequestHandler):
    """Says what stands in the script; a list = several calls in one turn. Questions beside the work are written down in sides: there should be none."""

    def log_message(self, *a):
        pass

    def do_GET(self):
        self.send_response(404)
        self.end_headers()

    def do_POST(self):
        d, me = json.loads(self.rfile.read(int(self.headers["Content-Length"]))), self.server
        self.send_response(200)
        self.end_headers()
        if not d.get("tools"):
            said = self.side(d)
            if not d.get("stream"):
                self.wfile.write(json.dumps({"choices": [{"message": {"content": said}}]}).encode())
                return
            deltas = [{"content": said}]
        else:
            me.seen.append(d)
            x = me.script.pop(0) if me.script else "Ready."
            calls = [x] if isinstance(x, tuple) else x
            deltas = [{"content": x}] if isinstance(x, str) else [{"tool_calls": [{"index": n, "id": f"c{len(me.seen)}_{n}", "function": {"name": c[0], "arguments": json.dumps(c[1])}}]} for n, c in enumerate(calls)]
        for q in deltas:
            self.wfile.write(b"data: " + json.dumps({"choices": [{"delta": q}]}).encode() + b"\n\n")
        self.wfile.write(b"data: [DONE]\n\n")

    def side(self, d) -> str:
        shape = ((d.get("response_format") or {}).get("json_schema") or {}).get("schema", {}).get("properties", {})
        self.server.sides.append(sorted(shape))
        return json.dumps({k: None for k in shape})
