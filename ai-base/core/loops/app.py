"""The loops inside the app: a chat message (reviewed.py) or a step of a longer job (piecework.py) runs FIND OUT > OUTPUT. The model does not see any of the way."""
from __future__ import annotations

from pathlib import Path

from .. import live
from ..deepweb.job import _own_file
from . import job, output


def can(plan, look_in) -> list[str]:
    """The places these loops can look in now, or [] when the step needs something else (the state of the PC, a device)."""
    places = job.sources(look_in)
    if "web" in places and "web_search" not in plan.tools:
        places.remove("web")
    if "files" in places and not (plan._proot() and Path(plan._proot()).is_dir()):
        places.remove("files")
    return places if plan.ask_loop else []


def run(plan, step_id: int, what: str, places: list[str], depth: str, give: str, rules=(), file: str = "") -> dict:
    goal = plan.lt.goal_id

    def write(path: str, text: str) -> str:
        full = str(plan._full_path(path) or Path(plan._proot() or plan.base) / path)
        args = {"path": full, "content": text}
        if plan.gate_of_tools and plan.gate_of_tools("write_file", args):
            raise ValueError("the permission settings want your yes for writing there")
        plan._run("write_file", args)
        return full

    return job.run(what, places, ask=plan.ask_loop, path=Path(plan.base) / "config" / "loops" / f"{goal}-{step_id}.json", give=output.OF.get(give, "answer"), depth=depth if depth in ("quick", "thorough") else "quick",
                   rules=rules, file=file, root=plan._proot(), base=plan.base, opt=plan.opt, allowed=lambda tool, args: not (plan.gate_of_tools and plan.gate_of_tools(tool, args)), write=write if plan._run else None,
                   stopped=live.stopped, say=live.say)


def step(plan, now: dict) -> tuple[bool, str]:
    """As one step of a longer job: what comes out stands in the plan for the next one."""
    fill = ((plan._dstate().get("pieces") or {}).get(str(now["id"])) or {}).get("fill") or {}
    look_in = [p for p in str(fill.get("look_in") or "the web").split("|") if p]
    places = can(plan, look_in)
    if not places:
        return False, "It can not look there now: " + ", ".join(look_in)
    got = run(plan, now["id"], fill.get("what") or plan.message, places, fill.get("depth") or "quick", fill.get("give") or "notes for the next step", plan._dstate().get("rules_of_user") or ())
    return got["state"] != "nothing", got["output"]["chat"]


def answer(plan, row: dict, rules=()) -> str:
    """A question that is nothing more than a question: the text for the user, straight from the loop."""
    from ..workplan import store
    plan._open()
    step_id = store.add(plan.lt.goal_id, "find", f"Find out: {row['what']}"[:390], by_app=True)
    rules = [*rules, *([f"The text: {row['text']}"] if row.get("text") else [])]
    got = run(plan, step_id, row["what"], can(plan, row.get("look_in")), row.get("depth"), row.get("give"), rules, row.get("file") or _own_file(plan.message))
    now = next(s for s in plan.steps() if s["id"] == step_id)
    store.close(now, got["output"]["chat"][:3000], "", "high" if got["state"] == "complete" else "unverified")
    return got["output"]["chat"]
