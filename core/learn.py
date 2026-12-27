"""LEARNING, the one way there is: a command was wrong, a corrected form of it worked, and that goes on the card of the program (core/cards.py). No model is asked for it.
First it counts in this project. It counts everywhere when it helped in a second project, or when it is about nothing but the program itself (a switch that is written another way).
A kept correction is only tried after a command has failed, and it goes through the same gate as every command (desk_run.py). What was learned can be seen, changed and removed on the Tools page."""
from __future__ import annotations

import re
from pathlib import Path

from . import cards, toolbox
from .desk_card import COMMON, programs
from .desk_fix import Fix, difference, folder_of

REST = "run"                                          # the card for lines that are not one program: folders, bash written for PowerShell
MOST = 40
SAME = {"python3": "python", "py": "python", "pip3": "pip"}
USUAL = set("python pip pytest git node npm npx yarn pnpm curl wget tar make robocopy".split())      # of the everyday words these are programs worth a card
_SWITCH = re.compile(r"(?:--?[A-Za-z?][\w-]*|/[A-Za-z?]\w*)(?:[=:][^\s\\/]*)?")
LISTS = {"fixes": "correction", "rules": "rule", "examples": "example"}


def _names(command: str) -> set[str]:
    return {SAME.get(c.name, c.name) for c in programs(command)}


def card_of(command: str) -> str:
    """The card a correction belongs to: the one program of the line, or REST."""
    names = _names(command)
    names = {n for n in names if n not in COMMON} or names & USUAL
    name = next(iter(names)) if len(names) == 1 else REST
    return REST if name in toolbox.builtin() or any(r["name"] == name and r["kind"] != "program" for r in cards.every()) else name


def _switches(text: str) -> bool:
    return bool(text) and all(_SWITCH.fullmatch(w) for w in text.split())


def _own(row: dict) -> bool:
    return row["kind"] == "program" or row["name"] == REST


def _same(one: dict):
    key = lambda f: (f.get("find"), f.get("put"), f.get("cwd"))   # noqa: E731
    return lambda f: key(f) == key(one)


# ---------- using it ----------
def known(command: str, cwd: Path, root: Path, project) -> list[Fix]:
    """What helped before: here first, then what counts everywhere; the newest first."""
    out, names = [], _names(command)
    for row in sorted(filter(_own, cards.every(project)), key=lambda r: (r["project_id"] is None, -r["id"])):
        for one in reversed(row["card"].get("fixes") or []):
            if row["kind"] == "program" and _switches(str(one.get("find") or "")) and row["name"] not in names:
                continue                              # the switch of another program
            new, used, _keep = cards.fix(command, [one])
            place = root / one["cwd"] if one.get("cwd") else root if one.get("cwd") == "" else cwd
            if place.is_dir() and (used or one.get("find") == command and place != cwd):
                out.append(Fix(new if used else command, place, one.get("why") or "helped before", by="card"))
    return out


# ---------- keeping it ----------
def keep(old: str, new: Fix, cwd: Path, root: Path, project, opt=None, worked: bool = True) -> str:
    """Writes a correction on the card. Returns where it counts, "" = nothing was written. worked: the program did its work; False = its tests ran and failed, so the form was right but says nothing about other projects."""
    if opt is not None and not opt("learn.on"):
        return ""
    find, put = difference(old, new.text) if old != new.text else (old, old)
    if len(find) > 300 or "\n" in find + put or re.search(r"\{[a-z]\}", find + put):
        return ""                                     # a long piece of code helps nobody a second time
    one = {"find": find, "put": put, "keep_first": "", "keep_last": "", "why": new.why[:160]}
    if new.cwd != cwd:
        one["cwd"] = folder_of(new.cwd, root)
    same, rows, name = _same(one), [r for r in cards.every() if _own(r)], card_of(new.text)
    has = [r for r in rows if any(map(same, r["card"].get("fixes") or []))]
    if any(r["project_id"] in (None, project) for r in has):
        return ""
    itself = worked and "cwd" not in one and name != REST and _switches(find) and _switches(put)
    if itself or has and not Path(put.strip("\"'")).is_absolute():
        _put(name, one, None, "it is about the program itself" if itself else "it helped in a second project")
        for r in has:                                 # it stands on the card for everywhere now
            cards.save(r["name"], r["kind"], {**r["card"], "fixes": [f for f in r["card"]["fixes"] if not same(f)]}, f"moved: {find} -> {put}"[:300], "it counts everywhere now", "the app", r["project_id"], "kept")
        return "every project"
    if project is None:
        return ""
    _put(name, one, project, "it was wrong before and worked like this")
    return "this project"


def _put(name: str, one: dict, project, why: str) -> None:
    row = next(iter(cards.find(name, project, exact=True)), None)
    card = dict(row["card"]) if row else {}
    card["fixes"] = [*(card.get("fixes") or []), one][-MOST:]
    cards.save(name, row["kind"] if row else "program", card, f"correction: {one['find']} -> {one['put']}"[:300], why, "the app", project, "kept")


# ---------- the Tools page ----------
def listing(rows: list[dict], where: dict) -> list[dict]:
    """Every single thing on the cards, the newest card first. where: number of a project -> its name."""
    out = []
    for row in sorted(rows, key=lambda r: r["updated_at"] or "", reverse=True):
        for part, kind in LISTS.items():
            for at, one in enumerate(row["card"].get(part) or []):
                fix = one if isinstance(one, dict) else {"find": "", "put": str(one)}
                out.append({"card": row["id"], "tool": "command lines" if row["name"] == REST else row["name"], "where": where.get(row["project_id"], "every project"), "kind": kind, "part": part, "at": at,
                            "find": fix.get("find") or "", "put": fix.get("put") or "", "why": fix.get("why") or "", "cwd": fix.get("cwd")})
    return out


def change(card_id: int, part: str, at: int, was: str, now: str | None) -> str:
    """He corrects one thing, or removes it (now is None). was: what the page showed, so that a card which changed in the meantime is not hit at the wrong place."""
    row = cards.get(card_id)
    rows = list((row or {}).get("card", {}).get(part) or []) if part in LISTS else []
    if not 0 <= at < len(rows) or str(rows[at].get("put") or "" if isinstance(rows[at], dict) else rows[at]) != was:
        raise ValueError("This card has changed in the meantime. Look again.")
    if now is None:
        rows.pop(at)
    else:
        text = " ".join(str(now).split())[:400]
        if not text and part != "fixes":
            raise ValueError("Write something, or remove it.")
        rows[at] = {**rows[at], "put": text} if isinstance(rows[at], dict) else text
    cards.edit(card_id, {**row["card"], part: rows})
    return "Removed." if now is None else "Saved."
