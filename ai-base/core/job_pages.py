"""Web pages the job made itself, in the agent's own browser: never as file:, but from a tiny server of the app on 127.0.0.1 that knows one folder and nothing outside of it.

Its name (job-....localhost) can not be guessed by other pages. http://localhost only when a program that this app started for the model listens there (program tool, run_command in the background)."""
from __future__ import annotations

import mimetypes
import os
import re
import secrets
import socket
import subprocess
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import places, shell
from .policy import NotRun

PAGE = re.compile(r"\.(?:x?html?|svg)$", re.I)
OWN = ("localhost", "127.0.0.1")
_folders: dict[str, Path] = {}                        # name -> the folder behind it
_server: list = []
_ports: list = [0.0, set()]
_lock = threading.Lock()


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *a) -> None:
        pass

    def do_GET(self) -> None:
        folder = _folders.get((self.headers.get("Host") or "").split(":")[0].lower())
        file = found(folder, urllib.parse.unquote(self.path.split("?")[0].split("#")[0])) if folder else None
        data = file.read_bytes() if file else b"There is no such file in the folder of this page."
        self.send_response(200 if file else 404)
        kind = "text/javascript" if file and file.suffix.lower() in (".js", ".mjs") else (mimetypes.guess_type(file.name)[0] if file else "") or "text/plain"
        for k, v in {"Content-Type": kind + ("; charset=utf-8" if kind.startswith("text/") else ""), "Content-Length": str(len(data)), "Cache-Control": "no-store", "Connection": "close"}.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)


def found(folder: Path, wish: str) -> Path | None:
    """The file, only inside of the folder, also when a link in it leads out."""
    try:
        file = (folder / wish.lstrip("/\\")).resolve()
        return file if file.is_file() and folder in file.parents and not places.secret(file) else None
    except (OSError, ValueError):
        return None


def wanted(text: str) -> bool:
    """A page on this PC, not a web address."""
    text = str(text or "").strip().strip('"')
    return bool(PAGE.search(text)) and (text.lower().startswith("file:") or not re.match(r"[a-z][a-z0-9+.-]+://", text, re.I) and (bool(re.match(r"[A-Za-z]:|[\\/.~]", text)) or not re.match(r"[\w-]+(?:\.[\w-]+)+/", text)))


def address(access, text: str) -> str:
    """Its address in the browser. Only a page inside the folders of this job."""
    text = str(text).strip().strip('"')
    if text.lower().startswith("file:"):
        text = re.sub(r"^/+(?=[A-Za-z]:)", "", urllib.parse.unquote(urllib.parse.urlsplit(text).path))
    file = access.resolve(text)
    if not any(root in file.parents for root in access.roots) or access.own(file) or places.secret(file) or not PAGE.search(file.name):
        raise NotRun("Only a page (.html, .svg) inside the folders of this job is opened in your browser, no other file of this PC.")
    if not file.is_file():
        raise ValueError(f"There is no file {file}.")
    with _lock:
        if not _server:
            made = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
            made.daemon_threads = True
            threading.Thread(target=made.serve_forever, daemon=True).start()
            _server.append(made)
        name = next((n for n, f in _folders.items() if f == file.parent), None)
        if not name:
            _folders[name := f"job-{secrets.token_hex(12)}.localhost"] = file.parent
    return f"http://{name}/{urllib.parse.quote(file.name)}"


def wish(access, text: str) -> str:
    """The address when he means a page or a server of this job, "" for a website."""
    if wanted(text):
        return address(access, text)
    if not local(text):
        return ""
    url = re.sub("^https?://", "http://", text, flags=re.I)
    if not mine(url):
        raise NotRun("On this PC only a server that you started yourself in this job can be opened (run_command with background true), and none listens on that port now. A page you made: op open with its path.")
    return url


def shown(url: str) -> str:
    """The file behind an address, for the texts the model reads."""
    parts = urllib.parse.urlsplit(url)
    folder = _folders.get(parts.hostname or "")
    return str(folder / urllib.parse.unquote(parts.path).lstrip("/")) if folder else url


def _listening(pids: set[int]) -> set[int]:
    """The ports these programs listen on (Windows)."""
    if os.name != "nt" or not pids:
        return set()
    try:
        said = subprocess.run(["netstat", "-ano"], capture_output=True, text=True, timeout=10, creationflags=subprocess.CREATE_NO_WINDOW).stdout
    except (OSError, subprocess.SubprocessError):
        return set()
    rows = [line.split() for line in said.splitlines() if line.strip().startswith("TCP")]
    return {int(r[1].rsplit(":", 1)[1]) for r in rows if len(r) >= 5 and r[2].endswith(":0") and r[-1].isdigit() and int(r[-1]) in pids}


def servers() -> set[int]:
    """Ports of programs the model started through this app and that still run."""
    if time.monotonic() - _ports[0] > 5:
        _ports[:] = [time.monotonic(), _listening({p for job in list(shell._jobs.values()) for p in shell._alive(job)})]
    return _ports[1]


def mine(url: str) -> bool:
    try:
        parts = urllib.parse.urlsplit(url)
        host, port = parts.hostname or "", parts.port or 80
    except ValueError:
        return False
    return parts.scheme == "http" and "@" not in parts.netloc and (host in _folders and port == 80 or host in OWN and port in servers())


def local(url: str) -> bool:
    """http://localhost...: refused with a word of its own when nothing of this job listens there."""
    return bool(re.match(r"https?://(?:localhost|127\.0\.0\.1)(?=[:/?#]|$)", str(url or "").strip(), re.I))


def connect(host: str, port: int) -> socket.socket | None:
    """For the guard every connection of the browser goes through."""
    if host in _folders and port == 80 and _server:
        return socket.create_connection(_server[0].server_address, timeout=10)
    if host in OWN and port in servers():
        return socket.create_connection(("127.0.0.1", port), timeout=10)
    return None


def read(access, text: str) -> str:
    """Such a page as text, its scripts run, in the hidden browser: also when the agent's own browser is off."""
    from . import agent_web, headless
    url = address(access, text)
    return agent_web.to_text(headless.page(url.replace(".localhost/", f".localhost:{_server[0].server_address[1]}/", 1), access.base)) or "(the page has no text)"
