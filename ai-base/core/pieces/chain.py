"""Pieces in a row: which output goes into which input, what does not fit (in plain words), and mending it where the app can.

A row is {"use": piece, "what": text, "fill": {slot: text}, "from": {slot: number of an earlier row, counted from 1}}, or one that holds
other rows (loops, 12-21 user: "loop if it fails, after 3 fails hop down a level for a bug hunt, come back up"):
  {"loop": [rows], "until": "passed" | "yes", "max": 3, "detour": [rows]}   again and again until its last piece passes (or the user says yes);
      when all rounds are used: the detour once, one more round, then the user is asked
  {"each": [rows], "max": 10}   once for every line of the list a piece before it gave; {item} in the words = that line"""
from __future__ import annotations

import re

from ..workplan import jobs
from .types import TYPES, joins

MAX = 25
FROM_REQUEST = ("text", "file", "folder", "facts")  # what a tool piece may get straight from the request, in a step of its own


UNTIL = ("passed", "yes")
ROUNDS = 3


def body(row: dict) -> list:
    return row.get("loop") or row.get("each") or [] if isinstance(row, dict) else []


def out_card(row: dict, cards: dict) -> dict:
    """What a row gives: its piece's card, or for a loop the card of its last piece."""
    held = body(row)
    return out_card(held[-1], cards) if held else cards.get(row.get("use"), {}) if isinstance(row, dict) else {}


def _check_block(i: int, row: dict, cards: dict, before: list[dict], skip: int = 0) -> tuple[dict, list[str]]:
    kind, bad = "loop" if "loop" in row else "each", []
    held, wrong = check(row[kind], cards, before)
    bad += [f"in the {kind} at {i}: {w}" for w in wrong]
    most = row.get("max", ROUNDS if kind == "loop" else 10)
    if not isinstance(most, int) or not 1 <= most <= (10 if kind == "loop" else 30):
        bad.append(f"the {kind} at {i}: max is a number from 1 to {10 if kind == 'loop' else 30}")
    new = {"use": "", kind: held, "max": most, "from": {}, "what": "", "fill": {}, "blanks": []}
    if kind == "loop":
        new["until"] = row.get("until", "passed")
        gives = out_card({"loop": held}, cards).get("out")
        if new["until"] not in UNTIL:
            bad.append(f"the loop at {i}: until is passed or yes")
        elif held and gives != ("passed" if new["until"] == "passed" else "reply"):
            bad.append(f"the loop at {i} must end with a " + ("check (a piece that gives passed, like run_tests or check_file)" if new["until"] == "passed" else "question to the user (ask_user)")
                       + ": without it the app cannot see when to stop")
        if row.get("detour"):
            new["detour"], wrong = check(row["detour"], cards, before)
            bad += [f"in the detour of the loop at {i}: {w}" for w in wrong]
    else:
        lists = [n for n, b in enumerate(before, 1) if out_card(b, cards).get("out") == "list"]
        if not lists:
            bad.append(f"the each at {i} needs a list before it. Pieces that give one: " + ", ".join(n for n, c in cards.items() if c["out"] == "list"))
        else:
            new["from"] = {"list": lists[-1] - skip if lists[-1] > skip else -lists[-1]}    # skip: the rows of before that stand outside
    return new, bad


def inside(rows: list, cards: dict, seen=None) -> set[str]:
    """Every piece used, also inside workflows."""
    seen = set() if seen is None else seen
    for row in rows if isinstance(rows, list) else []:
        if body(row):
            inside(body(row) + (row.get("detour") or []), cards, seen)
            continue
        name = row.get("use") if isinstance(row, dict) else None
        if name and name not in seen:
            seen.add(name)
            inside(((cards.get(name) or {}).get("do") or {}).get("chain") or [], cards, seen)
    return seen


