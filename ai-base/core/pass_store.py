"""The locked passwords of the agent's browser (config/browser_passwords.json). The app types them; the model only knows an entry's name.

Locked by Windows for this user (core/secret_box.py). Only his page and his own yes in the chat add or tick one. Nothing here ever hands a password to a page, a log or a chat."""
from __future__ import annotations

import base64
import html
import json
import re
import secrets
import string
import threading
import time
import urllib.parse
from pathlib import Path

from . import secret_box, site_rules

_lock = threading.RLock()
_open: dict[str, str] = {}                            # sealed -> password, only in memory: to blot it out of page text
_typed: set[str] = set()                              # typed somewhere since the app started
BLOT = "(password hidden)"


def _file(base) -> Path:
    return Path(base) / "config" / "browser_passwords.json"


def _load(base) -> list[dict]:
    file = _file(base)
    if not file.is_file():
        return []
    try:
        rows = json.loads(file.read_text(encoding="utf-8"))
        return [r for r in rows if isinstance(r, dict) and r.get("id")]
    except (OSError, ValueError, TypeError, AttributeError):          # never go on with an empty list: the next save would wipe them all
        raise ValueError("The file with the kept passwords cannot be read. Nothing was changed.") from None


def _save(base, rows: list[dict]) -> None:
    file = _file(base)
    file.parent.mkdir(parents=True, exist_ok=True)
    temp = file.with_suffix(".tmp")
    temp.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    temp.replace(file)


def _unseal(row: dict) -> str:
    sealed = row.get("sealed") or ""
    if sealed not in _open:
        try:
            _open[sealed] = secret_box.open_(sealed)
        except Exception:                             # whatever went wrong: no details, they could hold something
            raise ValueError(f"Windows could not open the kept password {row.get('name')!r}.") from None
    return _open[sealed]


def listing(base) -> list[dict]:
    """For his page: everything but the password."""
    return [{k: r.get(k) for k in ("id", "name", "host", "user", "tick", "by", "time")} for r in _load(base)]


def check(password) -> None:
    if not isinstance(password, str) or not 4 <= len(password) <= 500 or "\n" in password:
        raise ValueError("The password is empty, too short or too long.")


def _seal(password: str) -> str:
    try:
        return secret_box.seal(password)
    except Exception:
        raise ValueError("Windows could not lock this password, so it was not kept.") from None


def add(base, name: str, site: str, user: str, password: str, tick: bool = False, by: str = "you") -> dict:
    name, host = " ".join(str(name or "").split())[:60], site_rules.typed(site)
    if not name:
        raise ValueError("Give it a short name, such as: my forum.")
    check(password)
    with _lock:
        rows = _load(base)
        if any(r["name"].lower() == name.lower() for r in rows):
            raise ValueError("There is already one with this name. Take another name, or remove the old one first.")
        row = {"id": secrets.token_hex(6), "name": name, "host": host, "user": str(user or "").strip()[:200], "sealed": _seal(password), "tick": tick is True, "by": by, "time": time.time()}
        _save(base, [*rows, row])
    return row


def hush(password: str) -> None:
    """This one is blotted out of every text from now on, kept or not."""
    _typed.add(password)


def same(base, host: str, user: str, password: str) -> bool:
    try:
        return any(r["host"] == host and r["user"] == user and r.get("tick") is True and _unseal(r) == password for r in _load(base))
    except ValueError:
        return False


def keep(base, host: str, user: str, password: str) -> dict:
    """The login he just used himself, with the tick; a new password takes the place of the old one."""
    check(password)
    with _lock:
        rows, user = _load(base), user.strip()[:200]
        row = next((r for r in rows if r["host"] == host and r["user"] == user), None)
        if row:
            row |= {"sealed": _seal(password), "tick": True, "time": time.time()}
            _save(base, rows)
            return row
        names, first = {r["name"].lower() for r in rows}, site_rules.entry(host)[:60]
        return add(base, next(n for n in (first, f"{first} {user}"[:60], *(f"{first[:50]} {i}" for i in range(2, 1000))) if n.lower() not in names), "https://" + host, user, password, tick=True)


def tick(base, id_: str, on: bool) -> None:
    with _lock:
        rows = _load(base)
        for r in rows:
            if r["id"] == id_:
                r["tick"] = on is True
        _save(base, rows)


def remove(base, id_: str) -> None:
    with _lock:
        _save(base, [r for r in _load(base) if r["id"] != id_])


def find(base, name: str) -> dict:
    """An entry by its name. The tick is looked at in browse_gate.py, and once more in take()."""
    rows, name = _load(base), " ".join(str(name or "").split()).lower()
    row = next((r for r in rows if r["name"].lower() == name), None)
    if not row:
        raise ValueError(f"There is no kept password called {name!r}. The page text says which there are for a website. The user adds them on Tools > Browser; never ask him for a password in the chat.")
    return row


def names_for(base, host: str) -> list[str]:
    return [f"{r['name']}" + (f" (user name {r['user']})" if r.get("user") else "") + ("" if r.get("tick") is True else ", not ticked yet: the user is asked when you use it") for r in _load(base) if r["host"] == host]


def take(base, row: dict) -> str:
    """For the typing itself (own_page.py), nowhere else."""
    now = next((r for r in _load(base) if r["id"] == row["id"]), {})
    if now.get("tick") is not True:
        raise ValueError("This password is not ticked any more.")
    secret = _unseal(now)
    _typed.add(secret)
    return secret


def fresh(most: int = 0) -> str:
    """A new password: letters, digits and a sign, none that look alike. most: the longest the box takes."""
    size = min(20, most) if most and most > 0 else 20
    if size < 8:
        raise ValueError("This box takes less than 8 characters. That is no password box.")
    pools = ("abcdefghijkmnopqrstuvwxyz", "ABCDEFGHJKLMNPQRSTUVWXYZ", "23456789", "!-_")
    while True:
        made = "".join(secrets.choice(string.ascii_letters + string.digits + "!-_") for _ in range(size))
        if all(any(c in pool for c in made) for pool in pools) and not re.search(r"[lIO01]", made) and made[0].isalnum():
            return made


def hide(base, text: str, host: str = "") -> str:
    """Blots every password that was typed, or belongs to this website, out of a text, also as it stands in an address or in code."""
    found = set(_typed)
    try:
        for row in _load(base):
            if host and row["host"] in (host, "www." + host, site_rules.entry(host)):
                found.add(_unseal(row))
    except ValueError:
        pass
    every: set[str] = set()
    for secret in found:
        raw = secret.encode("utf-8")
        every |= {secret, " ".join(secret.split()), urllib.parse.quote(secret, safe=""), urllib.parse.quote(secret), urllib.parse.quote(secret, safe="!'()*~"), urllib.parse.quote_plus(secret), html.escape(secret), json.dumps(secret)[1:-1],
                  json.dumps(secret, ensure_ascii=False)[1:-1], base64.b64encode(raw).decode().rstrip("="), base64.urlsafe_b64encode(raw).decode().rstrip("="), raw.hex(), secret[::-1]}
    ways = "|".join(re.escape(w) for w in sorted(filter(None, every), key=len, reverse=True))
    return re.sub(ways, BLOT, str(text), flags=re.I) if ways else str(text)
