"""CHOOSE, the small one: a fixed number of options, one question, one pick. The app numbers them, asks, and looks whether the answer is one of them.
The model chooses: think = something hangs on it: asked twice, the second time in the other order; only the same answer twice counts, else a third question between these two.
He chooses: the options are the answers he can click; "2", "the second", a name or half a name do as well. What the app can not read, the model reads; what nobody can read is asked again, three times at most.
args: question, options [[name, what it means], ...] (2 to 12), context [lines], by "model" | "user", many (how many at most, 1), think, none (True: "none of these" is an answer too)
out: done(pick, picks, why, sure) | impossible(why, none, said_no). sure: False = it was close, or only half an answer came"""
from __future__ import annotations

import difflib
import re

from ...ask import T, l, o, one
from ...engine import END, Loop, app, model

NAME, WHAT = "choose", "Picks from a fixed number of options: the model does it, or you"
WHY = "One question with numbered options; the app checks the pick. For comparing things with facts there is v1"
MOST, ASKS = 12, 3
NONE = "none of these"
STOP = re.compile(r"^\W*(?:no|nope|stop|cancel|none|neither|nothing|forget (?:it|that)|never ?mind|leave it|nein|keine[rsn]?|nichts|abbrechen|lass (?:es|das)|vergiss es)\b", re.I)
YOU = re.compile(r"\b(?:you (?:choose|decide|pick)|your (?:choice|call|pick)|up to you|whatever|any of them|(?:i )?do(?:n'?t| not) (?:care|mind)|surprise me|egal|entscheide? du|such du aus|mach du)\b", re.I)
NOT = re.compile(r"\b(?:not|no|but|except|without|anything|everything|all|don'?t|nicht|kein\w*|au(?:ß|ss)er|alles?|ohne|aber)\b", re.I)
PLACES = [("first", "erste"), ("second", "zweite"), ("third", "dritte"), ("fourth", "vierte"), ("fifth", "fünfte"), ("sixth", "sechste"), ("seventh", "siebte"), ("eighth", "achte"), ("ninth", "neunte"), ("tenth", "zehnte"), ("eleventh", "elfte"), ("twelfth", "zwölfte")]


def flat(text) -> str:
    return " ".join(re.findall(r"\w+", str(text or "").lower()))


def tidy(options) -> list[list[str]]:
    """[[name, meaning], ...]: a bare name is fine too; empty ones and the same twice go."""
    out: list[list[str]] = []
    for x in options or []:
        x = [x.get("name"), x.get("means") or x.get("about")] if isinstance(x, dict) else list(x) if isinstance(x, (list, tuple)) else [x]
        name, means = " ".join(str(x[0] if x and x[0] is not None else "").split()), " ".join(str(x[1] if len(x) > 1 and x[1] is not None else "").split())
        if name and name.lower() not in (y[0].lower() for y in out):
            out.append([name[:200], means[:400]])
    return out


def begin(s):
    a, rows = s.args, tidy(s.args.get("options"))
    s.d["options"] = rows
    try:
        s.d["many"] = max(1, min(int(a.get("many") or 1), len(rows) or 1))
    except (TypeError, ValueError):
        s.d["many"] = 1
    if not rows:
        s.d["why"] = "there is nothing to choose from"
        return "nothing", s.d["why"]
    if len(rows) > MOST:                              # leaving some out in silence would be a choice nobody made
        s.d["why"] = f"{len(rows)} options are too many for one question ({MOST} at most)"
        return "nothing", s.d["why"]
    if len(rows) == 1 and not a.get("none"):
        s.d["picks"], s.d["why"], s.d["sure"] = [0], "it is the only one", True
        return "only one", rows[0][0]
    return ("he chooses" if a.get("by") == "user" else "the model chooses"), f"{len(rows)} options"


# ---------- the model chooses ----------
def put(s, order: list[int], think: bool, none: bool, many: int, more=()) -> dict:
    """One question. {"picks": [places in options], "why"}; [] = none of these; {} = no usable answer."""
    rows, wish = s.d["options"], s.job.d["wish"]
    numbers = [str(n) for n in range(1, len(order) + 1)] + (["0"] if none else [])
    lines = [*([f"The user wants: {wish[:1500]}"] if wish else []), *(f"His rule: {r}" for r in s.job.d["rules"]), *(str(c)[:2000] for c in s.args.get("context") or []), *more, "",
             f"One question: {s.args['question']}", *(f"{n}. {rows[i][0]}" + (f": {rows[i][1]}" if rows[i][1] else "") for n, i in enumerate(order, 1)), *(["0. none of these fits"] if none else []), "",
             "- why: the reason, in a few words.", f"- picks: the numbers of the ones that fit, {many} at most, the best first." if many > 1 else "- pick: the number of the one that fits best."]

    def ok(g) -> str:
        got = g.get("picks") if many > 1 else [g.get("pick")]
        if not got or None in got:
            return "pick a number from the list"
        return "0 means none of these: it can not stand together with others" if "0" in got and len(got) > 1 else ""
    got = s.ask(lines, o(why=T, picks=l(one(*numbers), many, 1)) if many > 1 else o(why=T, pick=one(*numbers)), think=think, ok=ok)
    said = got.get("picks") if many > 1 else [got["pick"]] if got.get("pick") else None
    if not said:
        return {}
    return {"picks": list(dict.fromkeys(order[int(n) - 1] for n in said if n != "0")), "why": got.get("why") or "", "places": [int(n) for n in said]}


