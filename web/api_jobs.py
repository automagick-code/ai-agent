"""Pages Job flows and Web search (the places), checking the notes, taking a project off the list."""
from __future__ import annotations

import json
import os
from pathlib import Path

from core import act_rules, agent_web, appdb, box, flows, lessons, notes, options, permissions, planner, project_drop, projects, role_texts, search_chain, send_rules, tool_words, turns

SHAPE = {"type": "object", "additionalProperties": False, "required": ["notes"], "properties": {"notes": {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["id", "say", "why"], "properties": {
    "id": {"type": "integer"}, "say": {"type": "string", "enum": ["keep", "look", "drop"]}, "why": {"type": "string"}}}}}}
ASK = ("These are short notes a user keeps for his local AI helper; each goes along with every new chat. Say for each one whether it still earns its place: keep = a lasting fact or wish of his; look = it may be out of date, names a version, a date, a path or a thing that changes, "
       "or it is about how the helper app itself works or is built (the app has changed a lot); drop = it is about one finished job or a test, says nothing, or another note says the same. why: at most twelve plain words. Be strict: a note that is only sometimes useful is look.")


def flows_get(app, req):
    appdb.open_db(app.base)
    return {"flows": flows.listing(app.base), "kinds": flows.kinds(app.base), "folder": str(flows.folder(app.base))}


def flows_post(app, req):
    """{save: {name, text, was}}, {remove: name}, {copy: path} (a copy of his own; its name comes back as "made") or {kind, text}: his additions to a kind of step."""
    b = req["body"]
    appdb.open_db(app.base)
    if b.get("copy"):
        return {"made": flows.copy(app.base, str(b["copy"])), **flows_get(app, req)}
    if isinstance(b.get("save"), dict):
        flows.save(app.base, b["save"].get("name"), b["save"].get("text"), str(b["save"].get("was") or ""))
    elif b.get("remove"):
        flows.remove(app.base, str(b["remove"]))
    elif b.get("kind"):
        flows.add(app.base, str(b["kind"]), str(b.get("text") or ""))
    else:
        raise ValueError("Nothing to do.")
    return flows_get(app, req)


def places_get(app, req):
    agent_web.setup(app.base)
    return {"places": search_chain.places(options.Options(app.settings.load()))}


def places_post(app, req):
    agent_web.setup(app.base)
    search_chain.change(req["body"])
    return places_get(app, req)


def check_notes(app, req):
    """The local model looks over all notes. It changes nothing."""
    st = app.server.status()
    if st.get("state") != "ready":
        raise ValueError("Load a model first.")
    rows = notes.listing(app.base)[:120]
    if not rows:
        return {"notes": []}
    got = planner.ask(st["port"], ASK, "\n".join(f"[{n['id']}] ({n['added'] or 'no date'}, {'on' if n['on'] else 'off'}) {n['text'][:600]}" for n in rows), SHAPE, 1500)
    ids = {n["id"] for n in rows}
    return {"notes": [x for x in json.loads(got["text"])["notes"] if x["id"] in ids]}


def lessons_get(app, req):
    names = {p["id"]: p["name"] for p in projects.listing()}
    return {"rows": [{**r, "of": names.get(r.get("project"), "") if r.get("project") else ""} for r in lessons.view(app.base)]}


def lessons_post(app, req):
    """{put: {id, topic, when, text}}, {id, keep: true}, {id, on} or {id, drop: true}"""
    b = req["body"]
    if isinstance(b.get("put"), dict):
        p = b["put"]
        lessons.put(app.base, p.get("topic"), p.get("when"), p.get("text"), "you", id_=int(p.get("id") or 0) or None)
    else:
        lessons.change(app.base, int(b.get("id") or 0), **{k: b[k] for k in ("keep", "on", "drop") if k in b})
    return lessons_get(app, req)


