"""THE ARCHITECT: an outside model is asked how it would do a new, big job. The local planner then makes the plan itself, with that advice beside his words, so the plan has the app's own form and nobody outside steers the work.
Asked once, before the work begins, and only for a wish the planner would plan anyway. Not switched on, a no of his or no answer = the plan is made as always."""
from __future__ import annotations

import os
import re

from . import approvals, learn_program, live, outside, outside_chain, outside_clean, outside_text, plan_text, planner, project_also, project_jobs, projects, role_cards

ASK = """You are the architect: you think up the way for a job, a smaller local AI agent does all the work on the user's PC. You only advise.
It can read and write files, run commands and Python, search and read the web, and has a clock for timers. It does one step at a time and sees only that step. The PC runs {pc}. You cannot see it.
WHAT THE USER ASKS FOR, in his own words:
{job}

REPLY RULES: Plain text. First in one or two sentences the way you would take, and why. Then numbered steps, 3 to 15, each one thing to do, understood alone, with "DONE WHEN:" and what one can see then. Name real programs and exact commands where you know them.
At the end what most likely goes wrong. Nothing he did not ask for. Say what you are not sure of."""
BESIDE = """{job}

---
ADVICE FOR YOUR PLAN. {outside}
{advice}
Make your own plan now, in your form, for what the user asked for above the line. Take what is good, leave out what does not fit or what he did not ask for."""


by_way: dict[str, str] = {}                            # chat -> the architect's name, when it is a contact with instructions


def first(chat: str) -> str:
    """Goes under his message once: the architect is asked before anything else."""
    name = by_way.pop(chat, "")
    return (f"\n\n(The app: before you begin, ask the contact \"{name}\" with the tool ask_contact how it would do this whole job. Give it his words and what is known, and ask for numbered steps with what one can see when each is done. "
            "Then change the plan where its way is better, and work.)") if name else ""


def _wanted(app, access, chat: str, job: str, ready: str) -> bool:
    if not outside.line(app.base, "architect") or not planner.on(access) or project_jobs.has_job(app.base, chat) or learn_program.asked(job):
        return False
    return _steps(ready, job) > 1 if ready else planner.wanted(job)


def _steps(text: str, job: str) -> int:
    return sum(len(g["cards"]) for g in plan_text.plan(text, job)["goals"])


def text(base, job: str) -> str:
    """Exactly what goes out."""
    return outside_clean.secrets(base, ASK.format(pc="Windows" if os.name == "nt" else "Linux", job=job[:8000]))


def advise(app, port: int, access, chat: str, job: str, ready: str, place: str):
    """Generator, before the work begins. ready: the plan's text so far, "" = it is made later. Returns the plan's text."""
    if not _wanted(app, access, chat, job, ready):
        return ready
    of = [projects._chats(app.base).get(chat), *project_also.of(app.base, chat)]
    now = outside.flags(app.base, of)
    if not now["on"]:
        return ready
    rows = outside.line(app.base, "architect")
    if rows[0]["service"]["kind"] == "way":           # the local model has to ask it, so that is the first thing it does
        by_way[chat] = rows[0]["contact"]["name"]
        return ready
    out = outside_text.begin(rows, text(app.base, job))
    if not now["auto"]:
        yes = yield from approvals.wait({"summary": f"Ask {outside_chain.names(rows)} how to plan this? This text then LEAVES YOUR PC:", "detail": out, "wait": 300, "tall": True})
        if yes is not True or not outside.flags(app.base, of)["on"]:
            return ready
        still = outside.line(app.base, "architect")
        rows = [r for r in rows if r in still]
    try:
        got = yield from live.call("Asking the outside architect", outside_chain.ask, app.base, "architect", rows, out)
    except outside_chain.Nobody as exc:
        yield {"type": "tool", "name": "outside architect", "detail": "nobody answered, the plan is made here", "ok": False, "result": str(exc)[:1500]}
        return ready
    answer = outside_clean.back(got["text"])
    yield {"type": "tool", "name": "outside architect", "detail": got["said"], "ok": True, "result": answer}
    known = planner.Planner(port, place, shared=planner.shared(app.base, access.trial), told=role_cards.told(app.base, "planning", projects._chats(app.base).get(chat))).known
    beside = BESIDE.format(job=job, outside=outside_text.OUTSIDE.format(who=f"{got['service']}, {got['model']}"), advice=outside_text.advice(answer))
    try:
        made = yield from live.call("Making a plan with that advice", planner.ask, port, plan_text.system(known), beside)
    except (OSError, ValueError):
        return ready
    plan = re.sub(re.escape(str(place)) + r"[\\/]", "", made["text"], flags=re.I)
    return plan if _steps(plan, job) > 1 else ready
