"""EVERY PERMISSION OPENS (his word 12-27 11:52: "install yes, uninstall no", and nothing locked): each row of options.ACTS has parts with an answer of their own, and lines of his: words that stand in a command, and what counts then, for good, until a day, or so many times.
A part without an answer follows its row. A line of his stands in place of the row, also when it allows more. "Send out" has its own kinds (send_rules.py). config/act_rules.json: {"parts": {"install.remove": answer}, "own": [{id, act, name, words, answer, left, until}]}."""
from __future__ import annotations

import re
import time
from pathlib import Path

from .options import ACTS, ANSWERS, ORDER
from .store import JsonStore

REST = ""                                             # no words of its own: what fits none of the others
PARTS = {
    "scripts": (("python", "Python", ".py files, and python -c.", r"\bpy(?:thon[\w.]*)?\b|\.py\b"), ("windows", "PowerShell and batch files", ".ps1, .bat, .cmd.", r"\.(?:ps1|bat|cmd)\b"), ("rest", "Everything else", "Other languages.", REST)),
    "delete": (("many", "Whole folders, or many files at once", "With everything inside, or with * in the name.", r"\s-r(?:ec\w*|f)?\b|\brmtree\b|\brmdir\b|\brd\s|\s/s\b|[*?]"), ("rest", "Single files", "Named one by one.", REST)),
    "commit": (("commit", "Save (commit)", "add and commit.", r"\bgit\b.*\b(?:commit|add)\b"), ("merge", "Merge and rebase", "", r"\bgit\b.*\b(?:merge|rebase|cherry-pick)\b"), ("rest", "Everything else", "branch, stash, tag.", REST)),
    "discard": (("force", "Force push", "Overwrites what is on the server.", r"\bpush\b.*(?:--force|\s-f\b)"), ("branch", "Delete a branch", "", r"\bbranch\s+-[dD]\b|--delete\b"), ("rest", "reset, clean, restore", "", REST)),
    "download": (("clone", "Copy a git project (clone)", "", r"\bgit\s+clone\b"), ("rest", "Files", "curl, wget, Invoke-WebRequest.", REST)),
    "packages": (("remove", "Remove", "", r"\b(?:uninstall|remove|rm|autoremove)\b"), ("rest", "Add or update", "", REST)),
    "install": (("remove", "Uninstall", "", r"\buninstall\w*\b|\bwinget\s+remove\b|\bmsiexec\b.*\s/x|Remove-Appx|Uninstall-Package|\bunins\d*\.exe"), ("rest", "Install or update", "", REST)),
    "admin": (("services", "Services", "Start, stop, change.", r"\bsc(?:\.exe)?\s|\bnet\s+(?:start|stop)\b|-Service\b"), ("tasks", "Tasks of Windows' scheduler", "", r"\bschtasks\b|ScheduledTask"), ("users", "Users and groups", "", r"\bnet\s+(?:user|localgroup)\b|LocalUser|LocalGroup"), ("rest", "Everything else", "Drivers, run as administrator.", REST)),
    "registry": (("delete", "Delete keys", "", r"\breg(?:\.exe)?\s+delete\b|\bRemove-Item"), ("rest", "Add or change", "", REST)),
    "power": (("off", "Shut down or restart", "", r"\bshutdown\b|(?:Restart|Stop)-Computer|\blogoff\b"), ("rest", "Format, partition", "Cannot be undone.", REST)),
}
MOST = 100
_NAMES = {a[0]: a[1] for a in ACTS}


def _store(base) -> JsonStore:
    return JsonStore(Path(base) / "config" / "act_rules.json")


def _line(r) -> dict | None:
    if not isinstance(r, dict) or r.get("act") not in _NAMES or r.get("answer") not in ANSWERS or not str(r.get("words") or "").strip() or type(r.get("id")) is not int:
        return None
    left, until = r.get("left"), str(r.get("until") or "")
    return {"id": r["id"], "act": r["act"], "name": str(r.get("name") or r["words"])[:80], "words": str(r["words"])[:400], "answer": r["answer"], "left": left if type(left) is int and left >= 0 else None, "until": until if re.fullmatch(r"\d{4}-\d\d-\d\d", until) else ""}


