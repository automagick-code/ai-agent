"""An MCP server that is a program on this PC: one JSON message per line on its input and output, its log on the error channel.
Nothing here waits for the program: reading, writing and its log each have their own thread."""
from __future__ import annotations

import collections
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

from .. import jobkill, procs
from . import wire

LOG_MOST = 2_000_000
GET = {"npx": "Install Node.js (nodejs.org), then restart the app.", "node": "Install Node.js (nodejs.org), then restart the app.",
       "uvx": "Install uv (docs.astral.sh/uv), then restart the app.", "uv": "Install uv (docs.astral.sh/uv), then restart the app.",
       "docker": "Install Docker Desktop and start it.", "python": "Install Python (python.org), then restart the app.",
       "java": "Install Java, then restart the app.", "bunx": "Install Bun (bun.sh), then restart the app."}


def expand(text: str, env) -> str:
    """${NAME} and ${NAME:-otherwise}, as other programs that read mcpServers do."""
    return re.sub(r"\$\{(?:env:)?(\w+)(?::-([^}]*))?\}", lambda m: env.get(m[1]) or (m[2] if m[2] is not None else m[0]), str(text))


def environment(opt, conf: dict) -> dict:
    """The PC's own, then the Tools page (Settings, Running commands), then the server's. The app's own Python comes last on PATH:
    a server that says "python" means the one its packages are installed in."""
    out = dict(os.environ, PYTHONIOENCODING="utf-8")
    for line in opt.lines("run.env"):
        name, sign, value = line.partition("=")
        if sign and name.strip():
            out[name.strip()] = value.strip()
    front = [str(x) for x in conf.get("path") or []] + opt.lines("run.path")
    for name, value in (conf.get("env") or {}).items():
        if str(name).upper() == "PATH":           # the whole PATH from a README would hide everything else: it goes in front
            front.insert(0, expand(value, os.environ))
        else:
            out[str(name)] = expand(value, os.environ)
    out["PATH"] = os.pathsep.join([*front, os.environ.get("PATH", ""), str(Path(sys.executable).parent)])
    return out


def find(program: str, env: dict) -> str:
    """The full path. On Windows npx is really npx.cmd, which only starts by its full name."""
    if os.path.dirname(program):
        found = shutil.which(program) or (program if Path(program).is_file() else "")
        if not found:
            raise wire.McpError(f"The program {program} is not there. Check the path in the server's settings.")
        return found
    found = shutil.which(program, path=env.get("PATH"))
    if not found:
        raise wire.McpError(f"Windows does not find the program \"{program}\". " + GET.get(program.lower().removesuffix(".exe").removesuffix(".cmd"),
                            "Install it, or add its folder to PATH in the server's settings."))
    return found


