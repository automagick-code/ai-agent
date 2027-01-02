"""The Tools page: every switch, the tools and their cards, the user's list, the trash and the project sheets."""
from __future__ import annotations

from pathlib import Path

from core import agent_tools, appdb, ask_model, bridge, cards, chatstore, grants, guard, held, steer, learn, mcp, options, permissions, projects, project_tools, recipes, sheet, tool_twins, toolbox, trash, undo
from core.runner import Runner


def _opt(app) -> options.Options:
    return options.Options(app.settings.load())


def page(app, req):
    """Everything that is drawn at once. The cards and the calls are read in one go each: one look per tool opened the database about eighty times (12-24)."""
    settings, opt = app.settings.load(), _opt(app)
    cards.open_db(app.base)
    access = permissions.Access(app)
    own, rows, rates = {p["id"]: p["name"] for p in projects.listing()}, cards.every(), cards.rates()
    of: dict[str, list] = {}
    for row in rows:
        of.setdefault(row["name"], []).append(row)

    def one(name: str, kind: str, group: str, about: str, mine: list) -> dict:
        count, share = rates.get(name, (0, 0.0))
        return {"project": mine[0]["project_id"] is not None if kind != "built in" and mine else False, "name": name, "kind": kind, "group": group, "about": about, "state": opt(f"tool.{name}"), "calls": count, "works": round(100 * (1 - share)), "cards": [_brief(r, own) for r in mine]}
    tools = []
    for action, spec in agent_tools.SPECS:
        name = spec["function"]["name"]
        tools.append(one(name, "built in", action, spec["function"]["description"], of.get(name, [])))
    tools += [one(r["name"], r["kind"], r["kind"], r["card"].get("about", ""), [r]) for r in rows if r["kind"] in ("recipe", "script")]
    programs = [dict(_brief(r, own), name=r["name"], about=r["card"]["known"].get("about") or "", release=r["card"]["known"].get("version") or "") for r in rows if r["kind"] == "program" and isinstance(r["card"].get("known"), dict)]
    return dict(options.page(settings), extension=bridge.state(app.base), tools=tools, programs=programs, learned=learn.listing([r for r in rows if r["project_id"] is None], own), twins=tool_twins.groups(app.base, opt, rows, rates, own), joined=tool_twins.joined(rows), groups_on=access.modes, held=held.listing(app.base), guard=guard.listing(app.base)[:60])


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
    from core import important, typist
    important.forget()
    if any(str(k).startswith("typist.") for k in changes) and (wrong := typist.follow(app)):
        raise ValueError(wrong)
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
    file = recipes.home(app.base) / str(row["card"].get("file") or "")
    return dict(row, versions=cards.versions(row["id"]), code=file.read_text(encoding="utf-8", errors="replace") if row["card"].get("file") and file.is_file() else None)


def card_post(app, req):
    cards.open_db(app.base)
    body, id_ = req["body"], int(req["body"].get("id") or 0)
    if body.get("op") == "back":
        return {"said": cards.back(id_, int(body["version"]) if body.get("version") else None)}
    if body.get("op") == "remove_made":               # all tools the model made, or one by its name
        gone = [r for r in cards.every() if r["kind"] in ("recipe", "script") and body.get("name") in (None, r["name"])]
        for r in gone:
            cards.remove(r["id"])
        app.settings.change(lambda now: {"agent": options.change(now, {f"tool.{r['name']}": None for r in gone})})
        return {"said": f"{len(gone)} removed."}
    if body.get("op") == "forget_learned":
        for x in sorted(learn.listing([c for c in cards.every() if c["project_id"] is None], {}), key=lambda x: -x["at"]):      # from the back, so the places stay right
            learn.change(x["card"], x["part"], x["at"], x["put"], None)
        return {"said": "Forgotten."}
    if body.get("op") == "remove":
        cards.remove(id_)
        return {"said": "Removed."}
    if body.get("op") == "one":                       # one correction, rule or example of it
        return {"said": learn.change(id_, str(body.get("part") or ""), int(body.get("at") or 0), str(body.get("was") or ""), None if body.get("now") is None else str(body["now"]))}
    if body.get("op") == "join":                      # tools that do the same become one, or are single again
        return {"said": tool_twins.join(app.base, body.get("ids") or [])}
    if body.get("op") == "apart":
        return {"said": tool_twins.apart(id_)}
    if body.get("op") == "forget_tests":
        project_tools.put_tests(app.base, int(body.get("project") or 0), "")
        return {"said": "Forgotten."}
    if body.get("op") == "place":                     # only its project, everywhere, or not used
        return {"said": learn.place(id_, int(body.get("at") or 0), str(body.get("was") or ""), str(body.get("to") or ""))}
    card = body.get("card")
    if isinstance(card, dict) and isinstance(body.get("code"), str) and card.get("file"):      # he changed the script itself
        row = cards.get(id_)
        old = recipes.home(app.base) / card["file"]
        if row and (not old.is_file() or old.read_text(encoding="utf-8", errors="replace") != body["code"]):
            from core import tool_door
            tool_door.check(app.base, body["code"])
            card = dict(card, file=recipes.write_script(app.base, row["name"], tool_door.ready(body["code"].replace("\r\n", "\n"))))
    return {"said": f"Saved as version {cards.edit(id_, card)['version']}."}


