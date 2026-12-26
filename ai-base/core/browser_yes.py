"""Did he say yes in the chat already? allowed_by_words(request, chat) -> ("yes" or "ask", why). The security bot decides (core/guard.py); it hears only what he typed himself.

Only for two things: working on a website in this chat, and using one kept login. Paying, sending, posting, accounts and terms are always asked in the box.
"ask", an error, or the switch of the bot off: the normal box in the chat. What he took back on the page is asked in the box again, whatever he wrote before."""
from __future__ import annotations

import json
import threading
from pathlib import Path

from . import guard

_lock = threading.Lock()


def _file(base) -> Path:
    return Path(base) / "config" / "browser_back.json"


def _back(base) -> list[str]:
    try:
        rows = json.loads(_file(base).read_text(encoding="utf-8"))
        return [str(x) for x in rows] if isinstance(rows, list) else []
    except FileNotFoundError:
        return []


def _save(base, rows: list[str]) -> None:
    file = _file(base)
    file.parent.mkdir(parents=True, exist_ok=True)
    temp = file.with_suffix(".tmp")
    temp.write_text(json.dumps(rows[-500:], ensure_ascii=False), encoding="utf-8")
    temp.replace(file)


def taken_back(base, name: str) -> None:
    """name: a website, or the id of a kept password."""
    with _lock:
        _save(base, [*(x for x in _back(base) if x != name), name])


def given(base, name: str) -> None:
    """He said yes in the box: from now on his words count again."""
    with _lock:
        rows = _back(base)
        if name in rows:
            _save(base, [x for x in rows if x != name])


def allowed_by_words(request: dict, chat: str, base) -> tuple[str, str]:
    """request: {"kind": "site", "host"} or {"kind": "login", "host", "name", "id"}. Takes seconds: approvals.wait() calls it on the side."""
    try:
        kind, host = request["kind"], request["host"]
        if (request.get("id") or host) in _back(base):
            return "ask", "you took this back on the tab Browser"
        text = f"work on the website https://{host}" if kind == "site" else f"log in at https://{host} with the kept login {request['name']!r}" if kind == "login" else ""
        if not text or "xn--" in host:
            return "ask", "this is always asked"
        answer, why = guard.clearly_allowed(text, chat, kind)
        return ("yes" if answer == "yes" else "ask"), str(why)
    except Exception as exc:                          # whatever went wrong: he is asked
        return "ask", f"the look at your words did not work ({type(exc).__name__})"


def spare(request: dict, chat: str, base) -> dict:
    """What goes along with the box (approvals.wait): it stays away when he said yes in the chat."""
    def look() -> tuple[bool, str, str]:
        answer, why = allowed_by_words(request, chat, base)
        return answer == "yes", why, f"this may be done on {request.get('host')}"
    return {"guard": look}
