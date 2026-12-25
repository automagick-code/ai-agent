"""What the Plan panel shows of a trail (core/trail.py), and his corrections on their way back into it.
The runner calls publish() after everything that happened and pick_up() before each turn. The page reads shown() and writes send_fix() (web/api_trail.py).
config/trail/<chat>.json = the last picture, config/trail/<chat>.fix.json = corrections nobody has taken up yet."""
from __future__ import annotations

import json
import os
import re
import threading
import time
from pathlib import Path

from . import stack_view
from .trail import size

WORDS = {"not started": "open", "a part is missing": "a part is missing", "changed": "changed, not shown yet", "works": "done", "taken as done": "done", "closed": "done", "dropped": "dropped", "open": "open"}
OVER = ("done", "dropped")
DOES = ("drop", "done", "edit", "add", "reopen")
QUIET = 15 * 60              # says "running", but nothing was written for so long: it was cut off
BY_HIM = "you marked it as done"
_lock = threading.RLock()


# ---------- the picture ----------
def view(trail, messages: list | None = None, running: bool = True, more: int = 0) -> dict:
    """messages = the worker's chat (for how full it is), more = tokens of the tools that go along. Plain data, ready for JSON."""
    rows = [_row(i) for i in trail.items]
    looks = [e for e in trail.events if e["what"].startswith("look (")]
    look = re.match(r"look \((.*?)\): (.*)", looks[-1]["what"], re.S) if looks else None
    tokens = None if messages is None else size(messages) + more
    return settle({
        "said": list(trail.said), "items": rows, "running": bool(running), "at": time.time(), "calls": trail.calls,
        "learnt": list(dict.fromkeys(i["learnt"] for i in trail.items if i.get("learnt"))),
        "last_look": {"after": looks[-1]["after_call"], "why": look[1], "text": look[2]} if look else None,
        "chat": {"tokens": tokens, "window": trail.window, "part": min(1.0, round(tokens / trail.window, 3)) if tokens is not None and trail.window else None, "tidy_at": trail.start},
        "clips": sum(e["what"].startswith("CLIPPED") for e in trail.events)})


def _row(i: dict) -> dict:
    stands, proof = WORDS.get(i["state"], i["state"]), i.get("proof")
    return {"id": i["id"], "parent": i.get("parent"), "during": i.get("during"), "trip": bool(i.get("trip")), "what": i["what"], "short": i.get("short") or i["what"][:80], "done_when": i.get("done_when", ""),
            "stands": stands, "sure": stands != "done" or bool(proof) or i["state"] == "closed" or i.get("result") == BY_HIM,
            "proof": f"Command {proof['call']} showed: {proof['line']}" if proof else "", "result": i.get("result", ""), "why": i.get("why", ""), "learnt": i.get("learnt", ""), "pending": False}


def settle(v: dict) -> dict:
    """Order, levels, and where it is right now. Worked out from the rows, so it is right again after a correction."""
    rows = v["items"]
    known = {r["id"] for r in rows}
    steps = _tree([r for r in rows if not r["trip"]], known)
    above = {r["parent"] for r in steps}
    todo = [r for r in steps if r["stands"] not in OVER and r["id"] not in above] or [r for r in steps if r["stands"] not in OVER]
    step = next((r for word in ("a part is missing", "open", WORDS["changed"]) for r in todo if r["stands"] == word), None)
    trips = [r for r in rows if r["trip"] and r["stands"] == "open"]
    now = trips[-1] if trips else step
    under: dict = {}
    for r in rows:
        up = r["parent"] if r["parent"] in known else None
        if r["trip"] and up is None:                          # the trail does not say what a side trip interrupted: what was going on then
            up = r["during"] if r["during"] in known else step["id"] if step else None
        under.setdefault(up, []).append(r)
    out: list = []

    def walk(up, level: int) -> None:
        for r in under.pop(up, []):
            r["level"] = level
            out.append(r)
            walk(r["id"], level + 1)
    walk(None, 0)
    for r in out:
        r["now"] = r is now
        r["waiting"] = bool(trips) and (r is step or r in trips[:-1])
        r["state"] = "now" if r["now"] else r["stands"]
    v.update(items=out, now=now["id"] if now else None, stack=[{"id": t["id"], "text": f"Side trip: {t['what']}"} for t in trips],
             interrupted=step["id"] if trips and step else None, done=sum(r["stands"] == "done" for r in steps), total=sum(r["stands"] != "dropped" for r in steps))
    return v


def _tree(steps: list, known: set, up=None) -> list:
    """The steps from top to bottom, as they are read on the screen."""
    return [x for r in steps if (r["parent"] if r["parent"] in known else None) == up for x in [r, *_tree(steps, known, r["id"])]]


# ---------- files ----------
def place(base, chat: str) -> Path:
    return Path(base) / "config" / "trail" / f"{re.sub(r'[^A-Za-z0-9_-]', '_', str(chat))[:80] or '_'}.json"


def fix_place(base, chat: str) -> Path:
    return place(base, chat).with_suffix(".fix.json")


def save(path, data) -> None:
    path = Path(path)
    with _lock:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        for n in range(5):
            try:
                return os.replace(tmp, path)
            except PermissionError:                           # Windows: another program has it open for a moment
                if n == 4:
                    raise
                time.sleep(0.05)


def load(path, default=None):
    with _lock:
        try:
            got = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return default
    return got if default is None or isinstance(got, type(default)) else default


