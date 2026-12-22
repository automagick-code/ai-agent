"""Projects with a roadmap (claude/DESIGN-PROJECTS.md, 12-21): a goal in the user's words, a folder, and steps the APP ticks. "Start a project ...",
"next step", "where are we". The model proposes the steps once (the user says yes), and does one step at a time as an ordinary job."""
from __future__ import annotations

import re

from agent_memory import db

from . import projects

TODO, DOING, DONE, DROPPED = "todo", "doing", "done", "dropped"
MARK = {TODO: "[ ]", DOING: "[~]", DONE: "[x]", DROPPED: "[-]"}

_START = re.compile(r"^\W*(?:please\s+|can you\s+|let'?s\s+)?(?:start|make|create|set up|begin|open|plan)\s+(?:me\s+|us\s+)?(?:a\s+|an\s+|the\s+|my\s+|new\s+)*project\b(?!\s+(?:file|folder|template))"
                    r"|\b(?:save|keep|turn)\s+(?:this|that|it)\s+(?:as|into)\s+a\s+project\b", re.I)
_NEXT = re.compile(r"^\W*(?:do\s+|start\s+|go on with\s+|continue with\s+|run\s+)?(?:the\s+)?next step\b(?:\s+(?:of|in|on|for)\s+(?:the\s+|my\s+)?(?P<a>.+?))?\W*$"
                   r"|^\W*(?:continue|go on with|carry on with|work on|resume)\s+(?:the\s+|my\s+)?(?:project\s+(?P<b>.+?)|(?P<c>.+?)\s+project)\W*$", re.I)
_WHERE = re.compile(r"^\W*(?:where (?:are|am) (?:we|i)|how far (?:are|am) (?:we|i)|what(?:'s| is) (?:left|next|the status|done))\b(?:.*?\b(?:in|on|with|for|of)\s+(?:the\s+|my\s+)?(?P<a>[\w -]+?)(?:\s+project)?)?\W*$", re.I)
_ADD = re.compile(r"^\W*add (?:a |the )?step\s*(?:to (?:the |my )?(?P<p>[\w -]+?)(?: project)?)?\s*:\s*(?P<t>.+)$", re.I | re.S)


def open_db() -> None:
    with db.conn() as c:
        c.execute("CREATE TABLE IF NOT EXISTS wp_roadmap (id INTEGER PRIMARY KEY, project_id INTEGER, n INTEGER, text TEXT, state TEXT DEFAULT 'todo', goal_id INTEGER, note TEXT DEFAULT '', updated_at TEXT)")
        c.execute("CREATE TABLE IF NOT EXISTS wp_project_goal (project_id INTEGER PRIMARY KEY, goal TEXT)")


def wants(message: str) -> str:
    """"start" | "next" | "where" | "add" | "" """
    text = " ".join(str(message or "").split())
    return "start" if _START.search(text) else "add" if _ADD.match(text) else "next" if _NEXT.match(text) else "where" if _WHERE.match(text) else ""


def save(name: str, goal: str, folder: str, steps: list[str]) -> int:
    open_db()
    project_id = projects.find_or_make(name, folder)
    have = [r["text"].lower() for r in steps_of(project_id)]
    with db.conn() as c:
        c.execute("INSERT OR REPLACE INTO wp_project_goal VALUES (?,?)", (project_id, goal[:1000]))
        for text in steps:
            if text.strip() and text.strip().lower() not in have:
                n = c.execute("SELECT COALESCE(MAX(n), 0) + 1 FROM wp_roadmap WHERE project_id=?", (project_id,)).fetchone()[0]
                c.execute("INSERT INTO wp_roadmap (project_id, n, text, updated_at) VALUES (?,?,?,?)", (project_id, n, text.strip()[:600], db.now()))
    return project_id


def steps_of(project_id) -> list[dict]:
    open_db()
    with db.conn() as c:
        return [dict(r) for r in c.execute("SELECT * FROM wp_roadmap WHERE project_id=? ORDER BY n, id", (project_id,))]


def goal_of(project_id) -> str:
    open_db()
    with db.conn() as c:
        row = c.execute("SELECT goal FROM wp_project_goal WHERE project_id=?", (project_id,)).fetchone()
    return row["goal"] if row else ""


def mark(step_id: int, state: str, goal_id=None, note: str = "") -> None:
    if state not in MARK:
        raise ValueError("state is todo, doing, done or dropped")
    with db.conn() as c:
        c.execute("UPDATE wp_roadmap SET state=?, goal_id=COALESCE(?, goal_id), note=?, updated_at=? WHERE id=?", (state, goal_id, note[:600], db.now(), step_id))


