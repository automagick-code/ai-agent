"""The top of the language: a message becomes one or more rows (piece, thing, about, when), and the rows run one after the other. Tested 12-23 with the real model on 166 everyday messages:
these 2 pieces + "when" were right 158 times, the 8 pieces of draft 2 149 times. Whatever else there is to decide is decided below, by what the app sees."""
from __future__ import annotations

import re

from . import engine
from .ask import T, l, o, one

FIND = "the user wants to KNOW something, wants something FOUND, or wants advice what he should do or which one is best. Nothing is changed, made or bought. Not for a complaint that something does not work"
DO = ("something must be different afterwards: something is made, written, downloaded, installed, changed, converted, moved, removed, set, switched, repaired or got back. "
      "Also when the user only says that something fails, crashes, is slow or is gone: he wants it to work again, and this piece finds the cause by itself")
PIECES = {
    "find out": FIND,
    "get it done": DO + ". Also when it goes out to other people or costs money: send, post, book, order, buy, cancel",
    "undo": "put back what was changed before, or stop what is running",
    "talk": "small talk, a question about you yourself, or about what was said earlier in this talk (what did i ask, what did you mean). No work",
    "ask": "it can not be known what the user means, not even roughly",
}
WHEN = {"now": "the work can be done right away. Also when he does not say when, and when a date only belongs to the thing itself (book it for friday)", "later": "the work itself must wait or be repeated: a reminder, every day, tell me when something happens"}
ABOUT = ("web", "files", "code", "this computer", "another device", "people and accounts")
SHAPE = o(steps=l(o(thing={"type": "string", "maxLength": 400}, piece=one(*PIECES), about=one(*ABOUT), when=one(*WHEN)), 6, 1))
SYSTEM = "You sort what a user asks for into a few ready-made pieces. You do not do the work and you do not answer the user."
WORK = {"find out": "find_out", "get it done": "get_done"}


def question(message: str, earlier=()) -> str:
    return ("The pieces:\n" + "\n".join(f"- {n}: {t}" for n, t in PIECES.items())
            + "\n\nEach piece looks up what it needs by itself, gets the programs it needs, checks its own work and tells the user how it went. So never add a step for looking things up first, "
              "for checking or for reporting.\nUse ONE step when the user wants one thing. Use more only when he wants several different things, in the order they must happen."
              "\nthing: what exactly, in the user's words. about: where the work happens."
              "\nwhen: " + "; ".join(f"{n} = {t}" for n, t in WHEN.items()) + ". What must happen then belongs into this same step."
            + ("\n\nEarlier in this talk (only so you know what \"it\" and \"that\" mean; do not do it again):\n" + "\n".join(earlier) + "\nWhen he speaks of something from there, name it in full in thing." if earlier else "")
            + f"\n\nThe user writes:\n\"\"\"{message}\"\"\"")


def rows(job: engine.Job, message: str, earlier=()) -> list[dict]:
    """What he wants, as rows. [] = no usable answer: the older way takes over."""
    kept = job.d.get("rows")
    if kept is not None:
        return kept
    s = engine.State(job, job.d.setdefault("top", {}), "top")
    got = s.ask(question(message[:6000], earlier), SHAPE, SYSTEM)
    job.d["rows"] = [dict(r, thing=r.get("thing") or message) for r in got.get("steps") or [] if r.get("piece")]
    job.d["rows"] = together(job.d["rows"], message)
    if vague(message, earlier) and any(r["piece"] in WORK for r in job.d["rows"]):
        job.d["rows"] = [{**job.d["rows"][0], "piece": "ask"}]
    if len(job.d["rows"]) == 1 and not earlier:       # one thing: his own words say it best
        job.d["rows"][0]["thing"] = message
    job.save()
    return job.d["rows"]


_WHY = re.compile(r"\b(?:why|cause|reason|what is wrong|whats wrong|what's wrong|what goes wrong)\b", re.I)


_TELL = re.compile(r"\b(?:what|which) (?:each|the|every|was|were|you|it)\b.{0,30}\b(?:bugs?|cause|change[sd]?|wrong|fix(?:ed)?|did|was)\b|\breport (?:of|on|about) (?:it|that|the (?:fix|change|bug))", re.I)


