"""THE WAY IN, ONE AFTER THE OTHER (his wish 12-28 00:24): "use your tools, if they fail, use your browser, if it still doesn't work load it and use it like a human". web.ladder says how far it may go by itself.
Plain code notices that a way failed and names the next one; the model does not have to come up with it. And before it looks for a fault in a page that he sees standing there, it has to look at the page as he does: tool browser, op look (a picture).
WHAT WORKED IS REMEMBERED for each website (his word 00:31): config/site_ways.json {website: {way: tools | browser | human, why, at, his}}. The next time it begins with that way. After a month a learned one is tried anew, because websites change; what HE set stays."""
from __future__ import annotations

import re
import time
from pathlib import Path

from . import site_rules
from .policy import NotRun
from .store import JsonStore

ASKS_HERE = re.compile(r"\b(?:curl(?:\.exe)?|wget|iwr|irm|Invoke-WebRequest|Invoke-RestMethod|Test-NetConnection|requests\.get|urlopen)\b", re.I)
LOCAL = re.compile(r"(?:https?://)?(?:localhost|127\.0\.0\.1)(?::\d+)?[^\s\"'`)|;]*", re.I)
EMPTY = re.compile(r"^(?:ERROR|error:|NOT RUN)|\b(?:403|429|503)\b.{0,40}\b(?:forbidden|too many|unavailable|error)|enable javascript|no text\)|captcha|are you (?:a )?human|access denied", re.I)
STEPS = ("click", "fill", "read", "details", "back")
AGAIN = 30 * 86400                                    # seconds after which a learned way is looked at anew
WAYS = ("tools", "browser", "human")
_trouble: dict = {}                                   # (chat, website, way) -> when that way failed last
_told: dict = {}                                      # (chat, what) -> when: each hint once in a while, not at every try


def _store(base) -> JsonStore:
    return JsonStore(Path(base) / "config" / "site_ways.json")


def known(base) -> dict:
    return {k: v for k, v in _store(base).load().items() if isinstance(v, dict) and v.get("way") in WAYS}


def way_of(base, host: str) -> dict:
    """What is known about this website: {} or {way, why, at, his}."""
    rows = known(base)
    row = rows.get(max((n for n in rows if n == host or site_rules.fits(host, [n])), key=len, default=""), {})
    return {} if row and not row.get("his") and time.time() - row.get("at", 0) > AGAIN else row


def put(base, name: str, way: str, why: str = "", his: bool = False) -> None:
    """way "" = forgotten."""
    if way and way not in WAYS:
        raise ValueError("There is no such way.")
    name = site_rules.entry(site_rules.typed(name) if his else name)
    if not his and known(base).get(name, {}).get("his"):
        return                                        # what he said stands
    _store(base).change(lambda d: {name: {"way": way, "why": why[:200], "at": time.time(), "his": his} if way else None})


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


def before(access, name: str, args: dict) -> str:
    """For web_fetch: the website is known not to answer that way. "" = try it."""
    if name != "web_fetch" or not _may(access, "browser"):
        return ""
    url = str(args.get("url") or "")
    row = way_of(access.base, _host(url)) if _host(url) else {}
    if row.get("way") not in ("browser", "human"):
        return ""
    return f"Not tried: this website is known to work only in the user's browser{' (he said so)' if row.get('his') else ''}. Tool browser, op open with {url}." + (HUMAN if row["way"] == "human" else "")


HUMAN = " There it works only like a person: look with op look, then tool computer in that window, op see, click and type."


def _went(access, host: str, way: str, why: str) -> None:
    """This way worked. Did the one before it fail here not long ago, it is remembered."""
    lower = WAYS[WAYS.index(way) - 1]
    if host and time.monotonic() - _trouble.pop((access.chat_id, host, lower), -1e9) < 3600:
        put(access.base, host, way, why)


def _failed(access, host: str, way: str) -> None:
    if host:
        if len(_trouble) > 500:
            _trouble.clear()
        _trouble[(access.chat_id, host, way)] = time.monotonic()


def _may(access, how: str) -> bool:
    far = str(access.opt("web.ladder"))
    if far == "stop" or access.modes.get("web") == "off":
        return False
    if how == "browser":
        return access.opt("browser.on") is True and access.opt("tool.browser") != "off"
    return far == "human" and access.opt("browser.on") is True and access.modes.get("input") != "off" and access.opt("tool.computer") != "off"


def _once(access, what: str) -> bool:
    key, now = (access.chat_id, what[:300]), time.monotonic()
    if now - _told.get(key, -1e9) < 600:
        return False
    if len(_told) > 500:
        _told.clear()
    _told[key] = now
    return True


def after(access, name: str, args: dict, said: str, failed: bool) -> str:
    """What stands under the answer of a tool: the next way, "" = none is needed."""
    try:
        return _after(access, name, args, str(said), failed)
    except (AttributeError, KeyError, TypeError):     # a pretend access in a test, a tool of its own: no hint
        return ""


def _after(access, name: str, args: dict, said: str, failed: bool) -> str:
    if name == "web_fetch" and (failed or len(said) < 1500 and EMPTY.search(said)):
        url = str(args.get("url") or "")
        _failed(access, _host(url), "tools")
        return f"This way did not work. The next one, as the user set it: tool browser, op open with {url}; that is his real browser. Does the text there not help: op look shows it as he sees it." if _may(access, "browser") and _once(access, url) else ""
    if name == "web_search" and (failed or said.startswith("Nothing")):
        return "The search did not work. The next way, as the user set it: tool browser, op open with https://search.brave.com/search?q=YOUR+WORDS" if _may(access, "browser") and _once(access, "search") else ""
    if name == "run_command":
        command = str(args.get("command") or "")
        if failed and ASKS_HERE.search(command) and (m := LOCAL.search(command)) and _may(access, "browser") and _once(access, m[0]):
            return f"Before you look for a fault: look at the page the way the user does. Tool browser, op open with {m[0]}, then op look. A command that gets no answer does not mean that the page is down in his browser."
        return ""
    op = str(args.get("op") or "").lower()
    if name == "browser" and not failed and op in ("open", "read") and len(said) > 700 and "NOT OPENED" not in said:
        host = _open_page(access)
        _went(access, host, "browser", "Its page could not be read by the tools, in your browser it could.")
        return HUMAN.strip() if way_of(access.base, host).get("way") == "human" and _once(access, "human " + host) else ""
    if name == "computer" and not failed and op in ("click", "double", "type", "key", "drag"):
        _went(access, _open_page(access), "human", "Pressing its buttons through the browser did not work, with mouse and keyboard it did.")
        return ""
    if name == "browser" and failed and op in STEPS and not said.startswith("NOT RUN"):
        _failed(access, _open_page(access), "browser")
    if name == "browser" and failed and str(args.get("op") or "").lower() in STEPS and not said.startswith("NOT RUN"):
        if _may(access, "human") and _once(access, "steps"):
            return "Does this go on failing: op look shows the page as the user sees it. After that the last way, as he set it: tool computer in the window of the browser, op see with a question, then click and type with mouse and keyboard, like a person."
        return ""
    return ""