def box_get(app, req):
    opt = options.Options(app.settings.load())
    now = box.ready(opt, fresh=req["query"].get("fresh") == "1")
    return {"linux": now["linux"], "windows": now["windows"], "tool": now["tool"], "busy": box._pull["text"], "said": box._pull["said"]}


def box_post(app, req):
    """{do: "pull"}: the Linux image. {do: "features"}: Windows' own list, where Windows Sandbox is ticked. Both only on his click."""
    if req["body"].get("do") == "pull":
        box.pull(options.Options(app.settings.load()))
    elif req["body"].get("do") == "features":
        if os.name != "nt":
            raise ValueError("Only on Windows.")
        os.startfile(str(Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "OptionalFeatures.exe"))
    return box_get(app, {"query": {}})


def project_look(app, req):
    """What would go with a project, and which ones are hidden."""
    appdb.open_db(app.base)
    id_ = int(req["query"].get("id") or 0)
    return {"hidden": project_drop.hidden(app.base), "look": project_drop.look(app.base, id_, permissions.Access(app)) if id_ else None}


def project_drop_(app, req):
    """{hide: id}, {show: id} or {delete: id, told: {files, chats, stays}}: only his click on the page Projects."""
    b = req["body"]
    appdb.open_db(app.base)
    if "hide" in b:
        said = project_drop.hide(app.base, b["hide"])
    elif "show" in b:
        said = project_drop.show(app.base, b["show"])
    elif "delete" in b and isinstance(b.get("told"), dict):
        said = project_drop.delete(app.base, b["delete"], permissions.Access(app), b["told"], turns.line())
    else:
        raise ValueError("Nothing to do.")
    return {"said": said, "hidden": project_drop.hidden(app.base)}


def flow_use(app, req):
    """{place, name}: a tool or a role follows this flow; "" = none."""
    appdb.open_db(app.base)
    if "place" in req["body"]:
        flows.use(app.base, str(req["body"]["place"]), str(req["body"].get("name") or ""))
    return {"uses": flows.uses(app.base), "names": sorted({f["name"] for f in flows.listing(app.base)}), "roles": list(flows.ROLE_KINDS)}


def words(app, req):
    """{name, text}: his own words for a tool, or {name, lines: [{text, when, of}]} (core/tool_words.py)."""
    if "name" in req["body"]:
        tool_words.put(app.base, str(req["body"]["name"]), req["body"]["lines"] if isinstance(req["body"].get("lines"), list) else req["body"].get("text"))
    appdb.open_db(app.base)
    return {"words": tool_words.lines(app.base), "projects": [{"id": p["id"], "name": p["name"]} for p in projects.listing()], "roles": role_texts.names(app.base)}


def acts(app, req):
    """Each permission in its parts, and his own lines (core/act_rules.py)."""
    return act_rules.change(app.base, req["body"]) if req["body"] else act_rules.view(app.base)


def sends(app, req):
    """What leaves this PC, kind by kind, and his own lines (core/send_rules.py)."""
    return send_rules.change(app.base, req["body"]) if req["body"] else send_rules.view(app.base)


ROUTES = {("GET", "/api/flow-use"): flow_use, ("POST", "/api/flow-use"): flow_use, ("GET", "/api/tool-words"): words, ("POST", "/api/tool-words"): words, ("GET", "/api/act-rules"): acts, ("POST", "/api/act-rules"): acts, ("GET", "/api/send-rules"): sends, ("POST", "/api/send-rules"): sends,
          ("GET", "/api/lessons"): lessons_get, ("POST", "/api/lessons"): lessons_post, ("GET", "/api/box"): box_get, ("POST", "/api/box"): box_post,
          ("GET", "/api/flows"): flows_get, ("POST", "/api/flows"): flows_post, ("GET", "/api/search-places"): places_get, ("POST", "/api/search-places"): places_post,
          ("POST", "/api/notes/check"): check_notes, ("GET", "/api/projects/drop"): project_look, ("POST", "/api/projects/drop"): project_drop_}