def check(rows: list, cards: dict, outer: list = ()) -> tuple[list[dict], list[str]]:
    """(the rows with every input wired, what is wrong). A slot takes: its own words, the row named, else the nearest earlier piece that
    gives the right thing. outer: the wired rows before a loop, for the rows inside it ("from" -2 = the second row outside)."""
    wired, bad = [], []
    if not isinstance(rows, list) or not rows:
        return [], ["there are no pieces"]
    if len(rows) > MAX:
        return [], [f"too long: {len(rows)} pieces, at most {MAX}. Put some of them into a workflow of their own"]
    for i, row in enumerate(rows, 1):
        if body(row):
            new, wrong = _check_block(i, row, cards, [*outer, *wired], len(outer))
            wired.append(new)
            bad += wrong
            continue
        card = cards.get(row.get("use")) if isinstance(row, dict) else None
        if not card:
            bad.append(f"piece {i}: there is no piece called {row.get('use') if isinstance(row, dict) else row!r}")
            wired.append({"use": "", "what": "", "fill": {}, "from": {}})
            continue
        blanks = []
        fill = {k: str(v) for k, v in (row.get("fill") or {}).items() if k in card["in"] and str(v).strip()}
        source, given = {}, row.get("from") if isinstance(row.get("from"), dict) else {}
        what = str(row.get("what") or fill.get("what") or "").strip()
        for slot, spec in card["in"].items():
            if slot == "what":
                if len(what) < 3 and not spec.get("optional"):
                    bad.append(f"piece {i} ({card['name']}): say what exactly it should do (what)")
                continue
            if slot in fill:
                continue
            if slot in given:
                n = given[slot]
                if n == 0 and spec.get("optional"):
                    continue                          # 0 = nothing, on purpose
                giver = out_card(wired[n - 1], cards) if isinstance(n, int) and 1 <= n < i else out_card(outer[-n - 1], cards) if isinstance(n, int) and -len(outer) <= n < 0 else {}
                gives = giver.get("out")
                if gives and joins(giver, spec):
                    source[slot] = n
                    continue
                bad.append(f"piece {i} ({card['name']}): {slot} cannot come from piece {n}" + (f": it gives {gives}, and {spec['type']} is needed" if gives else ""))
                continue
            best = max(((joins(out_card(w, cards), spec), n) for n, w in enumerate(wired, 1)), default=(0, 0))
            if not best[0] and outer:                 # inside a loop: what stands before the loop counts too
                best = max(((joins(out_card(w, cards), spec), n) for n, w in enumerate(outer, 1)), default=(0, 0))
                best = (best[0], -best[1])
            if best[0]:
                source[slot] = best[1]
            elif "tool" in card["do"] and spec["type"] in FROM_REQUEST:
                wrong_kind = [w["use"] for w in wired if cards.get(w["use"], {}).get("out") == "file" and spec.get("ext") and i > 1]
                if wrong_kind and not re.search("|".join(re.escape(e) for e in spec["ext"]), str(row.get("what")) + " ".join(str(r.get("what")) for r in rows if isinstance(r, dict)), re.I):
                    bad.append(f"piece {i} ({card['name']}) needs {spec.get('about') or 'a file'} ({', '.join(spec['ext'])}), and {wrong_kind[-1]} does not give that")
                blanks.append(slot)                   # the model fills it in from the request, in a step of its own
            elif not spec.get("optional"):
                makers = [n for n, c in cards.items() if joins(c, spec) == 2][:4]
                bad.append(f"piece {i} ({card['name']}) needs {spec['type']} ({spec.get('about') or TYPES[spec['type']]}), and no piece before it gives that"
                           + (f". Pieces that do: {', '.join(makers)}" if makers else ""))
        wired.append({"use": card["name"], "what": what, "fill": fill, "from": source, "blanks": blanks})
    return wired, bad


