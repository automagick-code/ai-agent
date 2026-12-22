"""Stand-in for llama-server that says in /props whether it has an mmproj, like the real one (tools/server/README.md, GET /props: "modalities"),
and answers questions about a picture with FAKE_SEES / FAKE_SEES_AGAIN (files with the JSON of a first and a second reading)."""
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

args = sys.argv[1:]
if "--help" in args:
    sys.stdout.reconfigure(encoding="utf-8")
    print(Path(os.environ["FAKE_HELP"]).read_text(encoding="utf-8"))
    sys.exit()
TABLE = {"kind": "table", "title": "Recommended MTP settings by GPU (UD-Q4_K_XL)", "header": ["GPU", "--n-cpu-moe", "Context", "Draft n-max", "tok/s"],
         "rows": [["RTX 3060 12 GB", "34", "32768", "2", "41.8"], ["RTX 4070 Ti 16 GB", "26", "65536", "3", "63.5"], ["RTX 4090 24 GB", "0", "131072", "?", "118.2"]], "settings": []}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def answer(self, value):
        body = json.dumps(value).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self.answer({"modalities": {"vision": "--mmproj" in args}} if self.path == "/props" else {"status": "ok"})

    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        parts = req["messages"][-1]["content"]
        if isinstance(parts, str):
            return self.answer({"choices": [{"message": {"content": '{"pick": [], "why": "test"}'}}]})
        assert parts[0]["image_url"]["url"].startswith("data:image/png;base64,iVBOR")
        again = "fresh eyes" in parts[1]["text"]
        name = os.environ.get("FAKE_SEES_AGAIN" if again else "FAKE_SEES")
        got = json.loads(Path(name).read_text(encoding="utf-8")) if name else json.loads(json.dumps(TABLE))
        if again and not name:
            got["rows"][1][1] = "28"                  # one digit read differently
        self.answer({"choices": [{"message": {"content": json.dumps(got)}}]})


ThreadingHTTPServer(("127.0.0.1", int(args[args.index("--port") + 1])), Handler).serve_forever()
