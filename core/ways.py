"""WHAT IT TRIES FIRST, AND WHAT THEN (his word 12-28 21:49: "try it this way, if that doesn't work, a different way ... for all the programs, configurable per program, per website, for the browser as a whole, per project, and in a workflow; it needs to save the ways that work").
For each KIND of work there is a list of ways, in his order, each on or off, with his own ways among them (words of his, or a job flow). config/ways.json {place: {kind: [{way, on, text, flow}]}}; place = all, project 3, browser, program notepad, site example.com: the narrowest place that has a list for the kind counts.
A job flow, or his message, can say it for that one job: a line "Ways: window, command" or "Ways for reading: browser, natural". core/ladder.py goes by this list; what worked where is kept there and in config/ways_learned.json."""
from __future__ import annotations

import re
import sqlite3
import time
from pathlib import Path

from . import bridge, program_rules, site_rules
from .store import JsonStore

KINDS = {"read": ("Read a web page", ("browser", "tools", "human")), "press": ("Press and fill in on a website", ("browser", "human")),
         "program": ("Do something with a program", ("command", "window", "human"))}
SEARCH = ("tools", "browser")                         # where it searches is set at the tool web_search (search_chain.py); a job flow can say here that his browser comes first
TEXT = ("once", "letters")                            # how text gets into a box is set with mouse and typing (core/manner.py); a job flow can say it here, and what was found out is kept here
LABEL = {"tools": "Its own tools", "browser": "Your browser", "human": "Natural: a look at the picture, then mouse and keyboard", "command": "A command or a small script", "window": "Its window: buttons and boxes", "once": "Instant", "letters": "Letter by letter", "own": "Your own way"}
WORDS = {"tools": r"(?:its |own )*tools?", "browser": r"(?:my |the |your )?browser", "human": r"natural(?:ly)?(?: mode)?|mouse(?: and keyboard)?", "command": r"commands?(?: (?:line|prompt))?|scripts?", "window": r"(?:its )?windows?|gui|buttons", "once": r"instant|(?:all )?at once|pasted?|paste", "letters": r"letters?|letter by letter|typ(?:e|ed|ing)"}
FOR = {"read": r"read\w*|pages?", "search": r"search\w*", "press": r"press\w*|click\w*|fill\w*|websites?|forms?", "program": r"programs?|apps?", "text": r"texts?|typing|boxes|box"}
LINE = re.compile(r"^[\s>*#-]*ways?(?: for ([a-z ]{3,40}))?\s*:\s*(.{3,200})$", re.I | re.M)
AGAIN = 30 * 86400                                    # after that a learned way is looked at anew
MOST, LONG = 8, 400


def _store(base) -> JsonStore:
    return JsonStore(Path(base) / "config" / "ways.json")


def _rows(kind: str, given) -> list[dict]:
    """His rows in his order; a way of the app that is missing there comes behind them, switched on."""
    out, seen = [], set()
    for r in given if isinstance(given, list) else []:
        way = r.get("way") if isinstance(r, dict) else ""
        if way == "own" and (str(r.get("text") or "").strip() or str(r.get("flow") or "").strip()):
            out.append({"way": "own", "on": r.get("on") is not False, "text": str(r.get("text") or "").strip()[:LONG], "flow": str(r.get("flow") or "").strip()[:80]})
        elif way in KINDS[kind][1] and way not in seen:
            seen.add(way)
            out.append({"way": way, "on": r.get("on") is not False})
    return out[:MOST] + [{"way": w, "on": True} for w in KINDS[kind][1] if w not in seen]


def load(base) -> dict:
    out = {}
    for name, d in _store(base).load().items():
        if isinstance(d, dict) and (now := {k: _rows(k, v) for k, v in d.items() if k in KINDS and isinstance(v, list)}):
            out[str(name)] = now
    return out


