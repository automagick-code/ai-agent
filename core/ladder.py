"""THE WAY IN, ONE AFTER THE OTHER (his wish 12-28 00:24): "use your tools, if they fail, use your browser, if it still doesn't work load it and use it like a human". core/ways.py keeps his order for each kind of work and place; this file goes by it.
Plain code notices that a way failed and names the next one; the model does not have to come up with it. And before it looks for a fault in a page that he sees standing there, it has to look at the page as he does: tool browser, op look (a picture).
WHAT WORKED IS REMEMBERED for each website (his word 00:31): config/site_ways.json {website: {way: tools | browser | human, why, at, his}}. The next time it begins with that way. After a month a learned one is tried anew, because websites change; what HE set stays."""
from __future__ import annotations

import re
import time
from pathlib import Path

from . import page_shell, program_rules, site_rules, ways
from .policy import NotRun
from .store import JsonStore

ASKS_HERE = re.compile(r"\b(?:curl(?:\.exe)?|wget|iwr|irm|Invoke-WebRequest|Invoke-RestMethod|Test-NetConnection|requests\.get|urlopen)\b", re.I)
LOCAL = re.compile(r"(?:https?://)?(?:localhost|127\.0\.0\.1)(?::\d+)?[^\s\"'`)|;]*", re.I)
EMPTY = re.compile(r"^(?:ERROR|error:|NOT RUN)|\b(?:403|429|503)\b.{0,40}\b(?:forbidden|too many|unavailable|error)|enable javascript|no text\)|captcha|are you (?:a )?human|access denied", re.I)
STEPS = ("click", "fill", "read", "details", "back")
AGAIN = 30 * 86400                                    # seconds after which a learned way is looked at anew
WAYS = ("tools", "browser", "human")
MANY = 4                                              # so many parts that need the same way, and it is the whole website
HANDS = ("click", "double", "right", "drag", "type", "key")
ORDER_AGAIN = 600                                     # seconds in which the same order is not held against the model twice
_trouble: dict = {}                                   # (chat, website, way) -> when that way failed last
_told: dict = {}                                      # (chat, what) -> when: each hint once in a while, not at every try


def _store(base) -> JsonStore:
    return JsonStore(Path(base) / "config" / "site_ways.json")


def known(base) -> dict:
    return {k: v for k, v in _store(base).load().items() if isinstance(v, dict) and v.get("way") in WAYS}


def way_of(base, host: str) -> dict:
    """What is known about this page: {} or {way, why, at, his}. What was found out for its part (search.example.com, example.com/search) comes before what is known of the whole website."""
    rows = known(base)
    row = rows.get(next(iter(site_rules.chain(rows, host)[::-1]), ""), {})
    return {} if row and not row.get("his") and time.time() - row.get("at", 0) > AGAIN else row


def put(base, name: str, way: str, why: str = "", his: bool = False) -> None:
    """way "" = forgotten."""
    if way and way not in WAYS:
        raise ValueError("There is no such way.")
    name = site_rules.place(name) if his else site_rules.entry(name)
    if not his and known(base).get(name, {}).get("his"):
        return                                        # what he said stands
    _store(base).change(lambda d: {name: {"way": way, "why": why[:200], "at": time.time(), "his": his} if way else None})


def forget(base, name: str) -> None:
    """All that was found out for this place."""
    _store(base).change(lambda d: {name: None})
    _fine_file(base).change(lambda d: {name: None})


# ---------- a website and its parts (his word 01-01 06:48 and 06:52) ----------
# A part gets an entry of its own only when the usual way of the website failed there and another one worked. As long as everything works the usual way, there is nothing to keep apart.
def _spot(host: str) -> str:
    """Where a failure counts: this part of the website, so that it is not held against the others."""
    part = site_rules.area(host)
    return str(host) + (f"/{part}" if part else "")


def _fine_file(base) -> JsonStore:
    return JsonStore(Path(base) / "config" / "site_fine.json")


