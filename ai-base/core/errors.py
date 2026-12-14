"""A tool that fails twice gets its cause looked for, instead of being retried blindly."""
from __future__ import annotations

import re

from agent_memory import tasks

FIX_AT, STOP_AT = 2, 5          # second failure: find the cause. Three more tries after that: ask for help
_SEARCH = re.compile(r"^\s*(findstr|find|where)\b", re.IGNORECASE)      # "nothing found" is not a fault

PROMPT = ("[check] This is an automatic note from the app, NOT the user. The tool {name} has now failed twice. "
          "Find the CAUSE before retrying. Check the saved tool items, paths, environment variables and shell "
          "syntax; search the web. When it works, save it with the memory tool (type tool, tool {name}): what "
          "failed, why, and the form that works.")


class Watch:
    """One per reply."""

    def __init__(self, open_fix=None) -> None:
        self.open_fix, self.count, self.due = open_fix, {}, []

    def result(self, name: str, args: dict, ok: bool) -> bool:
        """Note one tool result. True = it keeps failing and it is time to stop."""
        if ok:
            self.count.pop(name, None)
            return False
        if name == "run_command" and _SEARCH.match(str(args.get("command", ""))):
            return False
        self.count[name] = self.count.get(name, 0) + 1
        if self.count[name] == FIX_AT:
            self.due.append(name)
        return self.count[name] >= STOP_AT

    def clear(self) -> None:
        self.count.clear()

    def messages(self) -> list:
        """What to tell the model now (after all the results of this turn)."""
        out = []
        for name in self.due:
            if self.open_fix:
                self.open_fix(name)
            out.append({"role": "user", "content": PROMPT.format(name=name)})
        self.due = []
        return out


def open_fix(job, name: str) -> None:
    """A "fix: <tool>" subtask under the current task. The job comes back to the task after it."""
    active = tasks.get_active(job.goal_id) if job.goal_id else None
    if active and not active["title"].startswith("fix: "):
        tasks.set_active(tasks.add_task(job.goal_id, f"fix: {name}", parent_id=active["id"], priority=1000))
