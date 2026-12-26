"""Pretend outside services on this PC: each path answers in its own way. Nothing of the tests leaves it."""
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

from core import outside, outside_chain, outside_keys, secret_box

KEY = "sk-or-v1-pretendpretend77Zz"
TEXT = "Run:\nGet-Content log.txt\nSuccess means one line."


class Service(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _say(self, status, value, **head):
        raw = value if isinstance(value, bytes) else json.dumps(value).encode()
        self.send_response(status)
        for k, v in head.items():
            self.send_header(k.replace("_", "-"), v)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        try:
            self.wfile.write(raw)
        except OSError:
            pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        me = self.server
        me.got.append({"path": self.path, "body": body, "head": {k.lower(): v for k, v in self.headers.items()}})
        way = me.ways.pop(0) if me.ways else "fine"
        if way == "limit":
            return self._say(429, {"error": {"code": 429, "message": f"Rate limit exceeded for {KEY}"}}, Retry_After="120")
        if way == "refuse":
            return self._say(401, {"error": {"code": 401, "message": f"No auth: {KEY}"}})
        if way == "late":
            time.sleep(1.5)
        if way == "broken":
            return self._say(200, b"<html>Sorry</html>")
        if way == "empty":
            return self._say(200, {"choices": [{"message": {"content": ""}, "finish_reason": "stop"}]})
        if way == "error200":
            return self._say(200, {"error": {"code": 502, "message": "upstream is down"}})
        if way == "move":
            return self._say(302, {}, Location=f"http://127.0.0.1:{me.server_port}/elsewhere")
        if "/messages" in self.path:
            return self._say(200, {"content": [{"type": "thinking", "thinking": "hm"}, {"type": "text", "text": me.text}], "model": body["model"], "stop_reason": "end_turn", "usage": {"input_tokens": 12, "output_tokens": 6}})
        if ":generateContent" in self.path:
            return self._say(200, {"candidates": [{"content": {"parts": [{"text": "hm", "thought": True}, {"text": me.text}]}, "finishReason": "STOP"}], "usageMetadata": {"promptTokenCount": 9, "candidatesTokenCount": 3, "thoughtsTokenCount": 2}, "modelVersion": "g"})
        self._say(200, {"model": body["model"], "choices": [{"message": {"content": me.text}, "finish_reason": "stop"}], "usage": {"prompt_tokens": 1200, "completion_tokens": 300, "cost": 0.0012 if "paid" in body["model"] else 0}})


def start(test):
    """The server; the fixed services point at it, Windows' lock is replaced by a pretend one."""
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Service)
    srv.got, srv.ways, srv.text = [], [], TEXT
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    test.addCleanup(srv.server_close)
    test.addCleanup(srv.shutdown)
    url = f"http://127.0.0.1:{srv.server_port}"
    outside_chain._rest.clear()
    for patch in (mock.patch.object(secret_box, "_crypt", lambda d, lock: bytes(b ^ 90 for b in d)), mock.patch.object(outside, "FIXED", {k: (n, f"{url}/{k}") for k, (n, _u) in outside.FIXED.items()}),
                  mock.patch.object(outside, "local", lambda u: False)):
        test.enterContext(patch)
    return srv


def ready(base, role="helper", rows=(("openrouter", "maker/one:free"),), project="none", **flags):
    """As if he had switched on everything that is needed."""
    for service, _m in rows:
        outside_keys.put(base, service, KEY)
        outside.change(base, {"op": "service", "service": service, "on": True})
    outside.change(base, {"op": "role", "role": role, "on": True, "line": [{"service": s, "model": m, "paid": True} for s, m in rows]})
    for flag, on in {"on": True, **flags}.items():
        outside.change(base, {"op": "project", "project": project, "flag": flag, "on": on})