def _fine(base, host: str, way: str) -> None:
    """This way works on this website."""
    name, d = site_rules.entry(str(host)), _fine_file(base).load()
    if host and time.time() - (d.get(name) or {}).get(way, 0) > 86400:      # once a day is enough
        old = sorted(d, key=lambda k: max(d[k].values(), default=0))[:max(0, len(d) - 400)]
        _fine_file(base).change(lambda now: {**{k: None for k in old}, name: {**(now.get(name) or {}), way: time.time()}})


def found(base, host: str, way: str, failed: str, why: str) -> None:
    """One way failed here and this one worked. Did the failed one work elsewhere on the website, it is kept for this part alone; else for the website."""
    name, part, rows = site_rules.entry(str(host)), site_rules.area(host), known(base)
    if rows.get(name, {}).get("his"):
        return                                        # what he said of the website stands for its parts too
    usual = time.time() - (_fine_file(base).load().get(name) or {}).get(failed, 0) < AGAIN or rows.get(name, {}).get("way") == failed
    if not part or not usual and f"{name}/{part}" not in rows:
        return put(base, name, way, why)
    put(base, f"{name}/{part}", way, why)
    rows = known(base)
    same = [n for n, r in rows.items() if n.startswith(name + "/") and r["way"] == way and not r.get("his")]
    if way == "browser" and len(same) >= MANY and not rows.get(name, {}).get("his"):      # by now it is the website and no exception
        put(base, name, way, why)
        for n in same:
            put(base, n, "")


def _host(url: str) -> str:
    """The website, "" for a page on this PC or no address."""
    try:
        host = site_rules.host(url if "://" in url else "https://" + url)
    except (ValueError, NotRun):
        return ""
    return "" if LOCAL.match(host) or host.endswith(".localhost") else host


def _open_page(access) -> str:
    from . import browse
    tab = browse._tabs.get(browse._key(access))
    return _host(tab.url()) if tab else ""


def _program(access, args: dict) -> str:
    """The program a step with mouse and keyboard is about, "" = his browser, or not known."""
    from . import hands, his_browser
    try:
        h = hands.Hands(hands._the_desk(), access.chat_id, access=access)
        name = program_rules.name(h.program(h.window(args.get("window"))["id"]))
    except (ValueError, OSError, AttributeError, NotRun, RuntimeError):
        return ""
    return "" if his_browser.is_browser(name) else name


def _named(access, command: str) -> str:
    """A program with an order or a learned way of its own that this command is about."""
    names = {n[8:] for n in (*ways.load(access.base), *ways.learned(access.base)) if n.startswith("program ")} | set(program_rules.rules(access.base))
    return next((n for n in sorted(names, key=len, reverse=True) if re.search(rf"(?<![\w-]){re.escape(n)}(?:\.exe)?(?![\w-])", command, re.I)), "")


def which(access, name: str, args: dict) -> tuple | None:
    """(kind of work, way, program, website, name of the place) of a call, None = it is none of these."""
    op = str(args.get("op") or "").strip().lower()
    if name in ("web_fetch", "web_search"):
        host = _host(str(args.get("url") or "")) if name == "web_fetch" else ""
        return None if name == "web_fetch" and not host else ("read" if name == "web_fetch" else "search", "tools", "", host, _spot(host) or "search")
    if name == "browser" and op in ("open", "read", "look", "behind", "scroll", "parts", *STEPS):
        host = op == "open" and _host(str(args.get("url") or "")) or _open_page(access)
        search = op == "open" and re.search(r"[?&](?:q|query|p)=", str(args.get("url") or "")) and re.search(r"search|duckduckgo|bing|google|brave", host)
        return ("search" if search else "read" if op in ("open", "read", "look", "behind", "scroll", "parts") else "press", "browser", "", host, "search" if search else _spot(host)) if host else None
    if name == "computer" and op in HANDS:
        if program := _program(access, args):
            from . import manner
            return "program", "human" if manner.here(access, program=program).way == "human" else "window", program, "", program
        host = _open_page(access)
        return ("press", "human", "", host, _spot(host)) if host else None
    if name == "run_command" and (program := _named(access, str(args.get("command") or ""))):
        return "program", "command", program, "", program
    return None


