"""What both ways of talking to an MCP server share: JSON-RPC messages, waiting for an answer with a time limit, and the words for what went wrong.

Protocol: modelcontextprotocol.io, revision 2026-07-28 (every request stands alone) and the older ones that start with "initialize"."""
from __future__ import annotations

import itertools
import threading
import time

MODERN = ("2026-07-28",)
LEGACY = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
MODERN_ERRORS = {-32020, -32021, -32022}          # wrong headers, missing capability, unsupported version: only new servers say these
CLIENT = {"name": "local-agent", "version": "1.0"}
BIGGEST = 64_000_000                              # one answer; more than this is not read
CHANGED = "notifications/tools/list_changed"


class McpError(ValueError):
    """Something the model or the user can read."""


class TimedOut(McpError):
    """No answer in time. progress: what the server last said about it."""

    def __init__(self, seconds: float, progress: str = "", most: bool = False) -> None:
        super().__init__(f"no answer within {seconds:g} seconds")
        self.seconds, self.progress, self.most = seconds, progress, most


class Quiet(TimedOut):
    """It took long, and nothing was stopped: whoever asked with hold keeps the question (waiting.py)."""

    def __init__(self, seconds: float, slot, line, began: float) -> None:
        super().__init__(seconds, slot.progress)
        self.slot, self.wire, self.began = slot, line, began


class Gone(McpError):
    """The program stopped, or the connection broke, before the answer came."""


class RpcError(McpError):
    """The server answered with an error."""

    def __init__(self, error: dict) -> None:
        error = error if isinstance(error, dict) else {"message": str(error)}
        super().__init__(str(error.get("message") or "unknown error"))
        self.code, self.data = error.get("code"), error.get("data")


class HttpFail(McpError):
    def __init__(self, status: int, text: str = "", where: str = "") -> None:
        super().__init__(f"HTTP {status}" + (f": {text[:300]}" if text else ""))
        self.status, self.where = status, where


class Slot:
    """One question that waits for its answer."""

    def __init__(self, id_) -> None:
        self.id, self.done = id_, threading.Event()
        self.result, self.error = None, None
        self.heard, self.progress = time.monotonic(), ""

    def finish(self, result=None, error: Exception | None = None) -> None:
        if not self.done.is_set():
            self.result, self.error = result, error
            self.done.set()

    def ok(self) -> bool:
        return self.done.is_set() and self.error is None


class Wire:
    """A connection. The two kinds are in stdio.py and httpwire.py; they call deliver() for what comes in and down() when it breaks."""
    kind = ""

    def __init__(self) -> None:
        self.slots: dict = {}
        self.numbers, self.lock = itertools.count(1), threading.Lock()
        self.on_note = lambda message: None       # a message that is not an answer
        self.on_down = lambda why: None
        self.answer_requests = False              # only old servers may ask us something (ping)
        self.closed = self.broken = False

    # what each kind does itself
    def send(self, message: dict, headers: dict | None = None) -> None:
        raise NotImplementedError

    def drop(self, id_, why: str) -> None:
        """Tell the server that nobody waits for this any more."""

    def close(self) -> None:
        raise NotImplementedError

    def ask(self, method: str, params: dict | None = None, headers: dict | None = None) -> Slot:
        slot = Slot(next(self.numbers))
        if "progressToken" in ((params or {}).get("_meta") or {}):
            params["_meta"]["progressToken"] = slot.id        # its progress reports carry the question's own number
        with self.lock:
            self.slots[slot.id] = slot
        if self.closed or self.broken:
            self.end(slot.id, error=Gone("The connection is closed."))
            return slot
        self.send({"jsonrpc": "2.0", "id": slot.id, "method": method, "params": params or {}}, headers)
        return slot

    def tell(self, method: str, params: dict | None = None) -> None:
        self.send({"jsonrpc": "2.0", "method": method, **({"params": params} if params else {})})

    def forget(self, slot: Slot, why: str) -> None:
        """Nobody waits for it any more, and the server hears that."""
        with self.lock:
            self.slots.pop(slot.id, None)
        self.drop(slot.id, why)

    def wait(self, slot: Slot, seconds: float, most: float | None = None, hold: bool = False):
        """hold: when the time is over the question stays open (Quiet). The answer. seconds counts from the last sign of life: a server that reports progress is not cut off, until most is reached."""
        start = time.monotonic()
        most = max(most or seconds, seconds)
        slot.heard = max(slot.heard, start)
        while True:
            now = time.monotonic()
            left = min(slot.heard + seconds, start + most) - now
            if slot.done.wait(max(left, 0)):
                if slot.error:
                    raise slot.error
                return slot.result
            now = time.monotonic()
            if now >= start + most or now >= slot.heard + seconds:
                if hold:
                    raise Quiet(now - start, slot, self, start)
                self.forget(slot, f"no answer within {seconds:g} seconds")
                raise TimedOut(most if now >= start + most else seconds, slot.progress, most > seconds and now >= start + most)

    def end(self, id_, result=None, error: Exception | None = None) -> None:
        with self.lock:
            slot = self.slots.pop(id_, None)
        if slot:
            slot.finish(result, error)

    def deliver(self, message) -> None:
        """One message from the server."""
        if isinstance(message, list):             # revision 2025-03-26 allowed several in one
            for one in message:
                self.deliver(one)
            return
        if not isinstance(message, dict):
            return
        method, id_ = message.get("method"), message.get("id")
        if method and id_ is not None:            # the server asks us something
            if self.answer_requests:
                answer = {"result": {}} if method == "ping" else {"error": {"code": -32601, "message": f"{method} is not supported by this client"}}
                self.send({"jsonrpc": "2.0", "id": id_, **answer})
        elif method:
            params = message.get("params") if isinstance(message.get("params"), dict) else {}
            if method == "notifications/progress":
                self._progress(params)
            else:
                self.on_note(message)
        elif "error" in message:
            self.end(id_, error=RpcError(message["error"]))
        elif "result" in message:
            self.end(id_, result=message["result"] if isinstance(message["result"], dict) else {})

    def _progress(self, params: dict) -> None:
        with self.lock:
            slot = self.slots.get(params.get("progressToken"))
        if slot:
            slot.heard = time.monotonic()
            done, total = params.get("progress"), params.get("total")
            slot.progress = " ".join(str(x) for x in (f"{done} of {total}" if total else done, params.get("message")) if x not in (None, ""))[:200]

    def down(self, why: str) -> None:
        """The connection is gone: everybody who waits hears it now."""
        with self.lock:
            if self.broken:
                return
            self.broken = True
            slots, self.slots = list(self.slots.values()), {}
        for slot in slots:
            slot.finish(error=Gone(why))
        if not self.closed:
            self.on_down(why)
