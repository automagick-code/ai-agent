"""WHAT IT TRIES FIRST, AND WHAT THEN. The app goes through the ways by itself, always in the same order (his word 01-01 14:08; until 0.67 there was a page Ways with orders of his own).
Reading: his browser, then the quick reader (reading.py). Searching: the places at the tool web_search (search_chain.py). Pressing: the browser, then Natural. Programs: a command, its window, Natural.
What worked is kept at the single website (ladder.py) or program (config/ways_learned.json) and comes first the next time; he can say it there himself, then it stays.
A job flow, or his message, can say it for that one job: a line "Ways: window, command" or "Ways for reading: browser, natural"."""
from __future__ import annotations

import re
import sqlite3
import time
from pathlib import Path

from . import bridge, site_rules
from .store import JsonStore

KINDS = {"read": ("Read a web page", ("browser", "tools", "natural")), "press": ("Press and fill in on a website", ("browser", "natural")),
         "program": ("Do something with a program", ("command", "window", "natural"))}
SEARCH = ("tools", "browser")                         # where it searches is set at the tool web_search (search_chain.py); a job flow can say here that his browser comes first
TEXT = ("once", "letters")                            # how text gets into a box is set with mouse and typing (core/manner.py); a job flow can say it here, and what was found out is kept here
LABEL = {"tools": "Its own tools", "browser": "Your browser", "natural": "Natural: a look at the picture, then mouse and keyboard", "command": "A command or a small script", "window": "Its window: buttons and boxes", "once": "Instant", "letters": "Letter by letter"}
WORDS = {"tools": r"(?:its |own )*tools?", "browser": r"(?:my |the |your )?browser", "natural": r"natural(?:ly)?(?: mode)?|mouse(?: and keyboard)?", "command": r"commands?(?: (?:line|prompt))?|scripts?", "window": r"(?:its )?windows?|gui|buttons", "once": r"instant|(?:all )?at once|pasted?|paste", "letters": r"letters?|letter by letter|typ(?:e|ed|ing)"}
FOR = {"read": r"read\w*|pages?", "search": r"search\w*", "press": r"press\w*|click\w*|fill\w*|websites?|forms?", "program": r"programs?|apps?", "text": r"texts?|typing|boxes|box"}
LINE = re.compile(r"^[\s>*#-]*ways?(?: for ([a-z ]{3,40}))?\s*:\s*(.{3,200})$", re.I | re.M)
AGAIN = 30 * 86400                                    # after that a learned way is looked at anew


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


