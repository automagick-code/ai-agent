"""What the Plan panel shows of a stack (core/stack.py), and his clicks on their way back into it. The files: core/plan_view.py."""
from __future__ import annotations

import re
import time

from . import pictures, stack

WORDS = {stack.WAITING: "waiting", stack.OPEN: "open", stack.DONE: "done", stack.MISSED: "not done", stack.SKIPPED: "not needed"}
LEFT = ("waiting", "open")
DOES = ("go", "drop", "add", "hold", "free", "skip", "move", "edit")
EDITS = ("research", "get_ready", "coding", "write", "run", "choose", "workflow", "use", "look", "timer", "other")      # kinds he can give a step of a plan
IDLE = "Not working right now. Write \"go on\" and it continues at the marked step."
OUT = "the user took it out"
WHERE = "All steps are finished. It is putting the answer together."


def parts(what: str) -> tuple[str, str]:
    """(what is done, when it is complete), out of the words of a step."""
    text, _, done = str(what).partition("Complete when:")
    text = re.sub(r"^Research: ", "", text.strip())
    first, more, rest = text.partition(" what: ")
    if more and rest.startswith(first.rstrip(".")[:40]):      # older plans said it twice
        text = rest
    return text.strip().rstrip(".") + ("." if text.strip() else ""), done.split(" Known already:")[0].strip().rstrip(".")


def compose(text: str, done: str, kind: str = "") -> str:
    """The same words as core/plan_cards.py words() makes of a card."""
    text = " ".join(str(text).split()).rstrip(".")
    return f"{'Research: ' if kind == 'research' else ''}{text}." + (f" Complete when: {' '.join(str(done).split()).rstrip('.')}" if done else "")


def view(s, tokens: int, running: bool = True) -> dict | None:
    """The job with steps he saw last. None = there never was one."""
    top = next((n for n in reversed(s.kids(None)) if s.kids(n)), None)
    if not top:
        return None
    here, under, rows = None if s.over else s.here, {}, []
    way = {n["id"] for n in s.path()} if here else set()
    for n in s.nodes:
        under.setdefault(n["parent"], []).append(n)

    def walk(node, number: str, level: int) -> None:
        for k, n in enumerate(under.get(node["id"], ()), 1):
            no = f"{number}{k}"
            rows.append({"id": n["id"], "parent": None if node is top else node["id"], "number": no, "level": level, "what": n["what"], "short": stack.cut(" ".join(n["what"].split()), 90), "text": parts(n["what"])[0], "done_when": parts(n["what"])[1], "stands": WORDS[n["state"]],
                         "now": n is here, "path": n["id"] in way, "result": n["result"], "by": n["opened_by"], "alone": bool(n["alone"]), "said": [pictures.named(x) for x in n["said"]], "pending": "", "hold": bool(n.get("hold")), "kind": n.get("card") or "", "small": bool(n.get("part"))})
            walk(n, no + ".", level + 1)
    walk(top, "", 0)
    mine = bool(here) and top["id"] in way
    where = ((WHERE if here is top else "Working") if running else IDLE) if mine else "The whole job is finished." if top["state"] == stack.DONE else "The work has ended. Steps marked ✕ were not done."
    if mine and (red := s.held()):                    # its words: the panel shows no numbers
        where = f"It waits for you before \"{stack.cut(parts(red['what'])[0].rstrip('.'), 70)}\". Press Go on, or write what should be different."
    return count({"said": [pictures.named(x) for x in (top["what"], *top["said"])], "items": rows, "running": bool(running), "at": time.time(), "calls": s.rec.calls, "now": here["id"] if mine and here is not top else None, "where": where, "held": bool(mine and s.held()), "open": mine,
                  "clears": s.clears,
                  "chat": {"tokens": tokens, "window": s.window, "part": min(1.0, round(tokens / s.window, 3)), "tidy_at": s.start}})


def count(v: dict) -> dict:
    v.update(done=sum(r["stands"] == "done" for r in v["items"]), total=sum(r["stands"] != "not needed" for r in v["items"]))
    return v


def below(rows: list, id_) -> list:
    out = [r for r in rows if r["parent"] == id_]
    return out + [x for r in out for x in below(rows, r["id"])]