_NEXT = re.compile(r"\b(?:after|before|once|when|as soon as) (?:that|this|it|you|they|all)(?:'s| is| are| have| has)?(?: (?:done|ready|finished|over))?\b|\bafterwards\b|\bbefore (?:you|i)\b", re.I)      # "and delete it after that" is the next step, not a later time
_THEM = re.compile(r"\b(?:them|these|those|it|that|this|the (?:result|answer|list|numbers?|findings?))\b", re.I)          # what was found out goes straight into the work: one job
_FIX = re.compile(r"(?:^|[,.;:]|\band|\bthen)\s*(?:then\s+|please\s+|and\s+)*(?:fix|repair|correct|solve)\s+(?:it|them|that|this|the)\b", re.I)
_NEEDS = re.compile(r"\bi(?:'d| would)?\s*(?:need|want|like to have|could use)\s+(?:to (?:get|have|install)\s+)?(?:a|an|some|this|the)\s+(?:[\w\-.]+\s+){0,3}?(?:program|app|tool|software|package)\b|\b(?:install|get me|download)\b", re.I)
_ASKS = re.compile(r"\?|\b(?:which|what|best|better|should i|is there|do you know|recommend|worth|how)\b", re.I)
_ONLY = re.compile(r"\b(?:do not|don't|dont|without|not yet|before you|how (?:to|do|can|would|should))\b[^.;]{0,30}\b(?:fix|repair|correct|solv|chang)", re.I)


_CLOCK = re.compile(r"\b(?:later|remind\w*|every|each (?:day|week|month|morning|evening|night|hour|time)|daily|weekly|monthly|hourly|tomorrow|tonight|whenever|when|once|as soon as|after|before|until|always|regularly|watch|keep an eye|notify|alert|warn|let me know|tell me (?:if|when)|at \d|in (?:an?|\d+|\w+) (?:min\w*|hours?|days?|weeks?|months?)|on (?:mon|tues|wednes|thurs|fri|satur|sun)day|(?<!within the )(?<!in the )(?<!over the )(?<!for the )next (?:week|month|year|time)|o'?clock|\d ?(?:am|pm)|\d:\d\d)\b", re.I)


_SAY = re.compile(r"^\W*(?:please |can you |could you |pls )*(?:sum(?: it| this| that)? up|summari[sz]e|give me (?:a |an |the )?(?:\w+ )?(?:summary|overview)|explain|describe|tell me)\b", re.I)
_KEEP = re.compile(r"\b(?:write|save|put|store|file called|called|into (?:a |the )?(?:file|\S+\.\w{1,5})|as (?:a )?(?:file|pdf|\S+\.\w{1,5})|send|mail)\b", re.I)
_BACK = re.compile(r"\b(?:undo|undone|revert|restore|roll ?back|take (?:it|that|this|them) back|put\b.{0,40}\bback|back (?:to|how|the way|as) |as it was|how it was|the way it was|go back|bring\b.{0,30}\bback|rückgängig|zurück|mach das weg|never ?mind)\b", re.I)
_EMPTY = set("fix it that this make do please the a again better work works working now can you could just go help me my thing stuff something everything ok hey hi and to repair change solve handle sort out".split())


def vague(message: str, earlier) -> bool:
    """Not one word that says what it is about, and nothing before it either: "fix it"."""
    return not earlier and not any(w not in _EMPTY for w in re.findall(r"[\w.\-/\\]+", message.lower()))


