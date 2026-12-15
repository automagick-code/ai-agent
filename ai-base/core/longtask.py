"""LongTask — remembers goals, tasks and findings across API calls."""
import re
import sys
from pathlib import Path
_am = str(Path(__file__).resolve().parents[2])
if _am not in sys.path:
    sys.path.insert(0, _am)
del _am
from agent_memory import db, events, tasks
from . import longmemory, memo, projects, promptbuild, tasktree

_CARRY_ON = {"continue", "go", "go on", "keep going", "resume", "yes", "ok", "finish", "carry on"}
_LIST_WORDS = re.compile(r"\b(tasks?|plan|steps?|goal|then|roadmap)\b", re.IGNORECASE)


def short(title: str, limit: int = 200) -> str:
    """A goal is the user's whole first message; notes show only its start."""
    line = " ".join(str(title).split())
    return line if len(line) <= limit else line[:limit].rstrip() + "..."


class LongTask:
    request = ""                                  # the user's newest message
    ctx = None                                    # the model's context size, in tokens
    ask = None                                    # forced questions to the model (see closing.py)
    cut_at = 0.70
    project_id = None                             # None = not tied to a project (see projects.py)
    hint = ""                                     # what to ask the user when the project is unclear
    continuing = False                            # this reply picks up an open job
    on_new_goal = staticmethod(lambda goal_id: None)

    def __init__(self, db_path):
        self._file = Path(db_path)
        db.set_path(db_path)
        db.init_schema()
        self._goal_id = None
        self._goal_title = ""
        self.noted: set = set()       # results already asked about before a cut
        self.owner: dict = {}         # tool call id -> the task it was made for

    def resume(self, goal_id: int) -> None:
        """Continue a saved goal (after a restart or a chat switch)."""
        with db.conn() as c:
            row = c.execute("SELECT title FROM goals WHERE id=?", (goal_id,)).fetchone()
        if row:
            self._goal_id, self._goal_title = goal_id, row["title"]
            project = projects.of_goal(goal_id)
            self.project_id = project["id"] if project else None

    @property
    def goal_id(self):
        return self._goal_id

    def rows(self) -> list[dict]:
        """The task tree in reading order, each with its number ("2.1") and depth."""
        return tasktree.rows(self._goal_id) if self._goal_id is not None else []

    def state(self) -> dict:
        """Goal and tasks for the Chat panel."""
        if self._goal_id is None:
            return {"goal": "", "tasks": []}
        return {"goal": self._goal_title, "tasks": self.rows()}

    def checkpoint(self, name: str, args: dict, ok: bool, result: str = "") -> None:
        gone = ok and str(result).startswith("There is no file or folder ")
        longmemory.checkpoint(self, name, args, ok, "not there" if gone else "")
        if self._goal_id is None:
            return
        active = tasks.get_active(self._goal_id)
        what = str(args.get("path") or args.get("command") or args.get("query") or args.get("url") or "")[:100]
        summary = f"{name} {what}: " + ("not there" if gone else "ok" if ok else "FAILED " + " ".join(str(result).split())[:120])
        events.log_event("tool_result" if ok else "error", str(result), goal_id=self._goal_id,
                         task_id=active["id"] if active else None, summary=summary)

    @property
    def title(self):
        return self._goal_title

    @property
    def file(self):
        return self._file

    # ---------- high-level workflow --------------------------------

    def start(self, goal: str):
        pid = self.project_id or memo.open_db(self._file)
        self._goal_id = tasks.create_goal(pid, goal)
        self._goal_title = goal

    def plan(self, titles: list) -> str:
        # models send strings, objects like {"title": ...}, or one text with lines
        if isinstance(titles, str):
            titles = titles.splitlines()
        if isinstance(titles, dict):
            titles = [titles]
        titles = [str((t.get("title") or t.get("task") or t.get("name") or t.get("description") or next(iter(t.values()), ""))
                      if isinstance(t, dict) else t).strip() for t in titles]
        titles = [t for t in titles if t]
        if not titles:
            raise ValueError("Give make_tasks a list of short text titles.")
        if self.state()["tasks"]:
            # a list made for an earlier message makes way for the new job; otherwise keep it
            if not self.request or self.carry_on() or self.request == self.title:
                return "The task list already exists. Carry on with it:\n" + self.note()
            self.start(self.request)
            self.on_new_goal(self.goal_id)
        for i, t in enumerate(titles):
            tasks.add_task(self._goal_id, t, priority=len(titles) - i)
        with db.conn() as c:
            first_id = c.execute(
                "SELECT id FROM tasks WHERE goal_id=? ORDER BY priority DESC, id",
                (self._goal_id,),
            ).fetchone()["id"]
        tasks.set_active(first_id)
        return self.note()

    def finish(self, finding: str, also_done=None) -> str:
        """Close the current task, plus any others (by number) that are already done too."""
        active = tasks.get_active(self._goal_id)
        if not active:
            if self.state()["tasks"]:
                return self.note()          # already all done: say so instead of an error loop
            raise ValueError("There is no task in progress. Call make_tasks first.")
        finding = " ".join(str(finding).split())[:400]
        for task_id in [active["id"]] + tasktree.closable(self._goal_id, active["id"], also_done):
            tasktree.close(task_id, finding if task_id == active["id"] else "done in the same work")
            events.archive_task_events(task_id)       # its steps are over; the result stays on the task
        tasktree.advance(self._goal_id)
        return self.note()

    def split(self, steps: list) -> str:
        """Smaller steps (or a side problem) under the current task. It comes back to the task after."""
        active = tasks.get_active(self._goal_id) if self._goal_id is not None else None
        if not active:
            raise ValueError("There is no task in progress to split. Call make_tasks first.")
        titles = [str(t).strip() for t in (steps.splitlines() if isinstance(steps, str) else steps) if str(t).strip()]
        if not titles:
            raise ValueError("Give split_task a list of short text titles.")
        for i, title in enumerate(titles):
            tasks.add_task(self._goal_id, title, parent_id=active["id"], priority=len(titles) - i)
        tasktree.advance(self._goal_id)
        return self.note()

    def needs_goal(self) -> bool:
        """Return True if no goal exists or the current goal has tasks and all are done."""
        if self._goal_id is None:
            return True
        with db.conn() as c:
            rows = c.execute(
                "SELECT status FROM tasks WHERE goal_id=?",
                (self._goal_id,),
            ).fetchall()
        if not rows:
            return False  # goal exists but no tasks yet — need to plan
        return all(r["status"] == "done" for r in rows)

    def carry_on(self) -> bool:
        return self.request.strip().lower().rstrip(".!") in _CARRY_ON

    def wants_list(self) -> bool:
        """Is this message a job that needs a task list? A plain request is just done."""
        text = self.request
        return (not text or len(text) > 400 or bool(_LIST_WORDS.search(text))
                or len(re.findall(r"(?m)^\s*(?:\d+[.)]|[-*])\s", text)) >= 3)

    def unfinished(self) -> str:
        """A reminder for a model that stops while tasks are still open ("" if none are)."""
        left = [f'{t["num"]}. {t["title"]}' for t in self.rows() if t["status"] != "done"]
        if not left:
            return ""
        return ("[check] This is an automatic note from the app, NOT the user, who has asked for nothing new. "
                "The task list still shows these open: " + "; ".join(left) + ". If they are already done, do not redo "
                "or re-check them: call finish_task once, with their numbers in also_done. "
                "If you cannot finish or are waiting for the user, say why and stop.")

    # ---------- what the model is told -------------------------------

    def plan_text(self) -> str:
        """Goal and task list with marks."""
        lines = [f"Goal: {short(self._goal_title)}"]
        for t in self.rows():
            head = "  " * t["depth"] + t["num"] + ". "
            if t["status"] == "done":
                lines.append(f"{head}[DONE] {t['title']} -> {t['finding'][:160]}")
            else:
                lines.append(f"{head}{'[NOW]' if t['status'] == 'active' else '[TODO]'} {t['title']}")
        return "\n".join(lines)

    def note(self) -> str:
        """The answer to make_tasks and finish_task."""
        if self._goal_id is None:
            return "Goal: (none yet)"
        rows = self.state()["tasks"]
        if not rows:
            return self.plan_text() + ("\nmake_tasks first" if self.wants_list() else
                                       "\nno task list needed: just do it and answer.")
        if all(t["status"] == "done" for t in rows):
            return self.plan_text() + "\nAll tasks are done. Tell the user the result."
        return self.plan_text()

    def trim(self, messages: list) -> list:
        """A fresh, small prompt for the next model call (see promptbuild)."""
        return promptbuild.build(self, messages)
