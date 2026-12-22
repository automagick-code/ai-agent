"""An MCP server behind a web address. Http = "Streamable HTTP": every message is its own POST, answered with JSON or a stream of events.
OldSse = the first way (2024-11-05): one open stream for all answers, and a second address to post to."""
from __future__ import annotations

import base64
import http.client
import json
import re
import socket
import ssl
import threading
import urllib.parse

from . import wire

CONNECT = 15           # seconds to reach the address at all
TOKEN = re.compile(r"[!#$%&'*+\-.^_`|~0-9A-Za-z]+")


# ---------- tool inputs that also travel as headers (x-mcp-header) ----------

def marked(schema, path=()) -> list[tuple[tuple, dict]]:
    out = []
    for name, part in ((schema or {}).get("properties") or {}).items() if isinstance(schema, dict) else ():
        if isinstance(part, dict):
            if "x-mcp-header" in part:
                out.append(((*path, name), part))
            out += marked(part, (*path, name))
    return out


def refused(schema) -> str:
    """Why this tool may not be used over HTTP, or "". The protocol asks for this check."""
    rows, seen = marked(schema), set()
    if json.dumps(schema).count('"x-mcp-header"') != len(rows):
        return "a header mark stands where it may not"
    for _path, part in rows:
        name = part["x-mcp-header"]
        if not isinstance(name, str) or not TOKEN.fullmatch(name):
            return "a header name is not valid"
        if name.lower() in seen:
            return f"two inputs use the header {name}"
        if part.get("type") not in ("string", "integer", "boolean"):
            return f"the header {name} is on an input that is not text, a whole number or yes/no"
        seen.add(name.lower())
    return ""


def encode(value) -> str:
    text = str(value).lower() if isinstance(value, bool) else str(value)
    if re.fullmatch(r"[\x20-\x7e\t]*", text) and text == text.strip() and not (text.startswith("=?base64?") and text.endswith("?=")):
        return text
    return "=?base64?" + base64.b64encode(text.encode("utf-8", "replace")).decode() + "?="


def headers_for(schema, args: dict) -> dict:
    out = {}
    for path, part in marked(schema):
        value = args
        for key in path:
            value = value.get(key) if isinstance(value, dict) else None
        if value is not None and not isinstance(value, (dict, list)):
            out["Mcp-Param-" + part["x-mcp-header"]] = encode(value)
    return out


# ---------- one request ----------

class _Line:
    """One open connection that another thread can cut."""

    def __init__(self, url: str) -> None:
        parts = urllib.parse.urlsplit(url)
        if parts.scheme not in ("http", "https") or not parts.hostname:
            raise wire.McpError(f"{url} is not a web address (http:// or https://).")
        kind = http.client.HTTPSConnection if parts.scheme == "https" else http.client.HTTPConnection
        more = {"context": ssl.create_default_context()} if parts.scheme == "https" else {}
        self.conn = kind(parts.hostname, parts.port, timeout=CONNECT, **more)
        self.path = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
        self.sock, self.cut = None, False

    def open(self, method: str, body: bytes | None, headers: dict):
        try:
            self.conn.connect()
        except ssl.SSLError as exc:
            raise wire.Gone(f"The secure connection was refused: {exc}") from exc
        except OSError as exc:
            raise wire.Gone(f"Nothing answers at {self.conn.host}:{self.conn.port} ({exc}). Is the server running, and is the address right?") from exc
        self.sock = self.conn.sock
        self.sock.settimeout(None)                # whoever waits for the answer keeps the time, and cuts this line
        if self.cut:
            self.close()
        self.conn.request(method, self.path, body, headers)
        return self.conn.getresponse()

    def close(self) -> None:
        self.cut = True
        for step in (lambda: self.sock and self.sock.shutdown(socket.SHUT_RDWR), lambda: self.sock and self.sock.close()):
            try:
                step()
            except OSError:
                pass


