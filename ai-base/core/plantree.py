"""THE PLAN AS A TREE, plain code without any model (core/planner.py asks the questions). The plan lies in core/trail.py: items inside items.
In here: what comes next, when a parent is finished, his yes or no before something is installed, bought, sent or deleted, and the short note for a worker with a fresh chat."""
from __future__ import annotations

import re

from .trail import NOTE, cut, flat

KINDS = ("research", "decide", "ask the user", "install", "make", "try out", "write down")
LEVELS, MOST = 4, 10                                  # his item is level 1; children of one item
CLOSED = ("works", "taken as done", "dropped")
ACTS = ("installs", "buys", "sends or publishes", "deletes")
MAY = {"installs": "May this be installed?", "buys": "May this be bought or paid?", "sends or publishes": "May this be sent or published?", "deletes": "May this be deleted?"}
VERB = r"(?:^\W*|\b(?:and|then)\s+|[,;:]\s*)(?:please\s+)?"
DOES = {"installs": re.compile(VERB + r"(?:un|re)?install\b", re.I), "buys": re.compile(VERB + r"(?:buy|purchase|pay|subscribe)\b", re.I),
        "sends or publishes": re.compile(VERB + r"(?:send|publish|upload|deploy|post|e-?mail|push)\b", re.I), "deletes": re.compile(VERB + r"(?:delete|erase|wipe|remove (?:the |all |old |every )*(?:\w+ )?(?:files?|folders?|duplicates?|copies|photos?))\b", re.I)}
MENTIONS = {"installs": r"\binstall", "buys": r"\b(?:buy|buying|bought|pay|paying|purchas)", "sends or publishes": r"\b(?:send|sent|publish|upload|deploy)", "deletes": r"\b(?:delet|eras|wip)"}
# the model called "Write convert.py" an installing step (12-24 15:38): its word counts only when something in the text could mean it
COULD = re.compile(r"install|download|set ?up|\bget\b|\badd\b|package|librar|driver|plugin|\bpip\b|\bnpm\b|winget|\buv\b", re.I)

FALSE = re.compile(r"^\W*(?:write|make|create|build|run|read|parse|convert|test|check)\b", re.I)


def may_mean(act: str, what: str) -> bool:
    """The model said "Write convert.py" installs and deletes something (12-24): writing, reading and running count only when the text itself says so."""
    return bool(COULD.search(what)) if act == "installs" else not FALSE.search(what) or bool(re.search(MENTIONS[act], what, re.I))


YES = re.compile(r"^\W*(?:(?:yes|yeah|yep|ok|okay|sure|do it|fine|allowed|ja|agreed|please do)\b|go(?: ahead| on| for it)?\W*$)", re.I)
BUT = re.compile(r"\b(?:but|not|no|only|except|without|wait|later|if|aber|nicht|nur)\b|n't\b|\?", re.I)
TELL = {"research": "Find the answer and say where you found it. Install and change nothing for it.", "decide": "Choose with the results above and say why.", "install": "Install only what the user allowed. Run it once and see that it starts.",
        "make": "Make it, run it once and look at what comes out.", "try out": "Really run it and look at what comes out. When something is missing, say exactly what.", "write down": "Write it into a file and say which.", "ask the user": "Only the user can answer this."}


# ---------- the tree ----------
def get(trail, n):
    return next((i for i in trail.items if i["id"] == n), None)


def kids(trail, item) -> list[dict]:
    """In the order of the plan. item None: the top ones."""
    up = item["id"] if item else None
    return sorted((i for i in trail.items if i["parent"] == up and not i["trip"] and not i.get("gone")), key=lambda i: (i.get("order", i["id"]), i["id"]))


def above(trail, item) -> list[dict]:
    """Its parents, the nearest first."""
    out = []
    while item and item["parent"] and len(out) < 50:
        item = get(trail, item["parent"])
        if item:
            out.append(item)
    return out


def root(trail, item) -> dict:
    return ([item] + above(trail, item))[-1]


def level(trail, item) -> int:
    return len(above(trail, item)) + 1


def under(trail, item) -> list[dict]:
    """Everything inside it, in the order of the plan."""
    return [x for k in kids(trail, item) for x in (k, *under(trail, k))]


def closed(item) -> bool:
    return item["state"] in CLOSED


def reach(trail, ids) -> set:
    """All that must be done before, also what those need."""
    seen, todo = set(), list(ids)
    while todo:
        n = todo.pop()
        if n not in seen and get(trail, n):
            seen.add(n)
            todo += get(trail, n).get("needs") or []
    return seen


