"""ANOTHER PROGRAM'S MODEL SERVER (his wish 12-27 09:09: "connect to Unsloth as the server"). Unsloth Studio, LM Studio, Ollama or any llama-server with an address that works like OpenAI's: Symphony uses the model that is loaded there and loads none itself.
How: a small pass-through of its own on this PC (Relay) stands where the own llama-server would stand. It adds the key and the model's name, leaves out what only llama.cpp knows, and answers /health and /props when the other server does not. The rest of the app notices nothing (core/server.py lend, core/shared_model.py step).
Only addresses on this PC or in the home network: everything he says goes there. For models on the internet there are the contacts (Security, Connections). Kept in config/other_backend.json, the key locked by Windows. Off as it comes."""
from __future__ import annotations

import contextlib
import http.client
import ipaddress
import json
import socket
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import secret_box
from .store import JsonStore

EMPTY = {"on": False, "address": "", "key": "", "model": "", "ctx": 32768, "mode": "", "kept": []}      # mode: "server" = he has chosen it, see mode(); kept: setups under a name
USUAL = [["http://127.0.0.1:8888", "Unsloth Studio"], ["http://127.0.0.1:1234", "LM Studio"], ["http://127.0.0.1:11434", "Ollama"], ["http://127.0.0.1:8080", "llama-server"]]      # where they listen as they come
OURS = {"id_slot", "cache_prompt", "return_progress", "timings_per_token", "reasoning_format"}      # only llama.cpp knows these
FRESH = 10
_live: dict = {}                                      # base -> {"relay", "at", "ok", "why"}


def store(base) -> JsonStore:
    return JsonStore(Path(base) / "config" / "other_backend.json", EMPTY)


def on(base) -> bool:
    return store(base).load()["on"] is True


def clean(address: str) -> str:
    """http://host:port, without /v1 at its end. ValueError when it is not near."""
    text = str(address or "").strip().rstrip("/").removesuffix("/chat/completions").removesuffix("/v1").rstrip("/")
    if "://" not in text:
        text = "http://" + text
    u = urllib.parse.urlsplit(text)
    if u.scheme not in ("http", "https") or not u.hostname or u.username or u.query:
        raise ValueError("The address looks like this: http://127.0.0.1:8888")
    try:
        near = all(ipaddress.ip_address(a[4][0]).is_loopback or ipaddress.ip_address(a[4][0]).is_private for a in socket.getaddrinfo(u.hostname, u.port or 80))
    except (OSError, ValueError) as exc:
        raise ValueError(f"{u.hostname} was not found.") from exc
    if not near:
        raise ValueError("Only an address on this PC or in your own network. A model on the internet belongs under Security, Connections, Models on the internet.")
    return f"{u.scheme}://{u.netloc}{u.path.rstrip('/')}"


def _key(d: dict) -> str:
    try:
        return secret_box.open_(d["key"]) if d["key"] else ""
    except Exception:
        return ""


def _call(d: dict, method: str, path: str, body: bytes | None = None, seconds: float = 5, headers: dict | None = None):
    """(connection, answer). The caller closes the connection."""
    u = urllib.parse.urlsplit(d["address"])
    conn = (http.client.HTTPSConnection if u.scheme == "https" else http.client.HTTPConnection)(u.hostname, u.port, timeout=seconds)
    key = d["plain"] if "plain" in d else _key(d)
    conn.request(method, u.path + path, body=body, headers={"Content-Type": "application/json", **(headers or {}), **({"Authorization": f"Bearer {key}"} if key else {})})
    return conn, conn.getresponse()


def models(d: dict) -> list[str]:
    try:
        conn, r = _call(d, "GET", "/v1/models", seconds=6)
        with contextlib.closing(conn):
            data = r.read(2_000_000)
    except (OSError, http.client.HTTPException) as exc:
        raise ValueError(f"Nothing answers at {d['address']}. Is the program running, and is its server switched on?") from exc
    if r.status in (401, 403):
        raise ValueError("It wants a key. In Unsloth Studio you make one in its settings, under API.")
    if r.status != 200:
        raise ValueError(f"It answered with {r.status}. Is this the right address?")
    try:
        return [str(m["id"]) for m in json.loads(data)["data"]]
    except (ValueError, KeyError, TypeError) as exc:
        raise ValueError("That is no model server: it does not list its models.") from exc


