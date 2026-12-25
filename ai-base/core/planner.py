"""THE PLANNER: for long jobs that are really 5 to 10 projects. Small jobs need none.
The model gets ONE narrow question at a time with an otherwise empty context; the app puts the answers together, throws out what is no step, sets his yes before every installing, buying, sending and deleting,
and holds the plan in core/trail.py. Near steps in detail, far ones as a headline that is split when its turn comes, with what was learnt until then. Plain code for the tree: core/plantree.py.
The loop: start -> next_item -> (detail False: split) -> brief for a fresh worker -> finish / answer -> next_item ... ; stuck, or a result that changes things: revise."""
from __future__ import annotations

import re

from .plantree import (ACTS, KINDS, LEVELS, MENTIONS, MOST, TELL, above, act_of, answer, blocked, brief, child, closed, finish, gates, get, kids, level, line, may_mean, need,  # noqa: F401 (the loop takes all from here)
                       needed, next_item, question, reach, root, tree, under)
from .trail import cut, flat

SYSTEM = "You help to plan a long job on the user's Windows PC. You answer only the one question. You do not do the work. What you do not know, you do not claim. Answer in English."
SIZES = ("one item", "several small ones", "long job")
PLAN_IT = re.compile(r"\b(?:(?:make|write|draw up|come up with|start with|give me|build)\s+(?:me\s+|us\s+)?(?:a|the)\s+(?:\w+\s+)?plan\b(?!\s+(?:of|b)\b)|plan (?:it|this|that|everything)\b|plan first)", re.I)
JUST_DO = re.compile(r"\b(?:just do (?:it|this|that)|(?:no|without (?:a|any|making a)) plan(?:ning)?\b|(?:don'?t|do not|no need to) (?:make (?:a|any) )?plan\b)", re.I)
NO_STEP = re.compile(r"^\W*(?:(?:make|create|write|draw up|define|develop)\s+(?:a|an|the)?\s*(?:\w+\s+){0,2}plan\b|plan\b|understand\b|think\b|consider\b|get (?:an overview|familiar)\b|familiari[sz]e\b|prepare (?:for|yourself)\b|start (?:the )?(?:work|project|job)\W*$)", re.I)
YOURS = re.compile(r"\b(?:you (?:decide|choose|pick)|decide (?:on|for|yourself|which|what|how)|(?:choose|pick) (?:one|a|the)|up to you|your choice)\b", re.I)      # he gave the choice away: he is not asked for it (12-24)
WHOLE = 200                                           # items of one job: from here on nothing is split any more, so a plan can not grow without end
GENERIC = {"the", "a", "an", "of", "to", "and", "in", "for", "with", "is", "it", "its"}


def text_(most: int) -> dict:
    return {"type": "string", "maxLength": most}


def obj(**props) -> dict:
    return {"type": "object", "required": list(props), "properties": props}


def many(name: str, one: dict, most: int) -> dict:
    return obj(**{name: {"type": "array", "maxItems": most, "items": one}})


INT = {"type": "integer"}
SIZE = obj(why=text_(160), size={"enum": list(SIZES)})
ENDS = many("things", obj(thing=text_(160), seen_by=text_(160)), 6)
THERE = many("there", obj(name=text_(120), use=text_(160)), 8)
UNKNOWN = many("unknown", obj(question=text_(240), why=text_(160)), 3)
HIS = many("his", obj(what=text_(200), **{"is": {"enum": ["a choice only the user can make", *ACTS]}}), 4)
STEP = dict(what=text_(400), short=text_(80), done_when=text_(160), kind={"enum": list(KINDS)}, does={"enum": ["nothing of these", *ACTS]})
KIND_TELL = ("- kind: \"research\" = something is looked up; \"decide\" = a choice that can be made from what was found; \"ask the user\" = only the user can say it; \"install\"; \"make\" = something is written or changed; \"try out\" = something is really run to see whether it works; \"write down\" = a text for later.\n"
             "- does: does this step itself install, buy, send or publish, or delete something?\n")


def steps_shape(most: int, ends: bool) -> dict:
    return many("steps", obj(n=INT, **STEP, needs={"type": "array", "maxItems": 8, "items": INT}, **({"for": {"type": "array", "maxItems": 6, "items": INT}} if ends else {}), detail={"type": "boolean"}), most)


