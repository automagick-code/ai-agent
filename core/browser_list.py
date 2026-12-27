"""Looks once a day into the list his browser keeps for filling in forms (a file on this PC, "Web Data"), when he switched that on (forms.list, off as it comes). Only names, e-mail, address and the like are taken: the tables with cards and
bank numbers and the file with the passwords are never opened. The file itself is not changed."""
from __future__ import annotations

import os
import shutil
import sqlite3
import tempfile
import time
from pathlib import Path

from . import my_details
from .options import Options
from .store import JsonStore

HOMES = {"Brave": "BraveSoftware/Brave-Browser", "Google Chrome": "Google/Chrome", "Microsoft Edge": "Microsoft/Edge"}
KIND = {3: "first", 5: "last", 7: "name", 9: "email", 14: "phone", 30: "street", 31: "line2", 33: "city", 34: "state", 35: "zip", 36: "country", 60: "company", 77: "street"}      # the numbers Chromium gives its kinds of boxes
NAMES = {"email": "email", "e-mail": "email", "mail": "email", "firstname": "first", "givenname": "first", "lastname": "last", "surname": "last", "familyname": "last", "fullname": "name", "phone": "phone", "telephone": "phone", "mobile": "phone", "street": "street", "address": "street", "address1": "street",
         "zip": "zip", "zipcode": "zip", "postcode": "zip", "postalcode": "zip", "city": "city", "town": "city", "state": "state", "country": "country", "company": "company", "username": "user"}
TABLES = (("address_type_tokens", "addresses"), ("local_addresses_type_tokens", "local_addresses"), ("contact_info_type_tokens", "contact_info"))


def files(home=None) -> list[tuple[str, Path]]:
    top = Path(home or os.environ.get("LOCALAPPDATA") or "nowhere")
    return [(name, f) for name, where in HOMES.items() for f in sorted((top / where / "User Data").glob("*/Web Data")) if f.parent.name == "Default" or f.parent.name.startswith("Profile ")]


def read(file: Path) -> list[tuple[str, str, float]]:
    """(what, value, when it was used last), from a copy, so the browser is not disturbed."""
    out = []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        copy = Path(tmp) / "list.sqlite"
        shutil.copyfile(file, copy)
        for more in ("-wal", "-journal"):
            if Path(str(file) + more).is_file():
                shutil.copyfile(str(file) + more, str(copy) + more)
        db = sqlite3.connect(copy)
        try:
            there = {r[0] for r in db.execute("select name from sqlite_master where type='table'")}
            for table, _of in TABLES:
                if table in there:
                    out += [(KIND[int(k)], str(v), 0.0) for k, v in db.execute(f"select type, value from {table}") if int(k) in KIND and v]
            if "autofill" in there:
                for name, value, last in db.execute("select name, value, date_last_used from autofill where count > 1"):
                    if (what := NAMES.get("".join(c for c in str(name).lower() if c.isalnum() or c == "-").replace("-", "" if "e-mail" not in str(name).lower() else "-"))):
                        out.append((what, str(value), float(last or 0)))
        finally:
            db.close()
    return out


def look(base, home=None, most: float = 86400) -> dict:
    """{"at", "said"}: what came of it, for the page. Does nothing when it is off or was done today."""
    store = JsonStore(Path(base) / "config" / "browser_list.json")
    old = store.load()
    if Options(JsonStore(Path(base) / "config" / "settings.json").load())("forms.list") is not True or time.time() - float(old.get("at") or 0) < most:
        return old
    found, said = 0, []
    for name, file in files(home):
        try:
            before = {(r["what"], r["value"].lower()) for r in my_details.rows(base)}
            for what, value, when in sorted(read(file), key=lambda r: r[2])[-300:]:
                if (what, " ".join(value.split())[:120].lower()) not in before and my_details.remember(base, what, value, "", when, "browser"):
                    found += 1
        except (OSError, sqlite3.Error, ValueError) as exc:
            said.append(f"{name} did not let its list be read ({type(exc).__name__}). Close {name}, then look again.")
    new = {"at": time.time(), "said": " ".join(said) or (f"{found} new entries taken over." if files(home) else "No list of Brave, Chrome or Edge was found on this PC.")}
    store.save(new)
    return new
