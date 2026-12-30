"""COOKIES OF WEBSITES HE CLOSES HIMSELF (his word 12-29 21:37 and 23:18: "delete cookies after I close the site window unless it has a login associated", set for each website, without touching the browser's own settings).
The row "mine" (browser.mine): keep, show (only written down what would go) or clean; for all, for a kind of website, for one. The extension (extension/mine.js) knows when the last tab of a website is closed and asks here.
It must not guess: do the names of the cookies look like a login and nobody has seen him sign in, they stay, and he is asked once on the page."""
from __future__ import annotations

import time
from pathlib import Path

from . import site_groups, site_own, site_rules
from .store import JsonStore

MOST, NEWS = 80, 60


def _log(base) -> JsonStore:
    return JsonStore(Path(base) / "config" / "site_mine.json", {"log": []})


def on(base, opt) -> bool:
    return bool((site_groups.anywhere(base, opt, "mine") | {d.get("mine") for d in site_own.load(base).values()}) & {"show", "clean"})


def _name(host: str) -> str:
    return site_rules.whole(site_rules.entry(site_rules.clean(host)))


def signed(base, host: str) -> None:
    """The extension saw it: a way to sign out on the page, or a password that was sent. What he said himself stays."""
    name = _name(host)
    if site_groups.logged(base).get(name, {}).get("is") not in ("login", "no"):
        site_groups._seen(base).change(lambda _d: {name: {"is": "login", "at": time.time()}})


def say(base, name: str, what: str) -> None:
    """His own word: login, no, or "" = forget what was seen."""
    if what not in ("login", "no", ""):
        raise ValueError("login or no.")
    name = _name(name)
    site_groups._seen(base).change(lambda _d: {name: {"is": what, "at": time.time(), "his": True} if what else {}})


def closed(base, opt, host: str, maybe: bool) -> dict:
    """{site, how: keep, show or clean, wait}: the last tab there is closed."""
    try:
        name = _name(host)
    except ValueError:                                # a number, a page on this PC
        return {"site": "", "how": "keep", "wait": 0}
    way = site_own.opt(base, host, opt)("browser.mine")
    own = site_own.of(base, host)
    if way != "keep" and maybe and "mine" not in own and site_groups.of(base, host) != "login" and site_groups.logged(base).get(name, {}).get("is") != "no":
        if name not in site_groups.logged(base):
            site_groups._seen(base).change(lambda _d: {name: {"is": "maybe", "at": time.time()}})
        way = "keep"
    return {"site": name, "how": way, "wait": int(own.get("wait", opt("browser.forget_wait")))}


def done(base, name: str, cookies: int, how: str) -> None:
    if cookies or how == "clean":
        _log(base).change(lambda d: {"log": [[time.time(), name[:200], int(cookies), how], *(d.get("log") or [])][:MOST]})


def news(base, opt) -> list:
    """What went in the last minute, for the small message (static/js/gone.js), the oldest first: [[when, website, cookies, how]]. The page asks every 15 seconds anyway and knows which ones it has said already."""
    if opt("browser.mine_tell") is not True:
        return []
    return [r for r in reversed(_log(base).load().get("log") or []) if r[2] and time.time() - r[0] < NEWS]


def view(base, opt=None) -> dict:
    seen = site_groups.logged(base)
    return {"on": bool(opt and on(base, opt)), "log": _log(base).load().get("log") or [], "maybe": sorted(k for k, v in seen.items() if v["is"] == "maybe"), "logins": sorted(k for k, v in seen.items() if v["is"] == "login"), "not": sorted(k for k, v in seen.items() if v["is"] == "no")}
