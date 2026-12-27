"""ONE REPORT, SEVERAL STEPS (12-26): the worker often does the next steps along with the one it is at. It names them in "also" of step_finished, each with what was done for it, and they are closed together instead of being done a second time.
Plain code, no model is asked. What is not clear stays open and simply gets its turn: that costs a look, a wish that is swallowed costs more."""
from __future__ import annotations

import re

from . import own_words, plan_text, stack_kinds
from . import stack as st

MOST = 40                                             # steps named in one report
ASKS = re.compile(r"\bask(?:s|ing)?\b[^.;:]{0,25}\b(?:him|user|me|you)\b|\bwait(?:s|ing)?\b[^.;:]{0,20}\b(?:for|until|till)\b|\b(?:his|the user's|my) (?:yes|ok|okay|answer|reply|go)\b", re.I)
NAMED = re.compile(r"(?:^|[\n;,])\s*(?:step\s*)?(\d+(?:\.\d+)*)\s*(?:[:=)\u2013-]\s*([^\n;]*))?", re.I)
EMPTY = set("a an and all already as at been by complete completed did do does done finished fine for good had has have he here in is it its made me nothing now of ok okay on one she so step steps that the then there this to too was went were with yes you".split())
SMALL = EMPTY | set("add also are but can could from her him his how i if into like make my not or our please should some they thing things us use want we what when where which who will would your".split())


def read(rows) -> list[tuple[str, str]]:
    """[(number, what was done)] out of what the worker wrote: a list of {step, result}, a list of texts, {number: text}, or one text."""
    if isinstance(rows, dict):
        rows = [rows] if "step" in rows else [{"step": k, "result": v} for k, v in rows.items()]
    rows, out = rows if isinstance(rows, list) else [rows] if isinstance(rows, (str, int, float)) else [], {}
    for r in rows[:MOST]:
        if isinstance(r, dict):
            no = re.search(r"\d+(?:\.\d+)*", str(r.get("step") if r.get("step") is not None else "")[:60])
            found = [(no[0], next((str(r[k]) for k in ("result", "done", "what") if isinstance(r.get(k), str)), ""))] if no else []
        else:
            found = [(m[1], m[2] or "") for m in NAMED.finditer(str(r)[:4000])] if not isinstance(r, (list, type(None), bool)) else []
        for no, text in found:
            out.setdefault(no, " ".join(text.split()))
    return list(out.items())[:MOST]


def find(s, top: dict, number: str) -> dict | None:
    """The step with this number in this job."""
    node = top
    for n in [int(x[:6]) for x in number.split(".")] if number != "0" else []:
        kids = s.kids(node)
        if not 0 < n <= len(kids):
            return None
        node = kids[n - 1]
    return node


def stems(text: str, without: set) -> set[str]:
    return {(w.rstrip("s") or w)[:6] for w in own_words.words(text) if w not in without and (len(w) > 2 or w.isdigit())}


def mentions(wish: str, said: str) -> bool:
    """Does the report speak of this wish? A third of its words, at least one."""
    mine = stems(wish, SMALL)
    return len(mine & stems(said, SMALL)) >= max(1, min(4, round(len(mine) / 3)))


def wishes(node: dict) -> list[str]:
    """His words that hang on this step: said there and not answered yet, the lines of his list, or the whole step when he made it."""
    said = [t for t in [*node["said"], *node.get("heard", [])] if t.strip() and "[you answered: " not in t and not st.GO.match(t)]
    return [*said, *(x for x in str(node.get("source") or "").splitlines() if x), *([node["what"]] if node["opened_by"] == "him" else [])]


def why_not(s, node: dict, text: str, way: list) -> str:
    """"" = it can be closed, else the reason in a few words."""
    if any(node is n for n in way):
        return "you come back to it by itself"
    if node["state"] not in (st.WAITING, st.OPEN):
        return f"it is closed already ({node['state']})"
    if any(n.get("hold") for n in s.path(node)):
        return "it waits for the user"
    words = "" if node.get("part") else node["what"]  # the small steps of the app say "ask him" only for a case that is rare
    if node.get("pick") or ASKS.search(words) or plan_text.HIS.search(words) or st.WAITS.search(words):
        return "it asks the user something or waits"
    if st.WAITS.search(text) or text.endswith("?"):
        return "your words say that it still waits"
    left = [k for k in s.kids(node) if k["state"] in (st.WAITING, st.OPEN)]
    if left:
        return f"it holds open steps: {', '.join(s.number(k) for k in left[:5])}"
    if node.get("card") == "later":
        return "it gets its own steps when its turn comes"
    if stack_kinds.is_research(node["what"]):
        return "research has a report of its own"
    if len(own_words.words(text) - EMPTY) < 2:
        return "say in a few words what was done for it"
    lost = next((w for w in wishes(node) if not mentions(w, text)), "")
    if lost:
        return f"your report does not say what became of: \"{st.cut(lost, 160)}\""
    return ""


def looked(s, node: dict) -> str:
    """The app's own look, where there is one (is the file there?). A look that breaks says nothing."""
    try:
        got = s.check(node) if s.check else None
    except Exception as exc:
        if type(exc).__name__ in ("NotRun", "Stopped"):
            raise
        return ""
    node["checked"] = got[1] if got else ""
    return st.cut(" ".join(str(got[2]).split()), 200) if got and not got[0] else ""


def close(s, node: dict, rows) -> str:
    """node was closed just now, rows is what the report says about others. They are closed too, the deepest first, so that a step whose pieces are all named goes with them. What the worker is told."""
    way = s.path(node)
    named = [(no, find(s, way[0], no), text) for no, text in read(rows)]
    done, stay, near = [], [], []
    for no, one, text in sorted(named, key=lambda x: -x[0].count(".")):
        if one is node:
            continue
        why = "there is no such step" if one is None else why_not(s, one, text, way) or looked(s, one)
        if why:
            stay.append((no, why))
            continue
        s.shut(one, st.DONE, st.cut(text, st.RESULT))
        done.append(no)
        near.append(one)
        up = s.get(one["parent"])
        if one.get("part") and up and up not in way and up["state"] in (st.WAITING, st.OPEN) and all(k["state"] not in (st.WAITING, st.OPEN) for k in s.kids(up)):
            s.shut(up, st.DONE, st.cut(" ".join(k["result"] for k in s.kids(up) if k["state"] == st.DONE), st.RESULT))      # the small steps of the app are all of it
            near.append(up)
    if s.walk and near:
        s.walk.beside = [*s.walk.beside, *near]
    key = lambda no: [int(x[:6]) for x in no.split(".")]      # noqa: E731
    return ((f"Closed with it: {', '.join(sorted(done, key=key))}.\n" if done else "") +
            (f"Not closed: {'; '.join(f'{no} ({why})' for no, why in sorted(stay, key=lambda x: key(x[0])))}. What is open gets its turn.\n" if stay else ""))