def put(ask, question_: str, shape: dict) -> dict:
    try:
        got = ask(question_, shape, SYSTEM)
    except ValueError:                                # no readable answer: as if it had said nothing
        got = {}
    return got if isinstance(got, dict) else {}


def rows_of(got: dict, name: str) -> list[dict]:
    rows = got.get(name)
    return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []


def ints(row: dict, name: str) -> list[int]:
    rows = row.get(name)
    return [x for x in rows if type(x) is int] if isinstance(rows, list) else []


def say(row: dict, name: str, most: int = 400) -> str:
    return " ".join(str(row.get(name) or "").split())[:most]


# ---------- 1. does it want a plan at all ----------
def big(ask, text: str, trail) -> str:
    """One of SIZES. What the user says about planning wins, then nobody is asked."""
    no, yes = [m.start() for m in JUST_DO.finditer(text)], [m.start() for m in PLAN_IT.finditer(text) if not any(n.start() <= m.start() < n.end() for n in JUST_DO.finditer(text))]
    if yes:                                           # "make a plan and then just do it" = with a plan
        return "long job"
    if no:
        return "several small ones"
    now = "\n".join(f"- {i['short']}" for i in trail.open()[:12])
    got = put(ask, (f"Work that is going on already:\n{now}\n\n" if now else "") + f"The user says:\n\"{cut(text, 6000)}\"\n\nHow big is this? why: a few words, then size:\n"
              "- \"one item\" = one thing to do, to change or to answer; also one question that needs some looking up.\n- \"several small ones\" = a list of things, each of them done in one sitting, and it is clear how. A long list of small things is still this. So is a small program, its test and a text about its result, made from files that are there: they can simply be read.\n"
              "- \"long job\" = really several projects, one built on the other: first it must be found out how it can be done at all, or programs must be chosen and installed, or a large program is built from nothing. The later steps can not be known yet.", SIZE)
    return got["size"] if got.get("size") in SIZES else "several small ones"      # when in doubt no planner: grown() sees it later


def grown(trail, fill: int | None = None, calls: int = 25, fills: int = 2, since: int = 0) -> bool:
    """A job that began small has grown. fill: how often the worker's chat was too full and was clipped (None: counted from the trail). since: the call the job began with."""
    if not trail.open():
        return False
    clipped = fill if fill is not None else sum(e["what"].startswith("CLIPPED") and e["after_call"] >= since for e in trail.events)
    return bool(trail.trips()) and trail.calls - since > calls or clipped >= fills


def begin(trail, text: str) -> dict:
    """The user's words become the top item, as they are."""
    if text not in trail.said:
        trail.said.append(text)
    return child(trail, None, text, short=cut(" ".join(text.split()), 80), his=True, detail=False)


def start(ask, trail, text: str, known: str = ""):
    """All in one for a new message: the top item of the plan, or None when it wants no planner (then trail.heard as always)."""
    if big(ask, text, trail) != "long job":
        return None
    if listed(text):
        return take(trail, text)
    item = begin(trail, text)
    plan(ask, trail, item, known)
    return item


# ---------- 2. the plan ----------
def words(text: str) -> set:
    return set(re.findall(r"\w+", str(text).lower())) - GENERIC


def alike(a: str, b: str) -> bool:
    x, y = words(a), words(b)
    return flat(a) == flat(b) or len(x & y) > 3 and len(x & y) >= .9 * len(x | y)


def said_before(trail, item) -> str:
    """What came out so far, what this item needs first."""
    first = needed(trail, item)
    rest = [x for x in under(trail, root(trail, item)) if x["state"] in ("works", "taken as done") and x not in first and not kids(trail, x) and (x["result"] or x["learnt"])]
    out, room = [], 6000
    for x in [*first, *reversed(rest)]:
        t = f"- {x['id']}. {x['short']}: {cut(x['result'], 500)}" + (f" Learnt: {cut(x['learnt'], 250)}" if x["learnt"] else "")
        if len(t) > room:
            break
        room -= len(t)
        out.append(t)
    return "\n".join(out)


def head(trail, item, known: str = "") -> str:
    top, out = root(trail, item), []
    out.append(f"The user's words:\n\"{cut(top['what'], 5000)}\"")
    if item is not top:
        out.append("The plan of the whole job:\n" + "\n".join(line(x) for x in kids(trail, top)))
    came = said_before(trail, item)
    if came:
        out.append(f"What came out so far:\n{came}")
    if known:
        out.append(f"What the app knows of this computer and folder:\n{cut(known, 5000)}")
    if item is not top:
        out.append(f"Now it is only about THIS PART of the job:\n{item['what']}" + (f"\nIt is done when: {item['done_when']}" if item["done_when"] else ""))
    return "\n\n".join(out)


