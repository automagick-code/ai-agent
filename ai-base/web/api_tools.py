"""The Tools page: every switch, the tools and their cards, the user's list, the trash and the project sheets."""
from __future__ import annotations

from pathlib import Path

from core import agent_tools, cards, closing, held, mcp, options, permissions, projects, recipes, sheet, toolbox, trash, undo
from core.runner import Runner


def _opt(app) -> options.Options:
    return options.Options(app.settings.load())


def page(app, req):
    """Everything that is drawn at once."""
    settings, opt = app.settings.load(), _opt(app)
    cards.open_db(app.base)
    access = permissions.Access(app)
    own = {p["id"]: p["name"] for p in projects.listing()}
    tools = []
    for action, spec in agent_tools.SPECS:
        name = spec["function"]["name"]
        count, share = cards.rate(name)
        tools.append({"name": name, "kind": "built in", "group": action, "about": spec["function"]["description"], "state": opt(f"tool.{name}"),
                      "calls": count, "works": round(100 * (1 - share)), "cards": [_brief(r, own) for r in cards.find(name, None) + _others(name)]})
    for row in cards.every():
        if row["kind"] in ("recipe", "script"):
            count, share = cards.rate(row["name"])
            tools.append({"name": row["name"], "kind": row["kind"], "group": row["kind"], "about": row["card"].get("about", ""), "state": opt(f"tool.{row['name']}"),
                          "calls": count, "works": round(100 * (1 - share)), "cards": [_brief(row, own)]})
    return dict(options.page(settings), tools=tools, groups_on=access.modes, held=held.listing(app.base))


def _others(name: str) -> list[dict]:
    return [r for r in cards.every() if r["name"] == name and r["project_id"] is not None]


def _brief(row: dict, own: dict) -> dict:
    return {"id": row["id"], "where": own.get(row["project_id"], "every project"), "version": row["version"], "status": row["status"], "good": row["good"], "bad": row["bad"]}


def important_get(app, req):
    """Only when the list is opened: it searches the folders for databases and ranks all the code, seconds of work. It was part of the page, and came again after every click (12-24)."""
    return {"important": _important(permissions.Access(app))}


def _important(access) -> list[dict]:
    return [{"path": str(p), "why": why} for p, why in sorted(access.important().items(), key=lambda x: str(x[0]).lower())][:200]


def save(app, req):
    changes = req["body"].get("set")
    if not isinstance(changes, dict):
        raise ValueError("Nothing to save.")
    app.settings.change(lambda now: {"agent": options.change(now, changes)})
    from core import important
    important.forget()
    return page(app, req)


def try_it(app, req):
    """What would happen? Nothing is run."""
    from core import places, policy, shell
    access, text = permissions.Access(app), str(req["body"].get("text") or "").strip().strip('"')
    if not text:
        raise ValueError("Type a command, or the full path of a file or folder.")
    path = Path(text).expanduser()
    if path.is_absolute() and path.exists():
        kind, out = places.kind(access, path), {}
        for way in options.WAYS:
            verdict = policy.Verdict()
            policy.place(access, verdict, path, way)
            out[way] = options.SAY[verdict.answer]
        return {"answer": "", "kind": policy.PLACE[kind], "ways": out, "why": [w for w in [access.why_important(path) and f"important: {access.why_important(path)}",
                                                                                         access.locked(path) and "locked by you"] if w]}
    verdict = policy.command(access, text, access.roots[0])
    return {"answer": options.SAY[verdict.answer], "why": verdict.why or ["No rule holds it back."], "lines": verdict.lines, "shell": shell.choose(text, access.opt("run.shell"))}


def card_get(app, req):
    cards.open_db(app.base)
    row = cards.get(int(req["query"].get("id") or 0))
    if not row:
        raise ValueError("There is no such card.")
    return dict(row, versions=cards.versions(row["id"]))


def card_post(app, req):
    cards.open_db(app.base)
    body, id_ = req["body"], int(req["body"].get("id") or 0)
    if body.get("op") == "back":
        return {"said": cards.back(id_, int(body["version"]) if body.get("version") else None)}
    if body.get("op") == "remove":
        cards.remove(id_)
        return {"said": "Removed."}
    return {"said": f"Saved as version {cards.edit(id_, body.get('card'))['version']}."}


