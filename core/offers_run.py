"""THE APP LOOKS FIRST (his word 01-01 16:15: "the model teach the app how to do the thing"): before a timed job begins, the app itself opens the pages with offers the job used before, the way that worked then, and compares (offers.py). The model begins with what is new.
How it learns them: a page with offers the model opens in a timed job is kept for this job. Not on the way: pages that fail or show a check for humans; they are named, nothing is tried to get past it. Off for one job: "remember" (page Timed jobs)."""
from __future__ import annotations

import re
import time
from pathlib import Path

from . import agent_web, home, offers, offers_page, pages_seen
from .policy import NotRun

LONGEST, ROOM = 420, 60                                # seconds for all pages together; new offers the model gets at once
_runs: dict[str, dict] = {}                           # chat of a run -> {job, began, seen: {address: text}, had: addresses given whole}


def _same(url: str) -> str:
    url = str(url or "").strip().split("#")[0].rstrip("/")
    return url if "://" in url or not url else "https://" + url


def _sheet(base, e: dict) -> None:
    """The table of all offers, after each page, so that a run that breaks off leaves it too."""
    from . import job_form
    folder = Path(e.get("place") or e.get("folder") or "")
    folder = folder if str(folder) != "." and folder.is_dir() else home.kept(base) / "offers"
    name = re.sub(r"[^\w .-]+", " ", job_form.name(e)).strip(" .")[:50] or f"job {e['id']}"
    try:
        (folder / f"{name} - offers.csv").write_text("\ufeff" + offers.table(base, e["id"]), encoding="utf-8")
    except OSError:                                   # it is open in Excel: the next page writes it
        pass


def _look(access, url: str, way: str) -> list[dict]:
    """The offers on one page, by the same doors and the same rules as the model."""
    from . import agent_tools, browse
    name, args = ("browser", {"op": "open", "url": url}) if way == "browser" else ("web_fetch", {"url": url})
    if agent_tools.gate(access, name, args):
        raise ValueError("it needs your yes")
    if way != "browser":
        agent_tools.run(access, name, args)
        return offers_page.read(agent_web.pages.get(url, ""), url)
    access.quick = True                               # no picture: nobody looks at it
    try:
        browse.run(access, args)
    finally:
        access.quick = False
    return _in_tab(access)[1]


def _in_tab(access) -> tuple[str, list[dict], str]:
    """(address, the offers on it, its text)"""
    from . import bridge, browse
    tab = browse._tabs.get(browse._key(access))
    try:
        if not tab or browse.here(access, tab) == browse.OWN:
            return "", [], ""
        if browse._walled(tab.run("wall") or {}):
            raise ValueError("it asks whether a human is there")
        body = str(tab.run("html") or "")
        return tab.url(), offers_page.read(body, tab.url()), agent_web.to_text(body)
    except bridge.Gone:
        return "", [], ""


def begin(access, e: dict, event=lambda ev: None) -> str:
    """Before the model begins: what is added to its order, "" = nothing is known yet."""
    _runs.pop(access.chat_id, None)
    if not e or e.get("do") != "work" or e.get("remember") is False:
        return ""
    from . import browse, job_form
    base, job, chat = access.base, e["id"], access.chat_id
    offers.meant(base, job, f"{e['what']}\n{job_form.fields(e.get('fields'))}")
    run = _runs[chat] = {"job": e, "began": time.time(), "seen": {}, "had": set()}
    places = list(offers.load(base, job)["places"].items())
    if not places:
        return ""
    said, bad, room, fresh = [], [], ROOM, 0
    for url, p in places:
        began, why, got = time.monotonic(), "", None
        if time.time() - run["began"] > LONGEST:
            why = "there was no time left for it"
        else:
            try:
                found = _look(access, url, p.get("way", "tools"))
                if found:
                    got = offers.note(base, job, url, found, p.get("way", "tools"))
                else:
                    why = "no offers were found on it: it is empty now, or it was changed"
            except (ValueError, OSError, NotRun) as exc:
                why = " ".join(str(exc).split())[:160]
        if got:
            text, keys = offers.words(url, got, room)
            offers.shown(base, job, keys)
            room, fresh = room - len(keys), fresh + len(got["new"]) + len(got["changed"])
            said.append(text)
            run["seen"][_same(url)] = text
            _sheet(base, e)
        else:
            offers.failed(base, job, url, why)
            bad.append(f"- {url}: {why}")
        event({"type": "tool", "name": "browser" if p.get("way") == "browser" else "web_fetch", "detail": url, "ok": bool(got), "took": round(time.monotonic() - began, 1),
               "result": f"The app looked by itself: {len(got['new'])} new, {len(got['changed'])} changed, {len(got['same'])} the same." if got else f"The app looked by itself: {why}"})
    browse.done(access)
    out = ["\n\nTHE APP HAS LOOKED ALREADY. It opened the pages with offers this job used before, and compared them with the last time. Do not open these pages again and do not look for others, unless the job says so. Open a single offer only when you need more than stands here."]
    out += said
    if said and not fresh:
        out.append("Nothing is new on them. Is that all the job is about: write the result now and stop.")
    if bad:
        out.append("The app could not read these. Try each of them once, in the usual way; one that asks whether a human is there is left out and named in the result:\n" + "\n".join(bad))
    return "\n\n".join(out)


