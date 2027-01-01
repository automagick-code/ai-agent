"""WHAT HE ALLOWED FOR GOOD FROM A QUESTION (his words 01-01 13:25 and 13:57): every permission is a switch, on or off. Off = the model may ask, and he answers once, in this project, always, no, or later.
"Always" and "in this project" count for exactly what was asked about: this command, this file, this website, this program. They stand whatever the switch does, so they count again when he turns it off later.
One row: id, sw (the switch: do.install, file.windows.change, browser.pay, mode.input, tool.NAME), key (the exact thing, small letters), label, answer (yes, or never = "never ask"), project (its number, None = everywhere), at.
A website allowed for good goes to his list of websites (site_own.py, site_rules.py), a program to his list of programs (program_rules.py): there he had such lists before. config/grants.json"""
from __future__ import annotations

import re
import time
from pathlib import Path

from .store import JsonStore

MOST = 500
NEVER_ASK = re.compile(r"\b(?:never|don'?t|do not|stop)\s+(?:ever\s+)?ask(?:ing)?\b", re.I)


def _store(base) -> JsonStore:
    return JsonStore(Path(base) / "config" / "grants.json", {"rows": []})


def key_of(text) -> str:
    return " ".join(str(text or "").split()).lower()[:600]


def rows(base) -> list[dict]:
    got = _store(base).load().get("rows")
    return [r for r in got if isinstance(r, dict) and r.get("sw") and r.get("answer") in ("yes", "never")] if isinstance(got, list) else []


def has(base, sw: str, key, project=None) -> str:
    """"yes", "never" or "" for this very thing. His last word about it counts."""
    key, out = key_of(key), ""
    for r in rows(base):
        if r["sw"] == sw and r["key"] == key and r.get("project") in (None, project):
            out = r["answer"]
    return out


def keep(base, about: list, project=None, answer: str = "yes") -> list[str]:
    """about: [(switch, the exact thing, in words)] of the question. project None = always. Gives what was kept, in words."""
    from . import program_rules, site_own, site_rules
    said, new = [], []
    for sw, key, label in about:
        said.append(str(label or key)[:200])
        if project is None and answer == "yes" and sw == "mode.input" and key:
            program_rules.put(base, key, "allow")
        elif project is None and answer == "yes" and sw in ("browser.sites", "login"):
            if sw == "login" and "login" in site_own.load(base).get(key, {}):
                site_own.change(base, key, {"login": ""})
            site_rules.rule(base, key, "login" if sw == "login" or site_rules.rules(base).get(key) == "login" else "use")
        elif project is None and answer == "yes" and sw.startswith("browser.") and sw[8:] in site_own.ANSWERS:
            site_own.change(base, key, {sw[8:]: "yes"})
        else:
            new.append({"sw": sw, "key": key_of(key), "label": str(label or key)[:200], "answer": answer, "project": project, "at": time.time()})
    if new:
        def put(d):
            old = [r for r in (d.get("rows") or []) if not any(r.get("sw") == n["sw"] and r.get("key") == n["key"] and r.get("project") == n["project"] for n in new)]
            top = max((int(r.get("id") or 0) for r in old), default=0)
            return {"rows": [*old, *({**n, "id": top + 1 + i} for i, n in enumerate(new))][-MOST:]}
        _store(base).change(put)
    return said


def drop(base, id_: int) -> None:
    _store(base).change(lambda d: {"rows": [r for r in d.get("rows") or [] if r.get("id") != id_]})


def drop_project(base, project: int) -> None:
    _store(base).change(lambda d: {"rows": [r for r in d.get("rows") or [] if r.get("project") != project]})


def sites(base, project) -> dict[str, str]:
    """Websites he allowed in this project alone: {website: use or login}."""
    out: dict = {}
    for r in rows(base) if project is not None else ():
        if r["sw"] in ("browser.sites", "login") and r["answer"] == "yes" and r.get("project") == project:
            out[r["key"]] = "login" if r["sw"] == "login" or out.get(r["key"]) == "login" else "use"
    return out