# ---------- the page's side ----------
def shown(v: dict, fixes: list) -> dict:
    """The picture with his waiting clicks in it."""
    rows, going = v["items"], None
    for r in rows:                                    # a picture of an older version of the app
        if "text" not in r:
            r["text"], r["done_when"] = parts(r["what"])
    for f in fixes:
        row = next((r for r in rows if r["id"] == f.get("item")), None)
        if f.get("do") == "add":
            up = next((r for r in rows if r["id"] == f.get("parent")), None)
            inside = below(rows, f.get("parent"))
            at = rows.index(inside[-1] if inside else up) + 1 if inside or up else len(rows)
            number = sum(r["parent"] == f.get("parent") for r in rows) + 1
            rows.insert(at, {"id": f["item"], "parent": f.get("parent"), "number": f"{up['number']}.{number}" if up else str(number), "level": up["level"] + 1 if up else 0, "what": f["what"], "text": f["what"], "done_when": "", "short": stack.cut(f["what"], 90),
                             "stands": "waiting", "now": False, "path": False, "result": "", "by": "him", "alone": False, "said": [], "pending": "you added it"})
        elif row and row["what"] == f.get("was"):
            if f["do"] == "drop":
                for r in [row, *below(rows, row["id"])]:
                    if r["stands"] in LEFT:
                        r.update(stands="not needed", result=OUT, pending="you took it out")
            elif f["do"] in ("hold", "free"):
                row["hold"] = f["do"] == "hold"
                if row["path"] and v["open"]:
                    v["held"] = row["hold"]
            elif f["do"] == "edit":
                row.update(what=f["what"], short=stack.cut(f["what"], 90), text=parts(f["what"])[0], done_when=parts(f["what"])[1], kind=f.get("kind") or row["kind"], pending="you changed it")
            elif f["do"] == "move":
                to = next((r for r in rows if r["id"] == f["to"]), None)
                if to and not _inside(rows, to, row):
                    moved(rows, row, to, f["where"])
            elif f["do"] == "skip":
                way, up = {row["id"]}, row
                while up := next((r for r in rows if r["id"] == up["parent"]), None):
                    way.add(up["id"])
                for r in rows[:rows.index(row)]:
                    if r["id"] not in way and r["stands"] in LEFT:
                        r.update(stands="not needed", result="the user skipped it", pending="skipped")
                going = row
            elif f["do"] == "go":
                going = row
    if going:
        going["pending"] = "it goes here next"
    v["waiting"] = len(fixes)
    if v["open"] and not v["running"] and not v.get("held"):                # the app was shut hard: the picture still says it works
        v["where"] = IDLE
    return count(v)


def _inside(rows: list, row: dict, of: dict) -> bool:
    """Is row the same as of, or under it?"""
    while row:
        if row is of:
            return True
        row = next((r for r in rows if r["id"] == row["parent"]), None)
    return False


def moved(rows: list, row: dict, to: dict, where: str) -> None:
    """The picture after a drag: the rows in their new order, with new numbers."""
    group = [row, *below(rows, row["id"])]
    rows[:] = [r for r in rows if r not in group]
    end = [to, *below(rows, to["id"])][-1]
    row.update(parent=to["id"] if where == "under" else to["parent"], pending="you moved it")
    at = rows.index(to) if where == "before" else rows.index(end) + 1
    rows[at:at] = group
    count_, seen = {}, {}
    for r in rows:
        n = count_[r["parent"]] = count_.get(r["parent"], 0) + 1
        up = seen.get(r["parent"])
        r["number"], r["level"] = (f"{up['number']}.{n}", up["level"] + 1) if up else (str(n), 0)
        seen[r["id"]] = r


def move(v: dict, item, to, where: str) -> dict:
    """A drag, checked against what he sees."""
    rows = v["items"]
    row, at = (next((r for r in rows if r["id"] == x), None) for x in (item, to))
    if not row or not at or where not in ("before", "after", "under"):
        raise ValueError("The plan has changed meanwhile. Please look again.")
    up = at if where == "under" else next((r for r in rows if r["id"] == at["parent"]), None)
    if _inside(rows, at, row):
        raise ValueError("A step can not go into itself.")
    if row.get("small") or at.get("small"):
        raise ValueError("The small steps of the app stay where they are.")
    if up and up["stands"] not in LEFT and row["stands"] in LEFT:
        raise ValueError("That part is closed already.")
    if row.get("kind") in ("goal", "later") and (up or {}).get("id") != row["parent"]:
        raise ValueError("A goal can only change places with other goals.")
    return {"do": "move", "item": item, "to": to, "where": where, "was": row["what"], "what": "", "at": time.time()}


