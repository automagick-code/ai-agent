"""WHAT COUNTS ON A KIND OF WEBSITE (his word 12-29 23:18: "one thing on websites that are not well known, a different thing on the first 10,000 ... and for websites I have logins for"). The same rows as for one website, for each kind.
What counts first: the one website (site_own.py), then "where I have a login", then how well known it is (site_lists.py), then all websites (options browser.*). config/site_groups.json: {kind: {row: answer}}.
"go" = may it go there at all, for websites that are not on his list; for all websites that is browser.sites."""
from __future__ import annotations

from pathlib import Path

from . import logins, options_fixed, site_lists, site_rules
from .store import JsonStore

GROUPS = {"login": "Websites where you have a login", "top10k": "The biggest ones (first 10,000)", "top100k": "Well known (first 100,000)", "top1m": "Less known (first million)", "unknown": "Hardly known"}
HELP = {"login": "Where the app keeps a password for you, where you let it sign in, and where the extension saw that you are signed in. This counts before how well known the website is.",
        "top10k": "By the ranking of the most visited websites: the big names.", "top100k": "Also most shops and newspapers.", "top1m": "Many small ones, and now and then a bad one.",
        "unknown": "Not among the first million. A small shop can be one; a page somebody made yesterday to cheat people too."}
GO = ("no", "ask", "words", "read", "yes")
TOPS = {"top10k": 10_000, "top100k": 100_000, "top1m": 1_000_000}
KEEP = {"login": {"mine": "keep"}}                    # as it comes: closing a website never signs him out


def _store(base) -> JsonStore:
    return JsonStore(Path(base) / "config" / "site_groups.json")


def _seen(base) -> JsonStore:
    """Where he has a login, as far as the extension saw it: {website: {"is": login, no or maybe, "at"}}."""
    return JsonStore(Path(base) / "config" / "site_logins.json")


def answers() -> dict:
    from . import site_own
    return {"go": GO, **{k: tuple(a for a in v if a != "limit") for k, v in site_own.ANSWERS.items()}}


def _before(opt) -> dict:
    """Until he sets something here, his two rows of before 0.40 count: "not well known" (browser.small) and what is well known (browser.top)."""
    small, top = opt("browser.small"), opt("browser.top")
    if opt("browser.sites") != "yes" or small not in ("no", "ask", "read"):
        return {}
    out = ["top1m", "unknown"] if top in ("100k", None) else ["top100k", "top1m", "unknown"] if top == "10k" else ["unknown"]
    return {g: {"go": small} for g in out}


def load(base, opt) -> dict:
    d, allowed = _store(base).load(), answers()
    if not d.get("made"):
        d = {**KEEP, **_before(opt)}
    return {g: {k: v for k, v in (d.get(g) or {}).items() if v in allowed.get(k, ())} for g in GROUPS}


def change(base, opt, group: str, put: dict) -> None:
    """put: {row: answer, or "" = as for all websites}."""
    if group not in GROUPS:
        raise ValueError("There is no such kind of website.")
    now, allowed = load(base, opt), answers()
    for k, v in put.items():
        if k not in allowed or v not in (*allowed[k], "", None):
            raise ValueError("There is no such answer.")
        now[group].pop(k, None)
        if v:
            now[group][k] = v
    _store(base).change(lambda _d: {"made": True, **now})


# ---------- where he has a login ----------
def logged(base) -> dict:
    return {k: v for k, v in _seen(base).load().items() if isinstance(v, dict) and v.get("is") in ("login", "no", "maybe")}


def has_login(base, host: str) -> bool:
    """His own word about a website comes first."""
    seen = logged(base).get(site_rules.whole(site_rules.entry(host)), {})
    if seen.get("is") == "no":
        return False
    return seen.get("is") == "login" or site_rules.may_sign_in(base, "", host) or site_rules.fits(host, logins.sites(base))


def of(base, host: str) -> str:
    """The kind this website is, "" = none (the lists of websites are not fetched)."""
    if has_login(base, host):
        return "login"
    got = site_lists.look(base, host)
    if not got.ranked:
        return ""
    if got.rank:
        return next((g for g, n in TOPS.items() if got.rank <= n), "top100k" if got.good else "unknown")
    return "top100k" if got.good else "unknown"


def opt(base, host: str, usual):
    """The settings as they are on this kind of website."""
    mine = load(base, usual).get(of(base, host), {})
    return lambda id_: mine[id_[8:]] if id_.startswith("browser.") and id_ not in options_fixed.FIXED and id_[8:] in mine else usual(id_)


def go(base, host: str, usual) -> str:
    """May it go to a website that is not on his list: no, ask, words, read or yes."""
    return load(base, usual).get(of(base, host), {}).get("go") or str(usual("browser.sites") or "ask")


def free(base, usual) -> bool:
    """Is there any kind of website it may go to without a question?"""
    return bool({usual("browser.sites"), *(d.get("go") for d in load(base, usual).values())} & {"yes", "read"})


def anywhere(base, usual, row: str) -> set:
    """All answers that stand somewhere for this row."""
    return {usual("browser." + row), *(d.get(row) for d in load(base, usual).values())} - {None}