def place(kind: str, name: str = "") -> str:
    if kind in ("all", "browser"):
        return kind
    if kind == "project" and str(name).isdigit():
        return f"project {int(name)}"
    if kind == "program" and re.fullmatch(r"[\w .+()\-]{1,60}", program_rules.name(name)):
        return f"program {program_rules.name(name)}"
    if kind == "site":
        return f"site {site_rules.place(name)}"
    raise ValueError("Which program, website or project?")


def change(base, where: str, kind: str, rows: list | None) -> None:
    """rows None = as for the wider place."""
    if kind not in KINDS:
        raise ValueError("There is no such kind of work.")
    if rows is not None:
        rows = _rows(kind, rows)
        if not any(r["on"] for r in rows):
            raise ValueError("One way at least has to stay on.")
    _store(base).change(lambda d: {where: {k: v for k, v in {**(d.get(where) or {}), kind: rows}.items() if v is not None}})


def said(base, text: str) -> dict:
    """{kind: [ways]} of a line "Ways for ...: ..." in his message or in the job flow it names."""
    text = str(text or "")
    from . import flows
    files = re.findall(r"Follow the workflow in the file (\S.*?\.md)", text)
    try:
        files += [f["path"] for f in flows.named(base, text)]
    except (OSError, ValueError, RuntimeError, sqlite3.Error):
        pass
    for f in files[:3]:
        try:
            text += "\n" + Path(f).read_text(encoding="utf-8", errors="replace")[:20000]
        except OSError:
            continue
    out, every = {}, {**{k: own for k, (_l, own) in KINDS.items()}, "search": SEARCH, "text": TEXT}
    for m in LINE.finditer(text):
        ways = [w for part in re.split(r",|;|\bthen\b|>|->", m[2]) if (w := next((k for k, pattern in WORDS.items() if re.fullmatch(rf"(?:{pattern})", part.strip(" .").lower())), ""))]
        kinds = [k for k, pattern in FOR.items() if m[1] and re.search(rf"\b(?:{pattern})\b", m[1], re.I)] or [k for k, own in every.items() if ways and all(w in own for w in ways)]
        for k in kinds:
            if fit := [w for w in ways if w in every[k]]:
                out[k] = fit
    return out


def move_search(base) -> bool:
    """Until 0.66 the page Ways had an order for searching too. What he had set there for everything goes to the list at the tool web_search, once."""
    from . import agent_web, search_chain
    had = {k: v["search"] for k, v in _store(base).load().items() if isinstance(v, dict) and "search" in v}
    if not had:
        return False
    rows = [r for r in had.get("all") or [] if isinstance(r, dict)]
    agent_web.setup(base)
    if rows and rows[0].get("way") == "browser" and rows[0].get("on") is not False:
        search_chain.change({"order": [search_chain.HIS, *(p["name"] for p in search_chain.places() if p["name"] != search_chain.HIS)]})
    if any(r.get("way") == "browser" and r.get("on") is False for r in rows):
        search_chain.change({"name": search_chain.HIS, "on": False})
    _store(base).change(lambda d: {k: {a: b for a, b in d[k].items() if a != "search"} or None for k in had})
    return True


def learned(base) -> dict:
    """{"program notepad": {way, why, at}, "text example.com": ...}: for reading and pressing on websites see ladder.known."""
    return {k: v for k, v in JsonStore(Path(base) / "config" / "ways_learned.json").load().items() if isinstance(v, dict) and v.get("way") in LABEL and time.time() - v.get("at", 0) < AGAIN}


def letters_on(base, host: str) -> bool:
    """Found out: this website only takes text that is typed."""
    return any(k.startswith("text ") and v["way"] == "letters" and (k[5:] == host or site_rules.fits(host, [k[5:]])) for k, v in learned(base).items())


def learn(base, name: str, way: str, why: str = "") -> None:
    """way "" = forgotten."""
    JsonStore(Path(base) / "config" / "ways_learned.json").change(lambda _d: {name: {"way": way, "why": why[:200], "at": time.time()} if way else None})


