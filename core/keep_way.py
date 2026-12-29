"""KEEP THIS AS THE WAY TO DO IT (plan of 12-28, "D. Websites" and "Keep this as a job flow"): what worked once becomes a job flow, for one website or for a whole job. Written by the app from its own log (core/activity.py), so it holds what was really done, not what the model says it did.
What failed stays out. Words he searched for are marked as "last time", so the flow fits the next thing too. It is an ordinary job flow: he can change it, and for a website it is told to the model when it comes there (core/browse.py)."""
from __future__ import annotations

import re
from pathlib import Path

from . import diary, diary_say, flows, site_own

MOST = 40
QUIET = re.compile(r"^(?:read|looked at|went back|closed|waited|scrolled|brought|tried)", re.I)


def _step(r: dict) -> str:
    what, tool = str(r["what"]).strip(), r["tool"]
    if tool == "browser":
        out = []
        for one in what.split("; "):
            if m := re.match(r'searched for "(.+)"$', one):
                out.append(f'Search there for what is wanted this time (last time: "{m[1]}").')
            elif m := re.match(r"opened (.+)$", one):
                out.append(f"Open https://{m[1]}")
            elif m := re.match(r"pressed (.+)$", one):
                out.append(f"Press {m[1]}.")
            elif m := re.match(r"wrote into (.+)$", one):
                out.append(f"Fill in {m[1]}.")
            elif not QUIET.match(one):
                out.append(one[:1].upper() + one[1:] + ".")
        return " ".join(out)
    if tool == "computer":
        return "" if QUIET.match(what) else what[:1].upper() + what[1:] + (f" ({r['subject']})" if r.get("subject") and "in \"" not in what else "") + "."
    if tool == "run_command":
        return f"Run: {' '.join(what.split())[:400]}"
    if tool in ("web_fetch", "web_search"):
        return f"{'Read' if tool == 'web_fetch' else 'Search the web, last time for'}: {what[:200]}"
    files = r["files"]
    names = [Path(p).name for k in ("made", "changed") for p in files.get(k, [])]
    return f"Write {', '.join(names[:4])}." if names else ""


def text(base, key: str, site: str = "") -> str:
    s = diary.one(base, key)
    steps: list[str] = []
    for r in s["rows"]:
        if diary_say.bad(r) or site and r.get("site") != site:
            continue
        one = _step(r)
        if one and (not steps or steps[-1] != one):
            steps.append(one)
    if not steps:
        raise ValueError("There is no step in it that worked and could be done again.")
    more = len(steps) - MOST
    asked = "; ".join(f"\"{t}\"" for t in s["fors"][:3])
    return "\n".join([f"How it was done{' on ' + site if site else ''}. It was for: {asked}", "", *(f"{n}. {t}" for n, t in enumerate(steps[:MOST], 1)), *([f"(and {more} more steps, left out)"] if more > 0 else []), "",
                      "This is what worked last time, written down by the app. Take what is wanted THIS time in place of the old words. Something looks different: look for the same thing under another name. A step is not needed: leave it out. Paying, sending and deleting need the user's yes as always."])


def keep(base, key: str, name: str, site: str = "") -> str:
    """Saves it under this name; for a website it is also the way to do it there from now on. Gives the name as it is kept."""
    file = flows._file(base, name)
    flows.save(base, file.stem, text(base, key, site))
    if site:
        site_own.change(base, site, {"flow": file.stem})
    return file.stem


def told(base, host: str) -> str:
    """For the model when it opens a page there, "" = nothing is kept."""
    name = site_own.of(base, host).get("flow") if host else ""
    path = next((f["path"] for f in flows._every(base) if f["name"] == name), "") if name else ""
    return f"The user kept how things are done on this website: the job flow \"{name}\". Is it the same sort of job, read the file {path} first and go by it." if path else ""
