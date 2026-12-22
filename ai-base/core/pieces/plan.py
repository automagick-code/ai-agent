"""A workflow as the user sees and makes it on the Pieces page: rows of the short list (twelve.py), of own pieces and tools, and "repeat" boxes.
fold: saved rows of real pieces -> that plan. unfold: the plan -> real rows, each marked with what it was made from ("shown", which chain.check does
not look at), so an opened workflow looks the way it was made.

A plan row: {use, what} or {loop: [rows], until: passed | yes, max, ask?, detour?} or {each: [rows], max}. keep: the real rows of an older workflow
this row stands for; they stay as they are, only their words follow."""
from __future__ import annotations

import copy
import re

from . import cards as store
from . import chain, insides, twelve
from .piece_words import SHOWN_AS, USES, title_of

RIGHT = "Is this right? Yes, or what has to change."


# ---------- there and back ----------
def fold(rows: list[dict], cards: dict) -> list[dict]:
    out, marks = [], []                               # marks: the number in "shown" of each row of out
    for row in rows if isinstance(rows, list) else []:
        shown = row.get("shown") if isinstance(row, dict) else None
        if isinstance(shown, dict) and (shown.get("use") in twelve.CARDS or shown.get("use") in cards):
            if not (marks and marks[-1] == shown.get("n")):
                out.append({"use": shown["use"], "what": str(shown.get("what") or "")})
                marks.append(shown.get("n"))
            continue
        marks.append(None)
        if "loop" in row:
            held, until = list(row["loop"]), row.get("until", "passed")
            box = {"until": until, "max": row.get("max", chain.ROUNDS)}
            last = held[-1] if held else {}
            if last.get("use") == ("run_tests" if until == "passed" else "ask_user") and not last.get("shown"):
                held.pop()
                if until == "yes":
                    box["ask"] = str(last.get("what") or RIGHT)
            if row.get("detour"):
                box["detour"] = copy.deepcopy(row["detour"])
            out.append({"loop": fold(held, cards), **box})
        elif "each" in row:
            before = out[-1] if out else {}
            if len(row["each"]) == 1 and [r.get("use") for r in before.get("keep") or []] == ["list_parts"]:
                before.update(use="do_for_each", keep=[*before["keep"], copy.deepcopy(row)])
                marks.pop()
            else:
                out.append({"each": fold(row["each"], cards), "max": row.get("max", 10)})
        else:
            what, before = str(row.get("what") or ""), out[-1] if out else {}
            if row.get("use") == "check_facts" and [(r["use"], r.get("what")) for r in before.get("keep") or []] == [("search_web", row.get("what"))]:
                before["keep"].append(copy.deepcopy(row))
                marks.pop()
                continue
            mine = row.get("use") in cards and cards[row["use"]].get("by") != "app"
            out.append({"use": row.get("use") if mine else SHOWN_AS.get(row.get("use"), row.get("use")), "what": what, "keep": [copy.deepcopy(row)]})
    return out


def unfold(plan: list[dict], cards: dict) -> list[dict]:
    return _bare(_unfold(plan, cards))


def _unfold(plan: list[dict], cards: dict) -> list[dict]:
    """The real rows, each with _at: the place of its plan row ("1.loop.0")."""
    rows = _rows(plan, cards, "", True)
    if all(chain.body(r) or r.get("use") in cards for r in rows):
        calm = {n: dict(c, careful=False) if "tool" in c["do"] else c for n, c in cards.items()}       # a careful tool asks by itself (piecework.py)
        rows, _said = chain.mend(rows, calm)
        after: dict = {}
        for row in reversed(rows):                    # what the app put in belongs to the step that needs it
            if "_at" in row:
                after = row
            elif after:
                row["_at"] = after["_at"]
                if after.get("shown"):
                    row["shown"] = after["shown"]
    return rows


def _rows(plan: list[dict], cards: dict, path: str, top: bool) -> list[dict]:
    out = []
    for i, r in enumerate(plan):
        at = f"{path}{i}"
        if "loop" in r:
            held, until = _rows(r["loop"], cards, at + ".loop.", False), "yes" if r.get("until") == "yes" else "passed"
            if until == "yes" and [x.get("use") for x in held[-1:]] != ["ask_user"]:
                held.append({"use": "ask_user", "what": str(r.get("ask") or RIGHT), "_at": at})
            if until == "passed" and chain.out_card(held[-1] if held else {}, cards).get("out") != "passed":
                held.append({"use": "run_tests", "_at": at})
            out.append({"loop": held, "until": until, "max": r.get("max") or chain.ROUNDS, **({"detour": r["detour"]} if r.get("detour") else {}), "_at": at})
            continue
        if "each" in r:
            out.append({"each": _rows(r["each"], cards, at + ".each.", False), "max": r.get("max") or 10, "_at": at})
            continue
        what, keep = str(r.get("what") or "").strip(), r.get("keep")
        if keep:
            was = str(keep[0].get("what") or "").strip()
            for row in copy.deepcopy(keep):
                row.pop("from", None)                 # the numbers may have moved: the app connects them again
                if what != was and (str(row.get("what") or "").strip() == was and not chain.body(row)):
                    row["what"] = what
                out.append(dict(row, _at=at))
            continue
        made = twelve.under(r["use"], what, top and not i, top and len(plan) == 1) if r.get("use") in twelve.CARDS else [{"use": r.get("use"), "what": what}]
        out += [dict(row, shown={"n": at, "use": r.get("use"), "what": what}, _at=at) for row in made]
    return out


