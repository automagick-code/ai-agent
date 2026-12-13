"""LongTask — remembers goals, tasks and findings across API calls."""
import sys
from pathlib import Path
_am = str(Path(__file__).resolve().parents[2])
if _am not in sys.path:
    sys.path.insert(0, _am)
del _am
from agent_memory import context, continuation, db, tasks
from . import memo
from . import longmemory

_NOTE_MARKER = "__NOTE__"


class LongTask:
    def __init__(self, db_path):
        self._file = Path(db_path)
        db.set_path(db_path)
        db.init_schema()
        self._goal_id = None
        self._goal_title = ""

    def resume(self, goal_id: int) -> None:
        """Continue a saved goal (after a restart or a chat switch)."""
        with db.conn() as c:
            row = c.execute("SELECT title FROM goals WHERE id=?", (goal_id,)).fetchone()
        if row:
            self._goal_id, self._goal_title = goal_id, row["title"]

    @property
    def goal_id(self):
        return self._goal_id

    def state(self) -> dict:
        """Goal and tasks for the Chat panel."""
        if self._goal_id is None:
            return {"goal": "", "tasks": []}
        with db.conn() as c:
            rows = c.execute("SELECT title, status, result_summary FROM tasks WHERE goal_id=? "
                             "ORDER BY priority DESC, id", (self._goal_id,)).fetchall()
        return {"goal": self._goal_title, "tasks": [
            {"title": r["title"], "status": r["status"], "finding": r["result_summary"] or ""} for r in rows]}

    def checkpoint(self, name: str, args: dict, ok: bool) -> None:
        longmemory.checkpoint(self, name, args, ok)

    @property
    def title(self):
        return self._goal_title

    @property
    def file(self):
        return self._file

    # ---------- high-level workflow --------------------------------

    def start(self, goal: str):
        pid = tasks.create_project("default")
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
            raise ValueError("The task list already exists. Work on the [NOW] task, then call finish_task.")
        for i, t in enumerate(titles):
            tasks.add_task(self._goal_id, t, priority=len(titles) - i)
        with db.conn() as c:
            first_id = c.execute(
                "SELECT id FROM tasks WHERE goal_id=? ORDER BY priority DESC, id",
                (self._goal_id,),
            ).fetchone()["id"]
        tasks.set_active(first_id)
        return self.note()

    def finish(self, finding: str) -> str:
        active = tasks.get_active(self._goal_id)
        if not active:
            raise ValueError("There is no task in progress. Call make_tasks first.")
        finding = " ".join(str(finding).split())[:400]
        tasks.complete_and_advance(active["id"], finding)
        memo.add(self._file, "project_fact", f"{active['title']}: {finding}")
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

    # ---------- note -----------------------------------------------

    def note(self) -> str:
        if self._goal_id is None:
            return "Goal: (none yet)"
        lines = [f"Goal: {self._goal_title}"]
        with db.conn() as c:
            rows = [dict(r) for r in c.execute(
                "SELECT * FROM tasks WHERE goal_id=? ORDER BY priority DESC, id",
                (self._goal_id,),
            ).fetchall()]
        if not rows:
            lines.append(f"{_NOTE_MARKER} make_tasks first")
        for row in rows:
            if row["status"] == "done":
                lines.append(f"[DONE] {row['title']} -> {row.get('result_summary', '')}")
            elif row["status"] == "active":
                lines.append(f"[NOW] {row['title']}")
            else:
                lines.append(f"[TODO] {row['title']}")
        if rows and all(r["status"] == "done" for r in rows):
            lines.append("All tasks are done. Tell the user the result.")
        lines += longmemory.extra(self)
        return "\n".join(lines)

    # ---------- trim -----------------------------------------------

    def trim(self, messages: list) -> list:
        """Return a NEW list with note injected and finished steps dropped."""
        # 1. find the newest user-message index (the request being worked on)
        user_idx = None
        for i, m in reversed(list(enumerate(messages))):
            if m.get("role") == "user":
                user_idx = i
                break
        if user_idx is None:
            return list(messages)

        # 2. build the note text
        note_text = self.note()

        # 3. build the new user message (copy, never mutate input)
        new_user = dict(messages[user_idx])
        content = new_user.get("content", "")

        if _NOTE_MARKER in content:
            idx = content.index(_NOTE_MARKER)
            content = content[:idx].rstrip("\n") + f"\n{_NOTE_MARKER} {note_text}"
        else:
            content = content + f"\n{_NOTE_MARKER} {note_text}"
        new_user["content"] = content

        # 4. find the last finish_task tool-call index
        last_finish_call = -1
        for i, m in enumerate(messages):
            for call in m.get("tool_calls", []):
                if call.get("function", {}).get("name") == "finish_task":
                    last_finish_call = i

        # 5. assemble the result
        result = list(messages[:user_idx]) + [new_user]

        if last_finish_call < 0:
            result.extend(messages[user_idx + 1:])
        else:
            # Skip only the tool result IMMEDIATELY after finish_task (its own result).
            # Keep everything else — later assistant calls and their tool results.
            after = messages[last_finish_call + 1:]
            while after and after[0].get("role") == "tool":     # every result of that turn, or none match
                after = after[1:]
            result.extend(after)

        return result