def move(base) -> list[str]:
    """Once: what he had set on the page Ways (config/ways.json, gone with 0.68) goes where it belongs now. Gives what found no new place, for the log; the old file stays as ways_before.json."""
    file = Path(base) / "config" / "ways.json"
    if not file.exists():
        return []
    from . import agent_web, ladder, search_chain, site_own
    left = []
    for place, kinds in JsonStore(file).load().items():
        what, _, name = str(place).partition(" ")
        for kind, rows in kinds.items() if isinstance(kinds, dict) else ():
            rows = [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []
            on, off = [r.get("way") for r in rows if r.get("on") is not False], [r.get("way") for r in rows if r.get("on") is False]
            words = "; ".join(str(r.get("text")) for r in rows if r.get("way") == "own" and r.get("text"))
            first = next((w for w in on if w != "own"), "")
            try:
                if kind == "search" and place == "all":
                    agent_web.setup(base)
                    if first == "browser":
                        search_chain.change({"order": [search_chain.HIS, *(p["name"] for p in search_chain.places() if p["name"] != search_chain.HIS)]})
                    if "browser" in off:
                        search_chain.change({"name": search_chain.HIS, "on": False})
                elif what == "site" and kind in ("read", "press"):
                    if first and first != KINDS[kind][1][0] and not ladder.known(base).get(name, {}).get("his"):
                        ladder.put(base, name, first, "", True)
                    if words:
                        site_own.change(base, name, {"note": "\n".join(filter(None, [site_own.load(base).get(name, {}).get("note", ""), words]))})
                elif what == "program" and kind == "program":
                    if first and first != KINDS[kind][1][0]:
                        learn(base, place, first, "", True)
                    left += [f"{place}: {words}"] if words else []
                elif rows:
                    left.append(f"{place}, {kind}: {', '.join(filter(None, on))}")
            except (ValueError, KeyError) as exc:
                left.append(f"{place}, {kind}: {exc}")
    file.replace(file.with_name("ways_before.json"))
    return left


def learned(base) -> dict:
    """{"program notepad": {way, why, at}, "text example.com": ...}: for reading and pressing on websites see ladder.known."""
    return {k: v for k, v in JsonStore(Path(base) / "config" / "ways_learned.json").load().items() if isinstance(v, dict) and v.get("way") in LABEL and (v.get("his") or time.time() - v.get("at", 0) < AGAIN)}


def letters_on(base, host: str) -> bool:
    """Found out: this website only takes text that is typed."""
    return any(k.startswith("text ") and v["way"] == "letters" and (k[5:] == host or site_rules.fits(host, [k[5:]])) for k, v in learned(base).items())


def learn(base, name: str, way: str, why: str = "", his: bool = False) -> None:
    """way "" = forgotten. his: he said it himself; then nothing that is found out takes its place."""
    if way and (way not in LABEL or name.startswith("program ") and way not in KINDS["program"][1]):
        raise ValueError("There is no such way.")
    if not his and way and learned(base).get(name, {}).get("his"):
        return
    JsonStore(Path(base) / "config" / "ways_learned.json").change(lambda _d: {name: {"way": way, "why": why[:200], "at": time.time(), **({"his": True} if his else {})} if way else None})


def _old(access) -> set:
    """What the switch "When a way to the web fails" (before 0.34) had put off."""
    try:
        far = str((access.settings.load().get("agent") or {}).get("web.ladder") or "")
    except AttributeError:
        far = ""
    return {"stop": {"browser", "natural"}, "browser": {"natural"}}.get(far, set())


def rows(access, kind: str, program: str = "", host: str = "") -> tuple[list[dict], str]:
    """(the ways in their order, "chat" when his words for this job set it, else "")."""
    now = (getattr(access, "ways_said", None) or {}).get(kind)
    if now:
        return [{"way": w, "on": True} for w in now] + [{"way": w, "on": False} for w in KINDS[kind][1] if w not in now], "chat"
    off, first = _old(access) if kind in ("read", "press") else set(), learned(access.base).get(f"program {program}", {}).get("way") if program else ""
    return [{"way": w, "on": w not in off} for w in sorted(KINDS[kind][1], key=lambda w: w != first)], ""


def missing(access, kind: str, way: str) -> str:
    """Why this way is not there now on this PC, "" = it is. Such a way is never offered."""
    opt, modes = access.opt, access.modes
    if kind in ("read", "press") and modes.get("web") == "off":
        return "the web is switched off"
    if way == "browser" and (opt("browser.on") is not True or opt("tool.browser") == "off"):
        return "working in your browser is switched off"
    if way == "browser" and bridge.state(access.base) == "new":
        return "Symphony's extension is not in your browser yet (Computer use, Browser)"
    if way in ("window", "natural") and (modes.get("input") == "off" or opt("tool.computer") == "off" or kind in ("read", "press") and opt("browser.on") is not True):
        return "mouse and keyboard are switched off"
    if way == "command" and (modes.get("run") == "off" or opt("tool.run_command") == "off"):
        return "commands are switched off"
    if way == "tools" and opt("tool.web_fetch") == "off":
        return "that tool is switched off"
    return ""


def order(access, kind: str, program: str = "", host: str = "") -> list[dict]:
    """The ways that are on and there, the first one first."""
    return [r for r in rows(access, kind, program, host)[0] if r["on"] and not missing(access, kind, r["way"])]


def say(base, kind: str, r: dict, program: str = "", url: str = "") -> str:
    """What the model is told to do for this way."""
    at = f" of {program}" if program else ""
    return {("read", "tools"): f"tool web_fetch{' with ' + url if url else ''}.", ("read", "browser"): f"tool browser, op open with {url or 'the address'}; that is his real browser. Does the text there not help: op look shows it as he sees it, op behind the data the page loads.",
            ("press", "browser"): "tool browser, op click and fill.",
            ("program", "command"): f"tool run_command: a command or a small script{', when ' + program + ' has one (its help or its documentation says so)' if program else ''}.",
            ("program", "window"): f"tool computer in the window{at}: op look, then click and type on its buttons and boxes by their number.", 
            ("program", "natural"): f"tool computer in the window{at} in natural mode: op see with a question, then click and type by what is to be seen."}.get((kind, r["way"]), (f"tool browser, op open with {url}; " if url else "") + "op look shows the page as the user sees it; then tool computer in the window of the browser, op see with a question, then click and type with mouse and keyboard, in natural mode.")