def _bare(rows: list[dict]) -> list[dict]:
    return [{k: _bare(v) if k in ("loop", "each") else v for k, v in r.items() if k != "_at"} for r in rows]


def uses_subject(plan: list[dict]) -> bool:
    return "{what}" in str(plan)


def card(plan: list[dict], said: dict, cards: dict, old: dict | None = None) -> dict:
    """The card to save. said: name, about, words. old: the saved one it changes (its extra inputs stay; an unchanged plan keeps its rows to the letter)."""
    same = old and fold(old["do"]["chain"], cards) == plan
    rows = copy.deepcopy(old["do"]["chain"]) if same else unfold(plan, cards)
    last = chain.out_card(rows[-1], cards) if rows else {}
    given = {k: v for k, v in ((old or {}).get("in") or {}).items() if k != "what"}
    about = str(said.get("about") or "").strip()
    out = {"name": str(said.get("name") or ""), "about": about if len(about) >= 10 else about_of(plan, cards), "in": {**({"what": store.WHAT} if uses_subject(rows) else {}), **given},
           "out": last.get("out", "text"), "do": {"chain": rows}}
    if last.get("out_ext"):
        out["out_ext"] = last["out_ext"]
    words = [w for w in (str(w).strip() for w in said.get("words") or []) if w]
    return dict(out, words=words) if words else out


# ---------- in words ----------
def sentence(row: dict, cards: dict) -> str:
    if "loop" in row:
        return f"Repeat until {'you say yes' if row.get('until') == 'yes' else 'it works'}: " + ", ".join(sentence(r, cards) for r in row["loop"])
    if "each" in row:
        return "For each part: " + ", ".join(sentence(r, cards) for r in row["each"])
    what = insides.say(row.get("what"))
    return title_of(row["use"]) + (f": {what}" if what else "")


def about_of(plan: list[dict], cards: dict) -> str:
    names = [("repeat until it is right" if "loop" in r else "do each part" if "each" in r else title_of(r["use"])) for r in plan]
    return "Does this: " + ", then ".join(n[:1].lower() + n[1:] for n in names[:6]) + (", and more" if len(names) > 6 else "") + "."


def number(path: str) -> str:
    return ".".join(str(int(p) + 1) for p in path.split(".") if p.isdigit())


def look(plan: list[dict], cards: dict, name: str = "") -> dict:
    """{steps: {path: {title, known, uses, lines, gives}}, problems: [{path, text}]} for every row of the plan."""
    rows, problems, steps = _unfold(plan, cards), [], {}
    if name and name in chain.inside(rows, cards):
        return {"steps": {}, "problems": [{"path": "", "text": "A workflow cannot use itself. Take that step out."}]}
    wired, bad = chain.check(rows, cards)
    _views(plan, rows, wired, cards, "", [], steps)
    for text in bad if plan else []:
        at, said = _where(rows, text)
        problems.append({"path": at, "text": said})
    for path, row in _every(plan):
        if ("loop" in row and not row["loop"]) or ("each" in row and not row["each"]):
            problems = [p for p in problems if p["path"] != path] + [{"path": path, "text": "Nothing in here yet. Click on the left what it should do."}]
    order = [path for path, _row in _every(plan)]
    seen, once = set(), []
    for p in sorted(problems, key=lambda p: order.index(p["path"]) if p["path"] in order else -1):                                # one sentence per step is enough
        if p["path"] not in seen:
            seen.add(p["path"])
            once.append(p)
    return {"steps": steps, "problems": once}


def _every(plan: list[dict], path: str = ""):
    for i, row in enumerate(plan):
        yield f"{path}{i}", row
        for key in ("loop", "each"):
            if key in row:
                yield from _every(row[key], f"{path}{i}.{key}.")


def _where(rows: list[dict], text: str) -> tuple[str, str]:
    held, at = rows, ""
    while m := re.match(r"in the (?:(detour) of the )?(loop|each) at (\d+): ", text):
        box = held[int(m[3]) - 1]
        at, held, text = box.get("_at", at), box.get(m[1] or m[2]) or [], text[m.end():]
    m = re.match(r"piece (\d+)(?: \([\w.-]+\))?:?\s*(.*)$", text, re.S) or re.match(r"the (?:loop|each) at (\d+):?\s*(.*)$", text, re.S)
    if m and int(m[1]) <= len(held):
        at, text = held[int(m[1]) - 1].get("_at", at), m[2]
    if text.startswith("say what exactly"):
        return at, "Say here what it should do."
    if "there is no piece called" in text:
        return at, "This one is not there any more. Take it out, or make it again."
    if text.startswith("needs a list"):
        return at, "There is no list above it to go through. Take it out and use \"Do the same for each part\" instead."
    if text.startswith("too long"):
        return "", "This is too long. Save a part of it as a workflow of its own, and use that one here as a step."
    from . import look as older
    return at, older.plain("piece 1: " + text, {})


