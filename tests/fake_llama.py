"""Stand-in for llama-server so tests never need a real model.

Env: FAKE_DELAY=seconds before /health turns 200; FAKE_CRASH=1 exits immediately.
"""
import json
import os
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

args = sys.argv[1:]
print("fake llama-server args:", args, flush=True)
if os.environ.get("FAKE_CRASH"):
    print("error: failed to load model", flush=True)
    sys.exit(3)
port = int(args[args.index("--port") + 1])
ready_at = time.time() + float(os.environ.get("FAKE_DELAY", "0"))


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        ok = self.path == "/health" and time.time() >= ready_at
        self.send_response(200 if ok else 503)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"status":"ok"}' if ok else b'{"error":"loading"}')

    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        deltas = [{"reasoning_content": "thinking"}, {"content": "Hello"},
                  {"content": f" world [{len(req['messages'])} msgs]"}]
        for d in deltas:
            self.wfile.write(b"data: " + json.dumps({"choices": [{"delta": d}]}).encode() + b"\n\n")
            self.wfile.flush()
            time.sleep(0.02)
        self.wfile.write(b'data: {"choices":[{"delta":{},"finish_reason":"stop"}]}\n\ndata: [DONE]\n\n')


ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
