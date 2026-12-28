"""WAITING FOR YOU: everything that waits for his word, from all chats, in one list (the entry on top of the chat list, static/js/waiting.js).
Three kinds: "ask" = a question with Allow and Deny that stands in a chat now (core/approvals.py), "held" = what was put on his list (core/held.py), "plan" = a job that stands at a red step.
A step that waits for something else, a file or a time (core/waits.py), is not his to answer and is left out."""
from __future__ import annotations

from . import approvals, held, home, plan_view, waits

_seen: dict = {}                                      # plan file -> (its times, what it says): most plans never change, and the page asks every few seconds


def _plan(base, path) -> dict | None:
    chat = path.name.removesuffix(".plan.json")
    clicks = path.with_name(f"{chat}.clicks.json")
    try:
        key = tuple(p.stat().st_mtime_ns if p.exists() else 0 for p in (path, clicks))
    except OSError:
        return None
    if _seen.get(str(path), (None,))[0] == key:
        return _seen[str(path)][1]
    v, row = plan_view.shown(base, chat), None
    if v and v.get("open") and v.get("held") and not v.get("moved"):
        step = next((i for i in v["items"] if i.get("path") and i.get("hold")), None)
        if step:
            row = {"kind": "plan", "id": f"plan-{chat}", "chat": chat, "item": step["id"], "summary": "It stops before this step and waits for your go", "detail": step["text"], "at": v["at"]}
    _seen[str(path)] = (key, row)
    return row


def rows(base) -> list[dict]:
    """[{kind, id, chat, summary, detail, at}], the questions of now first, then the oldest first."""
    asks = [{"kind": "ask", **q} for q in approvals.waiting()]
    kept = [{"kind": "held", "id": x["id"], "chat": str(x.get("chat") or ""), "summary": f"{x['name']}: {x['why']}", "detail": str(x.get("shown") or x["args"].get("command") or x["args"].get("path") or x["args"])[:4000], "at": x["time"]}
            for x in held.listing(base)["items"] if x["state"] == "open"]
    other = {(r["chat"], r["item"]) for r in waits.rows(base)}
    plans = [p for f in (home.kept(base) / "stack").glob("*.plan.json") if (p := _plan(base, f)) and (p["chat"], p["item"]) not in other]
    return sorted(asks, key=lambda r: r["at"]) + sorted(kept + plans, key=lambda r: r["at"])