def _views(plan, rows, wired, cards, path, outer, steps) -> None:
    """outer: what stands before this list, as (place, what it gives), in the order chain.check counts it."""
    here = []
    for i, r in enumerate(plan):
        at = f"{path}{i}"
        mine = [n for n, row in enumerate(rows) if row.get("_at") == at]
        view = {"title": "", "known": True, "lines": [], "uses": "", "gives": insides.gives([rows[n] for n in mine], cards)}
        before = [(rows[n]["_at"], "yes" if rows[n].get("until") == "yes" else chain.out_card(rows[n], cards).get("out")) for n in range(mine[0])] if mine else []
        for key in ("loop", "each"):
            if key in r and mine:
                _views(r[key], rows[mine[0]][key], wired[mine[0]].get(key) or [], cards, f"{at}.{key}.", [*outer, *before], steps)
        if "loop" in r:
            last = "you" if r.get("until") == "yes" else "app"
            end = rows[mine[0]]["loop"][-1] if mine else {}
            view["title"] = "Repeat until I say yes" if last == "you" else "Repeat until it works"
            view["lines"] = insides.of_rows([end], cards) if end.get("_at") == at else []
            view["again"] = f"{'Not yes' if last == 'you' else 'Not right'} yet? Back to step {number(at)}.1, up to {r.get('max') or chain.ROUNDS} times. " + ("If that is not enough, it does something else first: " + "; ".join(
                sentence(x, cards) for x in fold(r["detour"], cards)) + ". " if r.get("detour") else "") + "Then it asks you how to go on."
        elif "each" in r:
            view["title"] = "For each part"
        else:
            view["title"], view["known"] = title_of(r["use"]), r["use"] in twelve.CARDS or r["use"] in cards
            view["lines"] = insides.of_rows([rows[n] for n in mine], cards, [wired[n] for n in mine]) if mine else []
        source = {}                                   # place -> what it gives, for what is really handed over
        for n in mine:
            for k in (wired[n].get("from") or {}).values():
                hit = before[k - 1] if 0 < k <= len(before) else outer[-k - 1] if k < 0 and -k <= len(outer) else None
                if hit and hit[0] != at:
                    source[hit[0]] = hit[1]
        if not source and "loop" not in r and (before or outer):       # nothing named: a step still sees every result above it
            source = dict([(before or outer)[-1]])
        if list(source.values()) == ["reply"]:        # an answer alone says little: what it was about counts too
            seen = [b for b in (before or outer) if b[1] != "reply" and b[0] not in source]
            source = {**dict(seen[-1:]), **source}
        view["uses"] = "Uses " + " and ".join((USES.get(out) or "the result of step %s") % number(p) for p, out in source.items()) + "." if source and r.get("use") not in ("ask_me", "run_tests") else ""
        steps[at] = view
        here.append(at)


def for_model(plan: list[dict], cards: dict) -> tuple[list[dict], dict, dict]:
    """The plan in the words of the short list, for "Change something". What the model has no word for (a repeat box, an old piece) becomes a piece of its
    own that it may keep, move or leave out: (rows, {name: card}, {name: plan row})."""
    rows, extra, back = [], {}, {}
    for i, r in enumerate(plan, 1):
        if "use" in r and (r["use"] in twelve.CARDS or r["use"] in cards and cards[r["use"]].get("by") != "app"):
            rows.append({"use": r["use"], "what": r.get("what", "")})
            continue
        name = f"keep_step_{i}"
        extra[name] = {"name": name, "about": f"Part of the workflow as it is now, stays as it is: {sentence(r, cards)}"[:300], "in": {"what": dict(store.WHAT, optional=True)}, "out": "text",
                       "do": {"step": "find", "title": "{what}"}, "by": "user", "version": 1}
        back[name] = r
        rows.append({"use": name, "what": "as it is"})
    return rows, extra, back


def from_model(chain_rows: list[dict], cards: dict, back: dict, old: list[dict]) -> list[dict]:
    """The model's answer as a plan again; a step whose words it did not touch keeps what it stood for."""
    out, kept = [], [r for r in old if r.get("keep")]
    for r in fold(chain_rows, {**cards, **{n: {} for n in back}}):
        if r.get("use") in back:
            out.append(back[r["use"]])
            continue
        same = next((k for k in kept if (k["use"], k.get("what")) == (r["use"], r.get("what"))), None)
        out.append(same or r)
    return out