def need(trail, item, n) -> bool:
    """item needs n. A need that would go in a circle, or to nothing, is left out."""
    if n in item["needs"]:
        return True
    if n == item["id"] or not get(trail, n) or item["id"] in reach(trail, [n]):
        return False
    item["needs"].append(n)
    return True


def child(trail, parent, what: str, kind: str = "make", order=None, **more) -> dict:
    rows = kids(trail, parent)
    more = {"done_when": "", "detail": True, "act": "", "does": "", "allowed": None, "needs": [], **more}
    more["short"] = cut(more.get("short") or what, 80)
    return trail.add(what, parent=parent["id"] if parent else None, kind=kind if kind in KINDS else "make", planned=True, order=order if order is not None else (max((k.get("order", k["id"]) for k in rows), default=0) + 1), **more)


# ---------- what comes next ----------
def met(trail, n) -> bool:
    x = get(trail, n)
    return x is None or (x.get("allowed") is True if x.get("act") else closed(x))      # a question for his yes that was dropped is no yes


def ready(trail, item) -> bool:
    return all(met(trail, n) for n in item.get("needs") or [])


def close_parents(trail) -> None:
    for item in reversed(trail.items):                # children stand behind their parents
        rows = [] if item["trip"] or closed(item) else kids(trail, item)
        if not rows or not all(closed(k) for k in rows):
            continue
        did = [k for k in rows if k["state"] != "dropped"]
        if did:
            item["state"] = "works" if all(k["state"] == "works" for k in did) else "taken as done"
            item["result"] = cut("; ".join(f"{k['short']}: {k['result']}" for k in did if k["result"] and not k.get("act")), 600)
            item["learnt"] = cut(" | ".join(k["learnt"] for k in did if k["learnt"]), 400)
        elif item["parent"] and not item.get("his"):
            item["state"], item["result"] = "dropped", "dropped: all its steps were dropped"


def next_item(trail, skip=()):
    """The first open item whose needs are done, the deepest one. None: all is done, or everything waits (blocked, skip). skip: ids that wait for him, so that the rest goes on."""
    close_parents(trail)

    def walk(item, strict: bool):
        for k in kids(trail, item):
            if closed(k) or k["id"] in skip or strict and not ready(trail, k):
                continue
            rows = kids(trail, k)
            if not rows or all(closed(x) for x in rows):
                return k
            got = walk(k, strict)
            if got:
                return got
        return None
    got = walk(None, True)
    if not got and not skip and not blocked(trail):
        got = walk(None, False)                       # needs that go in a circle must not stop the job
        if got:
            trail.event(f"the needs go in a circle: item {got['id']} is taken all the same")
    return got


def blocked(trail) -> list[dict]:
    """Open items that he did not allow: they want planner.revise with his words as the reason."""
    out = []
    for i in trail.items:
        if not i["trip"] and not i.get("gone") and not closed(i):
            for g in (get(trail, n) for n in i.get("needs") or []):
                if g and g.get("act") and g.get("allowed") is not True and (g["allowed"] is False or closed(g)):
                    out.append(i)
                    break
    return out


def finish(trail, item, result: str, learnt: str = "", shown: bool = True) -> None:
    """The app says so, not the worker. shown: something in the record shows it."""
    if item.get("act"):
        raise ValueError("only the user can answer this: use answer()")
    item.update(state="works" if shown else "taken as done", result=str(result).strip(), learnt=str(learnt).strip())
    trail.event(f"item {item['id']} done: {item['short']}")
    close_parents(trail)


def answer(trail, item, text: str) -> bool:
    """His answer to an "ask the user" item, his words kept. False: he did not simply say yes, what needs it stays shut (blocked)."""
    text = str(text).strip()
    if not text:
        return False
    yes = bool(YES.search(text)) and not BUT.search(text)
    item["asked"] = question(trail, item)             # his yes is for this and nothing else
    item.update(state="works", result=text)
    if item.get("act"):
        item["allowed"] = yes
    trail.event(f"he answered item {item['id']} ({item['short']}): {text}")
    close_parents(trail)
    return yes or not item.get("act")


