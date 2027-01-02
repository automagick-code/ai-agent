"""The roadmap of a project on the page: his clicks (core/roadmap.py). The list itself comes with /api/projects."""
from __future__ import annotations

from core import appdb, project_jobs, projects, roadmap


def post(app, req):
    """{chat, do: add (name, text) | state (item, state) | up | down | name (item, name) | words (item, text: said later) | end (the collecting)}"""
    b = req["body"]
    chat, do, item = str(b.get("chat", ""))[:40], str(b.get("do", "")), b.get("item")
    text = str(b.get("text") or "").strip()[:20000]
    appdb.open_db(app.base)
    now = b["project"] if type(b.get("project")) is int else projects._chats(app.base).get(chat)      # from the page Projects: the project itself
    now = now if projects.get(now) else None
    if do == "end":
        roadmap.chat_set(app.base, chat, on=False)
    elif do == "add":
        roadmap.add(app.base, now, str(b.get("name") or "") or " ".join(text.split()[:6]), text)
    elif do == "state":
        roadmap.state(app.base, now, item, str(b.get("state")))
    elif do in ("up", "down"):
        roadmap.move(app.base, now, item, -1 if do == "up" else 1)
    elif do == "name" and str(b.get("name") or "").strip():
        roadmap.change(app.base, now, lambda rows, _new: (i := roadmap.one(rows, item)).update(name=roadmap.named(rows, b["name"], i)))
    elif do == "words" and text:
        roadmap.change(app.base, now, lambda rows, _new: roadmap.one(rows, item)["words"].append({"text": text, "when": roadmap.time.time()}))
    else:
        raise ValueError("Write something first." if do in ("name", "words") else "That can not be done with the roadmap.")
    if now is not None:
        try:
            project_jobs.write(app.base, now)         # the copy to read
        except OSError:
            pass
    return {"roadmap": roadmap.view(app.base, now, chat)}


def every(app, req):
    """?project=ID: the list of one project, for the page Projects. Without: of all."""
    appdb.open_db(app.base)
    one = str((req.get("query") or {}).get("project") or "")
    return {"projects": [{"id": p["id"], "name": p["name"], "items": roadmap.view(app.base, p["id"], "")["items"]} for p in projects.listing() if one in ("", str(p["id"]))]}


ROUTES = {("POST", "/api/roadmap"): post, ("GET", "/api/roadmaps"): every}
