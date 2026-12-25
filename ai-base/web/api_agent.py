"""Agent chat with tools, the Allow/Deny answer, and the Tools page settings."""
from __future__ import annotations

import json
import re
from pathlib import Path

from core import (agent_loop, agent_tools, approvals, cards, chat, checks, closing, context_budget, errors, goals, gpu, items, lastsent, lessons, live, mcp, permissions, projects, promptbuild, roles,
                  runlog, runner, sheet, shell, steer, summarize, tasktree, toolkit, today, transcript, undo, unsloth, usage)
from core.code import tool as code_tool
from core.longmode import wrap as longmode_wrap
from core import ageing, meaning, memo, stack_chat, thinking, trail_chat
from core.lang import app as lang_app
from core.workplan import keep as wp_keep, manager as workplan


def _trim(app, port, ctx, tools: bool, max_tokens: int | None = None):
    s = app.settings.load()
    start = min(max(int(s.get("trim_at") or 70), 30), 95) / 100
    if ctx:       # always leave room for the reply
        start = min(start, 1 - min(max_tokens or ctx // 8, ctx // 4) / ctx)
    summary = summarize.make(port, roles.read(app.base, "Compressor"), ctx) if s.get("trim_mode") == "summarize" else None
    keep = min(max(int(s.get("trim_keep") or 15), 5), 60) / 100

    def fit(msgs: list, specs: list, notes: str = "") -> list:
        before = context_budget.estimate(msgs, specs)
        made = summary
        if notes:
            made = lambda dropped: notes
            made.reserve = lambda messages: len(notes) // 3
        out = context_budget.fit(msgs, specs, ctx, start, keep_first=tools, summarize=made, keep=keep)
        fit.said = {"before": before, "after": context_budget.estimate(out, specs)}
        return out

    fit.said = {}
    fit.with_notes = fit
    fit.due = lambda msgs, specs: bool(ctx and context_budget.estimate(msgs, specs) >= ctx * start)
    fit.last = lambda: dict(fit.said)
    return fit


def run(app, port: int, messages: list, max_tokens: int | None, chat_id: str = ""):
    """Events for one reply. With every tool off this is a plain chat."""
    access = permissions.Access(app, chat_id)
    kit = toolkit.Coding(app.base, app.settings.load())
    specs = kit.tools(agent_tools.specs(access.modes, access.opt))
    specs += mcp.for_chat(access)             # the tools of the MCP servers that are on
    ctx = usage.context_size(port) or app.server.status().get("ctx")
    if access.roots[0] == (Path.home() / "AgentWork").resolve():
        access.roots[0].mkdir(parents=True, exist_ok=True)
    lessons.ensure_notes(app.base, access.project)
    job = next((str(m.get("content", "")) for m in reversed(messages) if m.get("role") == "user"), "")
    fit = _trim(app, port, ctx, bool(specs), max_tokens)
    unfinished, advanced, must_finish = None, False, False
    open_fix = None
    job_goal = lambda: None

    lt, plan = None, None
    way = access.opt("lang.way") in ("trail", "stack") and bool(specs) and bool(chat_id)      # 12-24: the app keeps the plan outside of the context, the model works freely
    planned = not way and app.settings.load().get("long_task") is True and access.opt("plan.on") and bool(specs) and bool(chat_id)
    for tidy in (lambda: undo.tidy(app.base, access.opt), lambda: shell.tidy(access.opt)):
        try:
            tidy()
        except OSError:                 # cleaning up must never stop a reply
            pass
    changes = undo.Changes(app.base, chat_id)
    desk = runner.Runner(app.base, access, changes, ask=closing.asker(port), project=lambda: lt.project_id if lt else None,
                         folder=lambda: projects.folder(lt), goal=lambda: job_goal(), quiet=errors.no_saving(job),
                         calls=sum(1 for m in messages if m.get("role") == "tool"))

    def execute(name: str, args: dict) -> str:
        folder = projects.folder(lt)
        if name == "code":
            return code_tool.run(app.base, access, args, folder)
        if name == "memory":
            return items.apply(app.base, args, job_goal())
        if name == "remember":
            return lessons.remember(app.base, args)
        joined = projects.by_work(lt, args, access._full)
        result = desk.execute(name, args)
        if joined:              # what is saved about it was not in the prompt: say where it is
            found = sheet.note(app.base, lt.project_id, access.opt)
            result += f"\n\n[app note] This chat now belongs to project {joined}; its memories come along from here on.{found}"
        return _with_map(name, args, result, folder)

    def _with_map(name: str, args: dict, result: str, folder) -> str:
        if kit.mode != "off" and name in ("read_file", "search_files", "edit_file") and toolkit.touches_code(name, args):
            result += code_tool.first_map(app.base, access, args, folder, messages)
        return result

    # long task mode
    if app.settings.load().get("long_task") is True and not way:
        advanced = True
        last_user = next((str(m.get("content", "")) for m in reversed(messages) if m.get("role") == "user"), "")
        lt = goals.open_for(app.base, chat_id)
        lt.request, lt.ctx, lt.no_save = last_user, ctx, errors.no_saving(last_user)
        lt.on_new_goal = lambda goal_id: goals.remember(app.base, chat_id, goal_id)
        unfinished = lt.unfinished
        lt.ask_here, lt.opt = closing.asker_here(port), access.opt
        lt.ask, lt.cut_at = closing.asker(port), min(max(int(app.settings.load().get("trim_at") or 70), 30), 95) / 100
        open_fix = lambda name: errors.open_fix(lt, name)
        job_goal = lambda: lt.goal_id
        projects.adopt(app.base, *access.roots, access.project)
        if access.opt("memory.meaning") is True:
            meaning.setup(app)
        if planned:
            ageing.run(app.base, int(access.opt("memory.age")))
            if lt.project_id is None:         # small talk needs no project: only work is asked about
                lt.project_id = projects.named_in(last_user)
                if workplan.planner.needed(last_user) or projects.GO_ON.search(last_user[:200]):
                    projects.choose(lt, last_user)
        elif last_user and not projects.of_goal(lt.goal_id) and (lt.goal_id is None or not lt.carry_on()):
            projects.choose(lt, last_user)
        # a follow-up reopens this chat's goal; only a big new job after the old one is done starts a new one
        fresh = lt.goal_id is None or ((lt.needs_goal() or not lt.state()["tasks"]) and lt.wants_list()
                                       and not lt.carry_on())
        if planned:
            pass                              # the plan starts the job itself (see core/workplan)
        elif last_user and fresh:
            lt.start(last_user)
            goals.remember(app.base, chat_id, lt.goal_id)
        elif lt.project_id:
            projects.move(app.base, lt.goal_id, lt.project_id)
        lt.kit = kit = toolkit.Coding(app.base, app.settings.load(), projects.folder(lt))
        must_finish = not lt.hint and (lt.carry_on() or lt.wants_list())
    specs = lessons.with_tool_facts(app.base, cards.describe(specs, lt.project_id if lt else None, access.opt))
    if lt and not planned:
        specs, execute, fit = longmode_wrap(lt, specs, execute, fit)
        lt.fresh_specs = list(specs)
    always = int(access.opt("plan.always")) if planned else None

    known = sheet.note(app.base, lt.project_id, access.opt) if lt else ""
    system = (roles.render(app) + "\n" + lessons.note(app.base, job, (lt.project_id or 0) if lt else None, always) + known).strip()
    if planned:                               # the tools as the model sees them: with a goal, and the plan's own
        plan = workplan.Plan(lt, app.base, [], specs, access.opt, lt.ask, chat_id, ctx)
        plan.changes = changes
        plan.gate_of_tools = desk.gate
        plan.ask_deep = closing.deep_asker(port)
        plan.desk, plan.ask_lang, plan.lang_trail = desk, lang_app.asker(port, live.stopped), ""
        plan.talk = [(str(m.get("role")), str(m.get("content") or "")) for m in messages if m.get("role") in ("user", "assistant") and isinstance(m.get("content"), str)][:-1]
        plan.ask_plan, plan.ask_loop = closing.plan_asker(port), closing.loop_asker(port)
        specs, execute, fit = plan.specs(specs), plan.execute(execute), plan.fit(fit)
        unfinished, must_finish, open_fix = None, False, None
    if way:
        def number_of_project():
            try:
                return goals.open_for(app.base, chat_id).project_id
            except Exception:                 # no memory: what the desk learns stays in this reply
                return None
        full, more = min(max(int(app.settings.load().get("trim_at") or 70), 30), 95) / 100, {"root": str(access.roots[0]), "desk": desk, "project": number_of_project}
        if access.opt("lang.way") == "stack":
            fit = stack_chat.Fit(app.base, chat_id, ctx or 32000, full, **more)
        else:
            fit = trail_chat.Fit(app.base, chat_id, lang_app.asker(port, live.stopped), ctx or 32000, full, **more)
        specs, execute, advanced = fit.specs([x for x in specs if x["function"]["name"] != "memory"]), fit.execute(execute), True
    saved = transcript.load(app.base, chat_id, messages) if specs and chat_id and messages \
        and messages[-1].get("role") == "user" else None
    if saved:           # the full history from earlier replies, and the same start, so the cache is reused
        system = saved[0] or system
        undone = undo.news(app.base, chat_id)
        messages = saved[1] + ([{"role": "user", "content": undone}] if undone else []) + messages[-1:]
        desk.number = sum(1 for m in messages if m.get("role") == "tool")
        first = transcript.tools(app.base, chat_id)
        names = lambda rows: {x["function"]["name"] for x in rows} - {"make_tasks"}
        if first and names(first) == names(specs) and ("make_tasks" in json.dumps(first) or "make_tasks" not in json.dumps(specs)):
            shape = lambda rows: {x["function"]["name"]: x["function"]["parameters"] for x in rows if mcp.looks_mcp(x["function"]["name"])}
            specs = first if shape(first) == shape(specs) else specs           # same tools, older wording: the start of the prompt stays as it was until a cut
    if lt:
        lt.fresh_system = (roles.render(app) + "\n" + lessons.note(app.base, None, lt.project_id or 0, always) + known).strip()
    messages = ([{"role": "system", "content": system}] if system else []) + messages
    if not lt and specs and messages[-1].get("role") == "user":     # with a task list the note under the message says it
        messages[-1] = dict(messages[-1], content=f"{messages[-1].get('content', '')}\n{promptbuild.MARK} {promptbuild.APP} {today.say()}")

    if plan:
        plan.attach(messages)
        if not lt.no_save:
            for wish in wp_keep.wishes(job):  # "please remember ...": saved by the app, in the user's words
                plan.extra += f"The user asked to remember: \"{wish}\". The app did it: {wp_keep.save_wish(app.base, wish, lt.goal_id if lt.project_id else None, job)} Say so in a few words.\n"

    if not specs:
        return runlog.record(app.base, messages,
                             (dict(e, ctx=ctx) if e["type"] == "usage" else e
                              for e in chat.stream_chat(port, fit(messages, []), max_tokens=max_tokens)))

    def meet():
        """The first job in a project: get to know it, before the work starts."""
        project = projects.get(lt.project_id) if lt else None
        if not project or not project["root_path"] or not Path(project["root_path"]).is_dir() or access.opt("sheet.make") != "auto":
            return
        have = sheet.get(app.base, project["id"])
        if have and (saved or have["by_hand"] or not sheet.stale(have) or (sheet.old(have) < 1 and "tests" in have["data"])):
            return
        if not have and not (lt.wants_list() or len(job) > 60 or kit.folder_has_code):
            return

        def work():
            def attempt(command: str, where: str) -> tuple[bool, str]:
                try:
                    call = {"command": command, "cwd": where}
                    if desk.gate("run_command", call):
                        return False, "not run: the user is asked for commands first"
                    return True, desk.execute("run_command", call)
                except ValueError as exc:
                    return False, str(exc)
            return sheet.make(app.base, project, closing.asker(port), access.opt, ctx, attempt)

        try:
            made = yield from live.call(f"Getting to know the project {project['name']} (once)", work)
        except Exception as exc:
            yield {"type": "tool", "name": "project sheet", "detail": project["name"], "ok": False, "result": f"Not made: {exc}"}
            return
        yield {"type": "tool", "name": "project sheet", "detail": project["name"], "ok": True, "result": made["text"][:4000]}
        fresh = sheet.note(app.base, project["id"], access.opt)
        if messages and messages[0].get("role") == "system" and not saved:
            messages[0] = dict(messages[0], content=messages[0]["content"].replace(known, "").rstrip() + "\n" + fresh)
        lt.fresh_system = lt.fresh_system.replace(known, "").rstrip() + "\n" + fresh

    def planning():
        """Plan mode: the steps, before anything else happens."""
        try:
            text = yield from live.call("Making a plan", plan.begin, job)
        except Exception as exc:              # then the tool calls make their own steps
            yield {"type": "tool", "name": "plan", "detail": "", "ok": False, "result": f"No plan: {exc}"}
            return
        if text:
            yield {"type": "tool", "name": "plan", "detail": f"{len(plan.steps())} steps", "ok": True, "result": text}

    def keeping_some():
        try:
            kept = yield from live.call("Looking for something worth remembering", plan.keepers)
        except Exception as exc:
            kept = f"(Could not save: {str(exc)[:200]})"
        if kept:
            yield {"type": "tool", "name": "memory", "detail": "kept from this job", "ok": not kept.startswith("("), "result": kept}

    def listening():
        yield from meet()
        if plan:
            yield from planning()
            if getattr(plan, "lang_trail", ""):
                yield {"type": "tool", "name": "workings", "detail": f"what ran: {plan.lang_trail.count(chr(10)) + 1} steps", "ok": True, "result": plan.lang_trail}
            if plan.say_now:                          # the app answers by itself: the plan to look at, or a question before it
                yield {"type": "content", "text": plan.say_now}
                if getattr(plan, "lang_pick", None):  # an answer that can be picked: buttons in the chat
                    yield {"type": "pick", "choices": plan.lang_pick}
                keep(plan.say_now)
                return
        inbox = steer.open_for(chat_id)
        said = ""                       # the reply's text after its last tool step
        thought = thinking.Recorder(app.base, chat_id, messages)
        try:
            for ev in loop(inbox):
                thought.feed(ev)
                if ev.get("type") == "tool":
                    said = ""
                elif ev.get("type") == "content":
                    said += ev.get("text", "")
                yield ev
                card = plan.workings() if plan else None
                if card:
                    yield card
                if ev.get("type") == "tool" and ev.get("name") in agent_loop.CHANGES | {"run_command", "tool", "undo"} and changes.event():
                    yield changes.event()
            ageing.used(app.base, said) if plan else None
        finally:
            thought.flush()
            steer.close(chat_id, inbox)
            if way:
                fit.close()
            keep(said)
        if plan and plan.finished():
            yield from keeping_some()

    def keep(said: str) -> None:
        """Save the whole history for the next message (a failed save must not break the reply)."""
        if not chat_id:
            return
        try:
            last = messages[-1] if messages else {}
            if said.strip() and not (last.get("role") == "assistant" and not last.get("tool_calls")
                                     and str(last.get("content", "")).strip() == said.strip()):
                messages.append({"role": "assistant", "content": said.strip()})
            head = messages[0] if messages and messages[0].get("role") == "system" else None
            transcript.save(app.base, chat_id, str(head["content"]) if head else "",
                            [m for m in messages if m is not head], specs)
        except Exception:
            pass

    def gate(name: str, args: dict):
        if name in {"make_tasks", "split_task", "finish_task", "use_project", "done", "stuck", "project_command", "look", "table"} | workplan.OWN | getattr(fit, "own", set()):   # look reads only inside the project
            return None
        if name == "code" and args.get("op") == "live":
            args = code_tool.live_args(access, args, projects.folder(lt))
        return desk.gate(name, args)

    checker = checks.Checker(app.base, access, projects.folder(lt) or None,
                             on=permissions.check_edits(app.settings.load()))
    desk.checker = checker

    def loop(inbox):
        return agent_loop.run(port, messages, specs, execute, max_tokens,
                              gate=gate,
                              ctx=ctx, fit=fit, unfinished=unfinished,
                              rebuild=advanced, must_finish=must_finish, open_fix=open_fix, inbox=inbox, keep=True,
                              quiet=errors.no_saving(job) or access.opt("learn.on"), checks=checker, desk=desk)

    return runlog.record(app.base, messages, listening())


def goal_get(app, req):
    job = goals.open_for(app.base, str(req["query"].get("chat", "")))
    project = projects.get(job.project_id)
    return dict(job.state(), on=app.settings.load().get("long_task") is True, project=project["name"] if project else "",
                projects=[p["name"] for p in projects.listing()])


def goal_project(app, req):
    """The user corrects which project this chat is in."""
    chat_id = str(req["body"].get("chat", ""))
    job = goals.open_for(app.base, chat_id)
    job.on_new_goal = lambda goal_id: goals.remember(app.base, chat_id, goal_id)
    projects.use(job, str(req["body"].get("name", "")))
    return {"ok": True}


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


def undo_post(app, req):
    """The Undo link under a reply, and "Put back" after it."""
    chat_id = str(req["body"].get("chat", ""))
    if steer.busy(chat_id):
        raise ValueError("The model is still working in this chat. Stop it first, then undo.")
    return undo.switch(app.base, chat_id, str(req["body"].get("id", "")), req["body"].get("back") is not False)


def options_get(app, req):
    access = permissions.Access(app)
    return {"permissions": access.modes, "any_folder": access.any, "folders": [str(r) for r in access.roots],
            "coding_help": toolkit.mode(app.settings.load()),
            "check_edits": permissions.check_edits(app.settings.load()),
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
    if body.get("coding_help") in toolkit.MODES:
        app.settings.update(coding_help=body["coding_help"])
    if "check_edits" in body:
        app.settings.update(check_edits=body["check_edits"] is True)
    if "long_task" in body:
        app.settings.update(long_task=body["long_task"] is True)
    if isinstance(body.get("permissions"), dict):
        app.settings.change(lambda now: {"permissions": permissions.modes({"permissions": dict(permissions.modes(now), **body["permissions"])})})
    return options_get(app, req)


def project_commands_get(app, req):
    """Each project's commands that the app runs itself (tests, reset, ... ): found ones and the user's own."""
    from core import projcmds
    memo.open_db(app.base)
    settings = app.settings.load()
    out = []
    for p in projects.listing():
        if p["root_path"] and Path(p["root_path"]).is_dir():
            cmds = projcmds.listing(p["root_path"], settings)
            out.append({"project": p["name"], "folder": p["root_path"],
                        "commands": [{"name": n, "command": projcmds.shown(e), "from": e["from"]} for n, e in cmds.items()]})
    return {"projects": out}


def project_commands_post(app, req):
    """Add, change or remove one of the user's own: {folder, name, command} ("" command = remove)."""
    body = req["body"]
    folder, name, command = str(body.get("folder") or "").strip(), str(body.get("name") or "").strip().lower(), str(body.get("command") or "").strip()
    if not folder or not Path(folder).is_dir() or not re.fullmatch(r"[a-z][a-z0-9_ -]{1,30}", name):
        raise ValueError("Give the project folder, and a short name (letters, numbers).")
    mine = dict(app.settings.load().get("project_commands") or {})
    names = dict(mine.get(folder) or {})
    if command:
        names[name] = command
    else:
        names.pop(name, None)
    mine[folder] = names
    app.settings.update(project_commands=mine)
    return project_commands_get(app, req)


ROUTES = {
    ("GET", "/api/goal"): goal_get, ("POST", "/api/goal/new"): goal_new,
    ("POST", "/api/goal/project"): goal_project,
    ("GET", "/api/goals"): goal_list, ("POST", "/api/goal/resume"): goal_resume, ("GET", "/api/lastsent"): last_sent,("GET", "/api/agent/options"): options_get, ("POST", "/api/agent/options"): options_post,
          ("POST", "/api/agent/approve"): approve, ("POST", "/api/undo"): undo_post,
          ("POST", "/api/unsloth-import"): unsloth_import,
          ("GET", "/api/project-commands"): project_commands_get, ("POST", "/api/project-commands"): project_commands_post}