def together(plan: list[dict], message: str) -> list[dict]:
    """Neighbours that are one job: GET IT DONE finds the cause by itself, and splits a job into parts by itself, each with its check. (12-23: "find out why, then fix it" was looked up in the files first, 2 minutes, and could not even run the tests.)"""
    if not _CLOCK.search(_NEXT.sub(" ", message)):                    # nothing in it speaks of a time to come (12-23: "what did i spend in the last three months" waited for a clock)
        plan = [{**r, "when": "now"} for r in plan]
    if len(plan) == 1 and plan[0]["piece"] == "find out" and _FIX.search(message) and not _ONLY.search(message):
        plan = [{**plan[0], "piece": "get it done"}]
    if len(plan) == 1 and plan[0]["piece"] == "find out" and _NEEDS.search(message) and not _ASKS.search(message):
        plan = [{**plan[0], "piece": "get it done"}]  # "i need a program that ..." is no question (what is there and which one, GET IT DONE asks itself). And "find the cause, add a test, then fix it" came as finding out only (12-23)
    if len(plan) > 1 and _NEEDS.search(message) and not _ASKS.search(message) and plan[-1]["piece"] == "get it done" and all(r["piece"] == "find out" for r in plan[:-1]):
        plan = [{**plan[-1], "thing": message}]       # "i need the program that ..., get it please": which one it is, GET IT DONE finds out itself
    if any(r["piece"] == "get it done" and r["when"] == "now" for r in plan):       # a bare name is no question: "there is a program for it here, soundtext" (12-23)
        plan = [r for r in plan if r["piece"] != "find out" or len(r["thing"].split()) > 2 or "?" in r["thing"]]
    if len(plan) == 1 and plan[0]["piece"] == "get it done" and _SAY.search(message) and not _KEEP.search(message):      # he wants to read it, not to have a new file (12-23: "sum up story.txt for me" made a summary.txt)
        plan = [{**plan[0], "piece": "find out", "about": "web" if re.search(r"https?://|\bwww\.", message) else "files"}]
    if not _BACK.search(message):                     # 12-23: "ok, delete the folder old" was read as undo
        plan = [{**r, "piece": "get it done", "about": "files" if r["about"] == "another device" else r["about"]} if r["piece"] == "undo" else r for r in plan]
    out: list[dict] = []
    for r in plan:
        last = out[-1] if out else None
        now = r["piece"] == "get it done" and r["when"] == "now"
        if last and now and last["when"] == "now" and (last["piece"] == "get it done" or last["piece"] == "find out" and last["about"] in (r["about"], "files", "code") and (_WHY.search(last["thing"]) or last["about"] != "web" and _THEM.search(r["thing"]))):
            out[-1] = {**r, "thing": f"{last['thing']}; then: {r['thing']}"}
        elif last and last["piece"] == "get it done" and last["when"] == "now" and r["piece"] == "find out" and r["when"] == "now" and r["about"] != "web" and not _TELL.search(r["thing"]):
            out[-1] = {**last, "thing": f"{last['thing']}; and tell him: {r['thing']}"}       # one job: whoever did it knows it best (12-23: "sort words.csv, and tell me which english word is the longest" asked the dictionaries of the world)
        elif last and last["piece"] == "get it done" and last["when"] == "now" and r["piece"] == "find out" and _TELL.search(r["thing"]):
            continue                                  # telling what was done belongs to every job; his whole message goes along anyway
        else:
            out.append(r)
    return out


def run(job: engine.Job, message: str, earlier=()) -> dict:
    """All rows, one after the other. {"is", "text", "rows"}; "waiting" with a question when only he can say how it goes on."""
    job.d["wish"] = job.d["wish"] or message
    plan, done = rows(job, message, earlier), job.d.setdefault("done", [])
    clock = bool(job.d.get("clock"))                  # only in the chat: a test puts nothing on his clock
    work = [r for r in plan if r["piece"] in WORK and (r["when"] == "now" or clock)]
    for n, row in enumerate(work):
        if n < len(done):
            continue
        name = WORK[row["piece"]] if row["when"] == "now" else "later"
        args = {"thing": row["thing"], "message": message} if name == "later" else {"question": row["thing"], "about": row["about"]} if name == "find_out" else {"thing": row["thing"], "about": row["about"]}
        job.d["root"] = job.d["roots"][n] if n < len(job.d.setdefault("roots", [])) else {}
        if n >= len(job.d["roots"]):
            job.d["roots"].append(job.d["root"])
        out = engine.run(job, name, args)
        if out["is"] == "waiting":
            return {**out, "rows": plan}
        done.append({"is": out["is"], "text": out.get("text") or out.get("why") or "", "row": out.get("row") or f"{'On the clock' if name == 'later' else 'Find out'} ({row['thing'][:80]})", "changes": out.get("changes") or []})
        job.save()
        if out.get("said_no") or out["is"] == "impossible" and n + 1 < len(work) and name == "get_done":
            left = [r["thing"] for r in work[n + 1:]]
            if left:
                done[-1]["text"] += "\n\nNot started, because the step before it was not done: " + "; ".join(left)
            break
    kinds = [d["is"] for d in done]
    later = [r["thing"] for r in plan if r["when"] == "later" and r["piece"] in WORK and not clock]
    text = "\n\n".join(d["text"] for d in done if d["text"]) + (f"\n\nThis I can not do yet (it needs a clock): {'; '.join(later)}" if later else "")
    return {"is": "done" if kinds and set(kinds) == {"done"} else kinds[0] if len(set(kinds)) == 1 else "partly" if kinds else "impossible", "text": text.strip(), "rows": plan, "done": done}
