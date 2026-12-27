"""A TOOL THE AGENT MADE MAY USE TOOLS OF MCP SERVERS INSIDE (his word 12-27 07:46). In its script:
    from symphony import tool
    text = tool("server__name", input="value")
How: while the script runs, and only then, the app listens on this PC with a word that is good for this one run (Door). It passes calls on to mcp.call, for the tools whose names stand in the script and nothing else.
Permission: switched off = the script does not run; on "Ask" = one box before the run names all of them; each single call is still looked at (locked files, a server that changed what its tool says)."""
from __future__ import annotations

import ast
import json
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import mcp, policy, recipes

MOST = 2000                                           # calls in one run
HELPER = '''"""Made by Symphony: lets a tool of the agent use the tools of MCP servers. It only works while Symphony runs the tool."""
import json
import os
import urllib.error
import urllib.request


def tool(name, **inputs):
    """The answer as text. RuntimeError with the reason when it fails."""
    where, word = os.environ.get("SYMPHONY_DOOR"), os.environ.get("SYMPHONY_WORD")
    if not where:
        raise RuntimeError("This only works when Symphony runs the tool (op use).")
    ask = urllib.request.Request(where, json.dumps({"name": name, "args": inputs}).encode(), {"Content-Type": "application/json", "X-Word": word})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(ask, timeout=7200) as reply:
        said = json.loads(reply.read())
    if not said["ok"]:
        raise RuntimeError(said["text"])
    return said["text"]
'''


def uses(code: str) -> list[str]:
    """The MCP tools a script names in tool("..."). A name that is put together while it runs can not be known before, so it is refused."""
    if "symphony" not in code:
        return []
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return []
    if not any(isinstance(n, ast.ImportFrom) and n.module == "symphony" or isinstance(n, ast.Import) and any(a.name == "symphony" for a in n.names) for n in ast.walk(tree)):
        return []
    out = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and (isinstance(n.func, ast.Name) and n.func.id == "tool" or isinstance(n.func, ast.Attribute) and n.func.attr == "tool"):
            first = n.args[0] if n.args else next((k.value for k in n.keywords if k.arg == "name"), None)
            if not isinstance(first, ast.Constant) or not isinstance(first.value, str):
                raise ValueError("Write the name of the MCP tool as plain text in each call: tool(\"server__name\", ...). A name in a variable can not be checked before the run.")
            out.append(first.value)
    return list(dict.fromkeys(out))


def ready(code: str) -> str:
    """The app's own Python does not look beside a script for symphony.py, so the script says where."""
    if not uses(code) or "sys.path.insert(0, os.path.dirname" in code:
        return code
    at = 0
    for n in ast.parse(code).body:
        if isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant) and isinstance(n.value.value, str) or isinstance(n, ast.ImportFrom) and n.module == "__future__":
            at = n.end_lineno
        else:
            break
    lines = code.splitlines()
    return "\n".join([*lines[:at], "import os, sys", "sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))      # symphony.py stands beside this file", *lines[at:]]) + "\n"


def of_card(base, card: dict) -> list[str]:
    """Read from the script itself at every run, for he may have changed it."""
    file = recipes.home(Path(base)) / str(card.get("file") or "")
    return uses(file.read_text(encoding="utf-8", errors="replace")) if card.get("file") and file.is_file() else []


def check(base, code: str) -> list[str]:
    """When the tool is made: do they exist?"""
    names = uses(code)
    if wrong := [n for n in names if not mcp.owns(Path(base), n)]:
        there = [t for p in mcp.packs(Path(base)) for t in p["tools"]]
        raise ValueError(f"There is no MCP tool called {', '.join(wrong)}. " + (f"There are: {', '.join(there[:60])}." if there else "No MCP server is on. The built-in tools can not be used in a script."))
    return names


def gate(access, names: list[str], tool: str) -> dict | None:
    """One question for all of them, or NotRun."""
    asks = [n for n in names if mcp.gate(access, n, {})]
    if not asks:
        return None
    verdict = policy.Verdict()
    verdict.add("ask", f"let its own tool {tool} use {', '.join(asks)} of MCP servers, as often as it needs in this run", "")
    return policy.settle(access, "tool", {"name": tool}, verdict)


class Door:
    """with Door(...) as env: the script runs with env."""

    def __init__(self, access, names: list[str], opt, project=None) -> None:
        self.access, self.names, self.opt, self.project = access, set(names), opt, project
        self.word, self.count, self._lock = secrets.token_urlsafe(32), 0, threading.Lock()

    def answer(self, body: dict) -> str:
        name, args = str(body.get("name") or ""), body.get("args") if isinstance(body.get("args"), dict) else {}
        if name not in self.names:
            raise ValueError(f"{name} does not stand in this script as plain text, so it was not allowed.")
        with self._lock:
            self.count += 1
            if self.count > MOST:
                raise ValueError(f"More than {MOST} calls in one run.")
        mcp.gate(self.access, name, args)             # NotRun when this very call may not be; the box came before the run
        return mcp.call(self.access.base, name, args, self.opt, self.project)

    def __enter__(self) -> dict:
        door = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                if not secrets.compare_digest(self.headers.get("X-Word") or "", door.word) or self.headers.get("Origin"):
                    return self.send_error(403)
                try:
                    said = {"ok": True, "text": door.answer(json.loads(self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 5_000_000))))}
                except (ValueError, OSError, policy.NotRun) as exc:
                    said = {"ok": False, "text": str(exc)[:4000]}
                data = json.dumps(said).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *_a) -> None:
                pass
        folder = recipes.home(Path(self.access.base))
        folder.mkdir(parents=True, exist_ok=True)
        helper = folder / "symphony.py"
        if not helper.is_file() or helper.read_text(encoding="utf-8") != HELPER:
            helper.write_text(HELPER, encoding="utf-8")
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": .1}, daemon=True).start()
        return {"SYMPHONY_DOOR": f"http://127.0.0.1:{self.server.server_address[1]}/", "SYMPHONY_WORD": self.word}

    def __exit__(self, *_a) -> None:
        self.server.shutdown()
        self.server.server_close()
