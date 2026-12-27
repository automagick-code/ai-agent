"""Passwords for websites and programs, kept by the app and locked by Windows (config/logins.json). The model never sees one: it says where, the app types it, and only into a password box of the website or the program it belongs to.
For a new account the app makes one up after rules nearly every website takes; how long and which signs is his to set (page Passwords)."""
from __future__ import annotations

import json
import re
import secrets
import threading
import time
from pathlib import Path

from . import ext_lock, site_rules

LOWER, UPPER, DIGITS = "abcdefghijkmnopqrstuvwxyz", "ABCDEFGHJKLMNPQRSTUVWXYZ", "23456789"      # none that look alike
_lock = threading.RLock()
_copied = {"text": "", "at": 0.0}


def _file(base) -> Path:
    return Path(base) / "config" / "logins.json"


def rows(base) -> list[dict]:
    try:
        data = json.loads(_file(base).read_text(encoding="utf-8"))["rows"]
        return [r for r in data if isinstance(r, dict) and r.get("name") and r.get("sealed")]
    except (OSError, ValueError, KeyError, TypeError):
        return []


def _save(base, new: list[dict]) -> None:
    ext_lock._write(_file(base), {"rows": new})


def view(base) -> list[dict]:
    """For the page: everything but the password."""
    return [{k: r.get(k) for k in ("id", "name", "user", "made", "used", "ask", "own")} for r in rows(base)]


def place(text) -> str:
    """A website (example.com) or a program (steam), as it is kept."""
    text = str(text or "").strip().lower()
    if re.search(r"\.[a-z]{2,}(?:[/:]|$)", text) and not text.endswith(".exe") and "\\" not in text:
        return site_rules.entry(site_rules.typed(text))
    name = re.split(r"[\\/]", text)[-1].removesuffix(".exe").strip()
    if not re.fullmatch(r"[\w .+\-]{1,60}", name):
        raise ValueError("Write the website (example.com) or the name of the program (steam).")
    return name


def put(base, name, user, text, own: bool = False) -> dict:
    """own: made up by the app. The same place and user name again = the new password; the one before is kept as "old" until the next change."""
    name, user, text = place(name), " ".join(str(user or "").split())[:120], str(text or "")
    if not 1 <= len(text) <= 200 or re.search(r"[\x00-\x1f\x7f]", text):
        raise ValueError("That is no password: 1 to 200 characters on one line.")
    with _lock:
        all_ = rows(base)
        row = next((r for r in all_ if (r["name"], str(r.get("user") or "").lower()) == (name, user.lower())), None)
        if row is None:
            all_.append(row := {"id": secrets.token_hex(6), "name": name, "user": user, "ask": True})
        else:
            row["old"] = row["sealed"]
        row.update(sealed=ext_lock.seal(text), made=time.time(), own=own)
        _save(base, all_)
        return row


def change(base, id_, **what) -> None:
    with _lock:
        all_ = rows(base)
        for r in all_:
            if r["id"] == id_:
                r.update(what)
        _save(base, all_)


def edit(base, id_, name, user, text: str = "") -> None:
    """His change of an entry. An empty password = that one stays."""
    name, user = place(name), " ".join(str(user or "").split())[:120]
    if text and (len(text) > 200 or re.search(r"[\x00-\x1f\x7f]", text)):
        raise ValueError("That is no password: 1 to 200 characters on one line.")
    with _lock:
        all_ = rows(base)
        row = next((r for r in all_ if r["id"] == id_), None)
        if not row:
            raise ValueError("This one is gone.")
        if any(r is not row and (r["name"], str(r.get("user") or "").lower()) == (name, user.lower()) for r in all_):
            raise ValueError("There is one for this place and user name already.")
        row.update(name=name, user=user)
        if text:
            row.update(old=row["sealed"], sealed=ext_lock.seal(text), made=time.time(), own=False)
        _save(base, all_)


def show(base, id_) -> str:
    """For his eyes, on his click on the page."""
    row = next((r for r in rows(base) if r["id"] == id_), None)
    if not row:
        raise ValueError("This one is gone.")
    return text_of(row)


def sites(base) -> list[str]:
    return sorted({r["name"] for r in rows(base) if "." in r["name"]})