def before(access, name: str, args: dict) -> str:
    """Why this call is not the way to go now, "" = go on. What he switched off is always held back; the order only once in ten minutes, then the model may have its reason."""
    try:
        return _before(access, name, args)
    except (AttributeError, KeyError, TypeError):
        return ""


def _before(access, name: str, args: dict) -> str:
    if not (at := which(access, name, args)):
        return ""
    kind, way, program, host, place = at
    if name == "web_fetch":                           # the app itself goes through the ways there (reading.py)
        return ""
    rows, his = ways.rows(access, kind, program, host)
    left = ways.order(access, kind, program, host)
    url = str(args.get("url") or "")
    known = way_of(access.base, host) if host and kind in ("read", "press") else ways.learned(access.base).get(f"program {program}", {}) if program else {}
    if his and any(r["way"] == way and not r["on"] for r in rows) and left:
        where = "in this chat or job flow" if his == "chat" else "for " + his.split(" ", 1)[-1].replace("all", "everything")
        return f"Not tried: the user switched this way off {where}. His first way: {ways.say(access.base, kind, left[0], program, url)}"
    if name == "run_command" and not his and known.get("way") in ("window", "human") and any(r["way"] == known["way"] for r in left) and _once(access, "known " + program):
        return f"Not run yet: commands for {program} failed here before, this worked: {ways.say(access.base, kind, {'way': known['way']}, program)} Is this command about something else, send it once more."
    if his:                                           # his own order: the ways before this one that are there and have not failed here lately
        names = [r["way"] for r in left]
        first = next((r for r in left[:names.index(way)] if not _lately(access, place, r)), None) if way in names else None
        if first and (text := ways.say(access.base, kind, first, program, url)) and _once(access, f"order {kind} {place}"):
            if first["way"] == "own":
                _failed(access, place, _key(first))
            return f"Not tried yet: in the user's order something else comes first: {text} Does that not work, or does it not fit this step: go on with this one."
    return ""


HUMAN = " There it works only like a person: look with op look, then tool computer in that window, op see, click and type."


def _key(r: dict) -> str:
    return r["way"] if r["way"] != "own" else "own " + (r.get("flow") or r.get("text") or "")[:60]


def _lately(access, place: str, r: dict) -> bool:
    return time.monotonic() - _trouble.get((access.chat_id, place, _key(r)), -1e9) < 3600


def _went(access, kind: str, place: str, way: str, why: str, host: str = "") -> None:
    """This way worked. Did another one fail here not long ago, it is remembered."""
    others = [w for w in ("command", "window", "tools", "browser", "human") if w != way]
    if way in WAYS and kind != "program":
        others = [WAYS[WAYS.index(way) - 1]] if way != "tools" else []
    bad = [w for w in others if place and time.monotonic() - _trouble.pop((access.chat_id, place, w), -1e9) < 3600]
    if bad and kind == "program":
        ways.learn(access.base, f"program {place}", way, why)
    elif bad and host:
        found(access.base, host, way, bad[0], why)
    if host and way != "human":
        _fine(access.base, host, way)


def _failed(access, place: str, way: str) -> None:
    if place:
        if len(_trouble) > 500:
            _trouble.clear()
        _trouble[(access.chat_id, place, way)] = time.monotonic()


def _may(access, way: str, kind: str = "read", program: str = "", host: str = "") -> bool:
    return any(r["way"] == way for r in ways.order(access, kind, program, host))


def _once(access, what: str) -> bool:
    key, now = (access.chat_id, what[:300]), time.monotonic()
    if now - _told.get(key, -1e9) < ORDER_AGAIN:
        return False
    if len(_told) > 500:
        _told.clear()
    _told[key] = now
    return True


