"""Agent chat with tools, the Allow/Deny answer, and the Tools page settings."""
from __future__ import annotations

from pathlib import Path

from core import (agent_loop, agent_tools, approvals, chat, closing, context_budget, errors, goals, gpu, items, lastsent, lessons, permissions, roles,
                  runlog, steer, summarize, tasktree, unsloth, usage)
from core.longmode import wrap as longmode_wrap


def _trim(app, port, ctx, tools: bool):
    s = app.settings.load()
    start = min(max(int(s.get("trim_at") or 70), 30), 95) / 100
    summary = summarize.make(port, roles.read(app.base, "Compressor"), ctx) if s.get("trim_mode") == "summarize" else None
    return lambda msgs, specs: context_budget.fit(msgs, specs, ctx, start, keep_first=tools, summarize=summary)


def run(app, port: int, messages: list, max_tokens: int | None, chat_id: str = ""):
    """Events for one reply. With every tool off this is a plain chat."""
    access = permissions.Access(app)
    specs = lessons.with_tool_facts(app.base, agent_tools.specs(access.modes))
    ctx = usage.context_size(port) or app.server.status().get("ctx")
    if access.roots[0] == (Path.home() / "AgentWork").resolve():
        access.roots[0].mkdir(parents=True, exist_ok=True)
    lessons.ensure_notes(app.base, access.project)
    job = next((str(m.get("content", "")) for m in reversed(messages) if m.get("role") == "user"), "")
    system = (roles.render(app) + "\n" + lessons.note(app.base, job)).strip()
    messages = ([{"role": "system", "content": system}] if system else []) + messages
    fit = _trim(app, port, ctx, bool(specs))
    unfinished, advanced, must_finish = None, False, False
    open_fix = None
    job_goal = lambda: None

    def execute(name: str, args: dict) -> str:
        if name == "memory":
            return items.apply(app.base, args, job_goal())
        if name == "remember":
            return lessons.remember(app.base, args)
        return agent_tools.run(access, name, args)

    # long task mode
    if app.settings.load().get("long_task") is True:
        advanced = True
        last_user = next((str(m.get("content", "")) for m in reversed(messages) if m.get("role") == "user"), "")
        lt = goals.open_for(app.base, chat_id)
        lt.request, lt.ctx = last_user, ctx
        lt.on_new_goal = lambda goal_id: goals.remember(app.base, chat_id, goal_id)
        unfinished = lt.unfinished
        lt.ask, lt.cut_at = closing.asker(port), min(max(int(app.settings.load().get("trim_at") or 70), 30), 95) / 100
        open_fix = lambda name: errors.open_fix(lt, name)
        job_goal = lambda: lt.goal_id
        if last_user and (lt.needs_goal() or not (lt.state()["tasks"] or lt.carry_on())):
            lt.start(last_user)
            goals.remember(app.base, chat_id, lt.goal_id)
        must_finish = lt.carry_on() or lt.wants_list()
        specs, execute, fit = longmode_wrap(lt, specs, execute, fit)

    if not specs:
        return runlog.record(app.base, messages,
                             (dict(e, ctx=ctx) if e["type"] == "usage" else e
                              for e in chat.stream_chat(port, fit(messages, []), max_tokens=max_tokens)))

    def listening():
        inbox = steer.open_for(chat_id)
        try:
            yield from loop(inbox)
        finally:
            steer.close(chat_id, inbox)

    def loop(inbox):
        return agent_loop.run(port, messages, specs, execute, max_tokens,
                              gate=lambda n, a: None if n in ("make_tasks", "split_task", "finish_task") else agent_tools.gate(access, n, a),
                              ctx=ctx, fit=fit, unfinished=unfinished,
                              rebuild=advanced, must_finish=must_finish, open_fix=open_fix, inbox=inbox)

    return runlog.record(app.base, messages, listening())


def goal_get(app, req):
    state = goals.open_for(app.base, str(req["query"].get("chat", ""))).state()
    return dict(state, on=app.settings.load().get("long_task") is True)


def goal_new(app, req):
    goals.forget(app.base, str(req["body"].get("chat", "")))
    return {"ok": True}


def goal_list(app, req):
    goals.open_for(app.base, "")              # points memory at this app's database
    return {"goals": tasktree.goals()}


def goal_resume(app, req):
    goals.remember(app.base, str(req["body"].get("chat", "")), int(req["body"].get("goal", 0)))
    return {"ok": True}


def last_sent(app, req):
    return {"text": lastsent.text()}


def unsloth_import(app, req):
    """Reads Unsloth's last launch of this model and turns it into real settings."""
    from . import api as main
    key = str(req["body"].get("quant", ""))
    found = app.find_quant(key)
    if not found:
        raise ValueError("Pick a model on the left first.")
    tokens = unsloth.last_tokens(str(found[1]["path"]))
    out = unsloth.to_settings(tokens, main.ALL_CATALOG, gpu.total_mib())
    data = app.model_config._data()
    scope = data.setdefault("quants", {}).setdefault(key, {})
    for id_, _label, value in out["applied"]:
        scope[id_] = value
    app.model_config._save(data)
    if out["custom"]:
        app.model_config.set_value("custom", key, out["custom"], main.ALL_CATALOG)
    return {"applied": [[label, value] for _i, label, value in out["applied"]], "custom": out["custom"],
            "skipped": out["skipped"]}


def approve(app, req):
    approvals.answer(str(req["body"].get("id", "")), req["body"].get("ok") is True)
    return {"ok": True}


def options_get(app, req):
    access = permissions.Access(app)
    return {"permissions": access.modes, "any_folder": access.any, "folders": [str(r) for r in access.roots],
            "long_task": app.settings.load().get("long_task") is True}


def options_post(app, req):
    body = req["body"]
    if isinstance(body.get("folders"), list):
        folders = [str(f).strip().strip('"') for f in body["folders"] if str(f).strip()]
        for folder in folders:
            if not Path(folder).is_absolute() or not Path(folder).is_dir():
                raise ValueError(f"Not a folder that exists (type the full path): {folder}")
        app.settings.update(folders=folders)
    if "any_folder" in body:
        app.settings.update(any_folder=body["any_folder"] is True)
    if "long_task" in body:
        app.settings.update(long_task=body["long_task"] is True)
    if isinstance(body.get("permissions"), dict):
        merged = dict(permissions.modes(app.settings.load()), **body["permissions"])
        app.settings.update(permissions=permissions.modes({"permissions": merged}))
    return options_get(app, req)


ROUTES = {
    ("GET", "/api/goal"): goal_get, ("POST", "/api/goal/new"): goal_new,
    ("GET", "/api/goals"): goal_list, ("POST", "/api/goal/resume"): goal_resume, ("GET", "/api/lastsent"): last_sent,("GET", "/api/agent/options"): options_get, ("POST", "/api/agent/options"): options_post,
          ("POST", "/api/agent/approve"): approve,
          ("POST", "/api/unsloth-import"): unsloth_import}
