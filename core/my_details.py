"""What goes into forms: names, e-mail addresses, address, user names. It is remembered from what the model fills in and, when he wants, from what he types himself in his browser (extension/learn.js) or what his browser keeps
(browser_list.py). All of it is OFF until he switches it on (his word 12-26: "make sure it doesn't default to on"). One value for a website goes there again; are there several, he is asked.
No card, bank or identity numbers: a number that looks like one is not kept. Locked by Windows (config/browser_details.json)."""
from __future__ import annotations

import json
import re
import threading
import time
from pathlib import Path

from . import ext_lock, site_rules
from .options import Options
from .store import JsonStore

FIELDS = (("first", "First name"), ("last", "Last name"), ("name", "Name"), ("email", "E-mail"), ("user", "User name"), ("phone", "Phone"), ("street", "Street and number"), ("line2", "Address, second line"), ("zip", "Postcode"), ("city", "City"), ("state", "State or region"),
          ("country", "Country"), ("company", "Company"), ("birth", "Birthday"))
LABEL = dict(FIELDS)
_NUMBER = re.compile(r"\b\d{3}-\d{2}-\d{4}\b|\b[A-Z]{2}\d{2}\s?[A-Z0-9]{4}\s?\d{4}")      # a US identity number, a bank account
MOST = 12                                             # different values of one kind
_lock = threading.RLock()


def _file(base) -> Path:
    return Path(base) / "config" / "browser_details.json"


def rows(base) -> list[dict]:
    try:
        data = json.loads(_file(base).read_text(encoding="utf-8"))
        if "sealed" in data:
            data = json.loads(ext_lock.unseal(data["sealed"]))
        else:                                         # before 12-26: one of each, from the form in the settings
            data = [{"what": k, "value": str(v), "sites": [], "at": 0} for k, v in data.items() if k in LABEL and v]
        return [r for r in data if r.get("what") in LABEL and r.get("value")]
    except (OSError, ValueError, TypeError, AttributeError, KeyError, ext_lock.secret_box.SecretError):
        return []


def _save(base, new: list[dict]) -> None:
    ext_lock._write(_file(base), {"sealed": ext_lock.seal(json.dumps(new, ensure_ascii=False))})


def bad(what: str, text: str) -> bool:
    digits = re.sub(r"\D", "", text)
    if what == "phone":
        return not re.fullmatch(r"[\d\s()+./-]*", text) or not 5 <= len(digits) <= (15 if text.startswith(("+", "00")) else 12) or bool(_NUMBER.search(text))
    if what == "email":
        return not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", text)
    return len(digits) > 8 or bool(_NUMBER.search(text))


def way(base) -> str:
    """off, model (what the model fills in), all (also what he types himself)."""
    return str(Options(JsonStore(Path(base) / "config" / "settings.json").load())("forms.remember"))


def remember(base, what: str, value, site: str = "", when: float | None = None) -> bool:
    text, site = " ".join(str(value or "").split())[:120], str(site or "")[:200].lower()
    if what not in LABEL or not text or bad(what, text) or site and site_rules.never(base, site):
        return False
    with _lock:
        old = rows(base)
        row = next((r for r in old if r["what"] == what and r["value"].lower() == text.lower()), None)
        if row is None:
            old.append(row := {"what": what, "value": text, "sites": [], "at": 0})
        if site:
            for r in old:                             # the last one he used there counts there
                if r["what"] == what and site in r["sites"]:
                    r["sites"].remove(site)
            row["sites"] = [*row["sites"], site][-50:]
        row["at"] = when if when is not None else time.time()
        same = sorted((r for r in old if r["what"] == what), key=lambda r: -r["at"])[MOST:]
        _save(base, [r for r in old if r not in same])
    return True


def forget(base, what: str = "", value: str = "") -> None:
    """One of them, or with nothing said all."""
    with _lock:
        _save(base, [r for r in rows(base) if what and not (r["what"] == what and r["value"] == value)])


def ready(base, host: str = "") -> dict:
    """what -> the value for this website, or a list when he has to say which one."""
    known: dict = {}
    for what, _label in FIELDS:
        mine = sorted((r for r in rows(base) if r["what"] == what), key=lambda r: -r["at"])
        here = next((r for r in mine if host and any(site_rules.fits(host, [s]) for s in r["sites"])), None)
        if mine:
            known[what] = here["value"] if here else mine[0]["value"] if len(mine) == 1 else [r["value"] for r in mine]
    if "name" not in known and isinstance(known.get("first"), str) and isinstance(known.get("last"), str):
        known["name"] = f"{known['first']} {known['last']}"
    if isinstance(known.get("name"), str) and len(two := known["name"].split()) == 2:
        known.setdefault("first", two[0])
        known.setdefault("last", two[1])
    return known
