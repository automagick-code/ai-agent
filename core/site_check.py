"""MAY IT GO TO A WEBSITE THAT IS NOT ON HIS LIST? What the lists of good and bad websites (site_lists.py) mean for the tool browser, for reading (web_fetch) and for search results.
His own list wins over every other one, both ways. On a warning list, or only there for ads: not opened. Well known (browser.top): as before. Known to nobody: what he chose (browser.small), usual: open and read, but press, fill in or download nothing without a yes.
Without fetched lists nothing here changes anything."""
from __future__ import annotations

import re
import urllib.parse

from . import click_rules, site_groups, site_lists, site_rules
from .policy import NotRun

TOPS = {"10k": 10_000, "100k": 100_000, "1m": 1_000_000}
LOADS = re.compile(r"\.(?:exe|msi|msix|appx|bat|cmd|ps1|vbs|scr|jar|apk|dmg|pkg|iso|img|zip|rar|7z|gz|tgz|xz|bz2|tar|cab|torrent|docm|xlsm|crx|xpi|reg|lnk)$", re.I)
HIS = "The user can still allow this one website under Computer use, Browser (\"may work there\")."


def _his(base, name: str) -> bool:
    return site_rules.fits(name, site_rules.listed(base))


def warned(base, name: str, ads: bool = True) -> str:
    """Why this website is not opened by any way, "" = nothing is known against it."""
    if _his(base, name):
        return ""
    got = site_lists.look(base, name)
    if got.bad:
        return f"{name} stands on a warning list for malware, phishing or fraud ({', '.join(got.bad)}), so it is not opened. Do not try another way to it; use another website. {HIS}"
    if got.ads and ads:
        return f"{name} is an address for ads or tracking ({', '.join(got.ads)}), so it is not opened as a page. Use the address of the website itself. {HIS}"
    return ""


def address(base, url: str, ads: bool = True) -> str:
    """The same for a whole address. An address the browser could not open is none of the lists' business."""
    try:
        return warned(base, site_rules.host(url), ads)
    except ValueError:
        return ""


def small(base, name: str, opt) -> bool:
    """A website hardly anybody knows. False too while there is no ranking on this PC."""
    if _his(base, name):
        return False
    got = site_lists.look(base, name)
    return got.ranked and not got.good and not 0 < got.rank <= TOPS.get(opt("browser.top"), TOPS["100k"])


# ---------- the tool browser ----------
def _way(access, name: str) -> str:
    """no, ask, words, read or yes: what he set for this kind of website (site_groups.py). His own list always counts as yes."""
    if "browser.go" in (getattr(access, "over", None) or {}):
        return "ask"
    return "yes" if _his(access.base, name) else site_groups.go(access.base, name, access.opt)


def refused(access, name: str) -> str:
    """It is not opened, and he is not asked. "" = it is not refused."""
    if (no := warned(access.base, name)):
        return no
    if _way(access, name) == "no":
        kind = site_groups.GROUPS.get(site_groups.of(access.base, name), "all websites that are not on his list")
        return f"The user has set that this kind of website ({kind[0].lower() + kind[1:]}) is not opened in his browser, and {name} is one. Use another one. {HIS}"
    return ""


def goes(access, name: str) -> bool:
    """Without a question (site_rules.may_open)."""
    return not warned(access.base, name) and _way(access, name) in ("read", "yes")


def loads(url: str) -> str:
    """The file that would be downloaded by this address, as far as its name says so."""
    name = urllib.parse.unquote(urllib.parse.urlsplit(url).path).rsplit("/", 1)[-1]
    return name[:80] if LOADS.search(name) else ""


def opens(access, name: str, url: str) -> str:
    """What he has to be asked before this address is opened, "" = nothing."""
    file = loads(url)
    return f"download {file!r} from {name}, where the model may only read" if file and _way(access, name) == "read" else ""


def _link(d: dict) -> str:
    return d["href"] if d and d.get("kind") == "link" and re.match(r"https?:", d.get("href") or "", re.I) and not d.get("here") else ""


def press(access, d: dict) -> None:
    """A link that leads to a website that is not opened is not pressed at all."""
    try:
        no = refused(access, site_rules.host(_link(d))) if _link(d) else ""
    except ValueError:
        return
    if no:
        raise NotRun(f"This link leads there: {no}")


def step(access, name: str, op: str, d: dict | None) -> str:
    """Pressing, filling in and downloading on a website that he only lets it read: what he is asked. A plain link is reading, as op open is."""
    if _way(access, name) != "read" or op == "click" and _link(d) and not loads(d["href"]) and not click_rules.reasons(d):
        return ""
    what = {"click": "press {!r} on", "fill": "write into {!r} on"}.get(op, "fill in the form on").format(str((d or {}).get("name") or "a button without words")[:120])
    return f"{what} {name}. On this kind of website the model only reads, as you set it. Your yes puts {site_rules.asked(access, name)} on your list of websites"


# ---------- reading and searching ----------
def results(base, items: list[dict], opt=None) -> tuple[list[dict], str]:
    """Search results without the bad ones, the little known ones marked, and a line for the model about what is missing."""
    out, gone, opt = [], 0, opt or (lambda _id: None)
    for x in items:
        try:
            host = site_rules.host(str(x.get("url") or ""))
        except ValueError:
            out.append(x)
            continue
        if warned(base, host):
            gone += 1
        else:
            out.append({**x, "small": True} if small(base, host, opt) else x)
    return out, f"[{gone} result{'s' if gone > 1 else ''} left out: on a warning list for bad websites, or only ads]" if gone else ""


# ---------- the page ----------
def word(base, name: str, opt) -> str:
    """One small line for a website in his list."""
    got = site_lists.look(base, name)
    if got.bad:
        return f"on a warning list ({', '.join(got.bad)})"
    if got.ads:
        return f"ads or tracking ({', '.join(got.ads)})"
    if not got.ranked:
        return ""
    if got.good or 0 < got.rank <= TOPS.get(opt("browser.top"), TOPS["100k"]):
        return "well known (" + (f"rank {got.rank:,}" if got.rank else got.good[0]) + ")"
    return "unknown" + (f" (rank {got.rank:,})" if got.rank else "")


def verdict(base, text: str, opt) -> dict:
    """Try one out (his word 12-28 23:39: "I just wanted to make sure that it is not barring the top 1 million"): {name, good, say}. The same questions in the same order as when the model goes there."""
    name = site_rules.host(text if "://" in text else "https://" + text.strip())
    say = lambda good, words: {"name": name, "good": good, "say": words}      # noqa: E731
    if site_rules.never(base, name):
        return say(False, "blocked: you set it to \"never\"")
    if _his(base, name):
        return say(True, "opened: you allowed it yourself")
    if warned(base, name):
        return say(False, f"blocked: {word(base, name, opt)}")
    way = {"no": (False, "blocked"), "ask": (True, "you are asked first"), "words": (True, "you are asked first, but not when you named it in the chat"), "read": (True, "opened, only to read; you are asked before it presses or fills in something")}.get(site_groups.go(base, name, opt), (True, "opened"))
    kind, known = site_groups.GROUPS.get(site_groups.of(base, name), ""), word(base, name, opt)
    return say(way[0], way[1] + (f": {known or kind}" if known or kind else ": nothing is known against it") + (f". It counts as: {kind}" if kind else ""))
