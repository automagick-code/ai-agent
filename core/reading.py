"""READ A PAGE: one tool, and the APP goes through the ways by itself (his words 01-01 13:25 and 14:08): his regular browser first, in a tab of its own that stays behind; when that is not there or does not help, the app's own reader (agent_web.py, with the hidden browser). The model hears what was tried.
His order counts when he set one (ways.py), and what worked on this website last time (ladder.py). A page that asks whether a human is there ends it: no other way is tried to get past that."""
from __future__ import annotations

import copy

from . import agent_web, behind, bridge, ladder, page_shell, site_rules, wake, ways
from .policy import NotRun

LEAST = 300                                           # letters: with fewer a page does not count as read
WALL = "this page asks whether a human is there. Leave it, go on with the rest, and name it in your answer"


class Wall(ValueError):
    """A check for humans: here it ends."""


class Closed(ValueError):
    """His browser is not there. That says nothing about the website."""


def _own(access):
    """The same permissions, but a tab of its own: reading must not take the page away the model works on."""
    other = copy.copy(access)
    other.chat_id, other.quick = f"{access.chat_id}-reads", True
    return other


def order(access, url: str) -> list[str]:
    """browser and tools, as far as they are on and there."""
    try:
        host = site_rules.host(url)
    except (ValueError, NotRun):
        return ["tools"]
    names = [r["way"] for r in ways.order(access, "read", host=host) if r["way"] in ("browser", "tools")]
    known = ladder.way_of(access.base, host)
    first = {"human": "browser"}.get(known.get("way"), known.get("way"))
    if first in names and (known.get("his") or not ways.rows(access, "read", host=host)[1]):
        names.sort(key=lambda w: w != first)
    return names


def _browser(access, url: str) -> str:
    from . import browse, browse_gate
    own, args = _own(access), {"op": "open", "url": url}
    if browse_gate.gate(own, args):
        raise ValueError("it needs the user's yes for this website")
    if not bridge.there() and (why := wake.up(access)):
        raise Closed(why)
    browse.run(own, args)
    tab = browse._tabs.get(browse._key(own))
    if not tab or tab.held or tab.failed:
        raise ValueError("the page did not open there")
    browse.here(own, tab)
    got = tab.run("wall") or {}
    seen = tab.read()
    if browse._walled(got) or len(str(seen.get("text") or "")) < 1500 and agent_web.WALL.search(str(seen.get("title") or "")):      # "Just a moment..." stands in the title only
        raise Wall(WALL)
    body = str(tab.run("html") or "")
    text = agent_web.to_text(body) or str(seen.get("text") or "")      # an extension before 2.9 has no html
    if len(text) < LEAST:
        raise ValueError("hardly any text was there")
    while len(agent_web.pages) >= 6:
        agent_web.pages.pop(next(iter(agent_web.pages)))
    agent_web.pages[url] = body
    agent_web._heard.pop(url, None)
    if (kept := getattr(tab, "behind", None)) and kept[0] == tab.document():
        agent_web._heard[url] = kept[1]
    lies = behind.short(agent_web._heard.get(url) or [], how="web_fetch with the same url and number shows one, with text finds the entries with these words")
    return (lies + "\n\nTHE TEXT OF THE PAGE:\n" if lies else "") + text


def source(access, url: str) -> str:
    """The page itself, as it stands in his browser: for searching there (search_sources.py)."""
    _browser(access, url)
    return agent_web.pages.pop(url, "")


def fetch(access, url: str, hidden: bool, data: str) -> str:
    """The text of the page, with a line on what was tried before."""
    url, tried, last, failed = url.strip(), [], None, False
    url = url if "://" in url else "https://" + url
    way = order(access, url)
    if not way:
        raise NotRun("Every way to read a page is switched off. Say what you could not read.")
    for n, w in enumerate(way):
        try:
            if w == "browser":
                said = _browser(access, url)
            else:
                said = agent_web.fetch(url, hidden, data)
                if page_shell.MARK in said and n + 1 < len(way):
                    raise ValueError("only the frame of the page came, without what stands in it")
        except Wall:
            raise
        except (ValueError, OSError) as exc:          # NotRun and bridge.Gone are among them
            if "check for robots" in str(exc):
                raise Wall(WALL) from None
            last = exc
            tried.append(f"{'the user' + chr(39) + 's browser' if w == 'browser' else 'the quick reader'}: {' '.join(str(exc).split())[:160]}")
            if not isinstance(exc, Closed):
                failed = True
                ladder.missed(access, url, w)
            continue
        ladder.worked(access, url, w, failed)
        return said + (f"\n[Tried first, without success: {tried[0]}.]" if failed else "")
    if len(tried) == 1:
        raise last
    raise ValueError("The page could not be read. Tried: " + "; ".join(tried))


def done(access) -> None:
    from . import browse
    browse.done(_own(access))
