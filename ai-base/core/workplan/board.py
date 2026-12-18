"""The note at the end of the prompt: where are we, what is there, what is the next move. Short, and new at every step."""
from __future__ import annotations

from .. import today
from . import kinds, planner, store

APP = "[app note]"
ABOUT = """How work goes here
- The app keeps the plan. The note at the very end of the messages shows it: the steps, which one is NOW, and the next move. Follow it.
- Every tool call has goal: what you want from this one call, in one sentence.
- When you can answer the NOW step, call step_done. answer: what you found or did, complete, with exact names, numbers and paths, because the raw material is removed afterwards and only your answer and the proof stay. proof: the call and the lines that show it, such as "call 12: 38, 60-62". The app copies those lines itself.
- Nothing found is an answer too: say where you looked.
- A step closes only if something was really looked up or done for it. Do not write down what you did not see.
- Several calls that do not depend on each other can go in one message.
- Something is missing or too much in the plan: change_plan. You need an older tool answer again: look_again with its call number.
- You do not have to remember, save or tick off anything else. The app does that.
- Messages starting [app note] or [check] are from the app, not from the user."""
MARK = {"NOW": "NOW ", "done": "done", "open": "    "}


def _short(text: str, most: int = 200) -> str:
    line = " ".join(str(text).split())
    return line if len(line) <= most else line[:most].rstrip() + "..."


def plan(steps: list[dict], now: dict | None) -> str:
    out = []
    for s in steps:
        mark = "done" if s["done"] else "NOW" if now and s["id"] == now["id"] else "open"
        tail = ""
        if s["done"]:
            tail = " (dropped)" if s["sure"] == "dropped" else " (NOT VERIFIED)" if s["sure"] == "unverified" else ""
        out.append(f"{s['n']}. [{MARK[mark]}] {s['kind']}: {_short(s['title'], 260)}{tail}")
    return "\n".join(out)


def step_line(s: dict) -> str:
    return f"step {s['n']} ({s['kind']}): {s['title']}"


def result(s: dict) -> str:
    """What stays of a finished step. It takes the place of the raw material, and does not change any more."""
    if s["sure"] == "dropped":
        return ""
    how = {"high": "", "medium": "", "unverified": " NOT VERIFIED: nothing proves this."}.get(s["sure"], "")
    proof = f"\nProof (copied by the app):\n{s['proof']}" if s["proof"] else ""
    return f"{APP} Result of step {s['n']} ({s['kind']}: {_short(s['title'], 300)}).{how}\n{s['answer']}{proof}"


def _limits(job: str) -> str:
    """What is easily forgotten on the way."""
    hands, wanted = planner.hands_off(job), planner.target(job)
    return ((f"\nThe result goes in: {wanted}" if wanted else "")
            + (f"\nThe user said: {'no code may be changed' if hands == 'code' else 'nothing may be changed'}" + (" (that file is allowed)." if wanted else ".") if hands else ""))


def _next(now: dict, calls: list[dict], tools: set[str]) -> str:
    """The one next move."""
    fit = [t for t in kinds.KINDS[now["kind"]][1] if t in tools]
    if now["kind"] == "ask":
        return "Ask the user now, in one or two short sentences, and stop there."
    if now["kind"] == "decide":
        return "Call step_done now. answer: your conclusion and the reasons. proof: the numbers of the steps it rests on."
    if not calls:
        return f"Call {fit[0]}." + (f" Also good here: {', '.join(fit[1:])}." if fit[1:] else "") if fit else "Do it, then call step_done."
    if not kinds.enough(now["kind"], calls):
        said, first = kinds.missing(now["kind"], calls, tools)
        return f"Not enough yet: {said}." + (f" Use {first}." if first else "")
    if now["kind"] in ("change", "write"):
        return "Is all of it done? Then call step_done. Otherwise go on."
    if len(calls) >= 6:
        return "You have looked a lot already. Call step_done with what you know now, unless one exact thing is still missing."
    return "Can you answer the NOW step from this? Then call step_done. If one exact thing is missing, look for that."


def note(job: str, steps: list[dict], now: dict | None, calls: list[dict], tools: set[str], extra: list[str], mine: bool = True) -> str:
    parts = [f"{APP} (From the app. The user did not type this.) {today.say()}"]
    if steps and mine:
        parts.append(f"JOB: {_short(job, 600)}" + _limits(job))
        parts.append("PLAN\n" + plan(steps, now))
        if now:
            lines = [f"NOW: {step_line(now)}", "How: " + kinds.KINDS[now["kind"]][2]]
            if calls:
                lines.append("Done in this step so far:")
                lines += [f"- call {c['number']} {c['tool']} {_short(c['what'], 90)}: {'ok' if c['ok'] else 'FAILED'}"
                          + (f" (for: {_short(c['goal'], 90)})" if c["goal"] else "") + (f" -> {_short(c['gist'], 180)}" if c["gist"] and (c["folded"] or not c["ok"]) else "") for c in calls[-8:]]
            lines.append("NEXT: " + _next(now, calls, tools))
            parts.append("\n".join(lines))
        else:
            weak = [str(s["n"]) for s in steps if s["sure"] == "unverified"]
            parts.append("All steps are done. NEXT: tell the user the result, short and complete, from the step results above. No more tools."
                         + (f" Say plainly that step {', '.join(weak)} could not be verified." if weak else ""))
    else:
        parts.append("There is no plan, and for this message none is needed. Answer it. If you need a tool, just use it.")
    return "\n\n".join(parts + [x for x in extra if x])


__all__ = ["ABOUT", "APP", "note", "plan", "result", "step_line", "store"]
