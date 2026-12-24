"""LOOK INTO, the web and this PC in one go (core/lang/together.py), files as in v1. What comes back: the proven lines and the short answer made from them, as facts."""
from __future__ import annotations

from ... import together
from ...engine import app, model
from . import v1
from .v1 import NAME, WHAT  # noqa: F401

WHY = "12-23: a search in the middle of a job took 2 to 4 minutes; in one go 40 seconds"


def place(s):
    out, note = v1.place(s)
    if out == "look" and s.d["place"] != "files":
        s.d["been"] += [p for p in s.args.get("places") or [] if p != "files"]      # both at once
        return "together", note
    return out, note


def found(s):
    """What was found becomes the facts of this piece."""
    s.d["facts"] = [*s.d.get("facts", []), *s.d.get("mine", [])]
    s.d["looked"] = [b["at"] for b in s.d.get("books", [])]
    s.d["state"] = "complete" if s.d.get("mine") else s.d.get("state")
    if not s.d.get("mine"):
        s.d["open"] = [*s.d.get("open", []), f"{s.args['question']} (missing: {'; '.join(s.d.get('why_not', [])[:3]) or 'nothing was found'})"]
    return "ok", f"{len(s.d['facts'])} facts"


def table():
    t = v1.table()
    t.steps.update({
        "place": app("Where to look next?", place, {"look": "look", "together": "plan", "enough": "premise"}, 4, "close"),
        "plan": model("What must be searched for, and what looked at on this PC?", together.plan, {"ok": "gather", "not here": "found"}, 1, "found"),
        "gather": app("Searches and looks, all of it at once", together.gather, {"hits": "pages", "read": "answer", "nothing": "found"}, 3, "answer", uses="Web search, ready looks at this PC"),
        "pages": model("Which pages together answer it best?", together.choose, {"ok": "read"}, 4, "answer"),
        "read": app("Reads them side by side", together.read, {"ok": "answer", "again": "pages", "nothing": "found"}, 4, "answer", uses="Reading web pages"),
        "answer": model("The answer from everything that was read, with the words that prove it", together.answer, {"answered": "found", "look further": "gather", "once more": "answer", "no answer": "found"}, 4, "found"),
        "found": app("What was found becomes facts", found, {"ok": "place"}, 2, "close"),
    })
    return t
