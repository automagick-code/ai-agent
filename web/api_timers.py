"""The clock's side of the app (core/timers.py): starts what is due in a chat of its own, and hands the page the list and the news."""
from __future__ import annotations

import contextlib
import re
import threading
import time
from pathlib import Path

from core import activity, appdb, approvals, ask_model, chatstore, downloads, flows, guard, job_form, job_results, job_runs, may_say, offers, offers_run, permissions, planner, projects, reach, timers, watches


def _row(e: dict, last: dict) -> dict:
    """One job for the page. "what" is the long text for the model, everything else is for him."""
    r = last.get(e["id"])
    out = {"id": e["id"], "what": e["what"], "name": job_form.name(e), "named": bool(e.get("name")), "about": e.get("about", ""), "do": e["do"], "says": timers.says(e), "next": e["next"], "on": e.get("on", True), "ran": e.get("ran", 0),
           "command": e.get("command", ""), "then": e.get("then", ""), "folder": e.get("folder", ""), "times": e.get("times") or [e.get("time") or "09:00"], "daily": job_form.daily(e), "fields": e.get("fields", []),
           "phone": job_form.phone(e), "shows": job_form.shows(e), "longest": job_form.longest(e), "chat": job_form.home(e), "asks_phone": job_form.phone(e) == "never" and job_form.asks_phone(e), "next_job": e.get("next_job"), "next_when": e.get("next_when", "always"), "place": e.get("place", ""), "remember": e.get("remember", True), "model": e.get("model", ""),
           "last": {k: r[k] for k in ("at", "found", "short", "bad", "sent")} if r else None, "tell": (watches.TELLS if e["do"] == "watch" else timers.TELLS).get(e.get("tell"), "")}
    return {**out, **({"url": e.get("url", ""), "seen": e.get("seen", [])[-60:], "missed": e.get("missed", 0), "limit": e.get("limit")} if e["do"] == "watch" else {})}


def models_here(app) -> list[dict]:
    """The models of this PC, for a choice: [{key, label}]."""
    return [{"key": q["key"], "label": f"{m['name']} \u00b7 {q['quant']}"} for m in app.get_scan()["models"] for q in m["quants"]]


def _view(app) -> dict:
    timers.homes(app.base)
    rows, last = timers.rows(app.base), job_results.last(app.base)
    from . import api_working
    now = {r["job"]: r for r in api_working.rows(app) if r.get("job")}
    there, chats = projects.listing(), projects._chats(app.base)
    of = {e["id"]: timers.project_of(e, there, chats) or {} for e in rows}
    return {"rows": [{**_row(e, last), **({"offers": offers.view(app.base, e["id"])} if e["do"] == "work" else {}), "project": of[e["id"]].get("name", ""), "project_id": of[e["id"]].get("id"), "now": now.get(str(e["id"]))} for e in rows], "twins": job_form.twins(rows), "phones": list(job_form.PHONE.items()), "shows": list(job_form.SHOWS.items()), "chats": [{"id": c["id"], "title": str(c.get("title") or "")[:80]} for c in chatstore.load(app.base) if isinstance(c, dict) and c.get("id") not in (None, "timers") and not c.get("job")],
            "watch": list(watches.TELLS.items()), "days": list(timers.DAYS), "workflows": planner.every_flow(app.base), "phone": reach.on(), "models": models_here(app)}


def _explain(app, number) -> None:
    """The loaded model gives it a name, a sentence and fields. What he wrote himself stays."""
    e = next((r for r in timers.rows(app.base) if str(r["id"]) == str(number)), None)
    if not e:
        raise ValueError("That job is not there any more.")
    st = app.server.status()
    if st.get("state") != "ready":
        raise ValueError("Load a model first: it reads the job and explains it.")
    flow = ""
    for path in ([Path(e["workflow"])] if e.get("workflow") else [Path(e["folder"]) / m for m in re.findall(r"workflows[\\/][\w .-]+?\.md", e["what"])] if e.get("folder") else []):
        with contextlib.suppress(OSError):
            flow += path.read_text(encoding="utf-8", errors="replace")[:9000]
    got = job_form.explain(ask_model.asker(st["port"]), e, flow)
    timers.edit(app.base, e["id"], {**({} if e.get("name") else {"name": got["name"]}), "about": got["about"], **({} if e.get("fields") else {"fields": got["fields"]})})


