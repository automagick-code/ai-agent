"""What is wrong with a row of pieces, for the Pieces page: each problem in plain words, at the piece it belongs to (also inside boxes: loop, each,
detour), with a one-click fix where the app has one. chain.check finds the problems, chain.mend makes most fixes.

A piece's place is a path of 0-based numbers and box names: "2" = the third row, "2.loop.0" = the first piece in its box."""
from __future__ import annotations

import re

from . import chain, ways
from .describe import BOXES, SHORT, label, uses
from .types import TYPES, joins

NAME = r"[\w.-]+"


def is_box(row) -> bool:
    return isinstance(row, dict) and ("loop" in row or "each" in row)


def _names(text: str, cards: dict) -> str:
    """Names of pieces and types in a message, as the page shows them."""
    text = re.sub(r"\b[a-z][a-z0-9]*(?:_[a-z0-9]+)+\b", lambda m: f"\"{label(m[0])}\"" if m[0] in cards else m[0], text)
    return re.sub(r"\b(needs|gives|and) (" + "|".join(TYPES) + r")\b(?= \(|,| is needed)", lambda m: f"{m[1]} {SHORT[m[2]]}", text)


def _these(names: str | None) -> str:
    return f" These do: {', '.join(chr(34) + label(n) + chr(34) for n in names.split(', '))}." if names else ""


def plain(problem: str, cards: dict) -> str:
    """One problem of chain.check without its place, in words for the page."""
    rest = place(problem)[1]
    if "no pieces" in rest:
        return "Add at least one piece."
    if rest.startswith("say what exactly"):
        return "Say what exactly it should do."
    gone = re.match(r"there is no piece called (.*)", rest)
    if gone:
        return f"There is no piece called \"{label(gone[1].strip(chr(39)))}\" any more. Take it out, or put another one here."
    makers = re.match(r"needs (\w+) \((.*)\), and no piece before it gives that(?:\. Pieces that do: (.*))?$", rest)
    if makers:
        return f"It needs {SHORT.get(makers[1], makers[1])} first, and nothing above it gives that." + _these(makers[3])
    other = re.match(NAME + r" cannot come from piece (\S+?)(?:: it gives (\w+), and (\w+) is needed)?$", rest)
    if other:
        return (f"This cannot come from piece {other[1]}: that one gives {SHORT.get(other[2], other[2])}, and {SHORT.get(other[3], other[3])} is needed here." if other[2]
                else "Pick again where this comes from: only a piece above it can hand something over.")
    listed = re.match(r"needs a list before it\. Pieces that give one: (.*)", rest)
    if listed:
        return "It needs a list first, and nothing above it makes one." + _these(listed[1])
    if rest.startswith("must end with a check"):
        return f"It must end with a check, like \"{label('run_tests')}\": that is how the app sees when to stop."
    if rest.startswith("must end with a question"):
        return f"It must end with \"{label('ask_user')}\": your yes is how the app sees when to stop."
    most = re.match(r"max is (.*)", rest)
    if most:
        return f"How often at most: {most[1]}."
    text = _names(rest, cards)
    return text[:1].upper() + text[1:] + ("" if text.endswith((".", "?", ")")) else ".")


def place(problem: str) -> tuple[str, str]:
    """"in the loop at 2: piece 3 (change_files) needs ..." -> ("1.loop.2", "needs ..."); "" = the whole row."""
    path, rest = "", problem
    while m := re.match(r"in the (?:(detour) of the )?(loop|each) at (\d+): ", rest):
        path, rest = f"{path}{int(m[3]) - 1}.{m[1] or m[2]}.", rest[m.end():]
    m = re.match(r"piece (\d+)(?: \(" + NAME + r"\))?:?\s*(.*)$", rest, re.S) or re.match(r"the (?:loop|each) at (\d+):?\s*(.*)$", rest, re.S)
    return (f"{path}{int(m[1]) - 1}", m[2]) if m else (path.rsplit(".", 2)[0] if path else "", rest)


# ---------- rows by path ----------
def _split(path: str) -> tuple[list, int]:
    """"2.loop.0" -> ([2, "loop"], 0)"""
    parts = [int(x) if x.isdigit() else x for x in path.split(".")]
    return parts[:-1], parts[-1]


def _at(rows: list, where: list) -> list:
    for part in where:
        rows = rows[part]
    return rows


