"""THE ROADMAP OF A PROJECT: big things he wants later, a rough sketch and no plan. It belongs to the project, not to a chat. An item has a short name, HIS OWN WORDS (kept letter by letter), a state, notes gathered since, and the chats that worked on it.
How an item stands while it is built comes from the plan of its chat (core/plan_view.py); nothing of that is written down twice. Kept in roadmap.json. What the chat does with it: core/roadmap_chat.py."""
from __future__ import annotations

import re
import time

from . import home, plan_view, projects

STATES = {"idea": "idea", "working": "being worked on", "done": "done", "dropped": "dropped"}
OPEN = ("idea", "working")
MOST, NAMES = 300, 25                                 # items of one project; names told to the model at the start of a chat
MARK = re.compile(r"This is item (\d+) of the project's roadmap:")


def _file(base):
    return home.kept(base) / "roadmap.json"


def _all(base) -> dict:
    got = plan_view.load(_file(base), {})
    return {"projects": got.get("projects") or {}, "chats": got.get("chats") or {}, "last": int(got.get("last") or 0)}


def items(base, project_id) -> list[dict]:
    return _all(base)["projects"].get(str(project_id)) or []


def one(rows: list, id_) -> dict:
    found = next((i for i in rows if str(i["id"]) == str(id_)), None)
    if not found:
        raise ValueError(f"There is no item {id_} on the roadmap.")
    return found


def change(base, project_id, do):
    """do(rows, new) changes the list in place; new() gives a number no item of any project has. The only way in."""
    if project_id is None or not projects.get(project_id):
        raise ValueError("A roadmap belongs to a project, and this chat has none yet.")
    with plan_view._lock:
        data = _all(base)
        rows = data["projects"].setdefault(str(project_id), [])

        def new() -> int:
            data["last"] += 1
            return data["last"]
        got = do(rows, new)
        if len(rows) > MOST:
            raise ValueError(f"A roadmap holds {MOST} items at most.")
        plan_view.save(_file(base), data)
        return got


def named(rows: list, name: str, but=None) -> str:
    """A short name nobody else has."""
    name, n = " ".join(str(name).split())[:60].strip(" .\"") or "Idea", 2
    taken, first = {i["name"].lower() for i in rows if i is not but}, name
    while name.lower() in taken:
        name, n = f"{first} {n}", n + 1
    return name


def add(base, project_id, name: str, words: str) -> dict:
    """What he wrote on the page himself. words: his own, exactly."""
    if not str(words).strip():
        raise ValueError("Write what it is about.")

    def put(rows, new):
        rows.append({"id": new(), "name": named(rows, name), "words": [{"text": str(words).strip(), "when": time.time()}], "state": "idea", "notes": [], "chats": [], "at": time.time()})
        return rows[-1]
    return change(base, project_id, put)


def note(base, project_id, id_, text: str, of: str = "") -> None:
    """of: what it is the result of (a chat): a newer one takes the place of the old."""
    text = " ".join(str(text).split())[:600]

    def put(rows, _new):
        i = one(rows, id_)
        i["notes"] = [n for n in i["notes"] if n["text"] != text and not (of and n.get("of") == of)][-40:] + [{"text": text, "at": time.time(), "of": of}]
    if text:
        change(base, project_id, put)


def state(base, project_id, id_, to: str, chat: str = "") -> dict:
    """chat: it is worked on there from now on."""
    if to not in STATES:
        raise ValueError(f"Choose one of {', '.join(STATES)}.")

    def put(rows, _new):
        i = one(rows, id_)
        i.update(state=to, ask="")
        if chat:
            i["chats"] = [c for c in i["chats"] if c != chat][-20:] + [chat]
        return i
    return change(base, project_id, put)


def order(base, project_id, ids: list) -> None:
    """These first, in this order; the others stay behind them as they were."""
    def put(rows, _new):
        first = [one(rows, i) for i in dict.fromkeys(ids)]
        rows[:] = first + [i for i in rows if i not in first]
    change(base, project_id, put)


def move(base, project_id, id_, by: int) -> None:
    """One place up (-1) or down (1), among those that are still open."""
    def put(rows, _new):
        i = one(rows, id_)
        near = [k for k in rows if k["state"] in OPEN or k is i]
        to = near.index(i) + (1 if by > 0 else -1)
        if 0 <= to < len(near):
            a, b = rows.index(i), rows.index(near[to])
            rows[a], rows[b] = rows[b], rows[a]
    change(base, project_id, put)


