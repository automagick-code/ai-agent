"""The line to the small extension in his own browser (the folder extension). It asks the app again and again whether there is something to do (web/api_ext.py); here the orders wait and the answers come back.

Who gets an order: ext_lock.py."""
from __future__ import annotations

import json
import secrets
import threading
import time
from pathlib import Path

from . import ext_lock

HOLD = 20                                             # seconds one question of the extension waits for an order
FRESH = 40                                            # so long after the last question it counts as there
NONE = ("The user's browser does not answer. Either it is closed, or the small extension of this app is not in it yet (it works in Brave, Chrome and Edge, not in Firefox; Computer use, Browser shows how, it takes a minute, once). "
        "Tell him that and stop with this part. Reading (web_fetch) and searching (web_search) work without it.")


class Gone(ValueError):
    """The browser or the tab is not there any more."""


_door = threading.Condition()
_orders: list[dict] = []
_answers: dict[str, dict] = {}
_seen = {"at": 0.0, "browser": "", "version": ""}


def newest(base) -> str:
    try:
        return str(json.loads((Path(base) / "extension" / "manifest.json").read_text(encoding="utf-8"))["version"])
    except (OSError, ValueError, KeyError):
        return ""


def there() -> bool:
    return time.monotonic() - _seen["at"] < FRESH and bool(_seen["at"])


def state(base) -> str:
    """there = the extension answers now; closed = it was connected on this PC before, so his browser is only closed; new = never yet, and all that needs it is gray (his word 12-30 20:51)."""
    return "there" if there() else "closed" if ext_lock.secret(base) else "new"


def status() -> dict:
    return {"there": there(), "browser": _seen["browser"] if there() else ""}


def poll(base, browser: str, version: str, hold: float = HOLD) -> dict:
    """The extension asks: is there something to do?"""
    if browser and browser != _seen["browser"]:
        from . import wake
        wake.remember(base, browser)
    with _door:
        _seen.update(at=time.monotonic(), browser=str(browser)[:40], version=str(version)[:20])
        _door.notify_all()
        if version and newest(base) and version != newest(base):
            return {"reload": True}                   # the app was updated: it loads itself anew
        end = time.monotonic() + hold
        while not _orders and (left := end - time.monotonic()) > 0:
            _door.wait(left)
        _seen["at"] = time.monotonic()
        return _orders.pop(0) if _orders else {}


def answer(id_: str, body: dict) -> None:
    with _door:
        if id_ in _answers:                           # nobody waits any more: thrown away
            _answers[id_] = {"ok": body.get("ok") is True, "value": body.get("value"), "error": str(body.get("error") or "")[:300]}
            _door.notify_all()


def call(do: str, timeout: float = 30, **args):
    """One order, and its answer. Gone: no browser, or the tab was closed."""
    from . import live
    order = {"id": secrets.token_hex(8), "do": do, "args": args}
    with _door:
        end = time.monotonic() + 6                    # just after a start it needs a moment to come back
        while not there() and (left := end - time.monotonic()) > 0:
            _door.wait(left)
        if not there():
            raise Gone(NONE)
        _orders.append(order)
        _answers[order["id"]] = {}
        _door.notify_all()
        end = time.monotonic() + timeout
        try:
            while not _answers[order["id"]]:
                if (left := end - time.monotonic()) <= 0 or live.stopped():
                    raise Gone(NONE) if not there() else ValueError("The browser did not finish this in time. Look at the page (op read) before you do anything again.")
                _door.wait(min(left, 1))
            got = _answers[order["id"]]
        finally:
            _answers.pop(order["id"], None)
            if order in _orders:
                _orders.remove(order)
    if got["ok"]:
        return got["value"]
    if got["error"] == "closed" or "No tab with id" in got["error"]:
        raise Gone("This tab was closed. Use op open to open the page again.")
    if got["error"] == "changed":
        raise ValueError("The user went on to another page meanwhile. Send op here again.")
    if got["error"] == "first":
        raise ValueError("There is no page before this one in this tab. Use op open with the address.")
    if got["error"] == "unknown":                     # an older extension does not have this step yet
        raise ValueError(f"The extension in the user's browser is an older version ({_seen['version'] or 'not known'}) and can not do this yet. Tell him: on the browser's page with extensions, press the round arrow at Symphony once. Until then use op read.")
    if "debugger is already attached" in got["error"]:
        raise ValueError("The developer tools are open on this tab (F12), or another program is connected to it, and the browser lets only one in. Ask the user to close them there, then try again. Do not open them yourself: the app does not need them.")
    raise ValueError(f"The browser can not do that on this page ({got['error'][:160]}). Some pages (the browser's own, its shop, PDF files) are closed to extensions.")