def card_add(app, req):
    """The user writes a rule, setting or fix himself, or makes a recipe."""
    cards.open_db(app.base)
    body = dict(req["body"], where="always")
    said = toolbox.change(app.base, _opt(app), body, None, "", who="user")
    if body.get("op") == "make":                      # he made it himself: it is on
        app.settings.change(lambda now: {"agent": options.change(now, {f"tool.{recipes.check_name(body.get('name'), toolbox.builtin())}": "on"})})
    return {"said": said}


def held_post(app, req):
    """Allow or No on the user's list. {id, ok, keep: "project" or "always"}: a yes counts also now, hours later: it runs, and the chat goes on (his word 01-01 13:25)."""
    def go(item: dict) -> str:
        access = permissions.Access(app, item["chat"])
        changes = undo.Changes(app.base, item["chat"])
        cards.open_db(app.base)
        project = projects.OfChat(app.base, item["chat"], access)
        desk = Runner(app.base, access, changes, project=project.number, folder=project.folder)
        if item["name"] in agent_tools.ACTION or mcp.owns(app.base, item["name"]):
            desk.log.question = {"said": "you"}       # he has just pressed Allow
            access.project_now, access.allowed = project.number, {(a[0], grants.key_of(a[1])) for a in item.get("about") or ()}
            return desk.execute(item["name"], item["args"])
        raise ValueError("This cannot be run from here.")
    if isinstance(req["body"].get("forget"), list):
        return {"gone": held.forget(app.base, [int(x) for x in req["body"]["forget"]]), "held": held.listing(app.base)}
    b = req["body"]
    id_, ok = int(b.get("id") or 0), b.get("ok") is True
    row = next((x for x in held.listing(app.base)["items"] if x["id"] == id_ and x["state"] == "open"), None)
    if row and ok and b.get("keep") in ("project", "always"):
        appdb.open_db(app.base)
        project = projects._chats(app.base).get(row["chat"]) if b["keep"] == "project" else None
        if b["keep"] == "project" and not project:
            raise ValueError("This chat belongs to no project.")
        grants.keep(app.base, row.get("about") or [], project)
        if row["moment"]:                             # that moment is over; from now on it may
            held.forget(app.base, [id_])
            return {"item": {**row, "state": "kept"}, "held": held.listing(app.base)}
    item = held.settle(app.base, id_, ok, go)
    if ok and not item["chat"].startswith("timer-") and not steer.busy(item["chat"]) and any(c.get("id") == item["chat"] for c in chatstore.load(app.base)):
        from . import api_waits
        api_waits.go(app, item["chat"], "the user said yes to what was left out")
    return {"item": item, "held": held.listing(app.base)}


def grants_get(app, req):
    """What he allowed for good from a question, and what he is never to be asked."""
    appdb.open_db(app.base)
    names = {p["id"]: p["name"] for p in projects.listing()}
    return {"rows": [{**r, "of": names.get(r.get("project"), "") if r.get("project") else ""} for r in grants.rows(app.base) if r.get("project") is None or r["project"] not in names]}


def grants_post(app, req):
    grants.drop(app.base, int(req["body"].get("drop") or 0))
    return grants_get(app, req)


def trash_get(app, req):
    rows = [dict(r, there=Path(r["at"]).exists()) for r in reversed(trash.listing(app.base))]
    return {"rows": [r for r in rows if r["there"]][:300], "total": sum(r["size"] for r in rows if r["there"])}


def trash_post(app, req):
    if req["body"].get("empty") is True:
        gone = trash.empty(app.base)
        return dict(trash_get(app, req), said=f"{gone} deleted for good.")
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
        raise ValueError("This project has no folder. Open its folder under Permissions, at the bottom.")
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
    sheet.make(app.base, project, ask_model.asker(state["port"]), access.opt, state.get("ctx"), attempt)
    return sheets(app, req)


def research(app, req):
    """The projects the research can be for."""
    cards.open_db(app.base)
    return {"projects": [{"id": p["id"], "name": p["name"], "folder": p["root_path"] or ""} for p in projects.listing()]}


ROUTES = {("GET", "/api/research"): research, ("GET", "/api/tools"): page, ("GET", "/api/tools/important"): important_get, ("POST", "/api/tools"): save, ("GET", "/api/tools/card"): card_get, ("POST", "/api/tools/card"): card_post,
          ("POST", "/api/tools/add"): card_add, ("POST", "/api/tools/try"): try_it, ("POST", "/api/held"): held_post, ("GET", "/api/grants"): grants_get, ("POST", "/api/grants"): grants_post, ("GET", "/api/trash"): trash_get, ("POST", "/api/trash"): trash_post,
          ("GET", "/api/sheets"): sheets, ("POST", "/api/sheets"): sheet_post}
__all__ = ["ROUTES", "recipes"]