def merge(base, source: int, into: int) -> None:
    """Two projects become one: so do their roadmaps. The numbers stay, they are never used twice."""
    with plan_view._lock:
        data = _all(base)
        rows = data["projects"].pop(str(source), None)
        if rows:
            there = data["projects"].setdefault(str(into), [])
            for i in rows:
                there.append({**i, "name": named(there, i["name"])})
            plan_view.save(_file(base), data)


# ---------- what a chat is doing with it ----------
def chat(base, id_: str) -> dict:
    """{"on": he collects there, "asked": the question about a roadmap was put to him}"""
    return _all(base)["chats"].get(str(id_)) or {}


def chat_set(base, id_: str, **what) -> None:
    if not id_:
        return
    with plan_view._lock:
        data = _all(base)
        now = {**(data["chats"].pop(str(id_), None) or {}), **what}
        data["chats"] = dict([*data["chats"].items(), (str(id_), now)][-300:])
        plan_view.save(_file(base), data)


# ---------- how it stands ----------
def plan(base, item: dict) -> dict | None:
    """The newest plan made for it: {chat, done, total, open, next}. Goes along when the job moved to another chat. The chat has another plan by now: how it stood last."""
    for c in reversed(item["chats"]):
        for _ in range(6):
            v = plan_view.load(plan_view.place(base, c), {})
            if not v.get("moved"):
                break
            c = v["moved"]
        m = MARK.search((v.get("said") or [""])[0])
        if v.get("items") and m and int(m[1]) == item["id"]:
            left = [r for r in v["items"] if r["stands"] in ("waiting", "open")]
            now = next((r for r in left if r["now"]), left[0] if left else None)
            return {"chat": c, "done": v["done"], "total": v["total"], "open": bool(left and v["open"]), "next": now["short"] if now else ""}
    return item.get("plan")


def seen(base, project_id, id_, chat_: str) -> None:
    """At the end of a reply: this chat works on it, and so far it came."""
    def put(rows, _new):
        i = one(rows, id_)
        i["chats"] = [c for c in i["chats"] if c != chat_][-20:] + [chat_]
        i["plan"] = plan(base, i)
    change(base, project_id, put)


def line(base, i: dict) -> str:
    p = plan(base, i) if i["state"] == "working" else None
    return f"{i['id']} {i['name']} [{STATES[i['state']]}{f', {p['done']} of {p['total']} steps done' if p else ''}]"


def names(rows: list) -> str:
    left = [i for i in rows if i["state"] in OPEN]
    return ", ".join(f"{i['id']} {i['name']}" for i in left[:NAMES]) + (f" and {len(left) - NAMES} more" if len(left) > NAMES else "")


def whole(base, i: dict) -> str:
    """All of one item, his words first."""
    p = plan(base, i)
    return "\n".join([f"Item {line(base, i)}", "The user's own words:", *(f"\"{w['text']}\"" for w in i["words"]), *(["Notes since:"] + [f"- {time.strftime('%Y-%m-%d', time.localtime(n['at']))} {n['text']}" for n in i["notes"]] if i["notes"] else []),
                      *([f"Its plan: {p['done']} of {p['total']} steps done" + (f", next: {p['next']}" if p["next"] else "")] if p else [])])


def told(base, project_id) -> str:
    """For the start of a chat in this project: one short line. Whole items are read when they are needed."""
    rows = items(base, project_id) if project_id is not None else []
    left = sum(i["state"] in OPEN for i in rows)
    return f"\nRoadmap of this project (big things the user wants LATER; do none of them before he says so; the tool roadmap shows an item whole): {len(rows)} items, {left} open: {names(rows)}" if left else ""


def text(base, project_id) -> list[str]:
    """For PLAN.md, the copy to read."""
    rows = items(base, project_id)
    sign = {"idea": "[ ]", "working": "[~]", "done": "[x]", "dropped": "[-]"}
    return ["## Roadmap", "", *(f"- {sign[i['state']]} {i['name']}" for i in rows), ""] if rows else []


def view(base, project_id, chat_id: str) -> dict:
    """For the page."""
    rows = items(base, project_id) if project_id is not None else []
    return {"on": bool(chat(base, chat_id).get("on")), "items": [{"id": i["id"], "name": i["name"], "state": i["state"], "words": [w["text"] for w in i["words"]], "notes": [{"text": n["text"], "at": n["at"]} for n in i["notes"]],
                                                                  "plan": (p := plan(base, i)), "chat": p["chat"] if p else (i["chats"] or [""])[-1], "ended": bool(i["state"] == "working" and (i.get("ask") or p and not p["open"]))} for i in rows]}
