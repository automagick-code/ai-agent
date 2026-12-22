"""Projects: the top of the tree. The model decides which one a chat is about, and what it saves is filed there."""
from __future__ import annotations

import re
from pathlib import Path

from agent_memory import db, tasks

from . import memo, tasktree

GO_ON = re.compile(r"\b(?:continue|resume|carry on|go on with|keep (?:going|working)|pick\s+(?:\w+\s+){0,3}up|left off|back to|(?<!you )(?<!once )(?<!we )finish)\b", re.I)
NOT_REAL = ("memory", "default")     # the everywhere bucket, and the per-goal rows of older versions


def listing() -> list[dict]:
    """Real projects, newest first. The database must already be open."""
    with db.conn() as c:
        rows = c.execute("SELECT id, name, root_path FROM projects WHERE name NOT IN (?, ?) ORDER BY id DESC LIMIT 30",
                         NOT_REAL).fetchall()
    return [dict(r) for r in rows]


def get(project_id) -> dict | None:
    return next((p for p in listing() if p["id"] == project_id), None)


def of_goal(goal_id) -> dict | None:
    if goal_id is None:
        return None
    with db.conn() as c:
        row = c.execute("SELECT project_id FROM goals WHERE id=?", (goal_id,)).fetchone()
    return get(row["project_id"]) if row else None


def find_or_make(name: str, folder: str = "") -> int:
    name = " ".join(str(name).split())[:60]
    if not name or name.lower() in NOT_REAL:
        raise ValueError("Give the project a short name.")
    found = next((p for p in listing() if p["name"].lower() == name.lower()), None)
    project_id = found["id"] if found else tasks.create_project(name)
    folder = str(folder or "").strip().strip('"')
    if folder and Path(folder).is_dir():
        with db.conn() as c:
            c.execute("UPDATE projects SET root_path=?, updated_at=? WHERE id=?", (folder, db.now(), project_id))
    return project_id


def move(base: Path, goal_id: int, project_id: int) -> None:
    """File a goal, and what was saved for it before the project was known, under the project."""
    bucket = memo.open_db(base)
    with db.conn() as c:
        c.execute("UPDATE goals SET project_id=? WHERE id=?", (project_id, goal_id))
        c.execute("UPDATE memories SET project_id=? WHERE goal_id=? AND project_id=?", (project_id, goal_id, bucket))


def _open_jobs(skip=None) -> list[dict]:
    real = {p["id"] for p in listing()}
    return [g for g in tasktree.goals() if g["open"] and g["project_id"] in real and g["id"] != skip]


def adopt(base: Path, *folders) -> None:
    """A project without a folder that is called like one of the agent's own folders ("AI agent" = ai-agent) gets it."""
    memo.open_db(base)
    plain = lambda name: re.sub(r"[^a-z0-9]", "", str(name).lower())
    for p in listing():
        if not p["root_path"]:
            folder = next((f for f in folders if plain(p["name"]) and plain(p["name"]) == plain(Path(f).name) and Path(f).is_dir()), None)
            if folder:
                with db.conn() as c:
                    c.execute("UPDATE projects SET root_path=?, updated_at=? WHERE id=?", (str(folder), db.now(), p["id"]))


def named_in(message: str) -> int | None:
    """The one project whose folder holds a file or folder the message names, or None."""
    message = str(message)[:8000]
    names = re.findall(r"(?:[A-Za-z]:)?[\w.\-]*(?:[\\/][\w.\-]+)+|\b[\w\-]+\.[A-Za-z]\w{0,4}\b", message)
    names = [re.sub(r"^(?:\.{1,2}[\\/])+", "", n) for n in names]          # "..\\x" is meant from some folder inside
    words = set(re.findall(r"[\w.\-]{4,}", message))
    found = set()
    for p in listing():
        root = Path(p["root_path"]) if p["root_path"] else None
        if not root or not root.is_dir():
            continue
        try:
            inside = [x for x in root.iterdir() if x.is_dir() and not x.name.startswith((".", "_"))][:60]
        except OSError:
            inside = []
        # "the ai-base folder": a telling name (not just "tests" or "docs") of one of its folders, or of the project's own folder
        if any(x.name in words and re.search(r"[-_.\d]", x.name) for x in [root, *inside]):
            found.add(p["id"])
            continue
        for name in names[:60]:
            path = Path(name.rstrip(".").replace("\\", "/"))
            try:
                if path.is_absolute():
                    hit = path.exists() and (path == root or root in path.parents)
                else:
                    hit = ".." not in path.parts and ((root / path).exists() or (len(path.parts) > 1 and any((x / path).exists() for x in inside)))
            except OSError:
                hit = False
            if hit:
                found.add(p["id"])
                break
    return found.pop() if len(found) == 1 else None