class Stdio(wire.Wire):
    kind = "stdio"

    def __init__(self, conf: dict, opt, log: Path) -> None:
        super().__init__()
        self.last: collections.deque = collections.deque(maxlen=30)      # the end of its log
        self.garbage, self.first_garbage = 0, ""
        self.log, self._written = log, 0
        env = environment(opt, conf)
        args = [expand(a, os.environ) for a in conf.get("args") or []]
        cwd = expand(conf.get("cwd") or "", os.environ) or str(Path.home())
        if not Path(cwd).is_dir():
            raise wire.McpError(f"The folder {cwd} is not there. Change \"Folder\" in the server's settings.")
        command = [find(expand(conf["command"], os.environ), env), *args]
        log.parent.mkdir(parents=True, exist_ok=True)
        self._log = log.open("wb")
        self._note(f"--- {time.strftime('%Y-%m-%d %H:%M:%S')} start: {conf['command']}")        # not the arguments: they can hold keys
        try:
            self.process = subprocess.Popen(command, cwd=cwd, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                            start_new_session=not procs.WINDOWS, creationflags=procs.QUIET)
        except OSError as exc:
            self._log.close()
            raise wire.McpError(f"The program could not be started: {exc}") from exc
        jobkill.attach(self.process)              # Windows ends it together with the app, whatever happens
        self._out: queue.Queue = queue.Queue()
        self._err = threading.Thread(target=self._errors, daemon=True)
        for thread in (self._err, threading.Thread(target=self._read, daemon=True), threading.Thread(target=self._write, daemon=True)):
            thread.start()

    # ---------- the log ----------
    def _note(self, text: str) -> None:
        raw = (text + "\n").encode("utf-8", "replace")
        try:
            if self._written + len(raw) > LOG_MOST:           # a very talkative program: start the file again
                self._log.seek(0)
                self._log.truncate()
                self._written = 0
            self._log.write(raw)
            self._log.flush()
            self._written += len(raw)
        except (OSError, ValueError):
            pass

    def _errors(self) -> None:
        try:
            for raw in iter(lambda: self.process.stderr.readline(100_000), b""):
                line = raw.decode("utf-8", "replace").rstrip()
                if line:
                    self.last.append(line[:500])
                    self._note(line)
            self.process.stderr.close()
        except (OSError, ValueError):
            pass

    def said(self, lines: int = 6) -> str:
        """The last lines of its log, for a message."""
        return "\n".join(list(self.last)[-lines:])

    # ---------- messages ----------
    def _read(self) -> None:
        out = self.process.stdout
        try:
            while True:
                raw = out.readline(wire.BIGGEST)
                if not raw:
                    break
                if not raw.endswith(b"\n") and len(raw) >= wire.BIGGEST:
                    while raw and not raw.endswith(b"\n"):
                        raw = out.readline(wire.BIGGEST)
                    for id_ in list(self.slots):
                        self.end(id_, error=wire.McpError("The answer was larger than 64 MB and was not read. Ask for less at once."))
                    continue
                text = raw.decode("utf-8", "replace").lstrip("\ufeff").strip()
                if not text:
                    continue
                try:
                    message = json.loads(text)
                except ValueError:
                    message = None
                if not isinstance(message, (dict, list)):     # a print() in the server: not a message, never shown to the model
                    self.garbage += 1
                    self.first_garbage = self.first_garbage or text[:200]
                    if self.garbage <= 200:
                        self._note("[not a message] " + text[:300])
                    continue
                self.deliver(message)
        except (OSError, ValueError):
            pass
        code = None
        out.close()
        try:
            code = self.process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            pass
        self._err.join(1)                         # its last words
        self._out.put(None)
        self.down("The server program closed its output." if code is None else f"The server program stopped (exit code {code}).")

    def _write(self) -> None:
        while True:
            raw = self._out.get()
            try:
                if raw is None:
                    self.process.stdin.close()
                    return
                self.process.stdin.write(raw)
                self.process.stdin.flush()
            except (OSError, ValueError):         # it is gone; _read says so
                try:
                    self.process.stdin.close()
                except (OSError, ValueError):
                    pass
                return

    def send(self, message: dict, headers: dict | None = None) -> None:
        self._out.put(json.dumps(message, ensure_ascii=False).encode("utf-8", "replace") + b"\n")

    def drop(self, id_, why: str) -> None:
        self.tell("notifications/cancelled", {"requestId": id_, "reason": why})

    # ---------- the end ----------
    def close(self, wait: float = 2.0) -> None:
        """Close its input, give it a moment, then end it and everything it started (npx starts node)."""
        self.closed = True
        family = procs.family(self.process.pid)
        self._out.put(None)
        try:
            self.process.wait(timeout=wait)
        except subprocess.TimeoutExpired:
            pass
        now = procs.family(self.process.pid)
        left = [p for p, name in now.items() if self.process.poll() is None or family.get(p) == name]
        if self.process.poll() is None and self.process.pid not in left:
            left.append(self.process.pid)
        procs.stop(left)
        try:
            self.process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            pass
        self.down("The server was stopped.")
        try:
            self._log.close()
        except OSError:
            pass
