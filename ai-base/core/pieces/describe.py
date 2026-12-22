"""What the Pieces page shows: names and groups for people, which row a problem belongs to, the one-click fix (mend), and a dry run.
Nothing here decides whether a chain is right: chain.check and cards.problems do."""
from __future__ import annotations

import json
import re

from .. import agent_tools
from ..workplan import kinds
from . import cards as store, compose
from . import chain, ways
from .types import TYPES, fits

# type -> the few words on a socket or plug
SHORT = {"text": "words", "places": "places in files", "facts": "facts with source", "choice": "a choice", "file": "a file", "folder": "a folder",
         "changed": "changed files", "output": "program output", "table": "a table of figures", "passed": "a passed check", "reply": "your answer"}
SHORT.setdefault("list", "list")

GROUPS = [["find", "Find out"], ["decide", "Decide"], ["make", "Make and change"], ["check", "Check"], ["ask", "Ask"], ["tool", "Run a tool"],
          ["job", "Whole jobs"], ["flow", "My workflows"]]
STEP_GROUP = {"find": "find", "web": "find", "understand": "find", "decide": "decide", "change": "make", "write": "make", "check": "check", "ask": "ask"}
APP_GROUP = {"tests": "check", "made": "check", "sources": "check", "reset": "make"}
SPECIAL = {"draft": "make", "run_script": "tool"}
KIND = {"find": "Look in the files", "understand": "Work out how or why", "web": "Search the web", "decide": "Weigh and decide", "change": "Change files",
        "write": "Write a file", "check": "Run something and look", "ask": "Ask you"}
RESERVED = ("learned",)                               # config/pieces/learned.json: the fixes the app remembered (ways.py)


def label(name: str) -> str:
    """find_in_files -> Find in files"""
    words = re.sub(r"_job$", "", str(name or "")).replace("_", " ").strip()
    return words[:1].upper() + words[1:]


def group(card: dict) -> str:
    do = card["do"]
    if "chain" in do:
        return "flow"
    if "job" in do:
        return "job"
    if "tool" in do:
        return "tool"
    if card["name"] in SPECIAL:
        return SPECIAL[card["name"]]
    return STEP_GROUP.get(do.get("step"), "make") if "step" in do else APP_GROUP.get(do.get("app"), "check")


def used_by(name: str, cards: dict) -> list[str]:
    return [n for n, c in cards.items() if any(r.get("use") == name for r in c["do"].get("chain") or [] if isinstance(r, dict))]


def built_in(name: str) -> bool:
    return name in store.BUILT_IN or (name.endswith("_job") and name[:-4] in store.JOB_OUT)


def view(card: dict, cards: dict) -> dict:
    """A card as the page needs it. replaces: it stands in for a built-in piece of the same name."""
    mine = card.get("by") != "app"
    return dict(card, label=label(card["name"]), group=group(card), own=mine, replaces=mine and built_in(card["name"]), used_by=used_by(card["name"], cards))


def tools(own: list[dict]) -> list[dict]:
    """The app's tools and the user's own (rows of core.cards), with their arguments, for the editor."""
    out = []
    for _action, spec in agent_tools.SPECS:
        f = spec["function"]
        if f["name"] in ("memory", "tool", "ask_for_help"):
            continue
        out.append({"name": f["name"], "about": f["description"], "own": False, "need": list(f["parameters"].get("required") or []),
                    "args": [{"name": k, "type": v.get("type", "string")} for k, v in f["parameters"]["properties"].items() if k != "why"]})
    for row in own:
        if row["kind"] in ("recipe", "script") and not any(t["own"] and t["name"] == row["name"] for t in out):
            inputs = row["card"].get("inputs")
            out.append({"name": row["name"], "about": str(row["card"].get("about") or ""), "own": True, "need": list(inputs or []),
                        "args": [{"name": k, "type": "string"} for k in inputs or []]})
    return out


# ---------- problems, at the piece they belong to ----------
def _names(text: str, cards: dict) -> str:
    """Names of pieces and types in a message, as the page shows them."""
    text = re.sub(r"\b[a-z][a-z0-9]*(?:_[a-z0-9]+)+\b", lambda m: f"\"{label(m[0])}\"" if m[0] in cards else m[0], text)
    return re.sub(r"\b(needs|gives|and) (" + "|".join(TYPES) + r")\b(?= \(|,| is needed)", lambda m: f"{m[1]} {SHORT[m[2]]}", text)


def _plain(rest: str, cards: dict) -> str:
    if rest.startswith("say what exactly"):
        return "Say what exactly it should do."
    gone = re.match(r"there is no piece called (.*)", rest)
    if gone:
        return f"There is no piece called \"{label(gone[1].strip(chr(39)))}\" any more. Take it out, or put another one here."
    makers = re.match(r"needs (\w+) \((.*)\), and no piece before it gives that(?:\. Pieces that do: (.*))?$", rest)
    if makers:
        names = ", ".join(f"\"{label(n)}\"" for n in (makers[3] or "").split(", ") if n)
        return f"It needs {SHORT.get(makers[1], makers[1])} ({makers[2]}), and no piece above it gives that." + (f" These do: {names}." if names else "")
    other = re.match(r"\w+ cannot come from piece (\w+)(?:: it gives (\w+), and (\w+) is needed)?$", rest)
    if other:
        return (f"This cannot come from piece {other[1]}: that one gives {SHORT.get(other[2], other[2])}, and {SHORT.get(other[3], other[3])} is needed here." if other[2]
                else f"This cannot come from piece {other[1]}: only a piece above it can hand something over.")
    text = _names(rest, cards)
    return text[:1].upper() + text[1:] + ("" if text.endswith((".", "?", ")")) else ".")


