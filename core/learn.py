"""LEARNING, the one way there is: a command was wrong, a corrected form of it worked, and that goes on the card of the program (core/cards.py). No model is asked for it.
It counts in this project when it hangs on its files (a folder, a path, its tests, its own Python: run_forms.of_project), else everywhere; and everywhere once it helped in a second project. He can say otherwise with a click (place).
How it is used: before the command when the app saw the wrong form fail not long ago (ways_desk.py), else after it has failed; always through the same gate as every command (desk_run.py). What was learned can be seen, changed and removed on the Tools page.
One entry in "fixes": find -> put (the piece that changed), cwd, env, why; whole: the line that worked; failed: [{form, why}]; about: file or program; plain: may be put in by itself; at: when the wrong form failed last; last, times: when and how often the right one worked; bad: it failed after it was put in; from: project; off, his: his click."""
from __future__ import annotations

import re
import time
from pathlib import Path

from . import cards, run_forms, toolbox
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
def fits(one: dict, command: str) -> str:
    """The command as this entry would write it, "" = the entry is not about it."""
    flat = " ".join(command.split())
    if one.get("whole") and any(" ".join(str(f.get("form")).split()) == flat for f in one.get("failed") or []):
        return one["whole"]
    find, put = str(one.get("find") or ""), str(one.get("put") or "")
    if find == put:                                   # the same line, in another folder or with a variable
        return command if find == command else ""
    if find in put and put in command:
        return ""                                     # it is written like that already
    try:
        hit = cards.pattern(find or "\0").search(command)
    except re.error:
        return ""
    if not hit or hit.start() and command[hit.start() - 1] not in " \t\n;&|(\"'":
        return ""
    return cards.fix(command, [one])[0]


def known(command: str, cwd: Path, root: Path, project, env: bool = False) -> list[Fix]:
    """What helped before: here first, then what counts everywhere; the newest first. Each has .row and .one, the card and the entry it comes from. env: also those that need a variable."""
    out, names = [], _names(command)
    for row in sorted(filter(_own, cards.every(project)), key=lambda r: (r["project_id"] is None, -r["id"])):
        for one in reversed(row["card"].get("fixes") or []):
            if one.get("off") or one.get("env") and not env or row["kind"] == "program" and _switches(str(one.get("find") or "")) and row["name"] not in names:
                continue                              # switched off by him, or the switch of another program
            new = fits(one, command)
            place = root / one["cwd"] if one.get("cwd") else root if one.get("cwd") == "" else cwd
            if new and place.is_dir() and (new != command or place != cwd or one.get("env")):
                good = Fix(new, place, one.get("why") or "helped before", by="card")
                good.row, good.one = row, one
                out.append(good)
    return out


# ---------- keeping it ----------
def keep(old: str, new: Fix, cwd: Path, root: Path, project, opt=None, worked: bool = True, more: dict | None = None) -> str:
    """Writes a correction on the card. Returns where it counts, "" = nothing new was written. worked: the program did its work; False = its tests ran and failed, so the form was right but says nothing about other projects. more: what ways_desk.py knows beside it (failed, plain, about, env, stamp, absent)."""
    more = {k: v for k, v in (more or {}).items() if v not in (None, "", [], {})}
    if opt is not None and not opt("learn.on") or run_forms.secret(old, new.text, *(more.get("env") or {}).items()):
        return ""
    find, put = difference(old, new.text) if old != new.text else (old, old)
    if len(find) > 300 or "\n" in find + put or re.search(r"\{[a-z]\}", find + put):
        return ""                                     # a long piece of code helps nobody a second time
    now = int(time.time())
    one = {"find": find, "put": put, "keep_first": "", "keep_last": "", "why": new.why[:160], "whole": new.text, "failed": [{"form": old, "why": ""}], "at": now, "last": now, "times": 1, **({"from": project} if project is not None else {}), **more}
    if new.cwd != cwd:
        one["cwd"] = folder_of(new.cwd, root)
    same, rows, name = _same(one), [r for r in cards.every() if _own(r)], card_of(new.text)
    has = [r for r in rows if any(map(same, r["card"].get("fixes") or []))]
    if any(r["project_id"] in (None, project) for r in has) or any(r["project_id"] in (None, project) and _again(r, one) for r in rows):
        for r in has:
            if r["project_id"] in (None, project):
                _again(r, one)
        return ""
    has = [r for r in has if not any(same(f) and (f.get("his") or f.get("off")) for f in r["card"]["fixes"])]      # where he said "this project", it stays
    itself = worked and "cwd" not in one and name != REST and (_switches(find) and _switches(put) or not run_forms.of_project(one, new.text, root))
    if itself or has and not Path(put.strip("\"'")).is_absolute():
        _put(name, one, None, "nothing in it belongs to one project" if itself else "it helped in a second project")
        for r in has:                                 # it stands on the card for everywhere now
            cards.save(r["name"], r["kind"], {**r["card"], "fixes": [f for f in r["card"]["fixes"] if not same(f)]}, f"moved: {find} -> {put}"[:300], "it counts everywhere now", "the app", r["project_id"], "kept")
        return "every project"
    if project is None:
        return ""
    _put(name, one, project, "it was wrong before and worked like this")
    return "this project"