def _old(access) -> set:
    """What the switch "When a way to the web fails" (before 0.34) had put off."""
    try:
        far = str((access.settings.load().get("agent") or {}).get("web.ladder") or "")
    except AttributeError:
        far = ""
    return {"stop": {"browser", "human"}, "browser": {"human"}}.get(far, set())


def rows(access, kind: str, program: str = "", host: str = "") -> tuple[list[dict], str]:
    """(the list that counts, where it was set: "" = nowhere, "chat" = in his words)."""
    now = (getattr(access, "ways_said", None) or {}).get(kind)
    if now:
        return [{"way": w, "on": True} for w in now] + [{"way": w, "on": False} for w in KINDS[kind][1] if w not in now], "chat"
    have, project = load(access.base), getattr(access, "project_now", None)
    places = [f"site {n}" for n in (site_rules.chain([n[5:] for n in have if n.startswith("site ")], host)[::-1] if host else ())] + (["browser"] if host or kind == "press" else [])
    places += [f"program {program}"] if program else []
    for where in (*places, f"project {project}", "all"):
        if got := (have.get(where) or {}).get(kind):
            return got, where
    off = _old(access) if kind in ("read", "press") else set()
    return [{"way": w, "on": w not in off} for w in KINDS[kind][1]], ""


def missing(access, kind: str, way: str) -> str:
    """Why this way is not there now on this PC, "" = it is. Such a way is never offered."""
    opt, modes = access.opt, access.modes
    if kind in ("read", "press") and modes.get("web") == "off":
        return "the web is switched off"
    if way == "browser" and (opt("browser.on") is not True or opt("tool.browser") == "off"):
        return "working in your browser is switched off"
    if way == "browser" and bridge.state(access.base) == "new":
        return "Symphony's extension is not in your browser yet (Computer use, Browser)"
    if way in ("window", "human") and (modes.get("input") == "off" or opt("tool.computer") == "off" or kind in ("read", "press") and opt("browser.on") is not True):
        return "mouse and keyboard are switched off"
    if way == "command" and (modes.get("run") == "off" or opt("tool.run_command") == "off"):
        return "commands are switched off"
    if way == "tools" and opt("tool.web_fetch") == "off":
        return "that tool is switched off"
    return ""


def order(access, kind: str, program: str = "", host: str = "") -> list[dict]:
    """The ways that are on and there, the first one first."""
    return [r for r in rows(access, kind, program, host)[0] if r["on"] and (r["way"] == "own" or not missing(access, kind, r["way"]))]


def say(base, kind: str, r: dict, program: str = "", url: str = "") -> str:
    """What the model is told to do for this way."""
    if r["way"] == "own":
        if r.get("flow"):
            from . import flows
            path = next((f["path"] for f in flows.listing(base) if f["name"].lower() == r["flow"].lower()), "")
            return f"the user's own job flow \"{r['flow']}\": read the file {path} and follow it." if path else ""
        return f"in the user's own words: {r['text']}"
    at = f" of {program}" if program else ""
    return {("read", "tools"): f"tool web_fetch{' with ' + url if url else ''}.", ("read", "browser"): f"tool browser, op open with {url or 'the address'}; that is his real browser. Does the text there not help: op look shows it as he sees it, op behind the data the page loads.",
            ("press", "browser"): "tool browser, op click and fill.",
            ("program", "command"): f"tool run_command: a command or a small script{', when ' + program + ' has one (its help or its documentation says so)' if program else ''}.",
            ("program", "window"): f"tool computer in the window{at}: op look, then click and type on its buttons and boxes by their number.", 
            ("program", "human"): f"tool computer in the window{at} in natural mode: op see with a question, then click and type by what is to be seen."}.get((kind, r["way"]), (f"tool browser, op open with {url}; " if url else "") + "op look shows the page as the user sees it; then tool computer in the window of the browser, op see with a question, then click and type with mouse and keyboard, in natural mode.")
