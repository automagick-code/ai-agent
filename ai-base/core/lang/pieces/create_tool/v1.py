"""CREATE A TOOL (his word, 12-23): there is no card for it, so one is made. For now only for a program that is on this PC: it tells how it is used, the model fills in the card, the app checks it.
What to do when the program is not there at all is still open (another program, a small script, installing it): it ends with "need", and FIX IT goes on.
args: tool, inputs, why, old (the card that was wrong), said (what it said then)"""
from __future__ import annotations

import re

from ...engine import END, Loop, app, model
from ..use_tool import v1 as old

NEVER = re.compile(r"^(?:shutdown|logoff|format|diskpart|bcdedit|reg|regedit|cipher|sfc|dism|vssadmin|wbadmin|fdisk|mkfs[\w.]*|dd|reboot|halt|poweroff|init|rundll32|mshta|taskkill|netsh)(?:\.(?:exe|com|cmd))?$", re.I)

NAME, WHAT = "create_tool", "Makes the card of a tool nobody has told the app about"
WHY = "The half that was there already, as a piece of its own"


def begin(s):
    a = s.args
    s.d["calls"] = [{"inputs": dict(a.get("inputs") or {}), "errors": [a["said"]] if a.get("said") else [], "seen": [], "state": ""}]
    if a.get("old"):
        s.d["card"], s.d["program"] = a["old"], (s.job.box.card(a["old"]) or {}).get("program") or ""
        return "on this PC", s.d["program"]
    if NEVER.search(re.sub(r".*[\\/]", "", str(a.get("tool") or ""))):      # even asking it for its help may start it: shutdown -h puts the PC to sleep
        s.end("impossible", why=f"{a.get('tool')} changes the PC itself; it is not tried out. It can only be run as a whole command that he sees")
        return "not here", s.out["why"]
    where = s.job.box.program(a.get("tool"))
    if where:
        s.d["program"] = where
        return "on this PC", where
    s.need("missing", f"the program {a.get('tool')}", tool=a.get("tool"))
    return "not here", f"{a.get('tool')} is not on this PC"


def close(s):
    if s.out.get("is"):
        return "ok", s.out["is"]
    if s.d.get("wrote"):
        s.end("done", result=s.d["card"], tool=s.d["card"], inputs=s.d["calls"][0]["inputs"])
    else:
        s.end("impossible", why=s.d.get("cut") or f"nobody could find out how {s.args.get('tool')} is called")
    return "ok", s.out["is"]


def table() -> Loop:
    return Loop(NAME, "Create a tool", WHAT, "begin", "close", 1, {
        "begin": app("Is the program on this PC?", begin, {"on this PC": "help", "not here": "close"}, 1, "close"),
        "help": app("Lets the program tell how it is used", old.read_help, {"there": "card", "no help": "card"}, 1, "card", uses="The program itself, called for its help"),
        "card": model("How is this program called?", old.write_card, {"written": "close", "no card": "close"}, 1, "close"),
        "close": app("Keeps the card", close, {"ok": END}, 1, END),
    })