def question(trail, item) -> str:
    """What he is shown: the question and what was found out for it."""
    known = [f"- {x['short']}: {cut(x['result'], 300)}" for x in (get(trail, n) for n in item.get("needs") or []) if x and x["result"]]
    more = [f"- {k['what']}" for k in trail.items if item.get("act") and item["id"] in (k.get("needs") or []) and k.get("does") == item["act"] and not closed(k) and k["what"] not in item["what"]]
    return item["what"] + ("\nIt is also for:\n" + "\n".join(more) if more else "") + ("\nKnown so far:\n" + "\n".join(known) if known else "")


# ---------- his yes ----------
def act_of(kind: str, what: str, does: str = "") -> str:
    """Does this step install, buy, send or delete? The model's word or the app's own look: asked once too often is better."""
    if kind in ("research", "decide", "ask the user", "write down"):
        return ""
    if kind == "install":
        return "installs"
    return does if does in ACTS and may_mean(does, what) else next((a for a, p in DOES.items() if p.search(what)), "")


def names(text: str) -> set:
    """Names of programs and the like: capital letters inside a sentence, or digits and signs in the word."""
    found = re.findall(r"[A-Za-z][\w+#-]*", re.sub(VERB + r"[A-Za-z]+", " ", str(text)))
    first = re.search(r"\binstall\s+([\w+#-]+)", str(text), re.I)       # "install pyghidra"
    plain = first and first[1].lower() not in ("the", "a", "an", "it", "its", "them", "all", "what", "both", "chosen", "tools", "programs", "packages", "everything", "missing", "needed", "required", "dependencies")
    return ({first[1].lower()} if plain else set()) | {w.lower() for w in found if len(w) > 2 and (w[0].isupper() or re.search(r"[\d_-]", w))} - {"the", "windows", "powershell"}


def covered(trail, item, act: str) -> bool:
    ids = reach(trail, item["needs"])
    for up in above(trail, item):
        ids |= reach(trail, up.get("needs") or [])
    for g in (get(trail, n) for n in ids):
        if g.get("act") != act or g["allowed"] is False:
            continue
        text = flat(g.get("asked", "") + g["result"])
        if not closed(g) if g["allowed"] is None else all(flat(n) in text for n in names(item["what"])):
            if g["parent"] == item["parent"] and need(trail, item, g["id"]) or g["parent"] != item["parent"] and g["allowed"]:
                return True                           # tied to it directly: a step between them may be dropped later
    return False


def refused(trail, item, act: str) -> bool:
    """He said no to it, and it has not changed since: it is blocked, a second question would be the same one."""
    return any(g and g.get("act") == act and g["allowed"] is False for g in (get(trail, n) for n in item["needs"]))


def gates(trail, parent, said: dict | None = None) -> None:
    """Before the first step that installs, buys, sends or deletes stands a question to him. said: {act: [what the model said he must allow]}."""
    rows = kids(trail, parent)
    for act in ACTS:
        todo = [k for k in rows if not closed(k) and k.get("does") == act and not refused(trail, k, act) and not covered(trail, k, act)]
        if not todo and (said or {}).get(act) and not any(k.get("does") == act or k.get("act") == act for k in rows):
            todo = [k for k in rows if not closed(k) and k.get("kind") in ("make", "install", "try out")]        # it said so, but no step says which one it is: all of them wait
        if not todo:
            continue
        there = next((k for k in rows if k.get("act") == act and not closed(k)), None)
        if there and all(need(trail, k, there["id"]) for k in todo):
            continue
        ids = {k["id"] for k in todo}
        needs = [n for n in todo[0]["needs"] if not reach(trail, [n]) & ids]
        text = "; ".join(dict.fromkeys([k["what"] for k in todo if k["does"] == act] + (said or {}).get(act, [])))
        g = child(trail, parent, f"{MAY[act]} {text}", "ask the user", order=todo[0].get("order", todo[0]["id"]) - .5, short=f"{MAY[act]} {'; '.join(k['short'] for k in todo if k['does'] == act) or text}", done_when="the user said yes or no", act=act, needs=needs)
        for k in todo:
            need(trail, k, g["id"])


# ---------- to be read ----------
SIGN = {"works": "[done]", "taken as done": "[done, not shown]", "dropped": "[dropped]"}


def line(item) -> str:
    return f"{item['id']}. {SIGN.get(item['state'], '[open]')} {cut(item['short'], 90)}"