def ask(s):
    order = list(range(len(s.d["options"])))
    got = put(s, order, bool(s.args.get("think")), bool(s.args.get("none")), s.d["many"])
    if not got:
        s.d["why"] = "no usable answer came from the model"
        return "no answer", ""
    s.d["first"], s.d["picks"], s.d["why"] = got, got["picks"], got["why"]
    s.d["sure"] = True
    return ("something hangs on it" if s.args.get("think") else "ok"), said(s, got["picks"])


def said(s, picks) -> str:
    return ", ".join(s.d["options"][i][0] for i in picks) or NONE


def other_way(s):
    """The same question, the options the other way round: a pick that hangs on the order is no pick."""
    got = put(s, list(range(len(s.d["options"])))[::-1], False, bool(s.args.get("none")), s.d["many"])
    if not got:
        s.d["sure"] = False
        return "no answer", ""
    s.d["second"] = got
    return ("the same" if sorted(got["picks"]) == sorted(s.d["picks"]) else "another one"), said(s, got["picks"])


def between(s):
    """Only what the two answers do not share is still open."""
    a, b = s.d["first"]["picks"], s.d["second"]["picks"]
    both, s.d["sure"] = [i for i in a if i in b], False
    open_ = [i for i in [*b, *a] if i not in both]
    room = s.d["many"] - len(both)
    if room < 1 or not open_:
        s.d["picks"] = (both or a)[:s.d["many"]]
        return "ok", said(s, s.d["picks"])
    if len(open_) == 1 and both:                      # one answer had it, the other had not: only what both had is sure
        s.d["picks"] = both
        return "ok", said(s, both)
    none = not both and not (a and b)
    open_ = list(dict.fromkeys(open_))
    got = put(s, open_, True, none, min(room, len(open_)), ["Two answers were given to this, and they differ. Reasons for the one: " + (s.d["second"]["why"] or "none"), "Reasons for the other: " + (s.d["first"]["why"] or "none")])
    if got:
        s.d["picks"], s.d["why"] = [*both, *got["picks"]], got["why"] or s.d["why"]
    return "ok", said(s, s.d["picks"])


# ---------- he chooses ----------
def read(text: str, rows: list, many: int) -> list[int] | None:
    """What the app can read of his answer without a doubt. None = it can not."""
    low, names = flat(text), [flat(r[0]) for r in rows]
    if not low:
        return None
    exact = [i for i, r in enumerate(rows) if str(text).strip().lower() == r[0].lower()] or [i for i, n in enumerate(names) if n == low]
    if len(exact) == 1:
        return exact
    if NOT.search(low):                               # "not the second", "all but 3": reading a number out of that would be the wrong way round
        return None
    by_name = [i for i, n in enumerate(names) if n and re.search(rf"\b{re.escape(n)}\b", low)]
    by_name = [i for i in by_name if not any(i != k and names[i] != names[k] and names[i] in names[k] for k in by_name)]      # "png small" is not also "png"
    rest = low
    for i in by_name:
        rest = re.sub(rf"\b{re.escape(names[i])}\b", " ", rest)
    numbers = [int(n) for n in re.findall(r"\b\d+\b", rest)]
    words = rest.split()
    numbers += [n for n, pair in enumerate(PLACES, 1) if any(w == pair[0] or re.fullmatch(pair[1] + r"[nrsm]?", w) for w in words)]
    if "last" in words or any(re.fullmatch(r"letzte[nrsm]?", w) for w in words):
        numbers.append(len(rows))
    if by_name and numbers:                           # a name and a number that is none of the names: which of both?
        return by_name if sorted(set(n - 1 for n in numbers)) == sorted(by_name) else None
    if numbers:
        if any(not 1 <= n <= len(rows) for n in numbers):
            return None
        if any(re.search(rf"\b{n}\b", name) and i != n - 1 for n in numbers for i, name in enumerate(names)):
            return None                               # "2" when an option is called "2 GB"
        found = list(dict.fromkeys(n - 1 for n in numbers))
    else:
        found = by_name
        if not found:                                 # half a name, or a slip of the finger
            parts = [i for i, n in enumerate(names) if len(low) > 2 and re.search(rf"\b{re.escape(low)}", n)]
            near = difflib.get_close_matches(low, names, 2, .8) if len(low) > 3 else []
            found = parts if len(parts) == 1 else [names.index(near[0])] if len(near) == 1 else []
    return found if found and len(found) <= many else None