def number(path: str, rows: list) -> str:
    """The number the page shows: "1.loop.0" -> "2.1"; the pieces one level down count on after those of the box."""
    out, held = [], rows
    parts = path.split(".")
    for n, part in enumerate(parts):
        if part.isdigit():
            i, before = int(part), len(chain.body(row)) if n and parts[n - 1] == "detour" else 0
            out.append(str(i + 1 + before))
            row = held[i]
        else:
            held = row.get(part) or []
    return ".".join(out)


def _every(rows: list, path: str = "", item: bool = False):
    """(path, row, is it inside a "do for each" box) for every row."""
    for i, row in enumerate(rows if isinstance(rows, list) else []):
        yield f"{path}{i}", row, item
        for key in BOXES if isinstance(row, dict) else ():
            yield from _every(row.get(key) or [], f"{path}{i}.{key}.", item or key == "each")


def _tie(rows: list, outer: tuple = ()) -> list:
    """A copy where each "from" number is a name of its row instead, so rows can go in and out."""
    out = []
    for row in rows:
        if not isinstance(row, dict):
            out.append({"use": row})
            continue
        row = dict(row, _id=f"#{id(row)}")
        if isinstance(row.get("from"), dict):
            row["from"] = {k: out[n - 1]["_id"] if isinstance(n, int) and 0 < n <= len(out) else outer[-n - 1]["_id"] if isinstance(n, int) and -len(outer) <= n < 0 else n
                           for k, n in row["from"].items()}
        for key in BOXES:
            if key in row:
                row[key] = _tie(row[key] or [], (*outer, *out))
        out.append(row)
    return out


def _untie(rows: list, outer: tuple = ()) -> list:
    out, ids = [], []
    for row in rows:
        row = dict(row)
        mine = row.pop("_id", "")
        if isinstance(row.get("from"), dict):
            now = {**{r: -i for i, r in enumerate(outer, 1)}, **{r: i for i, r in enumerate(ids, 1)}}
            row["from"] = {k: now.get(n) if isinstance(n, str) else n for k, n in row["from"].items() if not isinstance(n, str) or n in now}
        for key in BOXES:
            if key in row:
                row[key] = _untie(row[key], (*outer, *ids))
        out.append(row)
        ids.append(mine)
    return out


# ---------- the problems, and what one click can do ----------
def look(rows: list, cards: dict, slots: dict | None = None) -> dict:
    """{wired, problems: [{path, at (its number in its own row or box, from 1), text, fix}], extras}. slots: what the workflow itself is given."""
    wired, bad = chain.check(rows, cards)
    problems, every = [], {path: (row, item) for path, row, item in _every(rows)}

    def add(path, text, mended):
        problems.append({"path": path, "at": _split(path)[1] + 1 if path else None, "text": text, "fix": mended})

    for text in bad:
        path = place(text)[0]
        row, item = every.get(path, (None, False))
        if is_box(row) and not chain.body(row):
            add(path, "Nothing in here yet. Click on the left what it should do.", None)
        else:
            said = plain(text, cards)
            if path:                                  # "piece 1" of a box is piece 2.1 on the page
                said = re.sub(r"come from piece (\d+)", lambda m: "come from piece " + number(".".join(map(str, [*_split(path)[0], int(m[1]) - 1])), rows) if 0 < int(m[1]) <= _split(path)[1] else m[0], said)
            mended = fix(rows, path, wired, cards, place(text)[1], item) if path and row is not None else None
            add(path, re.sub(r" These do: .*$", "", said) if mended else said, mended)
    for path, (row, item) in every.items():
        if is_box(row) and row.get("loop") and len(row["loop"]) == 1 and row["loop"][0].get("use") in ("run_tests", "check_file", "ask_user"):
            add(path, "Only the end of the box is there. Put the piece that does the work above it, or every round is the same.", None)
        words = " ".join(map(str, [row.get("what") or "", *(row.get("fill") or {}).values()])) if isinstance(row, dict) else ""
        for blank in sorted(set(ways.BLANK.findall(words)) - set(slots or {}) - ({"item"} if item else set())):
            add(path, "\"This part\" only works inside \"Do for each\". Take it out here." if blank == "item"
                else f"{{{blank}}} is not something this workflow is given. Take it out.", None)
    return {"wired": wired, "problems": problems, "extras": extras(rows, cards) if not problems else None}