def _again(row: dict, one: dict) -> bool:
    """The entry is there already: it helped once more, and maybe one more wrong form is known now."""
    rows = row["card"].get("fixes") or []
    hit = next((f for f in rows if _same(one)(f) or f.get("whole") == one["whole"] and f.get("about") and f.get("about") == one.get("about") and f.get("cwd") == one.get("cwd") and f.get("env") == one.get("env")), None)
    if not hit:
        return False
    have = {f["form"] for f in hit.get("failed") or []}
    hit.setdefault("whole", one["whole"])
    hit["failed"] = [*(hit.get("failed") or []), *(f for f in one["failed"] if f["form"] not in have)][-6:]
    hit.update({k: one[k] for k in ("at", "last", "about", "plain", "stamp", "absent") if k in one and (k != "plain" or _same(one)(hit))}, times=int(hit.get("times") or 0) + 1, bad=0)
    cards.quiet(row["id"], row["card"])
    return True


def drop(row: dict, one: dict) -> None:
    """The old form works again, or the kept one does not any more."""
    fresh = cards.get(row["id"])
    if fresh:
        cards.save(row["name"], row["kind"], {**fresh["card"], "fixes": [f for f in fresh["card"].get("fixes") or [] if not _same(one)(f)]}, f"forgotten: {one['find']} -> {one['put']}"[:300], "it is not so any more", "the app", row["project_id"], "kept")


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
                            "find": fix.get("find") or "", "put": fix.get("put") or "", "why": fix.get("why") or "", "cwd": fix.get("cwd"), **_told(fix, row, where)})
    return out


def _told(fix: dict, row: dict, where: dict) -> dict:
    """What the page shows of a correction beside its two forms."""
    if "find" not in fix or not _own(row):
        return {}
    home = row["project_id"] if row["project_id"] is not None else fix.get("from")
    return {"state": "off" if fix.get("off") else "every" if row["project_id"] is None else "here", "home": where.get(home, ""), "whole": fix.get("whole") or "", "failed": fix.get("failed") or [],
            "last": fix.get("last"), "times": fix.get("times") or 0, "env": fix.get("env") or {}, "itself": bool(fix.get("plain"))}


def place(card_id: int, at: int, was: str, to: str) -> str:
    """His click: it counts only in its project (here), everywhere (every), or not at all (off). What he chose the app does not move any more."""
    row = cards.get(card_id)
    rows = list((row or {}).get("card", {}).get("fixes") or [])
    if not 0 <= at < len(rows) or str(rows[at].get("put") or "") != was or to not in ("here", "every", "off"):
        raise ValueError("This card has changed in the meantime. Look again.")
    one = {**{k: v for k, v in rows[at].items() if k != "off"}, "his": True, **({"off": True} if to == "off" else {})}
    home = row["project_id"] if row["project_id"] is not None else one.get("from")
    target = row["project_id"] if to == "off" else None if to == "every" else home
    if to == "here" and home is None:
        raise ValueError("The app does not know in which project it learned this.")
    if row["project_id"] is not None:
        one["from"] = row["project_id"]
    if target == row["project_id"]:
        cards.edit(card_id, {**row["card"], "fixes": [*rows[:at], one, *rows[at + 1:]]})
    else:
        cards.edit(card_id, {**row["card"], "fixes": rows[:at] + rows[at + 1:]})
        _put(row["name"], one, target, "he said where it counts")
    return {"here": "It counts only in its project now.", "every": "It counts everywhere now.", "off": "It is not used any more."}[to]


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
        rows[at] = {**{k: v for k, v in rows[at].items() if k not in ("whole", "failed", "plain")}, "put": text, "his": True} if isinstance(rows[at], dict) else text      # what he wrote was not seen working yet: it is tried after a failure
    cards.edit(card_id, {**row["card"], part: rows})
    return "Removed." if now is None else "Saved."
