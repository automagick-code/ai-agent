"""SEVERAL PROJECTS (his wish, 12-25 21:41 and 21:59). A chat has one home project, there its files go. A project can USE others ("the Ghidra project is needed by every project that takes something apart"): their files, workflows and results are at hand in all its chats. And two projects can be merged into one.
Kept in project_uses.json (project -> projects), chat_also.json (the same for a chat without a project) and merged.json (project -> the one it went into)."""
from __future__ import annotations

import re
import shutil
from pathlib import Path

from . import home, notes, plan_view, project_jobs, project_shelf, projects, roadmap

SAID = re.compile(r"\b(?:also use|use also|(?:this (?:project )?|it )?(?:uses|needs|depends on)|also look (?:in|into|at)|together with|along with) (?:the |my )?projects? [\"'\u201c]?([\w][\w .,&-]{1,80})", re.I)
MOST_BYTES = 5_000_000_000
SKIP = {"PLAN.md"}


def _uses(base) -> dict:
    return plan_view.load(home.kept(base) / "project_uses.json", {})


def of(base, chat: str) -> list[int]:
    """What the chat's project uses, and what these use in turn; for a chat without a project what he said there."""
    home_, uses, out = projects._chats(base).get(chat), _uses(base), []
    todo = [*(uses.get(str(home_)) or [] if home_ is not None else []), *(plan_view.load(home.kept(base) / "chat_also.json", {}).get(chat) or [])]
    while todo and len(out) < 10:
        i = todo.pop(0)
        if i != home_ and i not in out and projects.get(i):
            out.append(i)
            todo += uses.get(str(i)) or []
    return out


def own(base, chat: str) -> list[int]:
    """Only what he chose himself for this project (or this chat)."""
    home_ = projects._chats(base).get(chat)
    ids = _uses(base).get(str(home_)) if home_ is not None else plan_view.load(home.kept(base) / "chat_also.json", {}).get(chat)
    return [i for i in ids or [] if projects.get(i)]


def put(base, chat: str, ids) -> None:
    with projects._lock:
        now = projects._chats(base).get(chat)
        path, key = home.kept(base) / ("chat_also.json" if now is None else "project_uses.json"), chat if now is None else str(now)      # a project needs it: then it counts for all its chats
        rows = {**plan_view.load(path, {}), key: [i for i in dict.fromkeys(ids) if projects.get(i) and i != now][:10]}
        plan_view.save(path, dict([(k, v) for k, v in rows.items() if v][-300:]))


def heard(base, chat: str, text: str) -> bool:
    """"also use project X (and Y)" in his message."""
    m = SAID.search(text)
    said = m[1].lower() if m else ""
    found = [p["id"] for p in projects.listing() if said and re.search(rf"(?<!\w){re.escape(p['name'].lower())}(?!\w)", said)]
    if found:
        put(base, chat, [*own(base, chat), *found])
    return bool(found)


def folders(base, chat: str) -> list[Path]:
    return [Path(p["root_path"]).resolve() for i in of(base, chat) if (p := projects.get(i)) and p["root_path"] and Path(p["root_path"]).is_dir()]


def note(base, chat: str) -> str:
    out = []
    for i in of(base, chat):
        p = projects.get(i)
        kept = [f"{r['name']}{': ' + r['about'] if r['about'] else ''}" for r in project_shelf.rows(p["root_path"])[:15]]
        out.append(f"- {p['name']}: {p['root_path'] or 'no folder'}" + "".join(f"\n  has {k}" for k in kept) + "".join(f"\n  job {project_jobs.line(j)}" for j in project_jobs.jobs(base, i, chat)[:4]))
    return "\nThe user has these projects beside this one (read there what helps; new files go into this chat's own folder unless he says otherwise):\n" + "\n".join(out) if out else ""