def with_steps() -> list[dict]:
    """The projects that have a roadmap, the one worked on last first."""
    open_db()
    with db.conn() as c:
        order = [r["project_id"] for r in c.execute("SELECT project_id, MAX(updated_at) m FROM wp_roadmap GROUP BY project_id ORDER BY m DESC, project_id DESC")]
    known = {p["id"]: p for p in projects.listing()}
    return [known[i] for i in order if i in known]


def find(name: str = "", project_id=None) -> dict | None:
    """The project meant: by its name, else this chat's, else the one worked on last."""
    rows = with_steps()
    name = re.sub(r"\W+", " ", str(name or "").lower()).strip()
    if name and name not in ("it", "this", "that", "project", "this project", "the project"):
        return next((p for p in rows if re.sub(r"\W+", " ", p["name"].lower()).strip() == name), None) or next((p for p in rows if name in p["name"].lower() or p["name"].lower() in name), None)
    return next((p for p in rows if p["id"] == project_id), None) or (rows[0] if rows else None)


def named(message: str) -> str:
    text = " ".join(str(message or "").split())
    for pattern in (_NEXT, _WHERE):
        hit = pattern.match(text)
        if hit:
            return next((v for v in hit.groupdict().values() if v), "").strip()
    return ""


def following(project_id) -> dict | None:
    rows = steps_of(project_id)
    return next((r for r in rows if r["state"] == DOING), None) or next((r for r in rows if r["state"] == TODO), None)


def shown(project: dict) -> str:
    rows = steps_of(project["id"])
    done = sum(r["state"] == DONE for r in rows)
    return "\n".join([f"PROJECT {project['name']}" + (f" (folder {project['root_path']})" if project.get("root_path") else "") + f": {done} of {len(rows)} steps done",
                      "Goal: " + goal_of(project["id"]), *(f"{MARK[r['state']]} {r['n']}. {r['text']}" + (f" ({r['note']})" if r["note"] else "") for r in rows)])


def job_text(project: dict, step: dict) -> str:
    """The step as a request of its own, with where it is."""
    text = step["text"][0].lower() + step["text"][1:] if step["text"][:2] != step["text"][:2].upper() else step["text"]
    return (f"In {project['root_path']}, " if project.get("root_path") and project["root_path"].lower() not in text.lower() else "") + text.rstrip(".") + "."


def add(message: str, project_id=None) -> tuple[dict | None, str]:
    hit = _ADD.match(" ".join(str(message or "").split()))
    project = find(hit["p"] or "", project_id) if hit else None
    if project:
        save(project["name"], goal_of(project["id"]), project.get("root_path") or "", [hit["t"]])
    return project, hit["t"] if hit else ""


# ---------- the first plan ----------
SHAPE = {"type": "object", "required": ["name", "goal", "steps"], "properties": {"name": {"type": "string"}, "goal": {"type": "string"}, "folder": {"type": "string"},
         "steps": {"type": "array", "minItems": 2, "maxItems": 15, "items": {"type": "string"}}}}


def question(wish: str, old: dict | None = None, reply: str = "") -> str:
    rows = ["The user wants to start a PROJECT that goes on over several chats. What they said:", "<<<", wish[:4000], ">>>", ""]
    if old:
        rows += ["The plan as it is now:", shown_draft(old), "", "The user said about it:", reply[:1500], "Change only that.", ""]
    rows += ["Give: name (1 to 3 words), goal (what must be true at the end, in the user's words, 1 or 2 sentences), folder (only if they named one, else empty), steps (2 to 15).",
             "- Each step is a request of its own that can be done and checked in one go, in the order they build on each other. Written so that it makes sense to someone who sees only that step.",
             "- Start with research or a decision only where something really is not known. The last step checks the whole thing.",
             "- Nothing the user did not ask for."]
    return "\n".join(rows)


def shown_draft(d: dict) -> str:
    return "\n".join([f"Project {d['name']}" + (f", folder {d['folder']}" if d.get("folder") else ""), f"Goal: {d['goal']}", *(f"{i}. {t}" for i, t in enumerate(d["steps"], 1))])


def clean(answer: dict) -> dict | None:
    steps = [" ".join(str(x).split()) for x in (answer or {}).get("steps") or [] if len(str(x).strip()) > 5]
    name = " ".join(str((answer or {}).get("name") or "").split())[:40]
    if not name or not steps:
        return None
    return {"name": name, "goal": " ".join(str(answer.get("goal") or "").split())[:800], "folder": str(answer.get("folder") or "").strip().strip('"'), "steps": steps[:15]}