def tree(trail) -> str:
    """The whole plan to be read by a person."""
    out = []

    def walk(item, deep: int) -> None:
        for k in kids(trail, item):
            pad = "    " * deep
            out.append(f"{pad}{line(k)}  ({k.get('kind', 'his words')}{', headline only' if k.get('detail') is False and not kids(trail, k) and not closed(k) else ''}{', needs ' + ', '.join(map(str, k['needs'])) if k.get('needs') else ''})")
            if k["done_when"]:
                out.append(f"{pad}      done when: {k['done_when']}")
            if k["result"] and not kids(trail, k):
                out.append(f"{pad}      => {k['result']}" + (f" | learnt: {k['learnt']}" if k["learnt"] else ""))
            walk(k, deep + 1)
    walk(None, 0)
    return "\n".join(out)


def outline(trail, item, most: int) -> str:
    """One line for each item: the top ones, opened up only on the way to this one. Too long: the far ends go first."""
    way = {x["id"] for x in [item, *above(trail, item)]}
    rows, at = [], 0

    def walk(up, deep: int) -> None:
        nonlocal at
        for k in kids(trail, up):
            if k["id"] == item["id"]:
                at = len(rows)
            rows.append("  " * deep + line(k) + ("   <== YOU ARE HERE" if k["id"] == item["id"] else ""))
            if k["id"] in way:
                walk(k, deep + 1)
    walk(root(trail, item), 0)
    lo, hi = 0, len(rows)
    while hi - lo > 1 and sum(len(r) + 1 for r in rows[lo:hi]) > most:
        if at - lo > hi - 1 - at:
            lo += 1
        else:
            hi -= 1
    return "\n".join([*([f"({lo} lines before)"] if lo else []), *rows[lo:hi], *([f"({len(rows) - hi} lines after)"] if hi < len(rows) else [])])


def needed(trail, item) -> list[dict]:
    """The items whose results it needs: its own needs first, then those of its parents."""
    ids = [n for x in [item, *above(trail, item)] for n in x.get("needs") or []]
    return [x for x in (get(trail, n) for n in dict.fromkeys(ids)) if x and x["state"] in ("works", "taken as done")]


def brief(trail, item, tokens: int = 1200) -> str:
    """All that a worker with a FRESH chat needs for this one item."""
    room, top = tokens * 3 - 100, root(trail, item)
    end = [f"\nYOUR STEP NOW, only this one: {cut(item['what'], 700)}"]
    if item["done_when"]:
        end.append(f"Done when: {cut(item['done_when'], 250)}")
    if item.get("tried"):
        end.append("Tried before: " + cut(" | ".join(item["tried"]), 300))
    end.append(f"{TELL.get(item.get('kind'), 'Do it and look at what comes out.')} When it is done, stop and say what came out. The app gives the next step.")
    end = "\n".join(end)
    his = f"{NOTE} One step of a longer job. The user's words:\n\"{cut(top['what'], 1000)}\""
    left = room - len(end) - len(his) - 600
    results, learnt, use = [], [], int(left * .6)
    for x in needed(trail, item):
        text = f"- {x['id']}. {cut(x['short'], 80)}: {cut(x['result'], 500)}" + (f" Learnt: {cut(x['learnt'], 250)}" if x["learnt"] else "")
        if use - len(text) < 0:
            results.append(f"- {x['id']}. {cut(x['short'], 60)}: {cut(x['result'], 90)}"[:max(0, use)])
            use -= len(results[-1])
            continue
        results.append(text)
        use -= len(text) + 1
    have = {x["id"] for x in needed(trail, item)}
    for x in reversed(under(trail, top)):
        if x["learnt"] and x["id"] not in have and not kids(trail, x) and len(x["learnt"]) + 3 < use:
            learnt.insert(0, f"- {x['learnt']}")
            use -= len(x["learnt"]) + 3
    said = [x for x in under(trail, top) if x.get("kind") == "ask the user" and not x.get("act") and x["result"] and x["id"] not in have and x["state"] == "works"]
    his += "".join(f"\nAsked: {cut(x['short'], 80)} The user answered: \"{cut(x['result'], 150)}\"" for x in said[-4:])
    left = room - len(end) - len(his)
    middle = ("\nWhat came out before, for this step:\n" + "\n".join(r for r in results if r) if any(results) else "") + ("\nAlso learnt on the way:\n" + "\n".join(learnt) if learnt else "")
    plan = outline(trail, item, max(200, left - len(middle) - 120)) if item is not top else ""
    return his + (f"\n\nThe plan:\n{plan}" if plan else "") + ("\n" + middle if middle else "") + "\n" + end
