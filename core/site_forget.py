"""CLEANING UP AFTER A WEBSITE (his word 12-29 00:59): when the agent is done on a website and goes to another one, what that website left in his browser goes after a moment. For all websites or for each one apart (browser.forget, site_own.py).
The work is done in the extension (extension/forget.js): it knows which cookies were there before. This only says where, how and after how long, and writes down what it did."""
from __future__ import annotations

from . import site_groups, site_own, site_rules, site_visits


def anywhere(base, opt) -> bool:
    return bool(site_groups.anywhere(base, opt, "forget") - {"no"}) or any(d.get("forget", "no") != "no" for d in site_own.load(base).values())


def of(base, opt, host: str) -> dict:
    """For this address: {site, how: no, new or all, wait: seconds}."""
    try:
        host = site_rules.clean(host)
    except ValueError:                                # a number, a page on this PC
        host = ""
    if not host:
        return {"site": host, "how": "no", "wait": 0}
    mine = site_own.of(base, host)
    wait = mine.get("wait", opt("browser.forget_wait"))
    return {"site": site_rules.whole(site_rules.entry(host)), "how": site_own.opt(base, host, opt)("browser.forget"), "wait": int(wait)}


def done(base, site: str, cookies: int, whole: bool, his: bool) -> None:
    text = "did not clean up: you had this website open yourself" if his else f"cleaned up: {cookies} cookie{'' if cookies == 1 else 's'}" + (" and all else it had stored" if whole else "")
    site_visits.note(base, site, text)