def by_work(job, args: dict, resolve) -> str:
    """The chat has no project yet, but the work is in a project's folder: then it is that one. Returns its name, or ""."""
    if not job or job.goal_id is None or of_goal(job.goal_id):
        return ""
    for text in (args.get("path"), args.get("cwd")):
        if not isinstance(text, str) or not text.strip():
            continue
        try:
            path = resolve(text)
        except (OSError, ValueError):
            continue
        fit = [p for p in listing() if p["root_path"] and (path == Path(p["root_path"]) or Path(p["root_path"]) in path.parents)]
        if fit:
            best = max(fit, key=lambda p: len(p["root_path"]))         # the innermost folder
            move(job.file, job.goal_id, best["id"])
            job.project_id, job.hint = best["id"], ""
            return best["name"]
    return ""


def choose(job, message: str) -> None:
    """Asked when a chat has no project yet. Sets job.project_id, may resume an open job, may leave a hint.
    A file or folder named in the message settles the project; the model is then only asked about open jobs."""
    sure_of = named_in(message)
    if sure_of and not (job.carry_on() or GO_ON.search(str(message)[:300])):
        job.project_id = sure_of              # 12-21: its folder is named and it is a job of its own: nothing to ask
        return
    if sure_of:
        _ask(job, message)
        chosen = of_goal(job.goal_id) if job.continuing else None
        if not (chosen and chosen["id"] == sure_of):
            job.hint = job.hint if "Continue it?" in job.hint and f'"{get(sure_of)["name"]}"' in job.hint else ""
            if not job.continuing:
                job.project_id = sure_of
        return
    _ask(job, message)


def _ask(job, message: str) -> None:
    if not job.ask:
        return
    known, jobs = listing(), _open_jobs(job.goal_id)
    lines = []
    for p in known:
        lines.append(f"- {p['name']}" + (f" (folder {p['root_path']})" if p["root_path"] else ""))
        lines += [f"    open job {g['id']}: {g['title'][:120]}" for g in jobs if g["project_id"] == p["id"]][:4]
    shape = {"type": "object", "required": ["project", "job", "sure"], "properties": {
        "project": {"type": "string"}, "job": {"type": "integer"}, "sure": {"type": "boolean"}}}
    try:
        answer = job.ask("\n".join(
            ["The user's projects:"] + (lines or ["(none yet)"])
            + ["", f"New message: {message[:800]}", "",
               "Which project is this message about? project: the exact name from the list; or a short new name if it "
               'is clearly work on something not listed; or "" for small talk or a one-off question. job: the number '
               "of the open job it continues, even if worded differently, else 0. sure: false only if you cannot tell."]),
            shape)
        name = " ".join(str(answer.get("project") or "").split())
        sure = answer.get("sure") is not False
        found = next((g for g in jobs if g["id"] == answer.get("job")), None)
        goes_on = job.carry_on() or bool(GO_ON.search(message[:300]))
        if found and not goes_on and (sure or len(message) > 80):       # like an old job, but a job of its own
            job.project_id = found["project_id"]
            return
        if found and sure:
            job.resume(found["id"])
            job.on_new_goal(found["id"])
            job.continuing = True
            return
        if found:
            project = get(found["project_id"])["name"]
            job.hint = (f'Unsure: the user may mean the open job {found["id"]} "{found["title"][:120]}" in project '
                        f'"{project}". Before doing anything, ask: "In your {project} project we were working on '
                        f'that. Continue it?" If yes, call use_project with name "{project}" and job {found["id"]}.')
        elif not sure:
            job.hint = ("Unsure which project this is about. Ask the user in one short line, then call use_project. "
                        "Projects: " + (", ".join(p["name"] for p in known) or "none yet"))
        elif name and name.lower() not in NOT_REAL:
            job.project_id = find_or_make(name)
    except Exception:              # no project is better than a stopped reply
        pass


def use(job, name: str, goal_id=None, folder: str = "") -> str:
    """Switch this chat to a project (made if new), optionally picking up one of its open jobs."""
    found = next((g for g in _open_jobs() if g["id"] == goal_id), None)
    if found:
        job.resume(found["id"])
        job.on_new_goal(found["id"])
        if folder:
            find_or_make(get(job.project_id)["name"], folder)
    else:
        project_id = find_or_make(name, folder)
        before = of_goal(job.goal_id)
        job.project_id = project_id
        if job.goal_id is not None:
            if before and before["id"] != project_id and job.rows():    # that work stays where it was
                job.start(job.request or job.title)
                job.on_new_goal(job.goal_id)
            else:
                move(job.file, job.goal_id, project_id)
    job.hint, job.continuing = "", True
    project = get(job.project_id)
    jobs = [f"open job {g['id']}: {g['title'][:120]}" for g in _open_jobs(job.goal_id) if g["project_id"] == project["id"]]
    return "\n".join([f"This chat is now in project {project['name']}."] + jobs[:4] + [job.note()])


def folder(job) -> str:
    """The folder of this chat's project, or ""."""
    project = get(job.project_id) if job else None
    return str((project or {}).get("root_path") or "")


def note(job) -> str:
    """The project lines of the memory note."""
    project = get(job.project_id)
    if not project:
        return job.hint
    text = f"Project: {project['name']}" + (f" (folder {project['root_path']})" if project["root_path"] else "")
    return f"{text}\n{job.hint}".strip()