def change(v: dict, item, text: str, done: str, kind: str) -> dict:
    """He rewrites a step: its words, when it is complete, its kind."""
    row = next((r for r in v["items"] if r["id"] == item), None)
    if not row or str(item).startswith("new-"):
        raise ValueError("The plan has changed meanwhile. Please look again.")
    if row["stands"] not in LEFT:
        raise ValueError("This step is closed already. Do it again, or add a new one.")
    if row.get("small") or row.get("kind") in ("goal", "later"):
        raise ValueError("This one is the app's own: change the steps around it.")
    if not str(text).strip():
        raise ValueError("Write what is to be done.")
    kind = kind if row.get("kind") and kind in EDITS else row.get("kind") or ""      # only a step of a plan has a kind
    return {"do": "edit", "item": item, "was": row["what"], "what": compose(text, done, kind), "text": " ".join(str(text).split()), "done": " ".join(str(done or "").split()), "kind": kind, "at": time.time()}


def fix(v: dict, do: str, item, what: str) -> dict:
    """One click of his, checked against what he sees. item: the step; for "add" the job it goes under, None = the whole job."""
    row = next((r for r in v["items"] if r["id"] == item), None)
    if row is None and not (do == "add" and item is None):
        raise ValueError("The plan has changed meanwhile. Please look again.")
    if do == "add":
        if row and row["stands"] not in LEFT:
            raise ValueError("This step is closed already. Add it under another one, or go back to this one first.")
        return {"do": do, "item": f"new-{time.time_ns()}", "parent": item, "was": row["what"] if row else "", "what": what, "at": time.time()}
    if do in ("drop", "hold", "free", "skip") and row["stands"] not in LEFT:
        raise ValueError("This step is closed already.")
    return {"do": do, "item": item, "was": row["what"], "what": "", "at": time.time()}


def between(s, node: dict) -> list:
    """The steps that come before this one, in the order he sees them."""
    out = []

    def walk(up) -> bool:
        for n in s.kids(up):
            if n is node:
                return True
            out.append(n)
            if walk(n):
                return True
        return False
    walk(s.path(node)[0])
    return out


# ---------- the runner's side ----------
def apply(s, fixes: list) -> bool:
    """Into the stack. was = the words of the step when he clicked: another plan by now, then it is left alone."""
    top = next((n for n in reversed(s.kids(None)) if s.kids(n)), None)
    new, any_ = {}, False
    for f in fixes:
        do, id_ = f.get("do"), f.get("parent") if f.get("do") == "add" else f.get("item")
        node = new.get(id_) or (top if do == "add" and id_ is None else s.get(id_))
        if not node or do not in DOES or node is not top and node["id"] not in {n["id"] for n in new.values()} and node["what"].strip() != str(f.get("was")).strip():
            continue
        if do == "edit":
            if node["state"] not in (stack.WAITING, stack.OPEN):
                continue
            node["what"] = f["what"]
            if s.walk:
                s.walk.edited(node, f["text"], f["done"], f.get("kind") or "")
            if node is s.here:
                s.news = "The user has changed the words of the step you are at. What stands here now counts."
            s.event(f"he changes step {s.number(node)}: {stack.cut(node['what'], 120)}")
        elif do == "move":
            if s.move(node["id"], f.get("to"), f.get("where") or "after"):
                continue
        elif do == "skip":                            # everything before it that is still open is not needed: go on there
            way = {n["id"] for n in s.path(node)}
            for n in between(s, node):
                if n["id"] not in way and n["state"] in (stack.WAITING, stack.OPEN):
                    s.shut(n, stack.SKIPPED, "the user skipped it")
            s.event(f"he skips to step {s.number(node)}")
            if node is s.here:
                continue
            s.click(node["id"])
        elif do == "add":
            made = new[f["item"]] = s.add(node["id"], f["what"], "him")
            s.event(f"he adds a step under {s.number(node)}: {stack.cut(f['what'], 100)}")
            if s.over or node["state"] not in (stack.WAITING, stack.OPEN) or node is s.here:      # nobody would come by there any more
                s.click(made["id"])
        elif do == "drop":
            if node["state"] not in (stack.WAITING, stack.OPEN) or not s.drop(node["id"]):
                continue
        elif do in ("hold", "free"):
            node["hold"] = do == "hold"
            s.event(f"he switched step {s.number(node)} to {'red' if do == 'hold' else 'green'}")
        elif not s.click(node["id"]):
            continue
        any_ = True
    return any_
