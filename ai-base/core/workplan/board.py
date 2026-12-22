"""The note at the end of the prompt: where are we, what is there, what is the next move. Short, and new at every step."""
from __future__ import annotations

from .. import today
from . import kinds, planner, store

APP = "[app note]"
ABOUT = """How work goes here (the app runs the job; the note at the very end of the messages says where you are and what comes next)
1. The app keeps the plan: the steps, which one is NOW, and the next move. Work only on the NOW step.
2. Every tool call has goal: what you expect to find or do with that one call, in one sentence.
3. Short tool answers (a folder list, a small file, "no matches") are kept whole by the app. After a LONG answer your next answer must be report: for that call, found yes, partly or no, the lines that show it, and the exact fact (names, paths, numbers). The app checks it against the answer and keeps only that, so keep everything you will need later (the exact lines of a bug, a path, a command). The note says when a report is due.
4. Commands and file changes are kept by the app itself: what ran and what it printed, what a file was before and what it is now.
5. found no or partly: what there is is kept, then you must change_plan (how you will get the rest) before any other tool.
6. Files are changed only in a change step, and only after something was found that the change rests on. Once the problem is found and reported, you may send the fix right away: the app closes the open find / understand steps with what was kept.
7. The app ticks check and change steps itself when a real run after your last change works. If that run fails: fix it, undo the change (undo op back), or find out why, then run again.
8. When what is kept answers the NOW step: report with answered true, or step_done. Then the next step is NOW.
9. Asking for the same thing twice with nothing changed in between gives the earlier answer again: you never need to repeat a call.
10. A refused call says why and what to do instead. Do that; do not try it another way.
11. Messages starting [app note] or [check] are from the app, not from the user."""
MARK = {"NOW": "NOW ", "done": "done", "open": "    ", "dropped": "drop", "stuck": "stuck"}


def _short(text: str, most: int = 200) -> str:
    line = " ".join(str(text).split())
    return line if len(line) <= most else line[:most].rstrip() + "..."


def ended(s: dict) -> str:
    """How a closed step ended: done, drop, or stuck (12-21: a step the model could not do stood there as done)."""
    return "drop" if s["sure"] == "dropped" else "stuck" if str(s.get("answer") or "").startswith("STUCK:") else "done"


def plan(steps: list[dict], now: dict | None) -> str:
    out = []
    for s in steps:
        mark = {"drop": "dropped"}.get(ended(s), ended(s)) if s["done"] else "NOW" if now and s["id"] == now["id"] else "open"
        tail = " (NOT VERIFIED)" if s["done"] and s["sure"] == "unverified" else ""
        out.append(f"{s['n']}. [{MARK[mark]}] {s['kind']}: {_short(s['title'], 260)}{tail}")
    return "\n".join(out)


def step_line(s: dict) -> str:
    return f"step {s['n']} ({s['kind']}): {s['title']}"


SHORT = 400


def result(s: dict, short: bool = False) -> str:
    """What stays of a finished step. It takes the place of the raw material, and does not change any more.
    short: the prompt got too full, so older results are cut down (never dropped); look_again with step shows the whole."""
    if s["sure"] == "dropped":
        return ""
    if short and len(s["answer"]) > SHORT:
        return (f"{APP} Result of step {s['n']} ({s['kind']}: {_short(s['title'], 200)}), shortened to save space.\n{s['answer'][:SHORT].rstrip()} ..."
                f"\n[look_again with step {s['n']} shows the whole result and its proof.]")
    if short:
        return f"{APP} Result of step {s['n']} ({s['kind']}: {_short(s['title'], 200)}).\n{s['answer']}"
    how = {"high": "", "medium": "", "unverified": " NOT VERIFIED: nothing proves this."}.get(s["sure"], "")
    proof = f"\nProof (copied by the app):\n{s['proof']}" if s["proof"] else ""
    return f"{APP} Result of step {s['n']} ({s['kind']}: {_short(s['title'], 300)}).{how}\n{s['answer']}{proof}"


def _limits(job: str) -> str:
    """What is easily forgotten on the way."""
    hands, wanted = planner.hands_off(job), planner.target(job)
    return ((f"\nThe result goes in: {wanted}" if wanted else "")
            + (f"\nThe user said: {'no code may be changed' if hands == 'code' else 'nothing may be changed'}" + (" (that file is allowed)." if wanted else ".") if hands else ""))


