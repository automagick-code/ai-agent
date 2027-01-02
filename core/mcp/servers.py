"""The servers that run: start, stop, start again after a crash, and what to say when something goes wrong.
A server starts by itself at the first call. Nothing here can hang: every wait has a limit."""
from __future__ import annotations

import threading
import time
from pathlib import Path

from . import client, config, deck, httpwire, stdio, wire

CRASHES, WITHIN = 3, 300         # so many crashes in so many seconds: leave it off until the user starts it
OLD = 300                        # a tool list older than this is asked again before a call
WORDS = {"new": "not started yet", "starting": "starting...", "running": "running", "stopped": "stopped", "failed": "could not start",
         "crashed": "stopped by itself; it starts again at the next call"}


class Server:
    def __init__(self, base: Path, name: str) -> None:
        self.base, self.name = base, name
        self.state, self.error, self.began = "new", "", 0.0
        self.session: client.Session | None = None
        self.lock = threading.RLock()             # one start at a time
        self.crashes: list[float] = []
        self.listed, self.stale, self.found, self.old_only, self._making = 0.0, True, {}, False, None
        self.began_with: dict = {}                # the settings it was started with

    @property
    def log(self) -> Path:
        return self.base / "logs" / "mcp" / f"{self.name}.log"

    def conf(self) -> dict:
        conf = config.load(self.base).get(self.name)
        if not conf:
            raise ValueError(f"There is no MCP server called {self.name}.")
        return conf

    # ---------- start ----------
    def _link(self, conf: dict, opt, kind: str = ""):
        if conf.get("url"):
            headers = {k: stdio.expand(v, stdio.os.environ) for k, v in (conf.get("headers") or {}).items()}
            return (httpwire.OldSse if kind == "sse" else httpwire.Http)(conf["url"], headers)
        return stdio.Stdio(conf, opt, self.log)

    def _talk(self, conf: dict, opt, seconds: float, kind: str = "") -> client.Session:
        link = self._making = self._link(conf, opt, kind)
        link.on_note = self._noted
        session = client.Session(link, self.old_only)
        try:
            if kind == "sse":
                link.ready(min(seconds, 20))
            session.connect(seconds)
        except BaseException:
            link.close()
            raise
        return session

    def start(self, opt) -> None:
        """Runs until it is ready or has failed. ValueError says why, in words for the user."""
        with self.lock:
            if self.session and not self.session.wire.broken:
                return
            conf = self.began_with = self.conf()
            limit = float(conf.get("start_seconds") or opt("mcp.start"))
            self.state, self.error, self.began = "starting", "", time.time()
            end = time.monotonic() + limit
            session = None
            try:
                try:
                    session = self._talk(conf, opt, limit, conf.get("type") or "")
                except wire.Gone:
                    if conf.get("url") or self.old_only or self.state != "starting":
                        raise
                    self.old_only = True              # some old programs end when they are asked something before the greeting
                    session = self._talk(conf, opt, max(5.0, end - time.monotonic()))
                except (wire.HttpFail, wire.RpcError) as exc:
                    if conf.get("url") and not conf.get("type") and getattr(exc, "status", 0) in (400, 404, 405):
                        try:
                            session = self._talk(conf, opt, max(5.0, end - time.monotonic()), "sse")
                        except wire.McpError:
                            raise exc from None
                    else:
                        raise
                session.wire.on_down = lambda why, s=session: self._down(s, why)
                if session.wire.broken:
                    raise wire.Gone("It stopped right after the start.")
                self.session = session
                self.refresh(max(5.0, end - time.monotonic()))
                if self.state != "starting":
                    raise wire.Gone("It was stopped.")
                self.state = "running"
            except (wire.McpError, OSError) as exc:
                self.session = None
                link = session.wire if session else self._making
                if session:
                    session.close()
                if self.state == "stopped":
                    raise ValueError(f"{self.name} was stopped.") from None
                self.state, self.error = "failed", self._why(exc, conf, limit, link)
                raise ValueError(f"The MCP server {self.name} could not start. {self.error}") from exc
            finally:
                self._making = None

    def _why(self, exc: Exception, conf: dict, limit: float, link) -> str:
        if isinstance(exc, wire.TimedOut):
            said = (f"It did not answer within {limit:g} seconds. The first start can take long, because programs like npx and uvx download it first: try again, "
                    f"or raise \"Time limit for starting\" for this server on the Tools page, MCP.")
        elif isinstance(exc, wire.HttpFail) and exc.status in (401, 403):
            said = (f"The address wants a key (HTTP {exc.status}). Put it under \"Keys for the address\", mostly as  Authorization: Bearer YOUR_KEY. "
                    "Signing in through the browser is not supported by this app.")
        elif isinstance(exc, wire.HttpFail) and 300 <= exc.status < 400:
            said = f"The address has moved{' to ' + exc.where if exc.where else ''}. Change the address if you trust the new one."
        else:
            said = str(exc)
        if isinstance(link, stdio.Stdio):
            if link.garbage and not isinstance(exc, wire.RpcError):
                said += f" It writes ordinary text where only messages belong, for example: \"{link.first_garbage}\". Perhaps this is not an MCP server, or it needs another option."
            last = link.said()
            if last:
                said += f"\nThe last lines it wrote:\n{last}"
        return said

    # ---------- while it runs ----------
    def _noted(self, message: dict) -> None:
        if message.get("method") == wire.CHANGED:
            self.stale = True
            threading.Thread(target=self._again, daemon=True).start()

    def _again(self) -> None:
        """The server says its tools changed: look, so the page shows it. A call looks by itself anyway."""
        time.sleep(0.2)                           # several at once: one look
        try:
            with self.lock:
                if self.stale and self.state == "running":
                    self.refresh(30)
        except (ValueError, OSError):
            pass

    def refresh(self, seconds: float = 30) -> None:
        self.stale = False
        try:
            tools = self.session.tools(seconds)
        except wire.McpError:
            self.stale = True
            raise
        self.listed = time.monotonic()
        self.found = deck.sync(self.base, self.name, tools)

    def _down(self, session, why: str) -> None:
        if self.session is not session:
            return
        self.session = None
        self.crashes = [t for t in self.crashes if time.monotonic() - t < WITHIN] + [time.monotonic()]
        said = session.wire.said() if isinstance(session.wire, stdio.Stdio) else ""
        self.state, self.error = "crashed", why + (f"\nThe last lines it wrote:\n{said}" if said else "")

    def ensure(self, opt) -> None:
        """Ready for a call: running, and with a tool list that is not old."""
        with self.lock:
            session = self.session
            if not session or session.wire.broken:
                recent = [t for t in self.crashes if time.monotonic() - t < WITHIN]
                if len(recent) >= CRASHES:
                    raise ValueError(f"The MCP server {self.name} stopped by itself {len(recent)} times in a short time, so the app leaves it off. "
                                     f"Do the job without it, and tell the user: Tools page, MCP, {self.name}, Start. {self.error}")
                self.start(opt)
            elif self.stale or time.monotonic() - self.listed > OLD:
                self.refresh(30)

    def call(self, tool: str, args: dict, seconds: float, opt, hold: bool = False) -> dict:
        most = max(float(opt("mcp.most")), seconds)
        session = self.session
        if not session:
            raise wire.Gone(self.error or "The server is not running.")
        try:
            return session.call(tool, args, seconds, most, hold)
        except wire.McpError as exc:
            again = (getattr(exc, "status", 0) == 404 and getattr(session.wire, "session", "")) or getattr(exc, "code", None) == -32020
            if again:                             # it forgot us, or wants other headers: neither ran the tool
                with self.lock:
                    if getattr(exc, "code", None) == -32020:
                        self.refresh(30)
                    else:
                        self.session = None
                        session.close()
                        self.start(opt)
                return self.session.call(tool, args, seconds, most, hold)
            if isinstance(exc, wire.Gone) and session.wire.kind != "stdio" and self.session is session and "Nothing answers" in str(exc):
                self.session, self.state, self.error = None, "crashed", str(exc)
            raise

    # ---------- stop ----------
    def stop(self) -> None:
        """Also in the middle of a start, so it does not wait for the lock."""
        making, session = self._making, self.session
        self.session, self.state, self.error, self.crashes = None, "stopped", "", []
        for link in {id(x): x for x in (making, session.wire if session else None) if x}.values():
            link.close()


# ---------- all of them ----------

_all: dict[tuple[str, str], Server] = {}
_lock = threading.Lock()


def get(base: Path, name: str) -> Server:
    with _lock:
        return _all.setdefault((str(base), name), Server(base, name))


def drop(base: Path, name: str) -> None:
    with _lock:
        server = _all.pop((str(base), name), None)
    if server:
        server.stop()


def stop_all(base: Path | None = None) -> None:
    """At the end of the app: all at the same time, and not longer than a few seconds."""
    with _lock:
        mine = [k for k in _all if base is None or k[0] == str(base)]
        rows = [_all.pop(k) for k in mine]
    threads = [threading.Thread(target=s.stop, daemon=True) for s in rows]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)
