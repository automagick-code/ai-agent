"""WHAT WAITS FOR HIM, IN PLAIN WORDS (12-29 20:01, his picture: "{'op': 'wait', 'seconds': 8}" with an Allow beside it: "pretty useless as far as an explanation").
Each card says: which job, what he had asked for, what the agent wanted, why it did not do it alone, and what his click does NOW.
A step with mouse, keyboard or browser counts only for its moment: hours later "click there" would press anything. Those get no Allow: one card for each job, "let it try again" or "forget it", and after a day they go by themselves."""
from __future__ import annotations

import re
import time

from . import chatstore, timers

DAY = 86400
MOMENT = {"computer", "browser"}
KEYS = {"click": "click on", "double": "double click on", "right": "right click on", "press": "press", "drag": "drag", "focus": "go to", "look": "look at", "see": "look at", "check": "tick", "choose": "choose", "fill": "fill in", "open": "open", "read": "read", "find": "look for", "search": "search for", "back": "go back", "close": "close"}
WHY = ((re.compile(r"can not see what this would press"), "The app could not tell which button that is, so it did not let it click without you."),
       (re.compile(r"until this reply is finished"), "Mouse and keyboard need your yes, and you did not answer in time or were not there."))


def _target(args: dict) -> str:
    on = str(args.get("on") or args.get("to") or args.get("url") or args.get("name") or args.get("what") or "").strip()
    if on and not on.isdigit():
        return f"\u201c{on[:120]}\u201d"
    asked = re.sub(r"^\s*(?:where|which|what)\s+(?:is|are)\s+(?:the\s+)?", "", str(args.get("question") or ""), flags=re.I).strip(" ?")
    return f"\u201c{asked[:160]}\u201d" if asked else f"number {on} in the window" if on else ""


def step(args: dict) -> str:
    """One step with mouse, keyboard or browser: "click on “Save” in Notepad"."""
    op, where = str(args.get("op") or "").strip().lower(), str(args.get("window") or "").strip()
    text = str(args.get("text") or "")
    if op == "wait":
        said = f"wait {args.get('seconds') or 'some'} seconds"
    elif op == "type":
        said = f"type \u201c{text[:200]}\u201d" if text else "type your clipboard" if args.get("clipboard") else "type something"
    elif op == "key":
        said = f"press the keys {args.get('keys') or '?'}"
    elif op == "scroll":
        said = "scroll"
    elif op == "windows":
        said = "see which windows are open"
    else:
        said = f"{KEYS.get(op, op or 'do something')} {_target(args)}".strip()
        said += f" and write \u201c{text[:200]}\u201d" if text else ""
    return said + (f" in {where[:60]}" if where else "")


def _wanted(x: dict) -> str:
    a, name = x["args"], x["name"]
    if name == "computer":
        return "use the mouse and the keyboard" if "until this reply is finished" in x["why"] else step(a)
    if name == "browser":
        return f"{step(a)}, in your browser"
    path = str(a.get("path") or "")
    what = {"run_command": "run a command", "delete": f"delete {path}", "write_file": f"write the file {path}", "edit_file": f"change the file {path}", "move": f"move {path}"}.get(name)
    return what or f"use the tool {name}" + (f" with {path}" if path else "")


def said(x: dict) -> str:
    return f"It wanted to {_wanted(x)}"


def over(x: dict, now: float | None = None) -> bool:
    """A step of a moment long gone."""
    return x["state"] == "open" and x["name"] in MOMENT and (now or time.time()) - x["time"] > DAY


def _asked(chats: dict, chat: str, at: float) -> str:
    """His last message before it."""
    said = [str(m.get("content") or "") for m in (chats.get(chat) or {}).get("messages") or [] if m.get("role") == "user" and float(m.get("time") or 0) / 1000 <= at + 5]
    text = " ".join(said[-1].split("\n__NOTE__")[0].split()) if said else ""
    return text[:200] + ("\u2026" if len(text) > 200 else "")


def cards(base, items: list[dict], now: float | None = None) -> list[dict]:
    """The open ones of core/held.py as cards; many steps of one job are one card."""
    now, out, jobs = now or time.time(), [], {}
    items = [x for x in items if x["state"] == "open" and not over(x, now)]
    if not items:
        return []
    chats, names = {str(c.get("id")): c for c in chatstore.load(base)}, {str(e["id"]): e for e in timers.rows(base)}
    for x in sorted(items, key=lambda x: x["time"]):
        chat, moment = str(x.get("chat") or ""), x["name"] in MOMENT
        timer = names.get(chat.split("-")[1]) if chat.startswith(timers.MARK) and "-" in chat else None
        if moment and (card := jobs.get(chat)):
            card["ids"].append(x["id"])
            card.update(at=x["time"], more=card["more"] + 1)
            card["steps"].append(step(x["args"]))
            continue
        why = next((said for p, said in WHY if p.search(x["why"])), "")
        card = {"kind": "held", "id": x["id"], "ids": [x["id"]], "chat": chat, "open": str(timer.get("chat") or "") if timer else chat, "at": x["time"], "more": 0, "moment": moment, "switch": bool(x.get("about")),
                "job": f"Timed job: {str(timer['what'])[:80]}" if timer else "A timed job that is not there any more" if chat.startswith(timers.MARK) else "",
                "timed": chat.startswith(timers.MARK), "asked": "" if timer else _asked(chats, chat, x["time"]), "summary": said(x),
                "why": why or f"Why it did not do it alone: {x['why']}.", "steps": [step(x["args"])] if moment else [],
                "detail": "" if moment else str(x.get("shown") or x["args"].get("command") or x["args"].get("path") or x["args"])[:4000],
                "now": "That moment is over, so nothing can be allowed any more. The job went on without it." if moment else "The job went on without it. Allow does exactly this now, as it stands here."}
        if moment:
            jobs[chat] = card
        out.append(card)
    return out