def sift(rows: list[dict], ends: int, fixed: list[dict], room: int, whole: list[str]) -> tuple[list[dict], list[str]]:
    """The steps that are steps, and what is wrong with the others. Their needs: ("fixed", place) or ("step", the row itself)."""
    why, good, alias = [], [], {}
    ns = [r.get("n") for r in rows]
    if not all(type(n) is int for n in ns) or len(set(ns)) < len(ns):
        ns = [len(fixed) + 1 + k for k in range(len(rows))]
    own = bool(ns) and min(ns) <= len(fixed)          # it began to count at 1 again: then its numbers speak of its own steps only
    at = {n: k for k, n in enumerate(ns)}
    for k, r in enumerate(rows):
        what = say(r, "what")
        twin = next((g for g in good if alike(what, g["what"])), None)
        old = next((f for f in fixed if alike(what, f["what"])), None)
        name = f"step {ns[k]} (\"{cut(what, 60)}\")"
        if len(flat(what)) < 4:
            why.append(f"step {ns[k]}: empty")
        elif twin or old:
            why.append(f"{name}: stands there twice")
            alias[k] = twin or old
        elif any(flat(what) == flat(w) for w in whole):
            why.append(f"{name}: that is the whole again, not a step of it")
        elif NO_STEP.search(what):
            why.append(f"{name}: planning, understanding or thinking is no step: say what is looked up, made or tried, and what is there afterwards")
        elif ends and not any(1 <= x <= ends for x in ints(r, "for")):
            why.append(f"{name}: it serves none of the things that must be there at the end")
        else:
            kind = r.get("kind") if r.get("kind") in KINDS else "make"
            good.append({"what": what, "short": say(r, "short", 80) or cut(what, 80), "done_when": say(r, "done_when", 160), "kind": kind, "does": act_of(kind, what, r.get("does")), "detail": r.get("detail") is not False, "for": ints(r, "for"), "row": k})
            alias[k] = good[-1]

    def leads(k: int, seen: tuple = ()) -> list:
        """A step that was thrown out hands on what it needed itself."""
        if k in alias:
            return [alias[k]]
        return [] if k in seen else [y for x in ints(rows[k], "needs") if x in at for y in leads(at[x], (*seen, k))]
    for g in good:
        g["needs"] = []
        for x in ints(rows[g["row"]], "needs"):
            g["needs"] += [fixed[x - 1]] if not own and 1 <= x <= len(fixed) else leads(at[x]) if x in at else []
    left = [n for n in range(1, ends + 1) if not any(n in g["for"] for g in good)]
    if left and good:
        why.append(f"no step leads to thing {', '.join(map(str, left))}")
    if len(good) > room:
        why.append(f"{len(good)} steps are too many: at most {room}. Put together what belongs together, as headlines")
    if not good:
        why.append("there is no step that can be done")
    return good, why


def ask_steps(ask, before: str, ends: list[dict], fixed: list[dict], room: int, whole: list[str]) -> tuple[list[dict], list[str]]:
    k = len(fixed)
    question_ = before + ("\n\nWhat must be there at the end:\n" + "\n".join(f"thing {n}: {e['thing']} (seen by: {e['seen_by']})" for n, e in enumerate(ends, 1)) if ends else "")
    if fixed:
        question_ += "\n\nThese steps stand already and come first:\n" + "\n".join(f"{n}. {f['what']}" for n, f in enumerate(fixed, 1))
    question_ += (f"\n\nWhich steps come {'after these' if fixed else 'here, in their order'}? At most {room}, fewer is better, up to the finished result. Give only steps that are really needed. Reading files is no step of its own, who makes something reads what he needs.\n- n: the number of the step, begin with {k + 1}.\n"
                  "- what: ONE thing to do, so that somebody understands it who sees only this step. Not \"plan\", \"understand\" or \"prepare\".\n- short: the same in a few words.\n- done_when: what one sees when it is done: a file, an output, an answer.\n" + KIND_TELL +
                  "- needs: the numbers of the steps that must be done before it, [] = none.\n" + ("- for: the numbers of the things at the end that it is needed for.\n" if ends else "") +
                  "- detail: true = it can be done in one sitting with what is known now. false = a headline: it is a project of its own, or what exactly must be done shows only when earlier steps are done. Then it is split later, do not guess its details now.")
    shape = steps_shape(room, bool(ends))
    good, why = sift(rows_of(put(ask, question_, shape), "steps"), len(ends), fixed, room, whole)
    if why:
        again, why2 = sift(rows_of(put(ask, question_ + "\n\nThe last answer was not good:\n" + "\n".join(f"- {w}" for w in why[:8]) + "\nGive the whole list anew.", shape), "steps"), len(ends), fixed, room, whole)
        if min(len(again), room) - len(why2) >= min(len(good), room) - len(why):
            good, why = again, why2
    return good, why