def points(text: str, rows: list) -> bool:
    """Is there a number or a word of an option in it? Then it is no plain no ("no, the second")."""
    words = set(flat(text).split())
    names = {w for r in rows for w in flat(r[0]).split() if len(w) > 1} - {"no", "none", "nothing", "the", "of", "them", "it"}
    return bool(words & names or any(w.isdigit() for w in words) or any(w == a or re.fullmatch(b + r"[nrsm]?", w) for w in words for a, b in [*PLACES, ("last", "letzte")]))


def ask_him(s):
    a, rows, before = s.args, s.d["options"], s.d.setdefault("said", [])
    if len(before) >= ASKS:
        s.d["why"] = "it did not become clear which one you want"
        return "not clear", s.d["why"]
    many = s.d["many"]
    text = "\n".join([*([f"I did not understand \"{before[-1][:120]}\" (question {len(before) + 1})."] if before else []), *(str(c) for c in a.get("context") or []), str(a["question"]), *(f"{n}. {r[0]}" + (f": {r[1]}" if r[1] else "") for n, r in enumerate(rows, 1)),
                      *([f"Up to {many} of them, for example \"1 and 2\"."] if many > 1 else [])])
    said_ = s.ask_user(text, [r[0] for r in rows] + ([NONE] if a.get("none") else []), "choice")
    before.append(said_)
    found = read(said_, rows, many)
    if found:
        s.d["picks"], s.d["why"], s.d["sure"] = found, "you chose it", True
        return "chosen", said(s, found)
    hint = points(said_, rows)
    if YOU.search(said_) and not hint:
        return "the model may", said_
    if STOP.search(said_) and not hint and len(flat(said_).split()) <= 5:
        s.d["picks"], s.d["why"], s.d["said_no"] = [], "you wanted none of them", True
        return "none", said_
    return ("what did he mean" if flat(said_) else "ask again"), said_


def meant(s):
    """His own words that name no option: the model reads them, it does not choose."""
    rows = s.d["options"]
    numbers = [str(n) for n in range(1, len(rows) + 1)]
    got = s.ask([f"The user was asked: {s.args['question']}", *(f"{n}. {r[0]}" + (f": {r[1]}" if r[1] else "") for n, r in enumerate(rows, 1)), f"He answers: \"\"\"{s.d['said'][-1][:1500]}\"\"\"", "",
                 "One question: which of them does he mean?" + (f" {s.d['many']} at most." if s.d["many"] > 1 else ""), "- picks: only what his words really say. [] when they do not say it. - no: true only when he wants none of them."],
                o(picks=l(one(*numbers), s.d["many"]), no={"type": "boolean"}))
    if got.get("no") and not got.get("picks"):
        s.d["picks"], s.d["why"], s.d["said_no"] = [], "you wanted none of them", True
        return "none", ""
    if got.get("picks") and not got.get("no"):
        s.d["picks"], s.d["why"], s.d["sure"] = list(dict.fromkeys(int(n) - 1 for n in got["picks"])), f"you said: {s.d['said'][-1][:200]}", True
        return "chosen", said(s, s.d["picks"])
    return "ask again", ""


def close(s):
    rows, picks = s.d.get("options") or [], s.d.get("picks")
    if picks:
        names = [rows[i][0] for i in picks]
        s.end("done", pick=names[0], picks=names, why=s.d.get("why") or "", sure=bool(s.d.get("sure")), result=", ".join(names))
    elif picks == []:
        s.end("impossible", why=s.d["why"] if s.d.get("said_no") else f"none of them fits: {s.d.get('why') or 'no reason given'}", none=True, said_no=bool(s.d.get("said_no")))
    else:
        s.end("impossible", why=s.d.get("cut") or s.d.get("why") or "no choice came out", none=False, said_no=False)
    return "ok", s.out["is"]


def table() -> Loop:
    return Loop(NAME, "Choose", WHAT, "begin", "close", 1, {
        "begin": app("Numbers the options, and looks who chooses", begin, {"the model chooses": "ask", "he chooses": "ask_him", "only one": "close", "nothing": "close"}, 1, "close"),
        "ask": model("Which one fits?", ask, {"ok": "close", "something hangs on it": "other_way", "no answer": "close"}, 1, "close"),
        "other_way": model("The same question with the options the other way round", other_way, {"the same": "close", "another one": "between", "no answer": "close"}, 1, "close"),
        "between": model("The two answers differ: one more question, only between these", between, {"ok": "close"}, 1, "close"),
        "ask_him": app("You choose", ask_him, {"chosen": "close", "none": "close", "the model may": "ask", "what did he mean": "meant", "ask again": "ask_him", "not clear": "close"}, ASKS + 1, "close", uses="A question to you"),
        "meant": model("Which one did you mean?", meant, {"chosen": "close", "none": "close", "ask again": "ask_him"}, ASKS, "ask_him"),
        "close": app("Notes the pick", close, {"ok": END}, 1, END),
    })