# ---------- the runner's side ----------
def publish(base, chat: str, trail, messages: list | None = None, running: bool = True, more: int = 0) -> None:
    """Writes the picture for the panel. Never stops the work: a picture that can not be written is only missed."""
    try:
        if any(i["trip"] and i["parent"] is None and "during" not in i for i in trail.items):
            step = view(trail)
            at = step["interrupted"] if step["stack"] else step["now"]
            for i in trail.items:
                if i["trip"] and i["parent"] is None:
                    i.setdefault("during", at)                # so it stays below that step when the work goes on
        save(place(base, chat), view(trail, messages, running, more))
    except OSError:
        pass


def pick_up(base, chat: str, trail) -> list[str]:
    """Takes his waiting corrections into the trail. Returns what was changed, in words."""
    path = fix_place(base, chat)
    with _lock:
        fixes = load(path, [])
        if not fixes:
            return []
        told = apply_fixes(trail, fixes)
        publish(base, chat, trail)
        try:
            path.unlink(missing_ok=True)
        except PermissionError:
            save(path, [])
    return told


def apply_fixes(trail, fixes: list) -> list[str]:
    """fixes = [{do, item, was, what}]. was = the words of the item when he clicked: another plan by now, then it is left alone."""
    new, told = {}, []
    for f in fixes:
        do, what = f.get("do"), str(f.get("what") or "").strip()
        if do == "add" and what:
            item = trail.add(what)
            new[f.get("item")] = item
            told.append(f"added: {what}")
        else:
            item = new.get(f.get("item")) or next((i for i in trail.items if i["id"] == f.get("item")), None)
            if item is None or item["what"] != f.get("was") or do not in DOES or do == "add" or do == "edit" and not what:
                continue
            if do == "edit":
                item.update(what=what, short=what[:80])
                if not item["trip"]:
                    item.update(done_when="", state="not started", proof=None, result="")      # other words, other proof: the next look says how it stands
            elif do == "reopen":
                item.update(state="open" if item["trip"] else "not started", proof=None, result="")
            else:
                for i in [item, *_below(trail.items, item["id"])]:
                    if WORDS.get(i["state"]) in OVER and i is not item:
                        continue
                    i.update(state="dropped" if do == "drop" else "closed" if i["trip"] else "works", proof=None, result="you dropped it" if do == "drop" else BY_HIM)
                    fault = trail.faults.get(i.get("fault"))
                    if i["trip"] and fault:
                        fault["times"] = 0                    # else the next failure opens the same side trip again at once
            told.append({"edit": "new words", "reopen": "open again", "drop": "dropped", "done": "done"}[do] + f": {item['what']}")
    if told:
        trail.pushed = 0                                      # the plan is another one: "finished" is asked anew
        trail.event("he corrected the plan: " + "; ".join(told))
    return told


def _below(items: list, top) -> list:
    out = [i for i in items if i["parent"] == top]
    return out + [x for i in out for x in _below(items, i["id"])]


# ---------- the page's side ----------
def shown(base, chat: str) -> dict | None:
    """The picture with his waiting corrections already in it. None = this chat has no plan."""
    with _lock:
        v, fixes = load(place(base, chat), {}), load(fix_place(base, chat), [])
    if not v.get("items"):
        return None
    v["running"] = v["running"] and time.time() - v["at"] < QUIET
    if v.get("kind") == "stack":
        return stack_view.shown(v, fixes)
    for f in fixes:
        do, item = f["do"], next((r for r in v["items"] if r["id"] == f["item"]), None)
        if do == "add":
            v["items"].append(dict(_row({"id": f["item"], "what": f["what"], "state": "not started"}), pending=True))
        elif item and item["what"] == f["was"]:
            if do == "edit":
                item.update(what=f["what"], short=f["what"][:80], **({} if item["trip"] else {"done_when": ""}))
            if do != "edit" or not item["trip"]:
                stands = {"drop": "dropped", "done": "done"}.get(do, "open")
                for r in [item, *(x for x in _below(v["items"], item["id"]) if do in ("drop", "done") and x["stands"] not in OVER)]:
                    r.update(stands=stands, proof="", sure=True, result={"drop": "you dropped it", "done": BY_HIM}.get(do, ""), pending=True)
            item["pending"] = True
    v["waiting"] = len(fixes)
    return settle(v)


def send_fix(base, chat: str, do: str, item=None, what: str = "") -> dict:
    """One correction of his. Waits in its file until the runner takes it up."""
    what = str(what or "").strip()
    if do not in {*DOES, *stack_view.DOES}:
        raise ValueError("That can not be done with a step.")
    if do in ("add", "edit") and not what:
        raise ValueError("Write what is to be done.")
    if len(what) > 2000:
        raise ValueError("That is too long for one step.")
    with _lock:
        v = shown(base, chat)
        if v is None:
            raise ValueError("This chat has no plan yet.")
        fix = {"do": do, "item": item, "what": what, "at": time.time()}
        if v.get("kind") == "stack":
            fix = stack_view.fix(v, do, item, what)
        elif do not in DOES:
            raise ValueError("That can not be done with a step.")
        elif do == "add":
            fix["item"] = f"new-{time.time_ns()}"
        else:
            row = next((r for r in v["items"] if r["id"] == item), None)
            if row is None:
                raise ValueError("The plan has changed meanwhile. Please look again.")
            fix["was"] = row["what"]
        save(fix_place(base, chat), [*load(fix_place(base, chat), []), fix])
        return shown(base, chat)