def get(app, req):
    appdb.open_db(app.base)
    return _view(app)


def _homes(app) -> dict[str, str]:
    """job -> the chat its results stand in."""
    return {str(e["id"]): job_form.home(e) for e in timers.rows(app.base) if e["do"] == "work"}


def of_chat(app, req):
    """The jobs that belong to this chat, for the button over the message box (static/js/job_run.js): its own job, one set up in it, or one of the same project."""
    chat = str((req.get("query") or {}).get("chat") or "")
    jobs = [e for e in timers.rows(app.base) if e["do"] == "work"] if chat else []
    if not jobs:
        return {"jobs": []}
    appdb.open_db(app.base)
    found = projects.get(projects.OfChat(app.base, chat, None).id)
    root = Path(found["root_path"]) if found and found.get("root_path") else None
    own = [e for e in jobs if job_form.home(e) == chat or f"job-{e['id']}" == chat]
    mine = own or [e for e in jobs if e.get("chat") == chat or root and e.get("folder") and Path(e["folder"]) == root]
    return {"jobs": [{"id": e["id"], "name": job_form.name(e), "says": timers.says(e), "next": e["next"], "on": e.get("on", True)} for e in mine[:6]]}


def post(app, req):
    """{add: {what, do, date, time, in_minutes, every, number, weekdays}}, {remove: id}, {switch: {id, on}}, {edit: {id, ...}}, {join: [ids]}, {again: {id, name}}, {explain: id} or {now: id}."""
    b = req["body"]
    if b.get("daily") is True:                        # the job flow that took the place of the page "What it did"
        timers.add(app.base, {"what": f"Do the job flow \"{flows.ready_made(app.base)}\".", "do": "work", "weekdays": list(timers.DAYS), "time": "21:00"})
    elif isinstance(b.get("add"), dict):
        appdb.open_db(app.base)
        flow = next((f for f in planner.every_flow(app.base) if f["path"] == b["add"].get("workflow")), None)
        if b["add"].get("workflow") and not flow:
            raise ValueError("That workflow is not there any more.")
        mine = projects.get(b["add"]["project"]) if type(b["add"].get("project")) is int else None      # made in a project: it works in its folder and stands there
        timers.add(app.base, {k: v for k, v in b["add"].items() if k != "project"}, folder=(mine or {}).get("root_path") or (flow["folder"] if flow else ""))
    elif "remove" in b:
        timers.remove(app.base, b["remove"])
    elif isinstance(b.get("switch"), dict):
        timers.change(app.base, b["switch"].get("id"), on=b["switch"].get("on") is True)
    elif isinstance(b.get("edit"), dict):             # {id, name, about, what, times, fields, phone_when, next_job, next_when}
        appdb.open_db(app.base)
        if b["edit"].get("model") and not app.find_quant(str(b["edit"]["model"])):
            raise ValueError("That model is not on this PC.")
        timers.edit(app.base, b["edit"].get("id"), b["edit"])
    elif isinstance(b.get("join"), list):
        timers.join(app.base, b["join"])
    elif isinstance(b.get("again"), dict):            # {id, name}: the same job for something else
        timers.again(app.base, b["again"].get("id"), str(b["again"].get("name") or ""))
    elif isinstance(b.get("forget"), dict):           # {id, place: an address, "" = all it remembers}
        offers.forget(app.base, b["forget"].get("id"), str(b["forget"].get("place") or ""))
    elif "explain" in b:
        _explain(app, b["explain"])
    elif "now" in b:
        timers.run_now(app.base, b["now"])
    return _view(app)


def results(app, req):
    """What the jobs found (core/job_results.py). job: only of one; found=1: only where something was found; count=1: how many are new."""
    q = req.get("query") or {}
    if q.get("count"):
        return {"fresh": job_results.fresh(app.base), "jobs": job_results.waiting(app.base), "homes": _homes(app)}
    job = int(q["job"]) if str(q.get("job") or "").isdigit() else None
    rows = job_results.listing(app.base, job, q.get("found") == "1")
    every = job_results.listing(app.base)
    return {"rows": rows[:100], "more": max(0, len(rows) - 100), "jobs": list({r["job"]: r["name"] for r in reversed(every)}.items())}


