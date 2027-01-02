"""The page Activity (core/activity.py): the log, "This is fine", put back, what lies around, and the word of the page that he is sitting at it."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

from core import activity, activity_rules, activity_short, activity_view, options, site_mine


def _n(x, usual: int) -> int:
    try:
        return int(x)
    except (TypeError, ValueError):
        return usual


def view(app, req):
    q = req["query"]
    if q.get("id"):
        return {"row": activity_view.one(app.base, _n(q["id"], 0))}
    if "short" in q:                                  # the box beside the chat
        return activity_short.chat(app.base, str(q["short"])[:40])
    if q.get("red"):
        now = activity_rules.chosen(app.base)
        return {"red": [{"code": c, "name": activity_rules.NAME[c], "say": say, "how": now[c], "usual": activity_rules.usual(c)} for c, say in activity_rules.SAY.items()]}
    if q.get("left"):
        return {"left": activity_view.leftovers(app.base)}
    return {**activity_view.jobs(app.base, q.get("day", ""), _n(q.get("days"), 1), _n(q.get("level"), 0), q.get("tag", ""), q.get("find", ""), q.get("chat", "")), "fresh": activity_view.fresh(app.base)}


def beat(app, req):
    """{here}: he has moved the mouse or typed in this window lately, and it is in front. The answer tells how many lines are new, after how many minutes he counts as away, and which websites he closed were cleaned just now (core/site_mine.py)."""
    if req["body"].get("here") is True:
        activity.beat()
    chat = str(req["body"].get("chat") or "")[:40]
    opt = options.Options(app.settings.load())
    return {"gone": site_mine.news(app.base, opt), "fresh": activity_view.fresh(app.base), "chat": activity_view.fresh(app.base, chat) if chat else 0, "away": opt("activity.away")}


def post(app, req):
    """One of: {seen: [ids]} or {seen_run} or {seen_all}, {fine: {id, code, scope, value}}, {always: the same}, {red: {code, how}}, {drop: rule}, {back: id, path}, {remove: [paths]}, {folder: path}."""
    b, said = req["body"], ""
    if "seen" in b:
        activity_view.seen(app.base, b["seen"] if isinstance(b["seen"], list) else [])
    elif "seen_run" in b:
        activity_view.seen(app.base, run=str(b["seen_run"]))
    elif b.get("seen_all") is True:
        activity_view.seen(app.base, every=True)
    elif isinstance(b.get("fine") or b.get("always"), dict):
        r = b.get("fine") or b["always"]
        activity_rules.add(app.base, str(r.get("code")), str(r.get("scope")), str(r.get("value") or ""), "always" in b)
    elif isinstance(b.get("red"), dict):
        activity_rules.choose(app.base, str(b["red"].get("code")), str(b["red"].get("how") or ""))
    elif "drop" in b:
        activity_rules.drop(app.base, _n(b["drop"], 0))
    elif "back" in b:
        said = activity_view.back(app.base, _n(b["back"], 0), str(b.get("path") or ""))
    elif isinstance(b.get("remove"), list):
        said = activity_view.remove(app.base, [str(p) for p in b["remove"]])
    elif "folder" in b:
        place = Path(str(b["folder"]))
        place = place if place.is_dir() else place.parent
        if not place.is_dir():
            raise ValueError("That folder is not there any more.")
        if os.name == "nt":
            subprocess.Popen(["explorer", str(place)])
        else:
            raise ValueError("Only on Windows.")
    else:
        raise ValueError("That is not something the log can do.")
    return {"said": said}


ROUTES = {("GET", "/api/activity"): view, ("POST", "/api/activity"): post, ("POST", "/api/activity/here"): beat}
