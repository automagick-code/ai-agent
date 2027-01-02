"""KEEP THIS AS THE WAY TO DO IT (plan of 12-28, "D. Websites" and "Keep this as a job flow"): what worked once becomes a job flow, for one website or for a whole job. Written by the app from its own log (core/activity.py), so it holds what was really done, not what the model says it did.
What failed stays out. Words he searched for are marked as "last time", so the flow fits the next thing too. It is an ordinary job flow: he can change it, and for a website it is told to the model when it comes there (core/browse.py)."""
from __future__ import annotations

import re
import time
from pathlib import Path

from . import activity, diary, diary_say, flows, program_rules, site_own, site_rules, ways
from .store import JsonStore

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


def _programs(base, rows: list[dict]) -> str:
    """What worked in the programs of this job after another way had failed (core/ways.py), when it is the same for all of them: it goes into the flow as its line "Ways for programs"."""
    used = {program_rules.name(str(r.get("subject") or "")) for r in rows if r["tool"] == "computer" and r.get("subject")}
    known = {n[8:]: r["way"] for n, r in ways.learned(base).items() if n.startswith("program ")}
    found = {known.get(n, "") for n in used}
    return {"command": "command, window, natural", "window": "window, natural, command", "natural": "natural, window, command"}.get(next(iter(found)), "") if len(found) == 1 else ""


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
    more, ways_ = len(steps) - MOST, _programs(base, s["rows"])
    asked = "; ".join(f"\"{t}\"" for t in s["fors"][:3])
    return "\n".join([f"How it was done{' on ' + site if site else ''}. It was for: {asked}", "", *(f"{n}. {t}" for n, t in enumerate(steps[:MOST], 1)), *([f"(and {more} more steps, left out)"] if more > 0 else []), "", *([f"Ways for programs: {ways_}", ""] if ways_ else []),
                      "This is what worked last time, written down by the app. Take what is wanted THIS time in place of the old words. Something looks different: look for the same thing under another name. A step is not needed: leave it out. Paying, sending and deleting need the user's yes as always."])


def keep(base, key: str, name: str, site: str = "") -> str:
    """Saves it under this name; for a website it is also the way to do it there from now on. Gives the name as it is kept."""
    file = flows._file(base, name)
    flows.save(base, file.stem, text(base, key, site))
    if site:
        site_own.change(base, site, {"flow": file.stem})
    return file.stem


ENOUGH = 3                                            # fewer steps that worked are no way worth keeping


def steps_of(said: str) -> int:
    return len(re.findall(r"(?m)^\d+\. ", said))


def _name(base, site: str) -> str:
    return f"On {site}"[:56]


def now(access, run: str, name: str = "", site: str = "") -> str:
    """He said in the chat that this is the way to do it there (tool browser, op keep): the newest work of this chat on that website. Gives what the model is to say."""
    base, key = access.base, run
    found, _more = diary.of(base, _ago(14), _ago(0), access.chat_id)
    want = site_rules.entry(site_rules.typed(site)) if site else ""
    for s in found:
        sites = [r["site"] for r in reversed(s["rows"]) if r.get("site") and not diary_say.bad(r)]
        if here := next((x for x in sites if not want or x == want or site_rules.fits(x, [want])), ""):
            kept = keep(base, s["key"] if not key or key not in s["runs"] else key, name or _name(base, here), here)
            return f"Kept: on {here} it is done this way from now on. It is the job flow \"{kept}\" (Jobs, Job flows) and it is chosen for that website already (Computer use, Browser, {here}, \"How it is done here\"). Nothing else has to be saved. Tell the user this in one sentence."
    raise ValueError(f"In this chat nothing was done{' on ' + want if want else ' on a website'} that could be kept: it has to be done there once, in his browser, and work.")


def _ago(days: float) -> float:
    return time.time() - days * 86400 + 1


def _asked(base) -> JsonStore:
    return JsonStore(Path(base) / "config" / "keep_ways.json", {"no": []})


def no(base, site: str) -> None:
    _asked(base).change(lambda d: {"no": [*[x for x in d["no"] if x != site], site][-500:]})


def after(access, run: str) -> dict | None:
    """A reply is over and it worked on a website for which no way is kept yet. browser.keep_way: ask = a line under the answer, auto = it is kept at once. -> {site, key, kept: name or ""}"""
    how = access.opt("browser.keep_way")
    if how not in ("ask", "auto") or access.trial or not run:
        return None
    alone, base = access.chat_id.startswith("timer-"), access.base
    if how == "ask" and alone:
        return None
    try:
        rows = diary.one(base, run)["rows"]
    except ValueError:
        return None
    done = [r for r in rows if r["run"] == run and r.get("site") and r["tool"] == "browser"]
    for site in dict.fromkeys(r["site"] for r in reversed(done)):
        if site_own.of(base, site).get("flow") or how == "ask" and site in _asked(base).load()["no"] or diary_say.bad([r for r in done if r["site"] == site][-1]):      # what it did last there has to have worked
            continue
        try:
            if steps_of(text(base, run, site)) < ENOUGH:
                continue
            return {"site": site, "key": run, "kept": keep(base, run, _name(base, site), site) if how == "auto" else ""}
        except ValueError:
            continue
    return None


def told(base, host: str) -> str:
    """For the model when it opens a page there, "" = nothing is kept."""
    name = site_own.of(base, host).get("flow") if host else ""
    path = next((f["path"] for f in flows._every(base) if f["name"] == name), "") if name else ""
    return f"The user kept how things are done on this website: the job flow \"{name}\". Is it the same sort of job, read the file {path} first and go by it." if path else ""