def for_real(base, project_id: int) -> str:
    """A project of a test run, with the workflows and manuals that count for all projects, goes to the real place. The test's files stay where they are."""
    p, test, real = projects.get(project_id), home.work(base, True), home.work(base)
    old = Path(p["root_path"]) if p and p["root_path"] else None
    if not old or not test or not real or test.resolve() not in old.resolve().parents:
        raise ValueError("This is no project of a test run.")
    to = _free(real / old.name)
    shutil.copytree(old, to)
    kept = 0
    for shared in ("_workflows", "_manuals"):
        for f in sorted((test / shared).glob("*.md")):
            there = real / shared / f.name
            if there.is_file() and (there.read_bytes() == f.read_bytes() or there.stat().st_mtime >= f.stat().st_mtime):
                continue
            there.parent.mkdir(parents=True, exist_ok=True)
            if there.is_file():
                shutil.copy2(there, _free(there.with_name(f"{there.stem}.old.txt")))
            shutil.copy2(f, there)
            kept += 1
    projects.find_or_make(p["name"], str(to))
    return f"{p['name']} is real now: {to}" + (f", with {kept} workflows and manuals for all projects" if kept else "") + f". The test's files are still in {old}."


def _free(path: Path) -> Path:
    n, new = 2, path
    while new.exists():
        new, n = path.with_name(f"{path.stem}-{n}{path.suffix}"), n + 1
    return new


def merge(base, source: int, into: int) -> str:
    """The files of one project go as a folder of its name into the other, its workflows to the workflows there, its chats, jobs and notes too. The old folder stays as it is until he deletes it."""
    a, b = projects.get(source), projects.get(into)
    if not a or not b or source == into:
        raise ValueError("Choose two different projects.")
    top = Path(b["root_path"] or "")
    if not b["root_path"] or not top.is_dir():
        raise ValueError(f"{b['name']} has no folder, so nothing can go into it.")
    old, files, flows = Path(a["root_path"]) if a["root_path"] else None, 0, 0
    if old and old.is_dir():
        if old.resolve() in top.resolve().parents or top.resolve() in old.resolve().parents or old.resolve() == top.resolve():
            raise ValueError("One of the two folders lies inside the other.")
        rows = [p for p in old.rglob("*") if p.is_file() and not p.is_symlink()]
        size = sum(p.stat().st_size for p in rows)
        if size > MOST_BYTES or shutil.disk_usage(top).free < size * 1.1:
            raise ValueError(f"{a['name']} holds {size // 1_000_000} MB: too much to copy. Move its folder by hand.")
        to = _free(top / (re.sub(r"[^\w.-]+", "-", a["name"]).strip("-.") or "merged"))
        for p in rows:
            part = p.relative_to(old)
            if len(part.parts) == 1 and part.name in SKIP:
                continue
            is_flow = part.parts[0] == "workflows" and p.suffix == ".md" and len(part.parts) == 2
            there = top / "workflows" / part.name if is_flow else to / part
            if is_flow and there.is_file() and there.read_bytes() == p.read_bytes():
                continue
            there = _free(there) if is_flow else there
            there.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, there)
            files, flows = files + (not is_flow), flows + is_flow
    chats = [c for c, i in projects._chats(base).items() if i == source]
    for c in chats:
        projects.OfChat(base, c, None)._put(into)
    for n in [n for n in notes.listing(base) if n.get("project") == source]:
        notes.change(base, n["id"], project=into)
    with projects._lock:
        also = home.kept(base) / "chat_also.json"
        plan_view.save(also, {c: list(dict.fromkeys(into if i == source else i for i in ids)) for c, ids in plan_view.load(also, {}).items()})
        uses = _uses(base)
        uses[str(into)] = [*(uses.get(str(into)) or []), *(uses.pop(str(source), None) or [])]
        plan_view.save(home.kept(base) / "project_uses.json", {k: v for k, ids in uses.items() if (v := [i for i in dict.fromkeys(into if i == source else i for i in ids) if str(i) != k])})
    roadmap.merge(base, source, into)
    projects.retire(source, f"{a['name']} (merged into {b['name']})")
    project_jobs.write(base, into)
    return f"{a['name']} is now part of {b['name']}: {files} files, {flows} workflows, {len(chats)} chats. Its old folder is still there: {old}" if old else f"{a['name']} is now part of {b['name']}: {len(chats)} chats."