def card_add(app, req):
    """The user writes a rule, setting or fix himself, or makes a recipe."""
    cards.open_db(app.base)
    body = dict(req["body"], where="always")
    return {"said": toolbox.change(app.base, _opt(app), body, None, "", allowed=True, who="user")}


def held_post(app, req):
    """Allow or No on the user's list."""
    def go(item: dict) -> str:
        access = permissions.Access(app, item["chat"])
        changes = undo.Changes(app.base, item["chat"])
        from core import goals
        job = goals.open_for(app.base, item["chat"])
        desk = Runner(app.base, access, changes, project=lambda: job.project_id, folder=lambda: projects.folder(job))
        if item["name"] == "tool":
            if item["args"].get("op") in ("change", "make"):
                return toolbox.change(app.base, access.opt, item["args"], job.project_id, projects.folder(job), allowed=True)
        if item["name"] in agent_tools.ACTION or mcp.owns(app.base, item["name"]):
            return desk.execute(item["name"], item["args"])
        raise ValueError("This cannot be run from here.")
    item = held.settle(app.base, int(req["body"].get("id") or 0), req["body"].get("ok") is True, go)
    return {"item": item, "held": held.listing(app.base)}


def trash_get(app, req):
    rows = [dict(r, there=Path(r["at"]).exists()) for r in reversed(trash.listing(app.base))]
    return {"rows": [r for r in rows if r["there"]][:300], "total": sum(r["size"] for r in rows if r["there"])}


def trash_post(app, req):
    said = trash.back(app.base, str(req["body"].get("at", "")))
    return dict(trash_get(app, req), said=f"Back at {said}")


def sheets(app, req):
    sheet.open_db(app.base)
    out = []
    for p in projects.listing():
        have = sheet.get(app.base, p["id"])
        out.append({"id": p["id"], "name": p["name"], "folder": p["root_path"] or "", "text": have["text"] if have else "", "made": have["updated_at"] if have else "",
                    "by_hand": bool(have and have["by_hand"]), "stale": sheet.stale(have) if have else ""})
    return {"projects": out}


def sheet_post(app, req):
    body = req["body"]
    sheet.open_db(app.base)
    project = projects.get(int(body.get("id") or 0))
    if not project:
        raise ValueError("There is no such project.")
    if "text" in body:
        have = sheet.get(app.base, project["id"])
        sheet.save(app.base, project["id"], Path(project["root_path"] or "."), have["data"] if have else {}, str(body["text"])[:60_000], by_hand=True)
        return sheets(app, req)
    if not project["root_path"] or not Path(project["root_path"]).is_dir():
        raise ValueError("This project has no folder yet. Tell the model in a chat which folder it is.")
    state = app.server.status()
    if state.get("state") != "ready":
        raise ValueError("Load a model first: it fills in the sheet.")
    access = permissions.Access(app)
    desk = Runner(app.base, access, undo.Changes(app.base, "sheet"), project=lambda: project["id"], folder=lambda: project["root_path"])

    def attempt(command: str, where: str) -> tuple[bool, str]:
        try:
            call = {"command": command, "cwd": where}
            if desk.gate("run_command", call):
                return False, "not run: commands are set to ask first"
            return True, desk.execute("run_command", call)
        except ValueError as exc:
            return False, str(exc)
    sheet.make(app.base, project, closing.asker(state["port"]), access.opt, state.get("ctx"), attempt)
    return sheets(app, req)


ROUTES = {("GET", "/api/tools"): page, ("GET", "/api/tools/important"): important_get, ("POST", "/api/tools"): save, ("GET", "/api/tools/card"): card_get, ("POST", "/api/tools/card"): card_post,
          ("POST", "/api/tools/add"): card_add, ("POST", "/api/tools/try"): try_it, ("POST", "/api/held"): held_post, ("GET", "/api/trash"): trash_get, ("POST", "/api/trash"): trash_post,
          ("GET", "/api/sheets"): sheets, ("POST", "/api/sheets"): sheet_post}
__all__ = ["ROUTES", "recipes"]