def lay(ask, trail, item, known: str, ends: list[dict]) -> list[dict]:
    """The questions what is not known, what is his, which steps. Then all of it becomes items under this one."""
    before, top = head(trail, item, known), root(trail, item)
    after = "\n\nWhat must be there at the end:\n" + "\n".join(f"- {e['thing']}" for e in ends) if ends else ""
    got = put(ask, f"{before}{after}\n\nWhat must be FOUND OUT before one can say how this is done? Only what really decides the next steps, what must be looked up in the web or tried on this computer, and what does not stand above. NOT what one sees by opening the user's files: who does the work reads them himself. unknown: one entry for each question (question: complete, it must be understood alone; why: what depends on it). "
              "At most 3. Nothing: an empty list.", UNKNOWN)
    old = [x for x in under(trail, top) if x.get("kind") == "research"]
    unknown = []
    for r in rows_of(got, "unknown"):
        q = say(r, "question", 240)
        if len(flat(q)) > 8 and not any(alike(q, x["what"]) for x in [*old, *unknown]) and len(unknown) < 3:
            unknown.append({"what": q, "why": say(r, "why", 160)})
    got = put(ask, f"{before}{after}\n\nWhat of this can only the USER say or allow? One entry each: a choice that is a matter of taste, money or risk and does not stand in the user's words; and everything that would be installed, bought, sent or published, or deleted. Not: what can be looked up or tried. At most 4. Nothing: an empty list.", HIS)
    choices, may = [], {}
    for r in rows_of(got, "his")[:4]:
        w = say(r, "what", 200)
        if len(flat(w)) < 5:
            continue
        if r.get("is") in ACTS and not may_mean(r["is"], w):
            continue                                  # "write convert.py" is nothing he must allow
        if r.get("is") in ACTS:
            may.setdefault(r["is"], []).append(w)
        elif len(choices) < 2 and not YOURS.search(top["what"]) and not any(alike(w, x["what"]) for x in under(trail, top) if x.get("kind") == "ask the user"):
            choices.append(w)
    fixed = [{"what": u["what"], "short": cut(u["what"], 80), "done_when": "the question is answered, and it is said where that was found" + (f" ({u['why']})" if u["why"] else ""), "kind": "research", "needs": []} for u in unknown]
    fixed += [{"what": f"Ask the user: {c}", "short": f"Ask the user: {cut(c, 65)}", "done_when": "the user has answered", "kind": "ask the user", "needs": list(fixed[:len(unknown)])} for c in choices]
    room = max(5, MOST - len(fixed))
    steps, why = ask_steps(ask, before, ends, fixed, room, [top["what"], item["what"]])
    if why:
        trail.event("the plan is not all good, the rest is taken: " + "; ".join(why)[:400])
    if len(steps) > room:                             # nothing is lost: the far ones become one headline
        rest = steps[room - 1:]
        fold = {"what": "The rest, in this order: " + "; ".join(s["short"] for s in rest), "short": f"The rest ({len(rest)} steps)", "done_when": rest[-1]["done_when"], "kind": "make", "does": "", "detail": False, "for": [n for s in rest for n in s["for"]], "needs": [steps[room - 2]]}
        for s in steps:
            s["needs"] = [fold if any(x is y for y in rest) else x for x in s["needs"]]
        steps = [*steps[:room - 1], fold]
    missing = [e for n, e in enumerate(ends, 1) if steps and not any(n in s["for"] for s in steps)]
    steps += [{"what": e["thing"], "short": cut(e["thing"], 80), "done_when": e["seen_by"], "kind": "make", "does": "", "detail": False, "for": [], "needs": [steps[-1]]} for e in missing[:2]]
    if not steps and not fixed and not may:
        item["detail"] = True
        return []
    if not steps:                                     # it knows only the questions: the work itself is laid out when they are answered
        steps = [{"what": f"The work itself, with what was found out: {cut(item['what'], 300)}", "short": "The work itself, with what was found out", "done_when": item["done_when"], "kind": "make", "does": act_of("make", item["what"]), "detail": False, "for": [], "needs": []}]
    if len(steps) == 1 and not fixed and not may and not steps[0]["does"] and (item is top or alike(steps[0]["what"], item["what"]) or steps[0]["detail"]):
        item["detail"] = True                         # one step is no plan: it is done as it is
        return []
    return grow(trail, item, fixed, steps, may)