def events(response):
    """(event name, data) of a server-sent stream."""
    name, data, size = "message", [], 0
    while True:
        raw = response.readline(wire.BIGGEST)
        if not raw:
            break
        size += len(raw)
        if size > wire.BIGGEST:
            raise wire.McpError("The answer was larger than 64 MB and was not read. Ask for less at once.")
        line = raw.decode("utf-8", "replace").rstrip("\r\n")
        if not line:
            if data:
                yield name, "\n".join(data)
            name, data, size = "message", [], 0
        elif line.startswith("data:"):
            data.append(line[5:].removeprefix(" "))
        elif line.startswith("event:"):
            name = line[6:].strip()
    if data:
        yield name, "\n".join(data)


def _json(text) -> dict | list | None:
    try:
        found = json.loads(text)
        return found if isinstance(found, (dict, list)) else None
    except ValueError:
        return None


class Http(wire.Wire):
    kind = "http"

    def __init__(self, url: str, headers: dict | None = None) -> None:
        super().__init__()
        self.url, self.extra = url, {str(k): str(v) for k, v in (headers or {}).items()}
        self.version, self.session, self.modern = "", "", True
        self.lines: dict = {}

    def _headers(self, message: dict | None, more: dict | None = None) -> dict:
        out = {"Accept": "application/json, text/event-stream", "User-Agent": "local-agent"}
        if message is not None:
            out["Content-Type"] = "application/json"
        if self.version:
            out["MCP-Protocol-Version"] = self.version
        if self.session:
            out["Mcp-Session-Id"] = self.session
        if self.modern and message and message.get("method"):
            out["Mcp-Method"] = message["method"]
            name = (message.get("params") or {}).get("name")
            if name and message["method"] == "tools/call":
                out["Mcp-Name"] = encode(name)
        return {**out, **(more or {}), **self.extra}

    def send(self, message: dict, headers: dict | None = None) -> None:
        threading.Thread(target=self._post, args=[message, self._headers(message, headers)], daemon=True).start()

    def _post(self, message: dict, headers: dict) -> None:
        id_ = message.get("id") if message.get("method") else None
        line = None
        try:
            line = _Line(self.url)
            if id_ is not None:
                self.lines[id_] = line
            response = line.open("POST", json.dumps(message, ensure_ascii=False).encode("utf-8", "replace"), headers)
            kind = (response.getheader("Content-Type") or "").lower()
            if message.get("method") == "initialize" and response.getheader("Mcp-Session-Id"):
                self.session = response.getheader("Mcp-Session-Id")
            if response.status >= 300:
                self._bad(id_, response)
            elif id_ is None:
                response.read(1000)
            elif "text/event-stream" in kind:
                for _name, data in events(response):
                    found = _json(data)
                    if found is not None:
                        self.deliver(found)
                    if id_ not in self.slots:     # answered: nothing more comes for this one
                        break
                self.end(id_, error=wire.Gone("The connection ended before the answer came."))
            else:
                raw = response.read(wire.BIGGEST + 1)
                found = _json(raw) if len(raw) <= wire.BIGGEST else None
                if found is not None:
                    self.deliver(found)
                self.end(id_, error=wire.McpError("The answer was larger than 64 MB and was not read. Ask for less at once." if len(raw) > wire.BIGGEST
                                                  else f"This address answers, but not as an MCP server ({kind or 'no type'})."))
        except wire.McpError as exc:
            self.end(id_, error=exc)
        except (OSError, http.client.HTTPException, ValueError, AttributeError) as exc:
            self.end(id_, error=wire.Gone(f"The connection broke: {exc or type(exc).__name__}"))
        finally:
            self.lines.pop(id_, None)
            if line:
                line.close()

    def _bad(self, id_, response) -> None:
        text = response.read(20_000).decode("utf-8", "replace")
        found = _json(text)
        if isinstance(found, dict) and isinstance(found.get("error"), dict) and response.status not in (401, 403):
            error = wire.RpcError(found["error"])
            error.status = response.status
            self.end(id_, error=error)
        else:
            self.end(id_, error=wire.HttpFail(response.status, " ".join(re.sub(r"<[^>]+>", " ", text).split()), response.getheader("Location") or ""))

    def listen(self) -> None:
        """Old servers (2025): an open stream on which they say that their tools changed. Many have none; that is fine."""
        def go() -> None:
            line = self.lines["listen"] = _Line(self.url)
            try:
                response = line.open("GET", None, dict(self._headers(None), Accept="text/event-stream"))
                if response.status == 200:
                    for _name, data in events(response):
                        self.deliver(_json(data))
            except (wire.McpError, OSError, http.client.HTTPException, ValueError, AttributeError):
                pass
            finally:
                line.close()
        threading.Thread(target=go, daemon=True).start()

    def drop(self, id_, why: str) -> None:
        line = self.lines.pop(id_, None)
        if not self.modern:                       # closing the line only counts as "cancel" since 2026-07-28
            self.tell("notifications/cancelled", {"requestId": id_, "reason": why})
        if line:
            line.close()

    def close(self) -> None:
        self.closed = True
        if self.session:
            try:
                line = _Line(self.url)
                timer = threading.Timer(2, line.close)
                timer.start()
                line.open("DELETE", None, self._headers(None))
                timer.cancel()
                line.close()
            except (wire.McpError, OSError, http.client.HTTPException, ValueError, AttributeError):
                pass
        for line in list(self.lines.values()):
            line.close()
        self.down("The connection was closed.")