FINISH = {
    "find": "step_done with the answer to this step (exact names, paths, lines), resting on what is kept in this job. Or report with answered true.",
    "understand": "step_done with how it works or what causes it (file, line, what is wrong), resting on what is kept in this job. Or report with answered true.",
    "web": "a web_search or web_fetch for it, reported with found yes, then step_done (or report with answered true).",
    "change": "your edits for it, then a test run (run_command) after the last edit that works. The app ticks it then.",
    "write": "the file written with write_file or edit_file, then step_done.",
    "check": "a test run (run_command) that works, made after your last change. The app ticks it then.",
    "decide": "step_done with your conclusion and reasons, resting on the step results above.",
    "ask": "ask the user in one or two sentences, then stop and wait.",
}


def finish(step: dict, changed: bool = True) -> str:
    """What closes this step: the same words in the note, in every refusal and when a step is reworded."""
    if step["kind"] == "check" and not changed:
        return "a test run (run_command). Nothing was changed yet, so failing tests are a fine result here: the app keeps what failed and ticks the step."
    return FINISH.get(step["kind"], "step_done.")


def next_move(now: dict, calls: list[dict], tools: set[str]) -> str:
    """The one next move."""
    fit = [t for t in kinds.KINDS[now["kind"]][1] if t in tools]
    if now["kind"] == "ask":
        return "Ask the user now, in one or two short sentences, and stop there."
    if now["kind"] == "decide":
        return "Call step_done now. answer: your conclusion and the reasons. proof: the numbers of the steps it rests on."
    if not calls and now["kind"] in ("find", "understand"):
        return "If what is already kept above answers it: step_done with the answer. Otherwise " + (f"call {fit[0]}." if fit else "look for it.")
    if not calls:
        return f"Call {fit[0]}." + (f" Also good here: {', '.join(fit[1:])}." if fit[1:] else "") if fit else "Do it, then call step_done."
    if not kinds.enough(now["kind"], calls):
        said, first = kinds.missing(now["kind"], calls, tools)
        return f"Not enough yet: {said}." + (f" Use {first}." if first else "")
    if now["kind"] == "change":
        return "Make the rest of the change, then run the check (run_command). The app keeps what changed and ticks the step when the run after it works."
    if now["kind"] == "write":
        return "Is all of it written? Then call step_done. Otherwise go on."
    if now["kind"] == "check":
        return "Run it (run_command). The app keeps what it printed and ticks the step."
    if len(calls) >= 6:
        return "You have looked a lot already. If what is kept answers the NOW step: step_done. Unless one exact thing is still missing."
    return "If what is kept answers the NOW step: step_done. If one exact thing is missing, look for that."


def note(job: str, steps: list[dict], now: dict | None, calls: list[dict], tools: set[str], extra: list[str], mine: bool = True, nxt: str = "", allowed: str = "",
         changed: bool = True) -> str:
    parts = [f"{APP} (From the app. The user did not type this.) {today.say()}"]
    if steps and mine:
        parts.append(f"JOB: {_short(job, 600)}" + _limits(job))
        parts.append("PLAN\n" + plan(steps, now))
        if now:
            lines = [f"WHERE YOU ARE: step {now['n']} of {len(steps)} ({now['kind']}): {_short(now['title'], 260)}",
                     "TO FINISH IT: " + finish(now, changed), "HOW: " + kinds.KINDS[now["kind"]][2]]
            if any(s["done"] for s in steps):
                lines.append("The results of the finished steps stand above, in order: that is what was found, tried and changed so far.")
            shown = [c for c in calls if c["tool"] not in ("report", "change_plan", "look_again", "step_done")]
            lines.append("DONE IN THIS STEP: " + ("nothing yet." if not shown else ""))
            if calls:
                lines += [f"- call {c['number']} {c['tool']} {_short(c['what'], 90)}: {'ok' if c['ok'] else 'FAILED'}"
                          + (f" (for: {_short(c['goal'], 90)})" if c["goal"] else "")
                          + (f" -> kept: {_short(c['kept'], 180)}" if c.get("kept") else f" -> {_short(c['gist'], 180)}" if c["gist"] and (c["folded"] or not c["ok"]) else "")
                          for c in calls[-8:] if c["tool"] not in ("report", "change_plan", "look_again", "step_done")]
            if allowed:
                lines.append("ALLOWED NOW: " + allowed)
            lines.append("NEXT: " + (nxt or next_move(now, calls, tools)))
            parts.append("\n".join(lines))
        else:
            weak = [str(s["n"]) for s in steps if s["sure"] == "unverified"]
            parts.append("All steps are done. NEXT: tell the user the result, short and complete, from the step results above. No more tools."
                         + (f" Say plainly that step {', '.join(weak)} could not be verified." if weak else ""))
    else:
        parts.append("There is no plan, and for this message none is needed. Answer it. If you need a tool, just use it.")
    return "\n\n".join(parts + [x for x in extra if x])


__all__ = ["ABOUT", "APP", "note", "plan", "result", "step_line", "store"]