def grow(trail, item, fixed: list[dict], steps: list[dict], may: dict) -> list[dict]:
    made, asked = {}, [f for f in fixed]
    for s in [*fixed, *steps]:
        made[id(s)] = child(trail, item, s["what"], s["kind"], short=s["short"], done_when=s["done_when"], does=s.get("does", ""), detail=s.get("detail", True) or level(trail, item) + 1 >= LEVELS)
    for s in [*fixed, *steps]:
        me = made[id(s)]
        for x in s["needs"]:
            if id(x) in made:
                need(trail, me, made[id(x)]["id"])
    for s in steps:                                   # what must be found out comes first, also when the model forgot to say so
        if not made[id(s)]["needs"]:
            for f in asked:
                need(trail, made[id(s)], made[id(f)]["id"])
    for f in asked:
        n = made[id(f)]["id"]
        if steps and not any(n in reach(trail, made[id(s)]["needs"]) for s in steps):
            need(trail, next((made[id(s)] for s in steps if s["kind"] in ("make", "install", "decide")), made[id(steps[0])]), n)
    gates(trail, item, may)
    item["detail"] = False
    rows = kids(trail, item)
    trail.event(f"PLAN for item {item['id']} ({item['short']}): {len(rows)} steps")
    return rows


def plan(ask, trail, item, known: str = "") -> list[dict]:
    """The fixed questions, one at a time. known: what the app knows: the listing of the folder, the system. Returns the new items; [] = no plan needed, the item is done as it is."""
    did = "\n".join(r["text"] for r in trail.rows[-60:])
    known = "\n".join(x for x in (known, f"What was done already, oldest first:\n{cut(did, 5000)}" if did else "") if x)
    before = head(trail, item, known)
    got = put(ask, f"{before}\n\nWhat must exist at the END, when all of this is done? things: one entry for each thing the user really asked for (thing: what it is; seen_by: how one sees that it is there and works: a file, a command and its output). Only results, no steps on the way, nothing the user did not ask for. At most 6, often it is 1.", ENDS)
    ends = []
    for r in rows_of(got, "things"):
        if len(flat(say(r, "thing", 160))) > 3 and not any(alike(say(r, "thing", 160), e["thing"]) for e in ends) and len(ends) < 6:
            ends.append({"thing": say(r, "thing", 160), "seen_by": say(r, "seen_by", 160)})
    if ends and not item["done_when"]:
        item["done_when"] = cut("; ".join(e["seen_by"] or e["thing"] for e in ends), 400)
    if known:
        got = put(ask, f"{before}\n\nWhat of this is THERE already and can be used for the job? there: one entry each (name: copied exactly as it stands above, a file, a folder or a program; use: what it is good for here). Nothing that fits: an empty list.", THERE)
        there = [r for r in rows_of(got, "there") if len(flat(say(r, "name"))) > 2 and flat(say(r, "name")) in flat(known)]      # only what really stands there
        item["there"] = [f"{say(r, 'name', 120)}: {say(r, 'use', 160)}" for r in there[:8]]
        if item["there"]:
            known = cut(known, 2500) + "\nOf use for the job: " + "; ".join(item["there"])
    return lay(ask, trail, item, known, ends)


# ---------- 3. a headline has its turn ----------
def split(ask, trail, item, known: str = "") -> list[dict]:
    """The same for one item, with what was learnt until now. [] = it is done as it is."""
    if level(trail, item) >= LEVELS or item.get("kind") == "ask the user" or len(under(trail, root(trail, item))) >= WHOLE:
        item["detail"] = True
        return []
    if any(not closed(k) for k in kids(trail, item)):
        return []
    for k in kids(trail, item):                       # all its old steps were dropped: they are kept, but do not count
        k["gone"] = True
    root_ = root(trail, item)
    return lay(ask, trail, item, "\n".join(x for x in (known, "Of use for the job: " + "; ".join(root_["there"]) if root_.get("there") else "") if x), [])


