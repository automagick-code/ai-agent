"""THE JOBS OF A PROJECT, over all its chats: what is open, what is done, and going on with one in another chat (his word 12-25 20:45). A chat has one job at a time; the project has them all.
The pictures are those of the Plan panel (core/plan_view.py). PLAN.md in the project's folder is a copy to read, written by the app."""
from __future__ import annotations

import re
import shutil
import time
from pathlib import Path

from . import home, plan_view, projects, roadmap

GO_ON = re.compile(r"^\W*(?:please\W+|ok(?:ay)?\W+|let'?s\W+|now\W+)*(?:go on|continue|carry on|resume|keep going|pick (?:it )?up|where (?:are|were) we|what(?:'s| is) (?:next|left|open))\b", re.I)
MOST = 12


def _state(base, chat: str) -> Path:
    at = plan_view.folder(base, chat)
    return at.with_name(f"{at.name}.state.json")


def jobs(base, project_id, but: str = "") -> list[dict]:
    """The newest first. open = steps are left. but: the chat that asks."""
    out = []
    for chat, id_ in projects._chats(base).items():
        if id_ != project_id or chat == but:
            continue
        v = plan_view.load(plan_view.place(base, chat), {})
        if not v.get("items") or v.get("moved"):
            continue
        left = [i for i in v["items"] if i["stands"] in ("waiting", "open")]
        now = next((i for i in v["items"] if i["now"]), left[0] if left else None)
        out.append({"chat": chat, "what": " ".join(v["said"][0].split())[:160], "done": v["done"], "total": v["total"], "open": bool(v["open"] and left), "next": now["short"] if now else "",
                    "result": "" if left else next((i["result"][:300] for i in reversed(v["items"]) if i["result"]), ""), "at": v["at"]})
    return sorted(out, key=lambda j: -j["at"])


def has_job(base, chat: str) -> bool:
    kept = plan_view.load(_state(base, chat), {}).get("stack") or {}
    return bool(kept.get("nodes")) and not kept.get("over")


def take(base, old: str, new: str) -> None:
    """The job of one chat goes on in another: the steps, results and the plan go along, the talk stays where it was."""
    if has_job(base, new) and plan_view.load(plan_view.place(base, new), {}).get("items"):
        raise ValueError("This chat has an open job of its own. Take a new chat for it.")
    state, at, to = plan_view.load(_state(base, old), {}), plan_view.folder(base, old), plan_view.folder(base, new)
    if not (state.get("stack") or {}).get("nodes") or old == new:
        raise ValueError("That job is not there any more.")
    if at.is_dir():
        shutil.copytree(at, to, dirs_exist_ok=True, ignore=shutil.ignore_patterns("chat.json"))
    plan_view.save(_state(base, new), {**state, "noted": 0, "off": 0, "came": True})
    v = plan_view.load(plan_view.place(base, old), {})
    plan_view.save(plan_view.place(base, new), {**v, "running": False, "at": time.time()})
    state["stack"]["over"] = True                     # one job, one place: the old chat starts something new when he writes there
    plan_view.save(_state(base, old), state)
    plan_view.save(plan_view.place(base, old), {**v, "moved": new, "open": False, "running": False, "where": "This job goes on in another chat."})


def stays(base, chat: str) -> None:
    """The next message comes from the app and may be the only one it knows: that is no new chat, the job stays (a job was lost that way in a test, 12-25 22:23)."""
    state = plan_view.load(_state(base, chat), {})
    if state:
        plan_view.save(_state(base, chat), {**state, "came": True})


def go_on(base, chat: str, said: str) -> bool:
    """"go on" in a chat that has no job, but its project has an open one."""
    id_ = projects._chats(base).get(chat)
    if id_ is None or has_job(base, chat) or not GO_ON.match(said):
        return False
    job = next((j for j in jobs(base, id_, chat) if j["open"]), None)
    if job:
        take(base, job["chat"], chat)
    return bool(job)


def line(j: dict) -> str:
    return f"\"{j['what']}\": " + (f"OPEN, {j['done']} of {j['total']} steps done, next: {j['next']}" if j["open"] else f"finished{': ' + j['result'] if j['result'] else ''}")


def note(base, project_id, chat: str) -> str:
    """For the start of a new chat in this project."""
    rows = jobs(base, project_id, chat)[:MOST] if project_id is not None else []
    return "\nJobs of this project in the user's other chats (newest first; he says \"go on\" and the app brings the open one here):\n" + "\n".join(f"- {line(j)}" for j in rows) if rows else ""


def write(base, project_id) -> None:
    """PLAN.md, only in a folder that is the agent's own."""
    p = projects.get(project_id)
    folder = Path(p["root_path"]) if p and p["root_path"] else None
    if not folder or not folder.is_dir() or not any(w and w.resolve() in folder.resolve().parents for w in (home.work(base), home.work(base, True))):
        return
    out = [f"# {p['name']}", "", "Written by the app after each reply. Changes made here are not read: use the Plan panel.", "", *roadmap.text(base, project_id)]
    sign = {"done": "[x]", "not needed": "[-]", "not done": "[!]"}
    for j in jobs(base, project_id)[:MOST]:
        v = plan_view.load(plan_view.place(base, j["chat"]), {})
        out += [f"## {j['what']}", f"{time.strftime('%Y-%m-%d %H:%M', time.localtime(j['at']))}, {j['done']} of {j['total']} done", ""]
        out += [f"{'  ' * i['level']}- {sign.get(i['stands'], '[ ]')} {i['number']} {i['short']}{' => ' + i['result'][:200] if i['result'] else ''}" for i in v["items"]] + [""]
    (folder / "PLAN.md").write_text("\n".join(out), encoding="utf-8")
