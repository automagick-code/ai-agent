"""One conversation with one MCP server: agree on the protocol, list its tools, call them."""
from __future__ import annotations

import time

from . import httpwire, wire

PROBE = 5.0            # how long a new-style question may stay unanswered before the old greeting is tried
PAGES, TOOLS = 200, 2000


class Session:
    def __init__(self, link, old_only: bool = False) -> None:
        self.wire, self.old_only = link, old_only
        self.version, self.modern, self.about, self.instructions, self.caps = "", False, "", "", {}
        self.schemas: dict[str, dict] = {}
        self.left_out: list[str] = []

    # ---------- the start ----------
    def _meta(self, more: dict | None = None) -> dict:
        out = dict(more or {})
        if self.modern:
            out |= {"io.modelcontextprotocol/protocolVersion": self.version, "io.modelcontextprotocol/clientInfo": wire.CLIENT,
                    "io.modelcontextprotocol/clientCapabilities": {}}
        return out

    def _use(self, modern: bool, version: str) -> None:
        self.modern, self.version = modern, version
        self.wire.answer_requests = not modern
        if isinstance(self.wire, httpwire.Http):
            self.wire.modern, self.wire.version = modern, version

    def connect(self, seconds: float) -> None:
        """New servers answer server/discover. Anything else, or silence, means an older one: greet it with initialize.
        A slow program can answer the first question late, so both answers are waited for."""
        end = time.monotonic() + seconds
        first = None
        if not self.old_only and self.wire.kind != "sse":
            self._use(True, wire.MODERN[0])
            first = self.wire.ask("server/discover", {"_meta": self._meta()})
            first.done.wait(min(PROBE, seconds))
            if self._discovered(first, end):
                return
        self._use(False, "")
        hello = self.wire.ask("initialize", {"protocolVersion": wire.LEGACY[0], "capabilities": {}, "clientInfo": wire.CLIENT})
        while not hello.done.wait(0.05) and time.monotonic() < end:
            pass
        if not hello.done.is_set():
            raise wire.TimedOut(seconds)
        if hello.error:
            while first and not first.done.is_set() and not isinstance(hello.error, wire.Gone) and time.monotonic() < end:
                first.done.wait(0.05)
            if first and first.ok():
                self._use(True, wire.MODERN[0])
                if self._discovered(first, end):
                    return
            raise hello.error
        found = hello.result
        version = str(found.get("protocolVersion") or "")
        if version not in wire.LEGACY:
            raise wire.McpError(f"The server speaks MCP version {version or '(none)'}, which this app does not know.")
        self._use(False, version)
        self.caps = found.get("capabilities") or {}
        self.instructions = str(found.get("instructions") or "")
        self.about = _name(found.get("serverInfo"))
        self.wire.tell("notifications/initialized")
        if (self.caps.get("tools") or {}).get("listChanged") and self.wire.kind == "http":
            self.wire.listen()

    def _discovered(self, slot, end: float) -> bool:
        """True: a new server, and a version we both know. False: go on with the old greeting."""
        for _try in range(2):
            if not slot.done.is_set():
                return False
            error = slot.error
            if error is None:
                known = [v for v in wire.MODERN if v in (slot.result.get("supportedVersions") or [])]
                if not known:
                    return False                  # it has no new version in common with us; perhaps an old one
                self._use(True, known[0])
                self.caps = slot.result.get("capabilities") or {}
                self.instructions = str(slot.result.get("instructions") or "")
                self.about = _name((slot.result.get("_meta") or {}).get("io.modelcontextprotocol/serverInfo"))
                if (self.caps.get("tools") or {}).get("listChanged"):
                    self.wire.ask("subscriptions/listen", {"_meta": self._meta(), "notifications": {"toolsListChanged": True}})
                return True
            if isinstance(error, wire.HttpFail) and error.status in (401, 403) or isinstance(error, wire.Gone):
                raise error                       # a key is missing or nobody is there: the old greeting would not help
            if not (isinstance(error, wire.RpcError) and error.code in wire.MODERN_ERRORS):
                return False
            offered = (error.data or {}).get("supported") if isinstance(error.data, dict) else None
            known = [v for v in wire.MODERN if v in (offered or [])]
            if not known:
                if any(v in wire.LEGACY for v in offered or []):
                    return False
                raise wire.McpError(f"The server only speaks MCP versions this app does not know: {', '.join(map(str, offered or [])) or error}.")
            self._use(True, known[0])
            slot = self.wire.ask("server/discover", {"_meta": self._meta()})
            slot.done.wait(max(0.1, min(PROBE, end - time.monotonic())))
        return False

    # ---------- the tools ----------
    def tools(self, seconds: float) -> list[dict]:
        """Every tool the server offers, page by page."""
        out, cursor, seen, end = [], None, set(), time.monotonic() + seconds
        self.left_out = []
        for _page in range(PAGES):
            params = {"cursor": cursor} if cursor else {}
            if self.modern:
                params["_meta"] = self._meta()
            found = self.wire.wait(self.wire.ask("tools/list", params), max(1.0, end - time.monotonic()))
            for tool in found.get("tools") or []:
                if not isinstance(tool, dict) or not str(tool.get("name") or ""):
                    continue
                schema = tool.get("inputSchema") if isinstance(tool.get("inputSchema"), dict) else {}
                bad = httpwire.refused(schema) if self.modern and self.wire.kind == "http" else ""
                if bad:
                    self.left_out.append(f"{tool['name']}: {bad}")
                    continue
                out.append({"name": str(tool["name"]), "title": str(tool.get("title") or ""), "description": str(tool.get("description") or ""),
                            "inputSchema": schema, "annotations": tool.get("annotations") if isinstance(tool.get("annotations"), dict) else {}})
            cursor = found.get("nextCursor")
            if not cursor or cursor in seen or len(out) >= TOOLS:
                break
            seen.add(cursor)
        self.schemas = {t["name"]: t["inputSchema"] for t in out}
        return out[:TOOLS]

    def call(self, name: str, args: dict, seconds: float, most: float, hold: bool = False) -> dict:
        params = {"name": name, "arguments": args, "_meta": self._meta({"progressToken": 0})}
        more = httpwire.headers_for(self.schemas.get(name), args) if self.modern and self.wire.kind == "http" else None
        found = self.wire.wait(self.wire.ask("tools/call", params, more), seconds, most, hold)
        return self.read(found)

    @staticmethod
    def read(found: dict) -> dict:
        if found.get("resultType") == "input_required":
            asks = [str((r.get("params") or {}).get("message") or r.get("method")) for r in (found.get("inputRequests") or {}).values() if isinstance(r, dict)]
            raise wire.McpError("The tool wants something from the user before it goes on, and this app cannot pass that on: " + "; ".join(asks)[:500])
        return found

    def close(self) -> None:
        self.wire.close()


def _name(info) -> str:
    return " ".join(str(info.get(k) or "") for k in ("title", "name", "version")).strip()[:120] if isinstance(info, dict) else ""