def _props(d: dict) -> dict | None:
    """What a llama-server says about itself; None = it is something else. Unsloth Studio has the same under /v1/props ("unsloth": True then)."""
    for path in ("/props", "/v1/props"):
        try:
            conn, r = _call(d, "GET", path, seconds=4)
            with contextlib.closing(conn):
                got = json.loads(r.read(4_000_000)) if r.status == 200 else None
            if isinstance(got, dict) and got.get("default_generation_settings", {}).get("n_ctx"):
                return {**got, "unsloth": True} if path.startswith("/v1") else got
        except (OSError, ValueError, AttributeError, http.client.HTTPException):
            continue
    return None


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *_a) -> None:
        pass

    def _say(self, status: int, data: dict) -> None:
        raw = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _go(self) -> None:
        if (self.headers.get("Host") or "").split(":")[0] not in ("127.0.0.1", "localhost") or self.headers.get("Sec-Fetch-Site") == "cross-site":
            return self._say(403, {"error": "Not allowed."})
        d = self.server.told()
        if self.path == "/health":
            return self._say(200, {"status": "ok"}) if self.server.good() else self._say(503, {"error": "The other server does not answer."})
        own = self.server.props(d)
        if self.path == "/props":
            return self._say(200, own or {"default_generation_settings": {"n_ctx": int(d["ctx"])}, "total_slots": 2, "modalities": {"vision": False}})
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else None
        if body and self.path.startswith("/v1/"):
            try:
                sent = json.loads(body)
                sent["model"] = d["model"] or sent.get("model") or ""
                if not own or own.get("unsloth"):
                    sent = {k: v for k, v in sent.items() if k not in OURS}
                if own and own.get("unsloth"):
                    sent["enable_tools"] = False      # else it uses tools of its own and Symphony's calls never come back (its documentation, 12-27)
                body = json.dumps(sent).encode()
            except (ValueError, TypeError, AttributeError):
                pass
        conn, begun = None, False
        try:
            conn, r = _call(d, self.command, self.path, body, 3600, {"Accept": self.headers.get("Accept") or "*/*"})
            begun = True
            self.send_response(r.status)
            for k, v in r.getheaders():
                if k.lower() not in ("connection", "keep-alive", "transfer-encoding", "content-length", "server", "date"):
                    self.send_header(k, v)
            self.end_headers()
            while part := r.read1(65536):
                self.wfile.write(part)
                self.wfile.flush()
        except (OSError, http.client.HTTPException) as exc:
            if not begun:
                self._say(502, {"error": {"message": f"The other model server does not answer: {exc}"}})
        finally:
            if conn:
                conn.close()

    do_GET = do_POST = _go


class Relay:
    def __init__(self, base) -> None:
        self.base, self.kept, self.checked = base, {}, {"at": 0.0, "ok": False, "why": ""}
        cls = type("Relay", (ThreadingHTTPServer,), {"daemon_threads": True})
        self.srv = cls(("127.0.0.1", 0), _Handler)
        self.srv.told, self.srv.good, self.srv.props = self.told, self.good, self.props
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def told(self) -> dict:
        return store(self.base).load()

    def props(self, d: dict) -> dict | None:
        """Asked once a minute."""
        if time.time() - self.kept.get("at", 0) > 60 or self.kept.get("of") != d["address"]:
            self.kept = {"at": time.time(), "of": d["address"], "props": _props(d)}
        return self.kept["props"]

    def good(self) -> bool:
        if time.time() - self.checked["at"] > FRESH:
            try:
                models(self.told())
                self.checked = {"at": time.time(), "ok": True, "why": ""}
            except ValueError as exc:
                self.checked = {"at": time.time(), "ok": False, "why": str(exc)}
        return self.checked["ok"]


def relay(base) -> Relay:
    got = _live.get(str(base))
    if not got:
        got = _live[str(base)] = Relay(base)
    return got