# ---------- 5. it goes otherwise ----------
def revise(ask, trail, item, why: str) -> list[dict]:
    """The item is stuck, he said no, or its result changes things. Only open items change; done ones never, the user's own words never. Returns what changed.
    A stuck item for which nothing changes becomes a question to the user, so the job never turns in a circle."""
    top, stuck = root(trail, item), not closed(item)
    all_ = {x["id"]: x for x in under(trail, top)}
    free = {n for n, x in all_.items() if not closed(x) and not x.get("his")}
    if stuck:
        item["tried"] = [*item.get("tried", []), cut(why, 300)][-3:]
    shape = many("changes", obj(id=INT, do={"enum": ["change", "drop", "add before", "add after"]}, why=text_(160), **STEP, detail={"type": "boolean"}), 8)
    question_ = (f"{head(trail, top)}\n\nThe whole plan with its numbers:\n" + "\n".join("  " * (level(trail, x) - 2) + line(x) for x in all_.values()) + f"\n\nItem {item['id']} ({item['what']}) " + ("does not go on" if stuck else "is done") + f":\n{cut(why, 1500)}\n\n"
                 "Which OPEN items must change because of this? changes: only what is really needed, one entry each.\n- id: the number of the item. do: \"change\" = it is done in another way (give what, short, done_when anew); \"drop\" = nobody needs it any more; \"add before\" or \"add after\" = a new item next to this one.\n- why: the reason.\n" + KIND_TELL +
                 "- detail: false = a headline that is split later.\n" + ("Do not give the same way again that did not work." if stuck else "When the plan still fits: an empty list."))

    def look(rows: list[dict]) -> tuple[list[dict], list[str]]:
        good, bad, open_ = [], [], [x["what"] for x in all_.values() if not closed(x)]
        for r in rows[:8]:
            n, do, what = r.get("id"), r.get("do"), say(r, "what")
            x = all_.get(n) if type(n) is int else None
            if not x or do not in ("change", "drop", "add before", "add after"):
                bad.append(f"there is no item {n} to change")
            elif do in ("change", "drop") and closed(x) or do == "add before" and closed(x):
                bad.append(f"item {n} is done and stays")
            elif do in ("change", "drop") and n not in free:
                bad.append(f"item {n} stands in the user's own words and stays")
            elif do == "change" and x.get("kind") == "ask the user":
                bad.append(f"item {n} is a question to the user and stays")
            elif do in ("change", "drop") and any(g["id"] == n and g["do"] in ("change", "drop") for g in good):
                bad.append(f"item {n} is named twice")
            elif do == "change" and any(k["state"] in ("works", "taken as done") for k in under(trail, x)):
                bad.append(f"item {n} is half done: change its open parts")
            elif do != "drop" and (len(flat(what)) < 4 or NO_STEP.search(what)):
                bad.append(f"item {n}: \"{cut(what, 60)}\" is nothing that can be done")
            elif do != "drop" and any(alike(what, y) for y in [*open_, *(g["what"] for g in good if g["do"] != "drop"), top["what"]]):
                bad.append(f"item {n}: \"{cut(what, 60)}\" stands there already")
            else:
                good.append({**r, "what": what, "why": say(r, "why", 160) or cut(why, 160)})
        return good, bad
    good, bad = look(rows_of(put(ask, question_, shape), "changes"))
    if bad:
        again, bad2 = look(rows_of(put(ask, question_ + "\n\nThe last answer was not good:\n" + "\n".join(f"- {b}" for b in bad) + "\nGive all changes anew.", shape), "changes"))
        good = again if len(again) - len(bad2) >= len(good) - len(bad) else good
    changed = []
    for r in good:
        x, kind = all_[r["id"]], r.get("kind") if r.get("kind") in KINDS else "make"
        if closed(x) and r["do"] != "add after":      # went with its parent a moment ago
            continue
        new = {"short": say(r, "short", 80) or cut(r["what"], 80), "done_when": say(r, "done_when", 160), "does": act_of(kind, r["what"], r.get("does")), "detail": r.get("detail") is not False}
        if r["do"] == "drop":
            for y in [x, *under(trail, x)]:
                if not closed(y):
                    y.update(state="dropped", result=f"dropped: {r['why']}")
        elif r["do"] == "change":
            for k in kids(trail, x):
                k["gone"] = True
            shut = [g for g in (get(trail, n) for n in x["needs"]) if g and g.get("act") and g["allowed"] is False]
            x.update(new, was=[*x.get("was", []), x["what"]], what=r["what"], kind=kind, state="not started", changed_because=r["why"])
            x["does"] = x["does"] or (shut[0]["act"] if shut else "")      # after a no he sees the other way before it is gone
            x["needs"] = [n for n in x["needs"] if n not in {g["id"] for g in shut}]
        else:
            up, rows = get(trail, x["parent"]), kids(trail, get(trail, x["parent"]))
            if sum(not closed(k) for k in rows) >= MOST + 4 or len(under(trail, top)) >= WHOLE:
                continue
            place, late = x.get("order", x["id"]), r["do"] == "add after"
            beside = [k.get("order", k["id"]) for k in rows if (k.get("order", k["id"]) > place if late else k.get("order", k["id"]) < place)]
            order = (place + (min(beside) if late else max(beside))) / 2 if beside else place + (1 if late else -1)
            y = child(trail, up, r["what"], kind, order=order, **new, added_because=r["why"])
            if late:
                wait = [k for k in rows if x["id"] in k.get("needs", []) and not closed(k)]
                need(trail, y, x["id"])
                for k in wait:
                    need(trail, k, y["id"])
            else:
                for n in x["needs"]:
                    if not (get(trail, n).get("act") and get(trail, n)["allowed"] is False):
                        need(trail, y, n)
                need(trail, x, y["id"])
            x = y
        changed.append(x)
    for x in under(trail, top):                       # a question for his yes that was dropped: who still needs one gets a new one
        x["needs"] = [n for n in x.get("needs") or [] if closed(x) or not (get(trail, n) and get(trail, n).get("act") and get(trail, n)["state"] == "dropped")]
    for up in [top, *under(trail, top)]:
        if kids(trail, up) and not closed(up):
            gates(trail, up)
    if changed:
        trail.event(f"PLAN changed after item {item['id']} ({cut(why, 120)}): " + "; ".join(f"{x['id']} {'dropped' if x['state'] == 'dropped' else x['short']}" for x in changed))
    helped = closed(item) or any(x is item or x["id"] in item.get("needs", []) for x in changed) and item not in blocked(trail)
    if stuck and not helped:                          # also when only others were changed: this one stands where it stood
        changed.append(ask_him(trail, item, why)) if item["parent"] else None
    return changed