def results_post(app, req):
    """{seen: true or [ids]} or {forget: [ids]}."""
    b = req["body"]
    if b.get("seen") is True:
        job_results.seen(app.base)
    elif isinstance(b.get("seen"), list):
        job_results.seen(app.base, {x for x in b["seen"] if isinstance(x, int)})
    elif isinstance(b.get("forget"), list):
        job_results.forget(app.base, [int(x) for x in b["forget"]])
    return {"fresh": job_results.fresh(app.base), "jobs": job_results.waiting(app.base), "homes": _homes(app)}


def news(app, req):
    """had = what the page has put into its chats."""
    from . import api_waits
    api_waits._seen[0] = time.time()
    had = req["body"].get("had")
    return {"news": timers.news(app.base, [n for n in had if isinstance(n, int)] if isinstance(had, list) else (), req["body"].get("chats") if isinstance(req["body"].get("chats"), list) else None)}


def _work(app):
    def work(chat: str, message: str, before=()) -> str:
        from . import api_agent
        if app.server.status().get("state") in ("loading", "starting"):      # the job before had another model, and the usual one is coming back
            _ready(app)(most=900)
        port = app.server.status().get("port")
        if not port:
            raise ValueError("no model is loaded")
        text, held = "", []
        job_runs.begin(chat)
        e, began = timers.of(app.base, chat), time.monotonic()
        most, runs, asked = 60 * job_form.longest(e) if e else 0, None, 0
        guard.away(chat)                              # nobody is there: the security bot says yes to nothing
        try:
            message += offers_run.begin(permissions.Access(app, chat), e, lambda ev: job_runs.event(chat, ev))
            runs = api_agent.run(app, port, [*before, {"role": "user", "content": message + may_say.timed(permissions.Access(app, chat))}], None, chat)
            for ev in runs:
                job_runs.event(chat, ev)
                if most and not asked and time.monotonic() - began > most:
                    raise ValueError(f"It was stopped after {most // 60} minutes. That is the longest time of a run; you can change it at the job.")
                if ev.get("type") == "got":
                    timers.toast(*downloads.in_words(ev))
                if asked and ev.get("type") != "ping":    # he has answered, or the time was over: that time does not count
                    job_runs.asks(chat, None)
                    began, asked = began + time.monotonic() - asked, 0
                if ev.get("type") == "approve" and job_runs.there(chat):
                    job_runs.asks(chat, ev)
                    asked = time.monotonic()
                elif ev.get("type") == "approve":         # nobody is there: no yes, no deed
                    held.append(str(ev.get("summary") or ev.get("title") or "something")[:200])
                    approvals.answer(str(ev.get("id")), False, alone=True)
                elif ev.get("type") == "tool":
                    text = ""
                    if (said := str(ev.get("result") or "")).startswith(f"NOT RUN: {activity.ALONE}: "):
                        held.append(said.removeprefix(f"NOT RUN: {activity.ALONE}: ").split(". Do not wait")[0][:200])
                elif ev.get("type") == "content":
                    text += ev.get("text", "")
                elif ev.get("type") == "error":
                    raise ValueError(ev.get("message") or "the model stopped")
        finally:
            getattr(runs, "close", lambda: None)()      # a run that is stopped ends here, and closes its tab
            guard.away(chat, False)
            job_runs.end(app.base, chat, [e.get("folder"), e.get("place")])
        return (text.strip() or "It ended without a result.") + ("\n\nThis needed your yes, so it was not done: " + "; ".join(dict.fromkeys(held)) if held else "")
    return work


def _ready(app):
    def ready(say=lambda why: None, most: float = 7200) -> None:
        from . import api_bench, api_control
        if getattr(app, "resting", False):            # the window is closed and the model was unloaded for it
            api_control.wake(app)
        end = time.monotonic() + most
        while time.monotonic() < end:
            state = app.server.status().get("state")
            if state == "ready" and not api_bench._state["running"]:
                return
            say("waits for the end of the model test" if state == "ready" else "waits for the model, it is loading" if state in ("loading", "starting") else "waits: no model is loaded")
            time.sleep(5)
        raise ValueError("no model was loaded and free for two hours.")
    return ready


def start(app) -> None:
    threading.Thread(target=timers.loop, args=(app, _work(app), _ready(app)), daemon=True).start()


ROUTES = {("GET", "/api/timers"): get, ("GET", "/api/timers/of"): of_chat, ("POST", "/api/timers"): post, ("POST", "/api/timers/news"): news, ("GET", "/api/results"): results, ("POST", "/api/results"): results_post}
