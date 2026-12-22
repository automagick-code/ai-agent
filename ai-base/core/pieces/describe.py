"""What the Pieces page shows: names and groups for people, what is wrong with one card, and a dry run. What is wrong with a row of pieces: look.py.
Nothing here decides whether something is right: chain.check and cards.problems do."""
from __future__ import annotations

import re

from .. import agent_tools
from ..workplan import kinds
from . import cards as store, compose
from . import chain, ways
from .types import TYPES, fits

# type -> the few words on a socket or plug
SHORT = {"text": "words", "places": "places in files", "facts": "facts", "choice": "a choice", "file": "a file", "folder": "a folder",
         "changed": "changed files", "output": "what a program prints", "table": "numbers", "passed": "a check", "reply": "your answer", "list": "a list"}
GROUPS = [["find", "Find out"], ["decide", "Decide"], ["make", "Make and change"], ["check", "Check"], ["ask", "Ask me"], ["tool", "Use a tool"],
          ["job", "Whole jobs"], ["flow", "My workflows"]]
STEP_GROUP = {"find": "find", "web": "find", "understand": "find", "decide": "decide", "change": "make", "write": "make", "check": "check", "ask": "ask"}
APP_GROUP = {"tests": "check", "made": "check", "sources": "check", "reset": "make"}
SPECIAL = {"draft": "make", "run_script": "tool"}
KIND = {"find": "Look in the files", "understand": "Work out how or why", "web": "Search the web", "decide": "Weigh and decide", "change": "Change files",
        "write": "Write a file", "check": "Run something and look", "ask": "Ask you"}
BOXES = ("loop", "each", "detour")                    # the keys of a row that hold rows (chain.py)
RESERVED = ("learned",)                               # config/pieces/learned.json: the fixes the app remembered (ways.py)


# names for people, where the piece's own name does not say it (the same list is in static/js/pieces_logic.js; a test compares them)
NAMES = {"research_and_decide": "Research it", "choose": "Decide", "ask_user": "Ask me", "build_and_test": "Build and test it", "fix_job": "Fix it", "write_file": "Write a document",
         "tell_user": "Tell me", "search_web": "Search the web", "check_facts": "Check the facts", "find_in_files": "Find in my files", "explain": "Find out why", "plan_work": "Make a plan",
         "draft": "Write a text", "run_script": "Run a program", "run_tests": "Run the tests", "check_file": "Check the file", "list_parts": "Split it into parts", "bug_hunt": "Hunt the bug",
         "build_in_parts": "Build something big", "feature_job": "Add something new", "change_job": "Change something", "operate_job": "Install or set up", "analyze_job": "Work out numbers",
         "answer_job": "Answer from my files", "investigate_job": "Find the cause", "create_job": "Make one file", "research_job": "Research in depth", "advise_job": "Compare and recommend",
         "communicate_job": "Write a message", "transform_job": "Turn it into another form", "app_job": "Remember or set something"}
INNER = ("describe_tool", "try_tool", "save_piece", "draft_workflow", "propose_knowhow", "try_knowhow", "check_file")     # only the app uses these: never offered


def label(name: str) -> str:
    """find_in_files -> Find in my files, price_watch -> Price watch"""
    if name in NAMES:
        return NAMES[name]
    words = re.sub(r"_+", " ", re.sub(r"_job$", "", str(name or ""))).strip()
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


def uses(rows) -> list[str]:
    """The pieces named in these rows, also in the boxes (loop, each, detour); not what those pieces are made of."""
    out = []
    for row in rows if isinstance(rows, list) else []:
        if isinstance(row, dict):
            out += [n for k in BOXES if k in row for n in uses(row[k])] if any(k in row for k in BOXES) else [str(row.get("use"))]
    return out


def used_by(name: str, cards: dict) -> list[str]:
    return [n for n, c in cards.items() if name in uses(c["do"].get("chain"))]


def built_in(name: str) -> bool:
    return name in store.BUILT_IN or (name.endswith("_job") and name[:-4] in store.JOB_OUT)


def view(card: dict, cards: dict) -> dict:
    """A card as the page needs it. replaces: it stands in for a built-in piece of the same name."""
    mine = card.get("by") not in ("app", "tool")      # "tool": made by the app from a tool that is on (auto.py)
    return dict(card, label=label(card["name"]), group=group(card), own=mine, replaces=mine and built_in(card["name"]), used_by=used_by(card["name"], cards))


def tools(own: list[dict], packs: list[dict] = ()) -> list[dict]:
    """The app's tools, those of MCP packs that are on (their specs) and the user's own (rows of core.cards), with their arguments, for the editor."""
    out = []
    for f in [s["function"] for s in [*(s for _a, s in agent_tools.SPECS), *packs]]:
        if f["name"] in ("memory", "tool", "ask_for_help"):
            continue
        out.append({"name": f["name"], "about": str(f.get("description") or ""), "own": False, "need": list((f.get("parameters") or {}).get("required") or []),
                    "args": [{"name": k, "type": v["type"] if isinstance(v.get("type"), str) else "string"} for k, v in ((f.get("parameters") or {}).get("properties") or {}).items()
                             if k != "why" and isinstance(v, dict)]})
    for row in own:
        if row["kind"] in ("recipe", "script") and not any(t["own"] and t["name"] == row["name"] for t in out):
            inputs = row["card"].get("inputs")
            out.append({"name": row["name"], "about": str(row["card"].get("about") or ""), "own": True, "need": list(inputs or []),
                        "args": [{"name": k, "type": "string"} for k in inputs or []]})
    return out


