"""Long-mode wrappers that add make_tasks / finish_task to agent tools."""
from __future__ import annotations

from pathlib import Path

from . import closing, context_budget, cutlog, memo, projects, promptbuild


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
    learned={"type": "string", "description": "A lesson or project fact worth keeping for future jobs, if any"})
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
MAP_PROJECT = _spec("map_project", "Make a map of the project folder's code files and functions.", "")


def wrap(task, specs: list, execute, fit) -> tuple:
    """Return (specs, execute, fit) that add make_tasks / finish_task."""
    # build new specs: old tools plus the two long-task tools
    specs = list(specs) + ([MAKE_TASKS] if task.wants_list() else []) + [SPLIT_TASK, FINISH_TASK, USE_PROJECT, MAP_PROJECT]

    def execute_wrapper(name: str, args: dict) -> str:
        if name == "make_tasks":
            titles: list[str] = args.get("tasks", [])
            if titles:
                return task.plan(titles)
            return "Please provide a non-empty list of tasks."
        if name == "use_project":
            job_id = str(args.get("job") or "")
            return projects.use(task, args.get("name", ""), int(job_id) if job_id.isdigit() else None,
                                args.get("folder", ""))
        if name == "split_task":
            return task.split(args.get("steps", []))
        if name == "finish_task":
            finding: str = args.get("finding", "")
            if finding:
                if args.get("learned"):
                    memo.add(task.file, "lesson", " ".join(str(args["learned"]).split())[:300], task.project_id)
                said = closing.review(task, args.get("also_done"), finding)
                note = task.finish(finding, args.get("also_done"))
                return f"{said}\n{note}" if said else note
            return "Please provide a short finding."
        try:
            result = execute(name, args)
        except Exception as exc:
            task.checkpoint(name, args, False, str(exc))
            raise
        task.checkpoint(name, args, True, result)
        return result

    def fit_wrapper(messages: list, specs_list: list) -> list:
        """Everything is sent until the cut point. Then one cut, kept in the history itself, so the start
        of the prompt stays the same (and cached) until the next cut."""
        if task.ctx and context_budget.estimate(messages, specs_list) >= task.ctx * task.cut_at:
            closing.before_cut(task, messages, specs_list)      # notes on what is about to leave
            before = list(messages)
            cut = fit(promptbuild.drop_finished(task, messages), specs_list)
            if getattr(task, "fresh_system", "") and cut and cut[0].get("role") == "system":
                cut = [dict(cut[0], content=task.fresh_system)] + cut[1:]   # memories as they are now
            messages[:] = cut
            try:                                                 # for the Memory page: what was cut
                cutlog.record(Path(task.file).parent, getattr(task, "chat_id", ""), before, cut,
                              context_budget.estimate(before, specs_list), context_budget.estimate(cut, specs_list))
            except Exception:                                    # never stop the work for this
                pass
        return task.trim(messages)

    return specs, execute_wrapper, fit_wrapper
