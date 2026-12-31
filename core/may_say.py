"""THE MODEL KNOWS BEFOREHAND WHAT IT MAY NOT DO (his word 12-29 21:03: "it should know what it's allowed to do and when it's getting stopped for a particular reason"). Until now it was told only when it was stopped, in the middle of a job.
At the start of a chat: what stands on No. In a timed job, where nobody can press Allow: also what would be asked. Only words; the locks are policy.py and runner.py."""
from __future__ import annotations

from . import bridge, once
from .options import ACTS

HANDS = {"browser": "work on websites in his browser", "computer": "use mouse and keyboard in programs", "phone": "write to his phone", "web_search": "search the web"}


def rows(access) -> dict[str, list[str]]:
    """{no, ask, later}: what stands on each answer, in words."""
    out: dict = {"no": [], "ask": [], "later": []}
    for id_, name, *_rest in ACTS:
        if (how := access.opt(f"do.{id_}")) in out:
            out[how].append(name[0].lower() + name[1:])
    if access.opt("browser.on") is not True:
        out["no"].append(HANDS["browser"])
    elif bridge.state(access.base) == "new":
        out["no"].append(HANDS["browser"] + " (not set up yet: his page Computer use, Browser, shows how)")
    for tool in ("computer", "web_search"):
        how = access.opt(f"tool.{tool}")
        mode = access.modes.get("input" if tool == "computer" else "web")
        if how == "off" or mode == "off":
            out["no"].append(HANDS[tool])
        elif how == "ask" or mode == "ask":
            out["ask"].append(HANDS[tool])
    return out


def chat(access) -> str:
    """For the start of a chat."""
    no = rows(access)["no"]
    return f"\nThe user has switched these off: {', '.join(no)}. Do not plan on them. Does the job need one, say so at once and go on with the rest." + (" Only when he himself asks for exactly that in this chat: try it, the app asks him then." if once.on(access) else "") if no else ""


def timed(access) -> str:
    """For a job that runs while nobody is there."""
    got = rows(access)
    lines = [f"Switched off: {', '.join(got['no'])}." if got["no"] else "", f"Needs his yes, and nobody is there to give it, so it is refused: {', '.join(got['ask'])}." if got["ask"] else "",
             f"Is put on his list instead of being done: {', '.join(got['later'])}." if got["later"] else ""]
    said = " ".join(filter(None, lines))
    return f"\n\nWhat you may not do in this job: {said} Find a way that does not need it, or leave that part out and say at the end what was left out and why." if said else ""