def for_him(base, host: str) -> list[dict]:
    """His click on the key in a password box of this website."""
    mine = [r for r in rows(base) if "." in r["name"] and site_rules.fits(str(host), [r["name"]])]
    for r in mine:
        change(base, r["id"], used=time.time())
    return [{"user": r.get("user") or "", "text": text_of(r)} for r in mine][:10]


def remove(base, id_) -> None:
    with _lock:
        _save(base, [r for r in rows(base) if r["id"] != id_])


def find(base, name: str, user: str = "", site: bool = False) -> dict:
    """The one that belongs here. ValueError in words for the model when there is none, or several."""
    mine = [r for r in rows(base) if (site_rules.fits(name, [r["name"]]) if site else r["name"] == name)]
    if user:
        mine = [r for r in mine if str(r.get("user") or "").lower() == user.strip().lower()]
    if not mine:
        raise ValueError(f"The app keeps no password for {name}{f' and the user name {user}' if user else ''}. The user can put it in under Passwords; or he signs in himself. Never ask for a password in the chat.")
    if len(mine) > 1:
        raise ValueError(f"The app keeps several for {name}: {', '.join(str(r.get('user') or 'without a user name') for r in mine)}. Say which one (text: the user name); do not know it: ask the user.")
    return mine[0]


def text_of(row: dict) -> str:
    try:
        return ext_lock.unseal(row["sealed"])
    except (ext_lock.secret_box.SecretError, ValueError):
        raise ValueError("Windows could not open this kept password. The user has to put it in again under Passwords.") from None


def make(opt, rules: str = "", most: int = 0) -> str:
    """rules: what the website says it wants, such as "8 to 12, letters and numbers only"."""
    length, signs = int(opt("logins.length")), "".join(dict.fromkeys(c for c in str(opt("logins.signs")) if c.isascii() and c.isprintable() and not c.isalnum() and c != " "))
    numbers = [int(n) for n in re.findall(r"\d+", rules)]
    fits = [n for n in numbers if 6 <= n <= 128]
    if fits:
        length = max(fits) if len(fits) > 1 or re.search(r"most|max|up to|exact", rules, re.I) else max(length, fits[0])
    if re.search(r"(?:no|without|not? allowed\w*) (?:any )?(?:special|sign|symbol|punct)|(?:letters|alphanumeric)[\w ]* only|only (?:letters|alphanumeric)", rules, re.I):
        signs = ""
    length = max(8 if not fits else 4, min(length, most or 128))
    sets = [LOWER, UPPER, DIGITS, *([signs] if signs else [])]
    letters = [secrets.choice(s) for s in sets]
    while len(letters) < length:                      # one sign is enough: some websites do not like more
        letters.append(secrets.choice(LOWER + UPPER + DIGITS))
    first = letters.pop(secrets.randbelow(2))         # begins with a letter
    secrets.SystemRandom().shuffle(letters)
    return first + "".join(letters)


def fresh(base, host: str, user: str, opt, rules: str = "", most: int = 0) -> dict:
    """For a new account: made up and kept before it is typed, so it can not be lost. Asked again within the hour for the same account, it is the same one, unless the website wants other rules."""
    old = next((r for r in rows(base) if r["name"] == host and str(r.get("user") or "").lower() == user.lower()), None)
    if old and old.get("own") and time.time() - float(old.get("made") or 0) < 3600 and not rules and (not most or len(text_of(old)) <= most):
        return old
    if old and not old.get("own"):
        raise ValueError(f"The app already keeps a password for {user or 'this user'} on {host}, one the user put in himself. Is it a new account all the same, he has to take the old one out under Passwords first.")
    return put(base, host, user, make(opt, rules, most), own=True)


def copy(base, id_) -> None:
    """To his clipboard; taken out again after 45 seconds. The model's tool for the clipboard does not hand it on."""
    from . import clipboard
    row = next((r for r in rows(base) if r["id"] == id_), None)
    if not row:
        raise ValueError("This one is gone.")
    text = text_of(row)
    _copied.update(text=text, at=time.time())
    clipboard.copy(text)

    def away() -> None:
        try:
            if _copied["text"] == text and clipboard.paste() == text:
                clipboard.copy(" ")
        except (OSError, ValueError):
            pass
    timer = threading.Timer(45, away)
    timer.daemon = True
    timer.start()


def is_copied(text: str) -> bool:
    return bool(_copied["text"]) and _copied["text"] in str(text)