def before(access, name: str, args: dict) -> str:
    """The model opens a page the app has just looked at: it gets what the app found, at once. Asked a second time it gets the page itself."""
    run = _runs.get(access.chat_id)
    if not run or not (name == "web_fetch" and args.get("number") in (None, "") and not args.get("text") or name == "browser" and args.get("op") == "open"):
        return ""
    url = _same(args.get("url"))
    if url not in run["seen"] or url in run["had"]:
        return ""
    run["had"].add(url)
    return f"The app opened this page a few minutes ago and compared it with the last time. The whole page: call the same once more.\n{run['seen'][url]}"


def after(access, name: str, args: dict, said: str) -> str:
    """A page the model opened in a timed job: are there offers on it, they are kept, and the next run begins with them."""
    run, op = _runs.get(access.chat_id), args.get("op")
    if not run or name not in ("web_fetch", "browser") or name == "browser" and op not in ("open", "click", "read", "back") or name == "web_fetch" and (args.get("number") not in (None, "") or args.get("text")):
        return said
    base, e = access.base, run["job"]
    try:
        body = "" if name == "browser" else agent_web.pages.get(str(args.get("url")), "")
        url, found, text = _in_tab(access) if name == "browser" else (_same(args.get("url")), offers_page.read(body, _same(args.get("url"))), agent_web.to_text(body))
    except (ValueError, OSError, NotRun):
        return said
    url = _same(url)
    d = offers.load(base, e["id"]) if found else {}
    if not found or offers_page.key(url) in d["offers"]:      # one offer with others below it is no list
        return _page(run, base, e, name, op, url, text, said)
    known = url in d["places"]
    got = offers.note(base, e["id"], url, found, "browser" if name == "browser" else "tools")
    _sheet(base, e)
    if url in run["had"] or not known or op == "read":      # it has the whole page in front of it
        offers.shown(base, e["id"], [o["key"] for o in (*got["new"], *got["changed"])])
        return said if known else f"{said}\n[The app keeps the {len(found)} offers of this page. From the next run on it looks here by itself and tells you only what is new.]"
    run["had"].add(url)
    text, keys = offers.words(url, got)
    offers.shown(base, e["id"], keys)
    return f"The app compared this page with the last time. The whole page: {'op read' if name == 'browser' else 'call the same once more'}.\n{text}"


def _page(run: dict, base, e: dict, name: str, op, url: str, text: str, said: str) -> str:
    """A page without offers: was it read in an earlier run, only what changed."""
    if not url.startswith("http") or len(text) < pages_seen.LEAST or url in run["had"] or name == "browser" and op != "open":      # after a press the same address may show something else
        return said
    run["had"].add(url)
    old = pages_seen.last(base, e["id"], url)
    pages_seen.keep(base, e["id"], url, text)
    return old and pages_seen.words(url, old, text, "op read" if name == "browser" else "call the same once more") or said


def failed(access, name: str, args: dict, why: str) -> str:
    """A page does not come, or not in time: what is known of it from an earlier run, "" = nothing."""
    run = _runs.get(access.chat_id)
    if not run or not (name == "web_fetch" or name == "browser" and args.get("op") == "open"):
        return ""
    old = pages_seen.last(access.base, run["job"]["id"], _same(args.get("url")))
    return pages_seen.missing(old, why) if old else ""


def end(base, e: dict, chat: str, got: dict, bad: bool) -> dict:
    """The run is over. It ended well: what it was shown is known from now on. It broke off: the result is what the app saw until then."""
    run = _runs.pop(chat, None)
    if not run:
        return got
    if not bad and (got["found"] is not None or got["items"]):
        offers.done(base, e["id"], got["items"])
        return got
    rows = sorted(offers.waiting(base, e["id"], run["began"]), key=lambda o: (not o.get("was"), -o["first"]))
    if not rows:
        return got
    items = got["items"] or [{"what": o["title"], "price": o["price"], "link": o["link"], "why": f"was {o['was']}" if o.get("was") else o["state"] or "new"} for o in rows[:25]]
    return {**got, "found": True, "items": items, "text": f"{got['text']}\n\nThe run did not get to its end. The list shows what the app saw itself until then: {len(rows)} new or changed offers. The model has not judged them; the next run gets them once more.".strip()}
