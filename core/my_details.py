"""His name, e-mail, phone and address, kept once (config/browser_details.json) and filled into forms by the app. No card numbers and no identity numbers: there is no field for them, and a number that looks like one is not kept."""
from __future__ import annotations

import json
import re
from pathlib import Path

FIELDS = (("first", "First name"), ("last", "Last name"), ("email", "E-mail"), ("phone", "Phone"), ("street", "Street and number"), ("line2", "Address, second line"), ("zip", "Postcode"), ("city", "City"), ("state", "State or region"), ("country", "Country"))
_NUMBER = re.compile(r"\b\d{3}-\d{2}-\d{4}\b|\b[A-Z]{2}\d{2}\s?[A-Z0-9]{4}\s?\d{4}")      # a US identity number, a bank account


def _file(base) -> Path:
    return Path(base) / "config" / "browser_details.json"


def load(base) -> dict:
    try:
        data = json.loads(_file(base).read_text(encoding="utf-8"))
        return {k: str(data[k]) for k, _l in FIELDS if data.get(k)}
    except (OSError, ValueError, TypeError, AttributeError):
        return {}


def _bad(key: str, text: str) -> bool:
    digits = re.sub(r"\D", "", text)
    if key == "phone":
        return not re.fullmatch(r"[\d\s()+./-]*", text) or len(digits) > (15 if text.startswith(("+", "00")) else 12) or bool(_NUMBER.search(text))
    return key != "email" and (len(digits) > 8 or bool(_NUMBER.search(text)))


def save(base, given: dict) -> dict:
    out = {}
    for key, label in FIELDS:
        text = " ".join(str(given.get(key) or "").split())[:120]
        if text and _bad(key, text):
            raise ValueError(f"{label}: this looks like a card or identity number. Those are not kept here.")
        if key == "email" and text and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", text):
            raise ValueError("That is not an e-mail address.")
        if text:
            out[key] = text
    file = _file(base)
    file.parent.mkdir(parents=True, exist_ok=True)
    temp = file.with_suffix(".tmp")
    temp.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    temp.replace(file)
    return out


def ready(base) -> dict:
    """With the whole name put together, for forms that have one box for it."""
    d = load(base)
    if not d:
        raise ValueError("The user has not kept his details yet (name, e-mail, address: Browser, programs). Ask him for what the form needs and use op fill.")
    d["name"] = " ".join(x for x in (d.get("first"), d.get("last")) if x)
    return {k: v for k, v in d.items() if v}
