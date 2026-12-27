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
SOURCES = ("model", "typed", "browser")               # filled in by the model, typed by him, from the browser's own list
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


def remember(base, what: str, value, site: str = "", when: float | None = None, by: str = "") -> bool:
    """by: where it came from, model, typed or browser (his word 12-27: a website may get only some of it)."""
    text, site = " ".join(str(value or "").split())[:120], str(site or "")[:200].lower()
    if what not in LABEL or not text or bad(what, text) or site and site_rules.never(base, site):
        return False
    with _lock:
        old = rows(base)
        row = next((r for r in old if r["what"] == what and r["value"].lower() == text.lower()), None)
        if row is None:
            old.append(row := {"what": what, "value": text, "sites": [], "at": 0})
        if by in SOURCES and by not in row.get("by", []):
            row["by"] = [*row.get("by", []), by]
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
    """what -> the value for this website, or a list when he has to say which one. Only what he lets this website have (own())."""
    known, rule = {}, own(base, host) if host else {}
    for what, _label in FIELDS:
        say = rule.get("fields", {}).get(what, "")
        if say:                                       # he chose the very value, or "no"
            if say != "no":
                known[what] = say
            continue
        mine = sorted((r for r in rows(base) if r["what"] == what and (not rule.get("from") or not r.get("by") or set(r["by"]) & set(rule["from"]))), key=lambda r: -r["at"])
        here = next((r for r in mine if host and any(site_rules.fits(host, [s]) for s in r["sites"])), None)
        if mine:
            known[what] = here["value"] if here else mine[0]["value"] if len(mine) == 1 else [r["value"] for r in mine]
    held = {k for k, v in rule.get("fields", {}).items() if v == "no"}
    if "name" not in known and "name" not in held and isinstance(known.get("first"), str) and isinstance(known.get("last"), str):
        known["name"] = f"{known['first']} {known['last']}"
    if isinstance(known.get("name"), str) and len(two := known["name"].split()) == 2:
        for k, v in (("first", two[0]), ("last", two[1])):
            if k not in held:
                known.setdefault(k, v)
    return known


# ---------- website by website (his word, 12-26 22:53) ----------
_waiting: dict[str, dict] = {}                        # base|host -> {what: value}: typed on a website he has not decided about; only in memory, gone with the app


def _sites(base) -> Path:
    return Path(base) / "config" / "form_sites.json"


def sites(base) -> dict:
    """{website: "yes" or "never"}"""
    try:
        return {str(k): v for k, v in json.loads(_sites(base).read_text(encoding="utf-8")).items() if v in ("yes", "never")}
    except (OSError, ValueError, AttributeError):
        return {}


def says(base, host: str) -> str:
    """yes, never, or "" = he has to be asked."""
    if (hit := next((v for k, v in sites(base).items() if site_rules.fits(host, [k])), "")):
        return hit
    return "yes" if Options(JsonStore(Path(base) / "config" / "settings.json").load())("forms.sites") == "all" else ""


def _own_file(base) -> Path:
    return Path(base) / "config" / "form_fields.json"


def _owns(base) -> dict:
    try:
        data = json.loads(_own_file(base).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) and "sealed" not in data else json.loads(ext_lock.unseal(data["sealed"]))
    except (OSError, ValueError, TypeError, KeyError, ext_lock.secret_box.SecretError):
        return {}


def own(base, host: str) -> dict:
    """What this one website may have: {"from": [sources], "fields": {kind: "no" or the value}}. Empty = everything he keeps, he is asked where there are several."""
    return next((v for k, v in _owns(base).items() if site_rules.fits(host, [k])), {})


def limit(base, host: str, from_, fields) -> None:
    host = site_rules.entry(str(host).lower())
    from_ = [s for s in SOURCES if s in (from_ or [])]
    fields = {k: " ".join(str(v).split())[:120] for k, v in (fields or {}).items() if k in LABEL and str(v or "").strip()}
    for k, v in fields.items():
        if v != "no" and bad(k, v):
            raise ValueError(f"{LABEL[k]}: that does not look right.")
    with _lock:
        now = {k: v for k, v in _owns(base).items() if k != host}
        if fields or 0 < len(from_) < len(SOURCES):
            now[host] = {"from": [] if len(from_) == len(SOURCES) else from_, "fields": fields}
        ext_lock._write(_own_file(base), {"sealed": ext_lock.seal(json.dumps(now, ensure_ascii=False))})


def decide(base, host: str, what: str) -> None:
    """what: yes, never, or "" = off the list. What was typed there and waits is kept now, or forgotten."""
    host = site_rules.entry(str(host).lower())
    with _lock:
        now = {k: v for k, v in sites(base).items() if k != host}
        if what in ("yes", "never"):
            now[host] = what
        ext_lock._write(_sites(base), dict(sorted(now.items())))
        waits = _waiting.pop(f"{base}|{host}", {})
        if what == "yes":
            for kind, (value, by) in waits.items():
                remember(base, kind, value, host, by=by)


def typed(base, what: str, value, host: str, by: str = "typed") -> bool:
    """He, or the model for him, has filled something in there. True = he has to be asked about this website for the first time."""
    host, says_ = site_rules.entry(str(host).lower()), says(base, str(host).lower())
    if says_ == "yes":
        remember(base, what, value, host, by=by)
    if says_ or what not in LABEL or site_rules.never(base, host) or bad(what, " ".join(str(value or "").split())[:120]):
        return False
    key = f"{base}|{host}"
    new = key not in _waiting
    if new and len(_waiting) > 40:
        _waiting.pop(next(iter(_waiting)))
    _waiting.setdefault(key, {})[what] = (str(value), by)
    return new


def waiting(base) -> list[dict]:
    return [{"site": k.split("|", 1)[1], "what": [LABEL[w] for w in v]} for k, v in _waiting.items() if k.startswith(f"{base}|")]