def load(base) -> dict:
    d = _store(base).load()
    parts, own = d.get("parts"), d.get("own")
    return {"parts": {k: v for k, v in (parts if isinstance(parts, dict) else {}).items() if v in ANSWERS}, "own": [r for r in map(_line, own if isinstance(own, list) else []) if r]}


def view(base) -> dict:
    d = load(base)
    return {"parts": {act: [{"id": f"{act}.{p[0]}", "label": p[1], "help": p[2], "answer": d["parts"].get(f"{act}.{p[0]}", "")} for p in rows] for act, rows in PARTS.items()}, "own": [{**r, "over": not _counts(r)} for r in d["own"]]}


def change(base, b: dict) -> dict:
    """{part, answer ("" = as the row)}, {own: {id?, act, name, words, answer, left, until}} or {drop: id}."""
    d = load(base)
    if "part" in b:
        act, _, part = str(b["part"]).partition(".")
        if part not in [p[0] for p in PARTS.get(act, ())] or b.get("answer") not in (*ANSWERS, "", None):
            raise ValueError("There is no such part or answer.")
        d["parts"] = {k: v for k, v in {**d["parts"], b["part"]: b.get("answer")}.items() if v}
    elif isinstance(b.get("own"), dict):
        o = b["own"]
        words = ", ".join(filter(None, (" ".join(w.split()) for w in str(o.get("words") or "").split(","))))
        if not words or min(len(w) for w in words.split(", ")) < 3:
            raise ValueError("Write words that stand in such a command, each of three letters or more, for example: winget install VideoLAN.VLC")
        left = str(o.get("left") if o.get("left") is not None else "").strip()
        if left and not left.isdigit():
            raise ValueError("How often: a whole number, or empty for always.")
        id_ = o["id"] if type(o.get("id")) is int else max((r["id"] for r in d["own"]), default=0) + 1
        row = _line({**o, "id": id_, "words": words, "name": " ".join(str(o.get("name") or "").split()) or words, "left": int(left) if left else None})
        if not row:
            raise ValueError("Choose an answer.")
        d["own"] = sorted([r for r in d["own"] if r["id"] != id_] + [row], key=lambda r: r["id"])
        if len(d["own"]) > MOST:
            raise ValueError(f"At most {MOST} lines of your own.")
    elif "drop" in b:
        d["own"] = [r for r in d["own"] if r["id"] != b["drop"]]
    else:
        raise ValueError("Nothing to do.")
    _store(base).update(**d)
    return view(base)


def _counts(r: dict) -> bool:
    return r["left"] != 0 and not (r["until"] and time.strftime("%Y-%m-%d") > r["until"])


def _hits(r: dict, text: str) -> bool:
    low = " ".join(text.lower().split())
    return _counts(r) and any(w.lower() in low for w in r["words"].split(", "))


def said(base, act: str, text: str, usual: str) -> tuple[str, str]:
    """(answer, what it goes by) for one row and a command with its scripts. Several parts in one command: the strictest."""
    d = load(base)
    if (mine := [r for r in d["own"] if r["act"] == act and _hits(r, text)]):
        r = max(mine, key=lambda r: ORDER[r["answer"]])
        return r["answer"], f"your line \"{r['name']}\""
    rows = PARTS.get(act, ())
    found = [p for p in rows if p[3] and re.search(p[3], text, re.I)] or [p for p in rows if p[3] == REST]
    answers = [(d["parts"].get(f"{act}.{p[0]}") or usual, p[1]) for p in found]
    return max(answers, key=lambda a: ORDER[a[0]]) if answers else (usual, "")


def used(base, text: str) -> None:
    """A command ran: lines that allowed it for so many times have one time less."""
    d = load(base)
    hit = [r for r in d["own"] if r["left"] and r["answer"] in ("yes", "think") and _hits(r, text)]
    if hit:
        for r in hit:
            r["left"] -= 1
        _store(base).update(**d)