def loan(base) -> dict | None:
    """The model of the other program, as core/server.py wants it; None = it does not answer now."""
    r, d = relay(base), store(base).load()
    if not r.good():
        return None
    name = d["model"].split("/")[-1] or "the model loaded there"
    return {"key": f"outside::{d['model'] or 'loaded'}", "label": name, "port": r.port, "exe": "", "ctx": size(base), "gpu_layers": None, "outside": True}


def size(base) -> int:
    d = store(base).load()
    own = relay(base).props(d)
    return int(own["default_generation_settings"]["n_ctx"]) if own else int(d["ctx"])


def look(base, address: str, key: str = "") -> dict:
    """Which models are there? Nothing is kept."""
    old = store(base).load()
    d = {**EMPTY, "address": clean(address), "plain": key or (_key(old) if old["address"] == clean(address) else "")}
    return {"models": models(d), "llama": bool(_props(d))}


def put(base, b: dict) -> None:
    """{on, address, key, model, ctx}; what is missing stays as it is."""
    d = store(base).load()
    if "address" in b:
        was, d["address"] = d["address"], clean(b["address"]) if str(b["address"]).strip() else ""
        if d["address"] != was:
            d["key"] = ""                             # a key never goes to another address
    if str(b.get("key") or "").strip():
        d["key"] = secret_box.seal(str(b["key"]).strip())
    if b.get("forget_key") is True:
        d["key"] = ""
    if "model" in b:
        d["model"] = str(b["model"])[:200].strip()
    if "ctx" in b:
        d["ctx"] = max(2048, min(int(b["ctx"] or 32768), 4_000_000))
    if "sealed" in b:                                 # out of a kept setup (load_kept), together with its own address
        d["key"] = b["sealed"]
    if b.get("mode") in ("", "server"):
        d["mode"] = b["mode"]
    if "on" in b:
        d["on"] = b["on"] is True
        if d["on"]:
            if not d["address"]:
                raise ValueError("Say its address first.")
            there = models(d)
            if not d["model"] and there:
                d["model"] = there[0]
    store(base).update(**d)
    if str(base) in _live:
        _live[str(base)].checked["at"] = _live[str(base)].kept["at"] = 0.0


def mode(base) -> str:
    """Which of the three he uses: all (Symphony alone), server (for other programs too), other (the model of another program)."""
    d = store(base).load()
    return "other" if d["on"] is True else "server" if d["mode"] == "server" else "all"


def keep(base, name: str) -> None:
    """The setup as it stands now, under a name. The same name again: it takes the place of the old one."""
    name, d = " ".join(str(name or "").split())[:40], store(base).load()
    if not name:
        raise ValueError("Give it a name.")
    rest = [k for k in d["kept"] if k["name"].lower() != name.lower()]
    if len(rest) >= 20:
        raise ValueError("At most 20. Remove one first.")
    store(base).update(kept=[*rest, {"name": name, "mode": mode(base), **{k: d[k] for k in ("address", "key", "model", "ctx")}}])


def drop(base, name: str) -> None:
    store(base).change(lambda d: {"kept": [k for k in d["kept"] if k["name"] != name]})


def load_kept(base, name: str) -> dict:
    """What put() has to be told to bring it back. Its key comes along, for its own address only."""
    row = next((k for k in store(base).load()["kept"] if k["name"] == name), None)
    if not row:
        raise ValueError("There is no such setup.")
    return {"on": row["mode"] == "other", "mode": "server" if row["mode"] == "server" else "", "address": row["address"], "sealed": row["key"], "model": row["model"], "ctx": row["ctx"]}


def view(base) -> dict:
    d = store(base).load()
    r = _live.get(str(base))
    return {"on": d["on"], "address": d["address"], "key": bool(d["key"]), "model": d["model"], "ctx": d["ctx"], "why": r.checked["why"] if d["on"] and r else "", "usual": USUAL, "mode": mode(base), "kept": [{k: x[k] for k in ("name", "mode", "address", "model")} for x in d["kept"]]}