def mend(rows: list, cards: dict, has_tests: bool = False) -> tuple[list[dict], list[str]]:
    """What the app can put right by itself: a piece that needs something gets the simplest built-in piece that gives it, code changes
    get a test run, a careful piece gets the user's yes first. (new rows, what was added)."""
    rows, said = [dict(r) for r in rows if isinstance(r, dict) and (r.get("use") in cards or body(r))], []
    i = 0
    while i < len(rows) and len(rows) <= MAX:
        if body(rows[i]):                             # loops are made by the user or in a workflow card: left as they are
            i += 1
            continue
        card = cards[rows[i]["use"]]
        earlier = [out_card(r, cards) for r in rows[:i]]
        before = [c.get("out") for c in earlier]
        for slot, spec in card["in"].items():
            if "tool" in card["do"] and spec["type"] in FROM_REQUEST:
                continue                              # the request names it (the file to convert): nothing has to make it first
            if slot == "what" or spec.get("optional") or slot in (rows[i].get("fill") or {}) or any(joins(b, spec) for b in earlier):
                continue
            maker = next((n for n, c in cards.items() if c.get("by") == "app" and "step" in c["do"] and joins(c, spec) == 2
                          and all(k == "what" or s.get("optional") for k, s in c["in"].items())), None)
            if maker:
                rows = _shift(rows, i)
                rows.insert(i, {"use": maker, "what": rows[i].get("what") or spec.get("about") or spec["type"]})
                said.append(f"{maker} before {card['name']} (it needs {spec['type']})")
                break
        else:
            if card.get("careful") and "reply" not in before[-1:]:
                rows = _shift(rows, i)
                rows.insert(i, {"use": "ask_user", "what": f"May the app do this now: {card['about']} ({rows[i].get('what') or card['name']})"})
                said.append(f"your yes before {card['name']}")
                i += 1
            i += 1
            continue
    last = max((n for n, r in enumerate(rows) if r.get("use") == "change_files"), default=-1)
    if has_tests and last >= 0 and not any(r.get("use") in ("run_tests", "fix_job", "feature_job", "change_job", "build_and_test") for r in rows[last + 1:]):
        rows = _shift(rows, last + 1)
        rows.insert(last + 1, {"use": "run_tests"})
        said.append("a test run after the changes")
    return rows, said


def _shift(rows: list[dict], at: int) -> list[dict]:
    """A row goes in at *at* (0-based): the numbers in later rows that point at it or past it move up."""
    return [dict(r, **{"from": {k: n + 1 if isinstance(n, int) and n > at else n for k, n in r["from"].items()}}) if isinstance(r.get("from"), dict) else r for r in rows]


def flat(rows: list[dict], cards: dict, depth: int = 0) -> list[dict]:
    """Workflows inside are opened, down to the pieces that do something. Rows must be wired (check). "from" then holds positions in
    this flat list (from 1)."""
    out, ends = [], {}                                # ends: row number here -> position of its last flat piece
    for n, row in enumerate(rows, 1):
        source = {k: ends.get(v, v) for k, v in (row.get("from") or {}).items() if v in ends or v < 0}
        if body(row):
            out.append(dict(row, **{"from": source, "seen": dict(ends)}))
            ends[n] = len(out)
            continue
        card = cards[row["use"]]
        if "chain" in card["do"] and depth < 5:
            start = len(out)
            wired, _bad = check(card["do"]["chain"], cards)
            for part in flat(wired, cards, depth + 1):
                if body(part):                            # words of the workflow go into the loop's rows too
                    part = _fill_block(part, row, card)
                    part["seen"] = {k: v + start for k, v in part["seen"].items()}
                    part["from"] = {k: v + start for k, v in part["from"].items()}
                    out.append(part)
                    continue
                part = dict(part, **{"from": {k: v + start if v > 0 else v for k, v in part["from"].items()}, "what": _blanks(part["what"], row, card),
                                     "within": [row["use"], *part.get("within", [])]})
                fill = {}
                for slot, value in part["fill"].items():
                    outer = re.fullmatch(r"\{(\w+)\}", value.strip())
                    if outer and outer[1] in card["in"] and outer[1] not in (row.get("fill") or {}) and outer[1] != "what":
                        if outer[1] in source:
                            part["from"][slot] = source[outer[1]]     # the workflow's input came from a piece before it
                        else:
                            part.setdefault("blanks", []).append(slot)
                        continue
                    fill[slot] = _blanks(value, row, card)
                part["fill"] = fill
                out.append(part)
        else:
            out.append({"use": row["use"], "what": row.get("what", ""), "fill": dict(row.get("fill") or {}), "from": source, "blanks": list(row.get("blanks") or [])})
        ends[n] = len(out)
    return out


def _fill_block(block: dict, row: dict, card: dict) -> dict:
    def go(rows):
        return [_fill_block(r, row, card) if body(r) else dict(r, what=_blanks(r.get("what", ""), row, card), fill={k: _blanks(v, row, card) for k, v in (r.get("fill") or {}).items()})
                for r in rows]
    return dict(block, **{k: go(block[k]) for k in ("loop", "each", "detour") if block.get(k)})


def with_item(rows: list, item: str) -> list:
    """{item} in the words of a row (and of rows inside it) becomes this line of the list."""
    return [dict(r, **{k: with_item(r[k], item) for k in ("loop", "each", "detour") if r.get(k)}) if body(r)
            else dict(r, what=str(r.get("what", "")).replace("{item}", item), fill={k: str(v).replace("{item}", item) for k, v in (r.get("fill") or {}).items()}) for r in rows]