# ---------- one card ----------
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
        text = "Give it a name of 3 letters or more." if at == "name" else text
        out.append({"field": at, "way": int(way[1]) if way else None, "text": text[:1].upper() + text[1:]})
    if card.get("name") in RESERVED:
        out.append({"field": "name", "way": None, "text": "The app keeps something else under this name. Pick another."})
    for slot in slots:
        if not re.fullmatch(r"\w+", slot):
            out.append({"field": "in", "way": None, "text": f"\"{slot}\": use letters, digits and _ only"})
    return out


def loops(card: dict, cards: dict) -> bool:
    return bool(card.get("name")) and card["name"] in chain.inside(card["do"].get("chain") or [], cards)


# ---------- the dry run ----------
def dry(card: dict, message: str, cards: dict) -> list[dict]:
    """The steps the driver would make for this piece and message (the way piecework._compose_plan does it), nothing is run.
    A box is one step with its inside steps in "boxes". Raises ValueError when it does not fit together."""
    cards = dict(cards, **{card["name"]: dict(card)})
    wired, bad = chain.check([{"use": card["name"], "what": compose.what_of(card, message)}], cards)
    if bad:
        from . import look
        raise ValueError("It cannot be started from the chat. " + " ".join(look.plain(b, cards) for b in bad))
    return _shown(chain.steps(wired, cards), cards, card["name"], "", [])


def _shown(steps: list[dict], cards: dict, top: str, prefix: str, outer: list, skip: int = 0) -> list[dict]:
    """prefix: "3." for the steps inside step 3; skip: how many of those are named already (the ones one level down count on). outer: the numbers of the steps that stand for the rows before the box (row -1, -2, ...)."""
    def number(n: int):
        return (f"{prefix}{n + skip}" if prefix else n) if n > 0 else outer[-n - 1] if -n <= len(outer) else "above"

    out = []
    for n, step in enumerate(steps, 1):
        used = {k: number(v) for k, v in step["uses"].items()}
        values = {**{k: f"(what step {v} gives)" for k, v in used.items()}, **step["fill"]}
        if step.get("filled_by"):
            used["blanks"] = number(step["filled_by"])
            values = {**{b: f"(from step {used['blanks']})" for b in cards[step["piece"]]["in"] if b != "what"}, **values}
        row = {"n": number(n), "who": "you" if step["kind"] == "ask" else "app" if step["app"] else "model", "kind": KIND.get(step["kind"], step["kind"]), "title": step["title"], "plain": _plain_title(step, cards),
               "piece": label(step["piece"]), "gives": SHORT[step["out"]], "uses": sorted(set(used.values()), key=str),
               "within": [label(w) for w in step.get("within", []) if w != top], "blanks": step.get("blanks") or [],
               "ways": [{"tool": w["tool"], "args": ways.fill(w.get("args") or {}, values), "fixes": len(w.get("fixes") or [])} for w in step.get("ways") or []]}
        if step.get("block"):
            block, before = step["block"], [*outer, *(number(v) for _k, v in sorted((step.get("seen") or {}).items()))]
            row.update(piece="", title=("Do this for each part of the list, at most {} parts" if "each" in block else "Repeat until you say yes, at most {} times" if block["until"] == "yes"
                                        else "Repeat until the tests pass, at most {} times").format(block["max"]), boxes=[])
            row["plain"] = row["title"]
            for key, title in (("loop", ""), ("each", ""), ("detour", f"Still not right after {block['max']} rounds: these once, one level down, then the steps above again. Then you are asked.")):
                if block.get(key):
                    held = _shown(chain.steps(block[key], cards), cards, top, f"{row['n']}.", before, sum(len(b["steps"]) for b in row["boxes"]))
                    row["boxes"].append({"title": title, "steps": held})
        out.append(row)
    return out


def _plain_title(step: dict, cards: dict) -> str:
    """The step without the instructions that are only for the model: "Check the facts: the prices"."""
    do = (cards.get(step["piece"]) or {}).get("do") or {}
    if "app" in do:
        return label(step["piece"])
    before, blank, after = str(do.get("title") or "").partition("{what}")
    text = step["title"]
    if blank and "{" not in before + after and text.startswith(before) and text.endswith(after):
        text = f"{label(step['piece'])}: {text[len(before):len(text) - len(after)]}"
    return text.replace("{item}", "this part")


def trigger(card: dict, message: str) -> str:
    """The chat message that starts this piece: its name comes first, so the app knows it is meant (compose.named)."""
    return f"Run {card['name'].replace('_', ' ')}: {' '.join(str(message or '').split())}".rstrip(": ")


def _outside() -> bool:
    """May a piece in a box name a row outside it ("from": {slot: -2})? Else the page only offers what the app picks by itself."""
    cards = store.all_cards()
    return not chain.check([{"use": "search_web", "what": "abc"}, {"loop": [{"use": "check_facts", "what": "abc", "from": {"facts": -1}}, {"use": "run_tests"}]}], cards)[1]


def facts() -> dict:
    """What the page needs once: types, what fits what, groups, step kinds."""
    return {"types": {t: {"short": SHORT[t], "about": about} for t, about in TYPES.items()}, "fits": {g: {n: fits(g, n) for n in TYPES} for g in TYPES}, "groups": GROUPS, "inner": INNER,
            "kinds": [[k, KIND[k]] for k in kinds.KINDS], "max": chain.MAX,
            "request": list(chain.FROM_REQUEST), "outside": _outside()}