def _place(problem: str) -> tuple[int | None, str]:
    """"piece 3 (change_files) needs ..." -> (3, "needs ...")"""
    m = re.match(r"piece (\d+)(?: \(\w+\))?:?\s*(.*)$", problem, re.S)
    return (int(m[1]), m[2]) if m else (None, problem)


def look(rows: list, cards: dict, slots: dict | None = None) -> dict:
    """{wired, problems: [{at (from 1, None = the whole row), text, fix}], extras}. slots: what the workflow itself is given."""
    wired, bad = chain.check(rows, cards)
    problems = []
    for text in bad:
        at, rest = _place(text)
        problems.append({"at": at, "text": "Add at least one piece." if "no pieces" in text else _plain(rest, cards),
                         "fix": fix(rows, at, cards, rest) if at else None})
    for n, row in enumerate(rows if isinstance(rows, list) else [], 1):
        words = " ".join(map(str, [row.get("what") or "", *(row.get("fill") or {}).values()])) if isinstance(row, dict) else ""
        for blank in sorted(set(ways.BLANK.findall(words)) - set(slots or {})):
            problems.append({"at": n, "text": f"{{{blank}}} is not something this workflow is given. Take it out, or add it under \"What it is given\".", "fix": None})
    return {"wired": wired, "problems": problems, "extras": extras(rows, cards) if not problems else None}


def _rest(rows: list, at: int, cards: dict) -> list[str]:
    """What is still wrong with piece *at*, its missing words left aside."""
    return [b for b in chain.check(rows, cards)[1] if _place(b)[0] == at and "say what exactly" not in b]


def fix(rows: list, at: int, cards: dict, text: str = "") -> dict | None:
    """What one click can do about piece *at* (from 1), and only about that one: {"say": button text, "rows": the new rows}, or None."""
    row = rows[at - 1]
    if not isinstance(row, dict) or row.get("use") not in cards:
        return {"say": "Take it out", "rows": _without(rows, at)}
    if text.startswith("say what exactly"):
        return {"say": "Use what I ask in the chat", "rows": [dict(r, what="{what}") if r is row else r for r in rows]}
    kept = {k: n for k, n in (row.get("from") or {}).items() if _can(rows, at, k, n, cards)}
    loose = [dict(r, **{"from": kept}) if r is row else r for r in rows]
    if kept != (row.get("from") or {}) and not _rest(loose, at, cards):
        return {"say": "Let the app choose where it comes from", "rows": loose}
    if any(not isinstance(r, dict) or r.get("use") not in cards for r in rows[:at]):
        return None
    calm = {n: dict(c, careful=False) for n, c in cards.items()}      # only what this piece lacks; the pieces before it count as right
    head = [dict(r, _was=i, **({"fill": {s: "-" for s in cards[r["use"]]["in"]}} if i < at else {})) for i, r in enumerate(loose[:at], 1)]
    head, said = chain.mend(head, calm)
    now = {r["_was"]: i for i, r in enumerate(head, 1) if "_was" in r}
    if not said:
        return None
    out = []
    for r in head:
        was = r.pop("_was", None)
        if was is None and not row.get("what"):
            r["what"] = "{what}"                      # mend() only knows "the file" here: the user's own words say more
        if was and was < at:
            r.pop("fill")
            r.update({"fill": loose[was - 1]["fill"]} if "fill" in loose[was - 1] else {})
        out.append(r)
    for r in loose[at:]:
        out.append(dict(r, **{"from": {k: now.get(n, n + len(head) - at) if isinstance(n, int) else n for k, n in r["from"].items()}}) if isinstance(r, dict) and r.get("from") else r)
    return None if _rest(out, now[at], cards) else {"say": "Add " + ", ".join(_added(s) for s in said), "rows": out}


def _added(said: str) -> str:
    """mend()'s note, for the button: "find_in_files before change_files (it needs places)" -> "\"Find in files\" before it"."""
    made = re.match(r"(\w+) before (\w+)", said)
    if made:
        return f"\"{label(made[1])}\" before \"{label(made[2])}\""
    yes = re.match(r"your yes before (\w+)", said)
    return f"a question for your yes before \"{label(yes[1])}\"" if yes else said


def _can(rows: list, at: int, slot: str, n, cards: dict) -> bool:
    spec = cards[rows[at - 1]["use"]]["in"].get(slot)
    giver = cards.get(rows[n - 1].get("use")) if isinstance(n, int) and 1 <= n < at and isinstance(rows[n - 1], dict) else None
    return bool(spec and giver and fits(giver["out"], spec["type"]))


