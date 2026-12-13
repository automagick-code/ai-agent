"""Agent chat with tools, the Allow/Deny answer, and the Tools page settings."""
from __future__ import annotations

from pathlib import Path

from core import (agent_loop, agent_tools, approvals, chat, context_budget, gpu, lessons, permissions, roles,
                  runlog, summarize, unsloth, usage)
from core.longmode import wrap as longmode_wrap
from core.longtask import LongTask


def _trim(app, port, ctx, tools: bool):
    s = app.settings.load()
    start = min(max(int(s.get("trim_at") or 70), 30), 95) / 100
    summary = summarize.make(port, roles.read(app.base, "Compressor"), ctx) if s.get("trim_mode") == "summarize" else None
    return lambda msgs, specs: context_budget.fit(msgs, specs, ctx, start, keep_first=tools, summarize=summary)


def run(app, port: int, messages: list, max_tokens: int | None):
    """Events for one reply. With every tool off this is a plain chat."""
    access = permissions.Access(app)
    specs = agent_tools.specs(access.modes)
    ctx = usage.context_size(port) or app.server.status().get("ctx")
    if access.roots[0] == (Path.home() / "AgentWork").resolve():
        access.roots[0].mkdir(parents=True, exist_ok=True)
    lessons.ensure_notes(app.base, access.project)
    system = (roles.render(app) + "\n" + lessons.note(app.base)).strip()
    messages = ([{"role": "system", "content": system}] if system else []) + messages
    fit = _trim(app, port, ctx, bool(specs))
    tracker = lessons.Tracker(app.base)

    def execute(name: str, args: dict) -> str:
        if name == "plan":
            return lessons.set_plan(app.base, args.get("plan", ""))
        if name == "remember":
            return lessons.add_note(app.base, args.get("text", ""))
        try:
            result = agent_tools.run(access, name, args)
        except (ValueError, OSError) as exc:
            if name == "run_command":
                tracker.failure(str(args.get("command", "")), str(exc))
            raise
        if name == "run_command":
            tracker.success(str(args.get("command", "")))
        return result

    # long task mode
    if app.settings.load().get("long_task") is True:
        db_path = str(app.base / "config" / "memory.db")
        # a different chat starts its own goal (never carry one over)
        said = [m.get("content", "") for m in messages if m.get("role") == "user"]
        if len(said) == 1 or said[:1] != getattr(app, "long_task_chat", None):
            app.long_task_obj = None
        app.long_task_chat = said[:1]
        if not hasattr(app, "long_task_obj") or app.long_task_obj is None:
            app.long_task_obj = LongTask(db_path)
        lt = app.long_task_obj
        # get the newest user message
        last_user = ""
        for m in reversed(messages):
            if m.get("role") == "user":
                last_user = m.get("content", "")
                break
        if last_user and lt.needs_goal():
            lt.start(last_user)
        specs, execute, fit = longmode_wrap(lt, specs, execute, fit)

    if not specs:
        return runlog.record(app.base, messages,
                             (dict(e, ctx=ctx) if e["type"] == "usage" else e
                              for e in chat.stream_chat(port, fit(messages, []), max_tokens=max_tokens)))

    return runlog.record(app.base, messages,
                         agent_loop.run(port, messages, specs, execute, max_tokens,
                                        gate=lambda n, a: None if n in ("make_tasks", "finish_task") else agent_tools.gate(access, n, a),
                                        ctx=ctx, fit=fit))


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


ROUTES = {("GET", "/api/agent/options"): options_get, ("POST", "/api/agent/options"): options_post,
          ("POST", "/api/agent/approve"): approve,
          ("POST", "/api/unsloth-import"): unsloth_import}
