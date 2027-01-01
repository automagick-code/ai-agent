"""What the extension in his browser calls (extension/worker.js): it asks for an order, and it brings the answer. Every question is signed, and so is what it gets back (core/ext_lock.py). This opens nothing else of the app."""
from __future__ import annotations

import json
import logging
import secrets
from pathlib import Path
from types import SimpleNamespace

from core import bridge, ext_lock, logins, my_details, options, site_check, site_forget, site_mine, site_parts, site_rules, timers


def ready(app, port: int) -> None:
    try:
        ext_lock.prepare(app.base, port)
    except OSError as exc:                            # the app works without it
        logging.getLogger("web").warning("the extension's code was not written: %s", exc)


def _old(app, path: str, head) -> bool:
    """The extension of before 12-26 (version 1.1, with a key in a file): all it is told is to load itself anew."""
    file = Path(app.base) / "config" / "browser_extension_key"
    given = str(head.get("X-Ext-Key") or "")
    return path == "/ext/poll" and len(given) >= 32 and file.is_file() and secrets.compare_digest(given.encode(), file.read_text(encoding="utf-8").strip().encode())


def answer(app, path: str, head, text: str) -> tuple[str, str] | None:
    """(the answer, its sign), None = not allowed. A website always sends its own address as the origin, so it never gets in."""
    if not str(head.get("Origin") or "").startswith("chrome-extension://"):
        return None
    try:
        body = json.loads(text or "{}")
        assert isinstance(body, dict)
    except (ValueError, AssertionError):
        raise ValueError("Invalid JSON request.") from None
    if path == "/ext/pair":
        try:
            return json.dumps(ext_lock.pair(app.base, body)), ""
        except PermissionError:
            return None
    if _old(app, path, head):
        return json.dumps({"reload": True}), ""
    key = ext_lock.opened(app.base, path, head, text)
    if not key:
        return None
    said = json.dumps(route(app, path, body))
    return said, ext_lock.answer(key, head.get("X-Ext-Nonce"), said)


def route(app, path: str, body: dict) -> dict:
    if path == "/ext/poll":
        got = bridge.poll(app.base, body.get("browser") or "", body.get("version") or "")
        opt = options.Options(app.settings.load())
        return {**got, "learn": my_details.way(app.base) == "all", "logins": logins.sites(app.base) if opt("logins.fill") is True else [], "forget": site_forget.anywhere(app.base, opt), "mine": site_mine.on(app.base, opt)}
    if path == "/ext/forget":                         # one of its tabs came to a website: does it clean up behind itself there?
        return site_forget.of(app.base, options.Options(app.settings.load()), str(body.get("site") or ""))
    if path == "/ext/cleaned":
        site_forget.done(app.base, str(body.get("site") or "")[:200], int(body.get("cookies") or 0), body.get("whole") is True, body.get("his") is True)
        return {"ok": True}
    if path == "/ext/closed":                         # HE closed the last tab of a website (extension/mine.js)
        return site_mine.closed(app.base, options.Options(app.settings.load()), str(body.get("site") or ""), body.get("maybe") is True)
    if path == "/ext/signed":                         # he is signed in there: the name of the website, nothing else
        site_mine.signed(app.base, str(body.get("site") or ""))
        return {"ok": True}
    if path == "/ext/emptied":
        site_mine.done(app.base, str(body.get("site") or ""), int(body.get("cookies") or 0), "clean" if body.get("how") == "clean" else "show")
        return {"ok": True}
    if path == "/ext/login":                          # his click on the key in a password box (extension/fill.js)
        return {"logins": logins.for_him(app.base, str(body.get("site") or "")) if options.Options(app.settings.load())("logins.fill") is True else []}
    if path == "/ext/site":                           # one of its tabs goes to another website: may it stay there? (core/site_check.py)
        may = SimpleNamespace(base=app.base, chat_id="", opt=options.Options(app.settings.load()))
        try:
            name = site_rules.clean(str(body.get("site") or ""))
            return {"stop": bool(site_check.warned(app.base, name)) or not (site_rules.fits(name, site_rules.listed(app.base)) or site_check.goes(may, name))}
        except ValueError:                            # a page of the job on this PC
            return {"stop": False}
    if path == "/ext/learned":                        # what he typed into a form himself (extension/learn.js)
        if my_details.way(app.base) == "all":
            site = str(body.get("site") or "")
            if my_details.typed(app.base, str(body.get("what") or ""), body.get("value"), site) and options.Options(app.settings.load())("notice.on") is True:
                timers.toast("Symphony", f"You filled in a form on {site[:80]}. Shall it remember that? Gear, Computer use, Browser.")
        return {"ok": True}
    if path == "/ext/taught":                         # learning mode: he pointed at something and said what it is (extension/teach.js)
        try:
            site_parts.put(app.base, str(body.get("site") or ""), body)
            return {"ok": True}
        except ValueError as exc:
            return {"ok": False, "why": str(exc)}
    if path == "/ext/answer":
        bridge.answer(str(body.get("id") or ""), body)
        return {"ok": True}
    raise ValueError("Not found.")