def _left(rows: list, path: str, cards: dict) -> bool:
    """Is something still wrong with this piece, its missing words left aside?"""
    return any(place(b)[0] == path and "say what exactly" not in b for b in chain.check(rows, cards)[1])


def fix(rows: list, path: str, wired: list, cards: dict, text: str = "", item: bool = False) -> dict | None:
    """What one click can do about the piece at *path*, and only about that one: {"say": button text, "rows": all rows, new}, or None."""
    where, i = _split(path)
    tied = _tie(rows)
    held = _at(tied, where)
    row, mine = held[i], held[i]["_id"] if "_id" in held[i] else ""

    def done(say: str, check: bool = True):
        new = _untie(tied)
        at = next((n for n, r in enumerate(held) if r.get("_id") == mine), i)
        return None if check and _left(new, ".".join(map(str, [*where, at])), cards) else {"say": say, "rows": new}

    if is_box(row):
        if text.startswith("needs a list"):
            held.insert(i, {"use": "list_parts", "what": "{item}" if item else "{what}"})
            return done(f"Add \"{label('list_parts')}\" above it")
        if text.startswith("must end with"):
            end = {"use": "ask_user", "what": "Is this right? Say yes, or say what has to change."} if "question" in text else {"use": "run_tests"}
            row["loop"].append(end)
            return done(f"Add \"{label(end['use'])}\" at the end")
        return None
    if row.get("use") not in cards:
        held.pop(i)
        return done("Take it out", False)
    if text.startswith("say what exactly"):
        row["what"] = "{item}" if item else "{what}"
        return done("Use this part" if item else "Use the subject", False)
    slots = cards[row["use"]]["in"]
    givers = {r["_id"]: r for _p, r, _i in _every(tied) if "_id" in r}
    kept = {k: n for k, n in (row.get("from") or {}).items() if n in givers and joins(chain.out_card(givers[n], cards), slots.get(k) or {}) or n == 0 and (slots.get(k) or {}).get("optional")}
    if kept != (row.get("from") or {}):
        row["from"] = kept
        if done(""):
            return done("Let the app put it right")
    if any(not chain.body(r) and r.get("use") not in cards for r in held[:i]):
        return None
    now = _at(wired, where)[i]                        # only what this piece lacks: what it has already, and the pieces before it, count as right
    has = {**{s: "-" for s in now.get("from") or {}}, **(row.get("fill") or {})}
    head = [r if chain.body(r) else dict(r, fill={s: "-" for s in cards[r["use"]]["in"]}) for r in held[:i]] + [dict(row, fill=has)]
    was = {r["_id"]: r for r in held if "_id" in r}
    head, said = chain.mend(head, {n: dict(c, careful=False) for n, c in cards.items()})
    if not said:
        return None
    held[:i + 1] = [was[r["_id"]] if "_id" in r else dict(r, what=r["what"] if row.get("what") else "{item}" if item else "{what}") for r in head]
    return done("Add " + ", ".join(_added(s) for s in said))


def _added(said: str) -> str:
    """mend()'s note, for the button: "find_in_files before change_files (it needs places)" -> "\"Find in files\" before \"Change files\""."""
    made = re.match(r"(\w+) before (\w+)", said)
    if made:
        return f"\"{label(made[1])}\" before \"{label(made[2])}\""
    yes = re.match(r"your yes before (\w+)", said)
    return f"a question for your yes before \"{label(yes[1])}\"" if yes else said


TESTED = ("run_tests", "build_and_test", "build_in_parts", "fix_job", "feature_job", "change_job")


def extras(rows: list, cards: dict) -> dict | None:
    """The row is right; what mend() would still add: a test run after changes. (A careful tool piece waits for the yes by itself: piecework.)"""
    calm = {n: dict(c, careful=bool(c.get("careful")) and "tool" not in c["do"]) for n, c in cards.items()}
    tied = _tie(rows)
    boxed = [name for r in rows if chain.body(r) for name in uses([r])]
    better, said = chain.mend(tied, calm, has_tests=not any(t in boxed for t in TESTED))
    better = _untie(better)
    if not said or chain.check(better, cards)[1]:
        return None
    return {"say": "Add " + ", ".join(_added(s) for s in said), "rows": better}