class OldSse(Http):
    """2024-11-05. Everything comes back on one stream."""
    kind = "sse"

    def __init__(self, url: str, headers: dict | None = None) -> None:
        super().__init__(url, headers)
        self.modern, self.post_to = False, ""
        self._ready, self._why = threading.Event(), None
        threading.Thread(target=self._stream, daemon=True).start()

    def _stream(self) -> None:
        why, line = "The connection ended.", None
        try:
            line = self.lines["stream"] = _Line(self.url)
            response = line.open("GET", None, dict(self._headers(None), Accept="text/event-stream"))
            if response.status != 200 or "text/event-stream" not in (response.getheader("Content-Type") or "").lower():
                raise wire.HttpFail(response.status, "This address does not answer as an MCP server.")
            for name, data in events(response):
                if name == "endpoint":
                    there, here = urllib.parse.urlsplit(urllib.parse.urljoin(self.url, data.strip())), urllib.parse.urlsplit(self.url)
                    if (there.scheme, there.netloc) != (here.scheme, here.netloc):
                        raise wire.McpError("The server wants its messages sent to another address. That is not allowed.")
                    self.post_to = urllib.parse.urlunsplit(there)
                    self._ready.set()
                else:
                    self.deliver(_json(data))
        except wire.McpError as exc:
            self._why = exc
        except (OSError, http.client.HTTPException, ValueError, AttributeError) as exc:
            why = f"The connection broke: {exc or type(exc).__name__}"
        finally:
            if line:
                line.close()
            self._ready.set()
            self.down(str(self._why or why))

    def ready(self, seconds: float) -> None:
        self._ready.wait(seconds)
        if not self.post_to:
            self.close()
            raise self._why or wire.McpError("This address does not answer as an MCP server.")

    def _post(self, message: dict, headers: dict) -> None:
        id_, line = message.get("id") if message.get("method") else None, None
        try:
            line = _Line(self.post_to)
            response = line.open("POST", json.dumps(message, ensure_ascii=False).encode("utf-8", "replace"), headers)
            if response.status >= 300:
                self._bad(id_, response)
        except wire.McpError as exc:
            self.end(id_, error=exc)
        except (OSError, http.client.HTTPException, ValueError, AttributeError) as exc:
            self.end(id_, error=wire.Gone(f"The connection broke: {exc or type(exc).__name__}"))
        finally:
            if line:
                line.close()