def _without(rows: list, at: int) -> list:
    out = []
    for i, r in enumerate(rows, 1):
        if i == at:
            continue
        if isinstance(r, dict) and isinstance(r.get("from"), dict):
            r = dict(r, **{"from": {k: n - (isinstance(n, int) and n > at) for k, n in r["from"].items() if n != at}})
        out.append(r)
    return out


def extras(rows: list, cards: dict) -> dict | None:
    """The row is right; what mend() would still add (a question before a careful piece, a test run after changes)."""
    better, said = chain.mend(rows, cards, has_tests=True)
    if not said or chain.check(better, cards)[1]:
        return None
    return {"say": "Add " + ", ".join(_added(s) for s in said), "rows": better}


def card_problems(card: dict, cards: dict) -> list[dict]:
    """What is wrong with one card, each with the field it belongs to. A workflow's rows are look()'s work."""
    out, slots = [], card.get("in") if isinstance(card, dict) and isinstance(card.get("in"), dict) else {}
    for text in store.problems(card, None):
        at = next((key for key, pattern in (("name", r"name:"), ("about", r"about:"), ("in", r"input "), ("out", r"out:"), ("title", r"the title|do\.step"),
                                            ("way", r"way \d+")) if re.match(pattern, text)), "")
        way = re.match(r"way (\d+)", text)
        text = re.sub(r"^(name|about|out|fail): ", "", text)
        text = re.sub(r"^way \d+:? ?", "", text) if at == "way" else text
        if "at least one piece" in text:
            continue                                  # look() says it
        if text.startswith("ok is missing"):
            text = "Tell the app how it can see that it worked: words in the answer, words that mean it failed, or a file that must be there."
        text = text.replace("a fix needs when (words of the error) and set (which args change)", "a known fix needs the words of the error and what to change")
        text = text.replace("say in one line what it does", "say in one line what it does (10 letters or more)").replace("needs tool (a tool's name) and args", "pick a tool").replace("which is not an input of this piece", "which is not under \"What it needs\"")
        out.append({"field": at, "way": int(way[1]) if way else None, "text": text[:1].upper() + text[1:]})
    if card.get("name") in RESERVED:
        out.append({"field": "name", "way": None, "text": "The app keeps something else under this name. Pick another."})
    if "tool" in card["do"] and "{what}" in json.dumps([(w or {}).get("args") for w in card["do"]["tool"] or [] if isinstance(w, dict)]):
        out.append({"field": "way", "way": 1, "text": "{what} stays empty when a tool runs. Add an input of your own and use that."})
    for slot in slots:
        if not re.fullmatch(r"\w+", slot):
            out.append({"field": "in", "way": None, "text": f"\"{slot}\": use letters, digits and _ only"})
    return out


def loops(card: dict, cards: dict) -> bool:
    return bool(card.get("name")) and card["name"] in chain.inside(card["do"].get("chain") or [], cards)


# ---------- the dry run ----------
def dry(card: dict, message: str, cards: dict) -> list[dict]:
    """The steps the driver would make for this piece and message (the way piecework._compose_plan does it), nothing is run.
    Raises ValueError when it does not fit together."""
    cards = dict(cards, **{card["name"]: dict(card)})
    wired, bad = chain.check([{"use": card["name"], "what": compose.what_of(card, message)}], cards)
    if bad:
        raise ValueError("It cannot be started from the chat. " + " ".join(_plain(_place(b)[1], cards) for b in bad))
    out = []
    for n, step in enumerate(chain.steps(wired, cards), 1):
        by_app = bool(step["app"])
        values = {**{k: f"(what step {v} gives)" for k, v in step["uses"].items()}, **step["fill"]}
        if step.get("filled_by"):
            values = {**{b: f"(from step {step['filled_by']})" for b in cards[step["piece"]]["in"] if b != "what"}, **values}
        out.append({"n": n, "who": "you" if step["kind"] == "ask" else "app" if by_app else "model", "kind": KIND.get(step["kind"], step["kind"]), "title": step["title"],
                    "piece": label(step["piece"]), "gives": SHORT[step["out"]], "uses": sorted(set(step["uses"].values()) | ({step["filled_by"]} if step.get("filled_by") else set())),
                    "within": [label(w) for w in step.get("within", []) if w != card["name"]], "blanks": step.get("blanks") or [],
                    "ways": [{"tool": w["tool"], "args": ways.fill(w.get("args") or {}, values), "fixes": len(w.get("fixes") or [])} for w in step.get("ways") or []]})
    return out


def trigger(card: dict, message: str) -> str:
    """The chat message that starts this piece: its name comes first, so the app knows it is meant (compose.named)."""
    return f"Run {card['name'].replace('_', ' ')}: {' '.join(str(message or '').split())}".rstrip(": ")


def facts() -> dict:
    """What the page needs once: types, what fits what, groups, step kinds."""
    return {"types": {t: {"short": SHORT[t], "about": about} for t, about in TYPES.items()}, "fits": {g: {n: fits(g, n) for n in TYPES} for g in TYPES}, "groups": GROUPS,
            "kinds": [[k, KIND[k]] for k in kinds.KINDS], "max": chain.MAX}
