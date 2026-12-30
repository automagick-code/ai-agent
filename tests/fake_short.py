"""A pretend llama-server for the short tests: it knows each question of the bank and answers right or wrong as it is told, with the shapes the real one uses (thinking, text, calls in pieces, timings)."""
from __future__ import annotations

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from core.short import ask, bank


def known(seeds: int = 8, cases=None) -> dict[str, tuple[str, int]]:
    """What is sent -> which question it is."""
    return {json.dumps(ask.body(bank.CASES[c], bank.make(c, s))["messages"], sort_keys=True): (c, s) for c in (cases or bank.all_()) for s in range(1, seeds + 1)}


class Fake:
    """right(case, seed) -> True: the answer that is right; False: one that looks right; a text: that text; None: the server refuses."""

    def __init__(self, right, seeds: int = 8, cases=None, slow: float = 0):
        self.right, self.slow, self.asked, self.bodies, self.cut = right, slow, [], [], 0
        self.known = known(seeds, cases)
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                fake.answer(self, body)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()

    def answer(self, h, body: dict) -> None:
        case, seed = self.known[json.dumps(body["messages"], sort_keys=True)]
        self.asked.append((case, seed))
        self.bodies.append(body)
        q, how = bank.make(case, seed), self.right(case, seed)
        if how is None:
            h.send_response(400)
            h.end_headers()
            h.wfile.write(b'{"error": {"message": "no"}}')
            return
        said = q.good if how is True else q.bad[0] if how is False else how
        if q.tools is None:
            said = {"text": said if isinstance(said, str) else json.dumps(said), "calls": []}
        elif isinstance(said, str):
            said = {"text": said, "calls": []}
        h.send_response(200)
        h.send_header("Content-Type", "text/event-stream")
        h.end_headers()
        deltas = [{"reasoning_content": "Let me see. "}] + [{"content": said["text"][i:i + 50]} for i in range(0, len(said["text"]), 50)]
        for i, c in enumerate(said["calls"]):
            args = json.dumps(c["args"])
            deltas += [{"tool_calls": [{"index": i, "id": "x", "type": "function", "function": {"name": c["name"], "arguments": ""}}]}, {"tool_calls": [{"index": i, "function": {"arguments": args[:9]}}]}, {"tool_calls": [{"index": i, "function": {"arguments": args[9:]}}]}]
        try:
            for d in deltas:
                h.wfile.write(b"data: " + json.dumps({"choices": [{"delta": d}]}).encode() + b"\n\n")
                h.wfile.flush()
                time.sleep(self.slow)
            h.wfile.write(b'data: {"choices":[{"delta":{},"finish_reason":"stop"}],"timings":{"predicted_n":120}}\n\ndata: [DONE]\n\n')
        except OSError:                               # broken off by the app
            self.cut += 1