def words(rows: list) -> str:
    return " > ".join(("repeat (" if "loop" in r else "for each (") + words(body(r)) + ")" if body(r) else str(r.get("use")) for r in rows)


def _blanks(text: str, row: dict, card: dict) -> str:
    """{what} and other {slot} blanks in a workflow's words are filled from the row that uses it."""
    values = dict(row.get("fill") or {}, what=row.get("what") or "")
    return re.sub(r"\{(\w+)\}", lambda m: values.get(m[1], m[0]) if m[1] in card["in"] else m[0], str(text or ""))


def steps(rows: list[dict], cards: dict, first: int = 1) -> list[dict]:
    """The driver's steps for wired rows: kind, title, app, rules, and piece, out, uses {slot: step number}, fill, ways, blanks."""
    out, ends = [], {}
    for n, row in enumerate(flat(rows, cards), 1):
        if "loop" in row and out and out[-1]["app"]:
            out[-1]["rules"] = {}                     # a check right before a loop: the loop is the repair
        if body(row):
            kind = "loop" if "loop" in row else "each"
            title = (f"Repeat until {'the user says yes' if row['until'] == 'yes' else 'the check passes'}, at most {row['max']} times: " if kind == "loop"
                     else f"For each line of the list, at most {row['max']}: ") + words(body(row))
            out.append({"kind": "check", "title": title[:390], "app": kind, "rules": {}, "piece": kind, "out": out_card(row, cards).get("out", "text"), "fill": {}, "within": row.get("within", []),
                        "uses": {k: ends[v] if v > 0 else v for k, v in row["from"].items() if v in ends or v < 0}, "block": {k: row[k] for k in ("loop", "each", "detour", "until", "max") if k in row},
                        "seen": {k: ends[v] for k, v in row["seen"].items() if v in ends}})
            ends[n] = first + len(out) - 1
            continue
        card, do = cards[row["use"]], cards[row["use"]]["do"]
        uses = {k: ends[v] if v > 0 else v for k, v in row["from"].items() if v in ends or v < 0}
        what = row["what"].rstrip(". ")
        meta = {"piece": row["use"], "out": card["out"], "uses": uses, "fill": {**({"what": what} if "tool" in do and what else {}), **row["fill"]}, "within": row.get("within", [])}
        if "job" in do:
            for kind, title, app, rules in jobs.steps(do["job"], what):
                out.append(dict(meta, kind=kind, title=title if kind in ("check",) else f"{title} -- for: {what}"[:390], app=app, rules=dict(rules), job=do["job"]))
        elif "app" in do:
            if "what" in card["in"] and what:             # the app's step needs the words too (deep research: what about)
                meta["fill"] = {"what": what, **meta["fill"]}
            out.append(dict(meta, kind="check", title=(f"{card['name'].replace('_', ' ').capitalize()}: {what}" if "what" in card["in"] and what else card["about"])[:390], app=do["app"], rules={"fail": "repair"} if card.get("fail") == "repair" else {}))
        elif "tool" in do:
            if row.get("blanks"):
                need = "; ".join(f"{b} = {card['in'][b].get('about') or b}" for b in row["blanks"])
                out.append(dict(meta, kind="decide", out="text", app="", rules={}, blanks=row["blanks"],
                                title=f"Fill in the blanks for {card['name']} ({card['about']}): {need}. In done's answer, one line each: name: value"))
                meta = dict(meta, filled_by=first + len(out) - 1)
            out.append(dict(meta, kind="check", title=(card["about"] + (f": {what}" if what else ""))[:390], app="piece", rules={}, ways=do["tool"], fail=card.get("fail", "ask")))
        else:
            title = re.sub(r"(?<!\{)\{(\w+)\}(?!\})", lambda m: what if m[1] == "what" else row["fill"].get(m[1]) or f"(step {uses[m[1]]}'s result)" if m[1] == "what" or m[1] in row["fill"] or m[1] in uses else "", do["title"]).replace("{{", "{").replace("}}", "}")
            out.append(dict(meta, kind=do["step"], title=title[:390], app="", rules={}))
        ends[n] = first + len(out) - 1
    return out
