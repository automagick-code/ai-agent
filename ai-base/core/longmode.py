"""Long-mode wrappers that add make_tasks / finish_task to agent tools."""
from __future__ import annotations

import time
from pathlib import Path

from . import closing, context_budget, cutlog, errors, projects, promptbuild


def _spec(tool: str, description: str, required: str, **props: str) -> dict:
    return {
        "type": "function",
        "function": {
            "name": tool,
            "description": description,
            "parameters": {
                "type": "object",
                "required": required.split(),
                "properties": {k: {"type": v} for k, v in props.items()},
            },
        },
    }


MAKE_TASKS = _spec(
    "make_tasks",
    "Make a task list. Only for jobs with 3 or more separate steps, or when the user asks for tasks.",
    "tasks",
    tasks="array",
)
MAKE_TASKS["function"]["parameters"]["properties"]["tasks"]["items"] = {"type": "string"}
FINISH_TASK = _spec(
    "finish_task",
    "Complete the current task with a short finding or result.",
    "finding",
    finding="string",
)


FINISH_TASK["function"]["parameters"]["properties"].update(
    also_done={"type": "array", "items": {"type": "string"},
               "description": "Numbers of other tasks this work already completed, e.g. [\"2\", \"3\"]"},
    learned={"type": "string", "description": "Only what would help in a DIFFERENT job later (not what this job found), if anything"})
SPLIT_TASK = _spec(
    "split_task",
    "Break the current task into smaller steps, or add a side problem to solve first. You return to it after.",
    "steps",
    steps="array",
)
SPLIT_TASK["function"]["parameters"]["properties"]["steps"]["items"] = {"type": "string"}


USE_PROJECT = _spec(
    "use_project",
    "Switch this chat to a project (new name = new project). Only when the user clearly says so or confirms. "
    "job: an open job number to continue. folder: where the project's files are.",
    "name", name="string", job="integer", folder="string")


def wrap(task, specs: list, execute, fit) -> tuple:
    """Return (specs, execute, fit) that add make_tasks / finish_task."""
    # build new specs: old tools plus the two long-task tools
    specs = list(specs) + ([MAKE_TASKS] if task.wants_list() else []) + [SPLIT_TASK, FINISH_TASK, USE_PROJECT]

    def execute_wrapper(name: str, args: dict) -> str:
        if name == "make_tasks":
            task.since = 0
            titles: list[str] = args.get("tasks", [])
            if titles:
                return task.plan(titles)
            return "Please provide a non-empty list of tasks."
        if name == "use_project":
            job_id = str(args.get("job") or "")
            return projects.use(task, args.get("name", ""), int(job_id) if job_id.isdigit() else None,
                                args.get("folder", ""))
        if name in ("split_task", "finish_task"):
            task.since = 0
        if name == "split_task":
            return task.split(args.get("steps", []))
        if name == "finish_task":
            finding: str = args.get("finding", "")
            if finding:
                said = closing.review(task, args.get("also_done"), finding, args.get("learned") or "")
                note = task.finish(finding, args.get("also_done"))
                return f"{said}\n{note}" if said else note
            return "Please provide a short finding."
        try:
            result = execute(name, args)
        except Exception as exc:
            task.checkpoint(name, args, errors.harmless(name, args, str(exc)), str(exc))
            raise
        task.checkpoint(name, args, True, result)
        if name not in ("memory", "tool"):
            task.since = getattr(task, "since", 0) + 1
        return result

    def due(messages: list, specs_list: list) -> bool:
        return bool(task.ctx and context_budget.estimate(messages, specs_list) >= task.ctx * task.cut_at)

    def fit_wrapper(messages: list, specs_list: list) -> list:
        """Everything is sent until the cut point. Then one cut, kept in the history itself, so the start
        of the prompt stays the same (and cached) until the next cut."""
        if due(messages, specs_list):
            started, size = time.monotonic(), context_budget.estimate(messages, specs_list)
            notes, saved = closing.handover(task, messages, specs_list)      # what it needs to go on, in its own words
            if not notes:
                closing.before_cut(task, messages, specs_list)
            before = list(messages)
            shorter = promptbuild.drop_finished(task, messages)
            with_notes = getattr(fit, "with_notes", None)
            cut = with_notes(shorter, specs_list, notes) if notes and with_notes else fit(shorter, specs_list)
            if notes and not any(notes in str(m.get("content")) for m in cut):       # nothing was dropped, only shortened
                at = next((i for i, m in enumerate(cut) if m["role"] == "user"), -1) + 1
                cut = cut[:at] + [{"role": "user", "content": f"[Notes on the older part of this conversation]\n{notes}"}] + cut[at:]
            if getattr(task, "fresh_system", "") and cut and cut[0].get("role") == "system":
                cut = [dict(cut[0], content=task.fresh_system)] + cut[1:]   # memories as they are now
            if getattr(task, "fresh_specs", None):
                specs_list[:] = task.fresh_specs                # and the tools with what was learned since
            messages[:] = cut
            left = context_budget.estimate(cut, specs_list)
            task.last_cut = {"before": size, "after": left, "seconds": round(time.monotonic() - started), "notes": notes, "saved": saved}
            try:                                                 # for the Memory page: what was cut
                cutlog.record(Path(task.file).parent, getattr(task, "chat_id", ""), before, cut, size, left)
            except Exception:                                    # never stop the work for this
                pass
        return task.trim(messages)

    def stock(messages: list, specs_list: list) -> str:
        return closing.stock(task, messages, specs_list)

    every = int(closing.settings(task)("memory.stock"))
    stock.due = lambda messages, specs_list: bool(every and getattr(task, "since", 0) >= every and not due(messages, specs_list))
    fit_wrapper.stock = stock
    fit_wrapper.due, fit_wrapper.last = due, lambda: dict(getattr(task, "last_cut", {}))      # for the chat page (see agent_loop)
    return specs, execute_wrapper, fit_wrapper