def ask_him(trail, item, why: str) -> dict:
    """Nobody knows how it goes on. After a no he is asked once more, his yes then counts; a second no and the step is dropped, so nobody is asked for ever."""
    shut = [g for g in (get(trail, n) for n in item["needs"]) if g and g.get("act") and g["allowed"] is not True and closed(g)]
    twice = [g for g in shut if g["act"] in item.get("noes", [])]
    if twice:
        for x in [item, *under(trail, item)]:
            if not closed(x):
                x.update(state="dropped", result=f"dropped: the user did not allow it: {cut(twice[-1]['result'], 200)}")
        trail.event(f"item {item['id']} dropped: he did not allow it")
        return item
    order, up = item.get("order", item["id"]) - .5, get(trail, item["parent"])
    if shut:
        act = shut[-1]["act"]
        item["noes"] = [*item.get("noes", []), act]
        q = child(trail, up, f"You answered \"{cut(shut[-1]['result'], 200)}\". No other way was found. Shall this be done all the same, or be left out? {item['what']}", "ask the user", order=order, short=f"Ask again: {cut(item['short'], 65)}", done_when="the user said yes or no", act=act)
        item["needs"] = [n for n in item["needs"] if n != shut[-1]["id"]]
    else:
        q = child(trail, up, f"\"{item['short']}\" does not go on: {cut(why, 400)} How shall it go on?", "ask the user", order=order, short=f"Ask the user: how shall \"{cut(item['short'], 45)}\" go on?", done_when="the user has answered")
    need(trail, item, q["id"])
    trail.event(f"nobody knows how item {item['id']} goes on: the user is asked")
    return q