def _next(access, kind: str, way: str, program: str, host: str, place: str, url: str = "") -> str:
    """The next way in his order that has not failed here lately; "" = there is none."""
    left = ways.order(access, kind, program, host)
    names = [r["way"] for r in left]
    later = left[names.index(way) + 1:] + left[:names.index(way)] if way in names else left
    for r in later:
        if r["way"] != way and not _lately(access, place, r) and (text := ways.say(access.base, kind, r, program, url)):
            if not _once(access, f"{kind} {place} {_key(r)} {url}"):
                return ""
            if r["way"] == "own":                     # it is told once; whether it worked is not known, so the next failure goes on
                _failed(access, place, _key(r))
            return f"This way did not work. The next one, as the user set it: {text}"
    return ""


def missed(access, url: str, way: str) -> None:
    """core/reading.py tried this way and it failed."""
    try:
        _failed(access, _spot(_host(url)), way)
    except (AttributeError, ValueError):
        pass


def worked(access, url: str, way: str, second: bool) -> None:
    """This way read the page. second: another one had failed just before; then it is kept for this website, or this part of it."""
    try:
        host, other = _host(url), "tools" if way == "browser" else "browser"
        if host and second:
            found(access.base, host, way, other, "Its page could not be read by the tools, in your browser it could." if way == "browser" else "In your browser its page did not come, the quick reader got it.")
        elif host:
            _fine(access.base, host, way)
    except (AttributeError, ValueError, OSError):
        pass


def after(access, name: str, args: dict, said: str, failed: bool) -> str:
    """What stands under the answer of a tool: the next way, "" = none is needed."""
    try:
        return _after(access, name, args, str(said), failed)
    except (AttributeError, KeyError, TypeError):     # a pretend access in a test, a tool of its own: no hint
        return ""


def _after(access, name: str, args: dict, said: str, failed: bool) -> str:
    if name == "run_command":
        command = str(args.get("command") or "")
        if failed and ASKS_HERE.search(command) and (m := LOCAL.search(command)) and _may(access, "browser") and _once(access, m[0]):
            return f"Before you look for a fault: look at the page the way the user does. Tool browser, op open with {m[0]}, then op look. A command that gets no answer does not mean that the page is down in his browser."
    if name not in ("web_fetch", "web_search", "browser", "computer", "run_command") or said.startswith("NOT RUN") or not (at := which(access, name, args)):
        return ""
    kind, way, program, host, place = at
    op, url = str(args.get("op") or "").lower(), str(args.get("url") or "")
    bad = failed or name == "web_fetch" and (page_shell.MARK in said or len(said) < 1500 and EMPTY.search(said)) or name == "web_search" and said.startswith("Nothing")
    if bad and name == "browser" and op in ("read", "look", "open", "behind", "scroll"):      # a page that is no page: the browser itself is fine
        kind = "press"
    if bad and name == "web_fetch" and "human is there" in said:      # a check for humans: no other way is named
        return ""
    if bad:
        again = _lately(access, place, {"way": way})
        _failed(access, place, way)
        if name == "run_command" and not again and not ways.rows(access, kind, program)[1]:      # a command may be wrong once
            return ""
        return _next(access, kind, way, program, host, place, url)
    if name == "browser" and op in ("open", "read") and len(said) > 700 and "NOT OPENED" not in said:
        _went(access, "read", place, "browser", "Its page could not be read by the tools, in your browser it could.", host)
        return HUMAN.strip() if way_of(access.base, host).get("way") == "human" and _once(access, "human " + host) else ""
    if name == "computer":
        _went(access, kind, place, way, "Commands for it failed, in its window it worked." if kind == "program" else "Pressing its buttons through the browser did not work, with mouse and keyboard it did.", host)
    if name == "web_fetch" and len(said) > 700 or name == "browser" and op in ("click", "fill"):      # the usual way works here
        _fine(access.base, host, way)
    if name == "run_command":
        _went(access, kind, place, way, "In its window it failed, by command it worked.")
    return ""
