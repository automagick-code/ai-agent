"""The lists of good and bad websites on the page Computer use, Browser (core/site_lists.py): what there is, how old, fetch now, on and off, a list of his own."""
from __future__ import annotations

import time
import urllib.parse

from core import options, site_check, site_feeds, site_lists, site_update


def get(app, req):
    if (name := (req.get("query") or {}).get("try")):
        return site_check.verdict(app.base, str(name)[:300], options.Options(app.settings.load()))
    d, now, rows = site_lists.state(app.base), dict(site_update.now), []
    for f in site_lists.feeds(app.base):
        g, here = d["got"].get(f["id"], {}), site_lists.path_of(app.base, f["id"]).is_file()
        rows.append({"id": f["id"], "name": f["name"], "kind": f["kind"], "sort": site_feeds.KINDS[f["kind"]], "about": f["about"], "license": f["license"], "home": f["home"], "from": urllib.parse.urlsplit(f["urls"][0]).netloc, "url": f["urls"][0], "days": f["days"], "own": f.get("own") is True,
                     "mb": g.get("mb") or f["mb"], "on": f["id"] not in d["off"], "here": here, "at": g.get("at", 0) if here else 0, "n": g.get("n", 0) if here else 0, "error": g.get("error", "")})
    return {"auto": d["auto"], "rows": rows, "busy": now["on"], "id": now["id"], "got": now["got"], "size": now["size"], "time": time.time()}


def post(app, req):
    """{fetch: "all" or id} (his click; from the first one on the app keeps them fresh), {stop: true}, {on: {id, on}}, {auto: bool}, {add: {name, url, kind}}, {drop: id}, {clear: true}."""
    b, base = req["body"], app.base
    if b.get("fetch"):
        rows = [f for f in site_lists.feeds(base) if (f["id"] not in site_lists.state(base)["off"] if b["fetch"] == "all" else f["id"] == b["fetch"])]
        if not rows:
            raise ValueError("Switch on at least one list first.")
        first = b["fetch"] == "all" and not site_lists.state(base)["got"]
        if not site_update.update(base, rows, his=True):
            raise ValueError("It is fetching already. One moment.")
        if first:
            site_lists.change(base, lambda d: {"auto": True})
    elif b.get("stop") is True:
        site_update.now["stop"] = True
    elif isinstance(b.get("on"), dict):
        site_lists.switch(base, str(b["on"].get("id")), b["on"].get("on") is True)
    elif isinstance(b.get("auto"), bool):
        site_lists.change(base, lambda d: {"auto": b["auto"]})
    elif isinstance(b.get("add"), dict):
        site_lists.add(base, b["add"].get("name"), b["add"].get("url"), str(b["add"].get("kind") or ""))
    elif b.get("drop"):
        site_lists.drop(base, str(b["drop"]))
    elif b.get("clear") is True:
        site_update.clear(base)
    else:
        raise ValueError("Nothing to do.")
    return get(app, {"query": {}})


ROUTES = {("GET", "/api/site_lists"): get, ("POST", "/api/site_lists"): post}
