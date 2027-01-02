"""The chat. With tools: the model works in steps and the app keeps its place (core/stack_chat.py). Without: a plain chat. Also the Allow/Deny answer, Undo, and the settings of the Tools page."""
from __future__ import annotations

from pathlib import Path

from core import (agent_loop, agent_tools, appdb, approvals, asked, asker, browse, cards, chat, chat_folder, chat_name, checks, contacts, context_budget, diary_model, downloads, flows, grants, guard, hands, his_facts, home, keep_way, lastsent, learn_program, lessons, may_say, mcp, model_for, notes, once, outside_help, outside_plan, permissions, picture_send, pictures, plan_text, planner, project_also, project_jobs, role_cards, role_texts, project_shelf, project_tools, projects, roadmap, roadmap_chat, roles, runlog, runner, sheet, sight_switch, shell, stack, stack_chat, steer, switcher, tab_keeper, tool_words,
                  thinking, timers, today, toolkit, transcript, turns, undo, usage, reading)
from core.code import tool as code_tool
from core.policy import NotRun


def _part(settings: dict, name: str, usual: int, low: int, high: int) -> float:
    """A percentage from the settings, between two limits."""
    return min(max(int(settings.get(name) or usual), low), high) / 100


def _plain(app, port: int, messages: list, max_tokens: int | None, ctx: int | None, chat_id: str = ""):
    """A chat without tools: the messages as they are, the oldest ones cut when it gets full."""
    s = app.settings.load()
    start = _part(s, "trim_at", 70, 30, 95)
    if ctx:                                           # always leave room for the reply
        start = min(start, 1 - min(max_tokens or ctx // 8, ctx // 4) / ctx)
    sent = context_budget.fit(messages, ctx, start, keep=.35)      # as in a chat with tools (12-26): no summing up, one big piece
    for e in picture_send.Eyes(app.base, chat_id, port, ctx).turn(lambda filled: chat.stream_chat(port, filled, max_tokens=max_tokens), sent):
        yield dict(e, ctx=ctx) if e["type"] == "usage" else e


def run(app, port: int, messages: list, max_tokens: int | None, chat_id: str = ""):
    """What comes before the work: is it a project (his word, or the planner asks him), the plan of a test run, and "keep it" for a workflow."""
    whole_text = str(messages[-1].get("content", "")) if messages and messages[-1].get("role") == "user" else ""
    job, name = pictures.words(whole_text).strip(), pictures.words(whole_text).strip() or "a picture"      # job: his words; whole_text: with the lines of his pictures, as the place in the work keeps it
    access = permissions.Access(app, chat_id)
    asker.tell(chat_id, access.trial)
    tab_keeper.busy(access)
    guard.heard(chat_id, messages, access)                    # his own words, before the app adds anything to them
    def load(key: str) -> None:
        from . import api
        api.load(app, {"body": {"model_key": key, "port": app.server.status().get("port")}, "query": {}})

    def with_model(work):
        """The model he chose for this job or flow, before the work and as long as it lasts."""
        nonlocal port
        given = model_for.Given(app, access, chat_id, messages, load)      # in his turn, so that no other chat works
        try:
            yield from given.before()
            if given.works:                           # only then: who calls may have a server of its own (tasks/chat_try.py)
                port = app.server.status().get("port") or port
            yield from work(given)
        finally:
            given.back()

    if not chat_id or not whole_text:
        return turns.take(chat_id, name, lambda: _run(app, port, messages, max_tokens, chat_id))
    if not home.work(app.base, access.trial):
        return turns.take(chat_id, name, lambda: with_model(lambda given: _run(app, port, messages, max_tokens, chat_id, road=roadmap_chat.Road(app.base, chat_id, access.opt("tool.roadmap") != "off"))))

    def whole(given):
        appdb.open_db(app.base)
        if not given.on and not pictures.MARK.search(whole_text):                # with a picture the model stays: the best one for this work may not see
            yield from switcher.before(app, port, access, chat_id, job, load)
        road = roadmap_chat.Road(app.base, chat_id, access.opt("tool.roadmap") != "off")
        kind = yield from road.before(access, whole_text)
        ready = "" if kind == "keep out" else (yield from planner.begin_with(app, port, access, chat_id, whole_text, kind == "collect"))
        if agent_tools.specs(access.modes, access.opt):
            chat_folder.begin(app.base, access, chat_id, job, first=len(messages) == 1, name=lambda: chat_name.at_once(port, job, access.opt))
            chat_folder.ready(app.base, chat_id)
        place = planner.root_of(app.base, chat_id, access)
        ready = yield from outside_plan.advise(app, port, access, chat_id, job, ready, place)
        done = planner.keep(app.base, place, access.trial, job)
        told = [*messages[:-1], dict(messages[-1], content=f"{whole_text}\n\n(The app has done it already: {done} Just tell him so.)")] if done else messages
        if (more := outside_plan.first(chat_id)) and not done:
            told = [*messages[:-1], dict(messages[-1], content=whole_text + more)]
        yield from _run(app, port, told, max_tokens, chat_id, ready, place, road, load, by_role=not given.on)

    return turns.take(chat_id, name, lambda: with_model(whole))


def _run(app, port: int, messages: list, max_tokens: int | None, chat_id: str = "", ready: str = "", place: str = "", road=None, load=None, by_role: bool = True):
    """Events for one reply. messages: the chat as the browser knows it, his new message last."""
    access, settings = permissions.Access(app, chat_id), app.settings.load()
    typed = [] if chat_id.startswith(timers.MARK) else asked.by_him(messages)      # his own words; what a timer says was written by the model
    appdb.open_db(app.base)
    if chat_id:
        project_tools.apply(app.base, projects._chats(app.base).get(chat_id), access)
    if place:                                         # the project's own folder comes first
        access.roots = [Path(place), *(r for r in access.roots if r != Path(place))]
    access.roots += [f for f in project_also.folders(app.base, chat_id) if f not in access.roots]      # projects he uses beside it
    hands.port_of[0] = port
    ctx = usage.context_size(port) or app.server.status().get("ctx")
    job = pictures.words(next((str(m.get("content", "")) for m in reversed(messages) if m.get("role") == "user"), "")).strip()
    asks = once.words(access, hands.heard(chat_id, job))      # he asks for mouse and keyboard and has them off: the box comes (core/once.py)
    specs = agent_tools.specs({**access.modes, "input": "ask"} if asks else access.modes, once.Over(access.opt, {"tool.computer": "ask"}) if asks else access.opt) + contacts.specs(app.base) + mcp.for_chat(access)      # with the tools of the MCP servers that are on
    specs = toolkit.tools(settings, specs)

    appdb.open_db(app.base)
    projects.adopt(*access.roots, access.project)
    project = projects.OfChat(app.base, chat_id, access)
    project.heard(job)
    system = f"{roles.render(app, access=access, project=project.number())}\n{notes.block(app.base, project.number())}{sheet.note(app.base, project.number())}{chat_folder.note(app.base, chat_id)}{'' if chat_id.startswith(timers.MARK) else may_say.chat(access)}{project_jobs.note(app.base, project.id, chat_id)}{roadmap.told(app.base, project.id)}{project_shelf.note(project.id)}{project_also.note(app.base, chat_id)}{learn_program.note(app.base, access.trial)}".strip()
    if not specs:
        messages = ([{"role": "system", "content": system}] if system else []) + messages
        return runlog.record(app.base, messages, _plain(app, port, messages, max_tokens, ctx, chat_id), access.trial)

    if access.roots[0] == access.project:
        access.roots[0].mkdir(parents=True, exist_ok=True)
    for tidy in (lambda: undo.tidy(app.base, access.opt), lambda: shell.tidy(access.opt)):
        try:
            tidy()
        except OSError:                               # cleaning up must never stop a reply
            pass
    changes = undo.Changes(app.base, chat_id)
    desk = runner.Runner(app.base, access, changes, project=project.number, folder=project.folder, calls=sum(m.get("role") == "tool" for m in messages),
                         said=lambda: [*typed, *asked.on_the_way(messages[begun:])])
    desk.checker = checker = checks.Checker(app.base, access, project.folder() or None, on=permissions.check_edits(settings))
    fit = stack_chat.Fit(app.base, chat_id, ctx or 32000, _part(settings, "trim_at", 70, 30, 95), root=str(access.roots[0]), desk=desk, project=project.number,
                         planner=planner.Planner(port, str(access.roots[0]), shared=planner.shared(app.base, access.trial), small=bool(access.opt("plan.parts")), ready=ready, told=role_cards.told(app.base, "planning", project.number()),
                                                 first_red=(access.opt("plan.begin") == "wait" or plan_text.hold(job)) and not chat_id.startswith("timer-"), later_red=access.opt("plan.added") == "wait" and not chat_id.startswith("timer-"))
                         if planner.on(access) else None, trial=access.trial, road=road)
    specs = fit.specs(tool_words.add(app.base, cards.describe(specs, project.number()), project.number()))

    helper = fit.outside = outside_help.Helper(app.base, access, fit, lambda: [project.number(), *project_also.of(app.base, chat_id)])

    def tool(name: str, args: dict) -> str:
        if name == "code":
            return code_tool.run(app.base, access, args, project.folder())
        project.worked(args)
        said = desk.execute(name, args)
        if toolkit.mode(settings) != "off" and name in ("read_file", "search_files", "edit_file") and toolkit.touches_code(name, args):
            said += code_tool.first_map(app.base, access, args, project.folder(), messages)
        return said

    saved = transcript.load(app.base, chat_id, messages) if chat_id and messages and messages[-1].get("role") == "user" else None
    if saved:                                         # the whole history of earlier replies, tool steps too
        undone = undo.news(app.base, chat_id)
        messages = saved[1] + transcript.since(saved[1], messages) + ([{"role": "user", "content": undone}] if undone else []) + messages[-1:]
        desk.number = sum(m.get("role") == "tool" for m in messages)
        first = transcript.tools(app.base, chat_id)
        shape = lambda rows: {x["function"]["name"]: x["function"]["parameters"] if mcp.looks_mcp(x["function"]["name"]) else None for x in rows}
        if shape(first) == shape(specs):              # the same tools, perhaps in other words: the start of the prompt stays as it was, so the server's cache holds
            system, specs = saved[0] if saved[0] and (project.id is None or not place or str(access.roots[0]) in saved[0]) else system, first      # another project: its folder has to stand there
    learned, ids = lessons.under(app.base, job, project.number(), access.opt("learn.on") is True) if not access.trial else ("", [])
    if messages and messages[-1].get("role") == "user":
        messages = [*messages[:-1], dict(messages[-1], content=today.under(str(messages[-1].get("content", ""))) + his_facts.under(job) + flows.under(app.base, job) + role_cards.under(app.base, job, project.number()) + tool_words.under(app.base, job, [x["function"]["name"] for x in specs]) + learned + role_texts.talk(app.base, chat_id, project.number()))]
    messages = [{"role": "system", "content": fit.system(system)}, *messages]
    eyes = picture_send.Eyes(app.base, chat_id, port, ctx)
    begun = len(messages)                             # what comes after this is of this reply

    def gate(name: str, args: dict):
        if name in fit.own:
            return None
        if why := fit.road.holds(name):
            raise NotRun(why)
        if name == "code" and args.get("op") == "live":
            args = code_tool.live_args(access, args, project.folder())
        if name == "timer" and str(args.get("command") or "").strip() and args.get("op") in ("add", "wait"):      # it will run without anybody looking: asked like the command itself
            return desk.gate("run_command", {"command": str(args["command"])})
        return desk.gate(name, args)

    def listening():
        inbox = steer.open_for(chat_id)
        said = ""                                     # the reply's text after its last tool step
        approvals._story[chat_id] = lambda: messages
        thought = thinking.Recorder(app.base, chat_id, messages)
        inside = sight_switch.Sight(app, port, access, chat_id, fit, load, switcher.Inside(app, port, access, chat_id, fit, load) if by_role else None) if load else None
        try:
            for ev in agent_loop.run(port, messages, specs, fit.execute(tool), max_tokens, gate=gate, ctx=ctx, fit=fit, inbox=inbox, checks=checker, desk=desk, helper=helper, between=inside, eyes=eyes):
                thought.feed(ev)
                said = "" if ev.get("type") == "tool" else said + ev.get("text", "") if ev.get("type") == "content" else said
                yield ev
                if ev.get("type") == "tool" and (got := downloads.told(chat_id)):
                    yield got
                if ev.get("type") == "tool" and ev.get("name") in agent_loop.CHANGES | {"run_command", "tool", "undo"} and changes.event():
                    yield changes.event()
            if fit.planner and (more := fit.planner.offer(fit.s)):
                said += more
                yield {"type": "content", "text": more}
            if more := fit.road.offer(fit.s):
                said += more
                yield {"type": "content", "text": more}
            if way := keep_way.after(access, desk.log.run):      # it worked on a website: keep how?
                yield {"type": "way", **way}
        finally:
            reading.done(access)
            thought.flush()
            approvals._story.pop(chat_id, None)
            if inside:
                inside.back()
            if browse._key(access) in browse._tabs and (access.trial or access.opt("browser.tabs") == "close" or browse.private_open(access) or browse.cleans(access)) and (chat_id.startswith(timers.MARK) or not stack.asks_him(said) or not access.opt("browser.tabs_wait")):      # he may still need the page when he is asked something
                browse.done(access)
            elif access.opt("browser.tabs") == "close":
                tab_keeper.wait(access)
            if access.opt("browser.tabs") == "close" and not access.trial:
                browse.tidy(access)                   # what was left over: tabs a website opened, tabs of a job that was cut off
            chat_folder.sweep(app.base, chat_id)
            steer.close(chat_id, inbox)
            fit.close()
            desk.log.end()
            diary_model.after(app, desk.log.run, access.opt)
            if project.id is not None:
                try:
                    project_jobs.write(app.base, project.id)
                except OSError:                       # a copy to read, nothing depends on it
                    pass
            keep(said)
            if not access.trial:
                try:
                    lessons.count(app.base, ids, lessons.faults(messages[begun:]) >= lessons.WRONG)
                except OSError:
                    pass
                if lessons.faults(messages[begun:]) >= lessons.WRONG and access.opt("learn.on") is True and access.opt("learn.look_back") != "off":
                    lessons.later(app, port, job, list(messages[begun:]), access.opt("learn.look_back"), ids, project.number())

    def keep(said: str) -> None:
        """Save the whole history for the next message (a failed save must not break the reply)."""
        last = messages[-1]
        if said.strip() and not (last.get("role") == "assistant" and not last.get("tool_calls") and str(last.get("content", "")).strip() == said.strip()):
            messages.append({"role": "assistant", "content": said.strip()})
        if chat_id:
            try:
                transcript.save(app.base, chat_id, str(messages[0]["content"]), messages[1:], specs)
                if access.trial:
                    home.review(app.base, chat_id, job)
            except (OSError, TypeError, ValueError):
                pass

    return runlog.record(app.base, messages, listening(), access.trial)


def last_sent(app, req):
    return {"text": lastsent.text()}


def approve(app, req):
    """{id, ok, note: his words with it, change: true = not run, but done anew in his way, keep: "project" or "always" with a yes, later: true}"""
    b = req["body"]
    id_, ok, note = str(b.get("id", "")), b.get("ok") is True, str(b.get("note") or "")
    about, chat = approvals.about(id_)
    if about and ok and b.get("keep") in ("project", "always"):
        appdb.open_db(app.base)
        project = projects._chats(app.base).get(chat) if b["keep"] == "project" else None
        if b["keep"] == "project" and not project:
            raise ValueError("This chat belongs to no project.")
        grants.keep(app.base, about, project)
    elif about and not ok and grants.NEVER_ASK.search(note):
        grants.keep(app.base, about, None, "never")
    approvals.answer(id_, None if b.get("later") is True else ok, note, b.get("change") is True)
    return {"ok": True}


def why(app, req):
    """{id, ask}: the model says why it needs this, or answers his question about it. It stands still meanwhile, so it is free for that."""
    st = app.server.status()
    return {"text": approvals.why(str(req["body"].get("id", "")), st.get("port") if st.get("state") == "ready" else 0, str(req["body"].get("ask") or ""))}


def undo_post(app, req):
    """The Undo link under a reply, and "Put back" after it."""
    chat_id = str(req["body"].get("chat", ""))
    if steer.busy(chat_id):
        raise ValueError("The model is still working in this chat. Stop it first, then undo.")
    return undo.switch(app.base, chat_id, str(req["body"].get("id", "")), req["body"].get("back") is not False)


def options_get(app, req):
    access = permissions.Access(app)
    return {"permissions": access.modes, "any_folder": access.any, "folders": [str(r) for r in access.listed],
            "coding_help": toolkit.mode(app.settings.load()),
            "check_edits": permissions.check_edits(app.settings.load())}


def options_post(app, req):
    body = req["body"]
    if isinstance(body.get("folders"), list):
        folders = [str(f).strip().strip('"') for f in body["folders"] if str(f).strip()]
        for folder in folders:
            if not Path(folder).is_absolute() or not Path(folder).is_dir():
                raise ValueError(f"Not a folder that exists (type the full path): {folder}")
        app.settings.update(folders=folders)
        appdb.open_db(app.base)
        for folder in folders:
            projects.open_folder(folder)
    if "any_folder" in body:
        app.settings.update(any_folder=body["any_folder"] is True)
    if body.get("coding_help") in toolkit.MODES:
        app.settings.update(coding_help=body["coding_help"])
    if "check_edits" in body:
        app.settings.update(check_edits=body["check_edits"] is True)
    if isinstance(body.get("permissions"), dict):
        app.settings.change(lambda now: {"permissions": permissions.modes({"permissions": dict(permissions.modes(now), **body["permissions"])})})
    return options_get(app, req)


ROUTES = {("GET", "/api/lastsent"): last_sent, ("GET", "/api/agent/options"): options_get, ("POST", "/api/agent/options"): options_post,
          ("POST", "/api/agent/approve"): approve, ("POST", "/api/agent/why"): why, ("POST", "/api/undo"): undo_post}
