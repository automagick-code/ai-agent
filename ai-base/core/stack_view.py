"""What the Plan panel shows of a stack (core/stack.py), and his clicks on their way back into it. The files: core/plan_view.py."""
from __future__ import annotations

import time

from . import stack

WORDS = {stack.WAITING: "waiting", stack.OPEN: "open", stack.DONE: "done", stack.MISSED: "not done", stack.SKIPPED: "not needed"}
LEFT = ("waiting", "open")
DOES = ("go", "drop", "add", "hold", "free")
IDLE = "Not working right now. Write \"go on\" and it continues at the marked step."
OUT = "the user took it out"
WHERE = "All steps are finished. It is putting the answer together."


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
            rows.append({"id": n["id"], "parent": None if node is top else node["id"], "number": no, "level": level, "what": n["what"], "short": stack.cut(" ".join(n["what"].split()), 90), "stands": WORDS[n["state"]],
                         "now": n is here, "path": n["id"] in way, "result": n["result"], "by": n["opened_by"], "alone": bool(n["alone"]), "said": list(n["said"]), "pending": "", "hold": bool(n.get("hold")), "kind": n.get("card") or "", "small": bool(n.get("part"))})
            walk(n, no + ".", level + 1)
    walk(top, "", 0)
    mine = bool(here) and top["id"] in way
    where = ((WHERE if here is top else "Working") if running else IDLE) if mine else "The whole job is finished." if top["state"] == stack.DONE else "The work has ended. Steps marked ✕ were not done."
    if mine and s.held():
        where = f"It waits for you before step {s.number(here)}. Press Go on, or write what should be different."
    return count({"said": [top["what"], *top["said"]], "items": rows, "running": bool(running), "at": time.time(), "calls": s.rec.calls, "now": here["id"] if mine and here is not top else None, "where": where, "held": bool(mine and s.held()), "open": mine,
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
    for f in fixes:
        row = next((r for r in rows if r["id"] == f.get("item")), None)
        if f.get("do") == "add":
            up = next((r for r in rows if r["id"] == f.get("parent")), None)
            inside = below(rows, f.get("parent"))
            at = rows.index(inside[-1] if inside else up) + 1 if inside or up else len(rows)
            number = sum(r["parent"] == f.get("parent") for r in rows) + 1
            rows.insert(at, {"id": f["item"], "parent": f.get("parent"), "number": f"{up['number']}.{number}" if up else str(number), "level": up["level"] + 1 if up else 0, "what": f["what"], "short": stack.cut(f["what"], 90),
                             "stands": "waiting", "now": False, "path": False, "result": "", "by": "him", "alone": False, "said": [], "pending": "you added it"})
        elif row and row["what"] == f.get("was"):
            if f["do"] == "drop":
                for r in [row, *below(rows, row["id"])]:
                    if r["stands"] in LEFT:
                        r.update(stands="not needed", result=OUT, pending="you took it out")
            elif f["do"] in ("hold", "free"):
                row["hold"] = f["do"] == "hold"
                if row["path"] and not row["hold"]:
                    v["held"] = False
            elif f["do"] == "go":
                going = row
    if going:
        going["pending"] = "it goes here next"
    v["waiting"] = len(fixes)
    if v["open"] and not v["running"] and not v.get("held"):                # the app was shut hard: the picture still says it works
        v["where"] = IDLE
    return count(v)


def fix(v: dict, do: str, item, what: str) -> dict:
    """One click of his, checked against what he sees. item: the step; for "add" the job it goes under, None = the whole job."""
    row = next((r for r in v["items"] if r["id"] == item), None)
    if row is None and not (do == "add" and item is None):
        raise ValueError("The plan has changed meanwhile. Please look again.")
    if do == "add":
        if row and row["stands"] not in LEFT:
            raise ValueError("This step is closed already. Add it under another one, or go back to this one first.")
        return {"do": do, "item": f"new-{time.time_ns()}", "parent": item, "was": row["what"] if row else "", "what": what, "at": time.time()}
    if do in ("drop", "hold", "free") and row["stands"] not in LEFT:
        raise ValueError("This step is closed already.")
    return {"do": do, "item": item, "was": row["what"], "what": "", "at": time.time()}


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
        if do == "add":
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