# ---------- 6. he brings a plan ----------
MARK = re.compile(r"^(\s*)(?:(?:step|phase|part)\s+\d+\s*[:.)-]|\d+(?:\.\d+)*[.):](?=\s)|\d+(?:\.\d+)+(?=\s)|[-*\u2022])\s+(.+?)\s*$", re.I)
HEAD = re.compile(r"^\s*#{1,6}\s+(.+?)\s*#*\s*$")
KIND_OF = (("ask the user", r"^\W*ask (?:me|the user|him|her|them)\b"), ("install", r"^\W*(?:download and )?install\b"), ("research", r"^\W*(?:research|find out|look up|search|investigate|compare)\b"), ("decide", r"^\W*(?:decide|choose|pick|select)\b"),
           ("try out", r"^\W*(?:try|test|run|check|verify)\b"), ("write down", r"^\W*(?:write down|document|note)\b"))


def listed(text: str) -> list[dict]:
    """A clean list: [{deep, what, box}], the first entry (deep -1) is what stands before it. [] = it is no clean list."""
    rows, before, code, loose, heads = [], [], False, 0, 0
    for raw in str(text).replace("\t", "    ").split("\n"):
        fence, m, h = raw.strip().startswith("```"), MARK.match(raw), HEAD.match(raw)
        if h and not code:
            rows.append({"deep": 0, "what": h[1], "head": True})
            heads = 1
        elif m and not code and not fence:
            rows.append({"deep": heads + len(m[1]) / 100, "what": m[2], "head": False})
        elif raw.strip():
            if not rows:
                before.append(raw.strip())
            else:                                     # goes with the step above it, nothing of his is lost
                rows[-1]["what" if not rows[-1]["head"] else "about"] = (rows[-1].get("what" if not rows[-1]["head"] else "about", "") + "\n" + raw.strip()).strip()
                loose += not raw.startswith("  ") and not code and not fence
        code ^= fence
    while rows and rows[0]["head"] and (len(rows) == 1 or rows[1]["head"]):       # a title
        before.insert(0, rows.pop(0)["what"])
    steps = [r for r in rows if not r["head"]]
    if len(steps) < 3 or loose > len(steps) / 2 or len(" ".join(before)) > 1500:
        return []
    return [{"deep": -1, "what": "\n".join(before)}, *rows]


def take(trail, text: str, parent=None) -> dict | None:
    """A finished plan, from the user or a big model the user has. His words stay. Returns the item the steps lie under. A clean list asks nobody; free text is cut up by the model, and only what really stands in it is taken. None: nothing found."""
    rows = listed(text)
    if not rows:
        got = put(trail.ask, f"This is a finished plan:\n\"{cut(text, 12000)}\"\n\nCut it into its steps, in their order. steps: one entry each, COPIED exactly from the text, word for word, nothing left out that belongs to the step, nothing added.", many("steps", obj(words=text_(600)), 25))
        seen, rows = [], [{"deep": -1, "what": ""}]
        for r in rows_of(got, "steps"):
            w = str(r.get("words") or "").strip()
            if len(flat(w)) > 5 and flat(w) in flat(text) and flat(w) not in seen:
                seen.append(flat(w))
                rows.append({"deep": 0, "what": w, "head": False})
        if len(rows) < 3:
            return None
    if text not in trail.said:
        trail.said.append(text)
    top = parent or child(trail, None, rows[0]["what"] or "The plan that the user gave", short=cut(" ".join((rows[0]["what"] or "The plan that the user gave").split()), 80), his=True, detail=False)
    way = [(-1, top)]
    for r in rows[1:]:
        while len(way) > 1 and way[-1][0] >= r["deep"]:
            way.pop()
        up, before = way[-1][1], kids(trail, way[-1][1])
        box = re.match(r"\[([ xX])\]\s+", r["what"])
        what = r["what"][box.end():] if box else r["what"]
        kind = next((k for k, p in KIND_OF if re.search(p, what, re.I)), "make")
        seen_by = re.search(r"\bdone when:?\s*(.+)", what, re.I)
        x = child(trail, up, what + ("\n" + r["about"] if r.get("about") else ""), kind, short=cut(what.split("\n")[0], 80), done_when=seen_by[1].strip() if seen_by else "", does=act_of(kind, what), his=True, needs=[before[-1]["id"]] if before else [])
        if box and box[1] in "xX":
            x.update(state="taken as done", result="it was ticked in the plan already")
        way.append((r["deep"], x))
    for up in [top, *under(trail, top)]:
        if kids(trail, up):
            up["detail"] = False
            gates(trail, up)
    trail.event(f"a finished plan was taken: {len(under(trail, top))} items")
    return top
