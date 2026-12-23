"""Walking along a plan of filled-in sentences (madlib.py). 12-22: on 15 whole jobs the model picked the right sentences, and the walking broke: it judged one
step against the whole job and did finished work again (20 of 82 steps), had no way to hand a login to the user (13 steps), turned the user's rules
into work, and walked on past a failure. So here the model only says what came out of THIS step; what happens next is decided by code.
No model calls and nothing of the app in here: tasks/madlib_try.py and the app use the same rules."""
from __future__ import annotations

import re

from core.pieces import madlib

GO, AGAIN, HAND, ASK, REPLAN = "go on", "again", "hand to the user", "ask the user", "plan again"
WORKED, PART, FAILED = "it worked", "it worked in part", "it did not work"
# what is in the way -> what the app does about it, once; after that the user is asked
BLOCKS = {"nothing": AGAIN, "a mistake that can be repaired": AGAIN, "a program or file is missing": "get", "information is missing": "find",
          "a login, password or account": HAND, "something only the user can do or decide": HAND, "a permission or a security program": HAND}
EXPECT = {"find_out": "the answer, list or report is there. What has to be done with it later does not matter here.",
          "plan": "the list of steps is there.",
          "get_ready": "the program is there and starts. Nothing has to be made with it yet: that is a later step.",
          "make": "the thing itself is there and the check was fine. Putting it to use, sending or uploading it is a later step.",
          "run": "it was really done to the thing named in the step.",
          "keep_watch": "the watch is set and went off once. That the user signs in himself each time is fine."}

# ---------- the user's standing wishes ----------
_WISH = re.compile(r"\b(?:show|let) me (?:see |look |check )?.{0,40}\b(?:before|first)\b|\b(?:ask|check with) me\b.{0,40}\b(?:before|first)\b|\b(?:see|look at|check) it (?:before|first)\b|"
                   r"\bbefore (?:you|it|its|it's|it is|anything|they)\b.{0,30}\b(?:send|sent|post\w*|goes|go out|delet\w*|buy|pay|upload\w*|submit\w*|live)\b|"
                   r"\b(?:don'?t|do not|dont|never|without)\b.{3,}", re.I)
_SHOW = re.compile(r"\b(?:show|let|ask) me\b.*\b(?:before|first)\b|\bcheck with me\b|\b(?:see|look at|check|approve) (?:it|them|that) (?:before|first)\b|"
                   r"\bbefore\b.*\b(?:sen[dt]|post\w*|goes|go out|delet\w*|buy|pay|upload\w*|submit\w*|live)\b", re.I)
_TALKING = re.compile(r"\b[Ii] (?:know|heard|read|think)\b|\b(?:i |we )?(?:don'?t|dont|do not) (?:know|think|care|mind|have|need|want to know|understand|get it)\b", re.I)


def wishes(texts) -> list[str]:
    """The rules in the user's own messages, found by code: the model dropped "show me before you send it" (12-22)."""
    out = []
    for text in texts:
        for part in re.split(r"[.!?;\n]+|,? but |\u2014| -- ", str(text or "")):
            hit = _WISH.search(part)
            if hit and not _TALKING.search(part):
                part = re.split(r",? (?:and |but )?then\b", part[hit.start():])[0] if re.search(r"\bthen\b", part[hit.end() - 1:]) or re.search(r"\bthen\b", part[hit.start():]) else part
                said = " ".join((part if len(part) <= 90 else part[(_WISH.search(part) or hit).start():]).split()).strip(" ,-")[:160]
                if said and said.lower() not in (o.lower() for o in out):
                    out.append(said)
    return out


def rules_of(from_model, texts, most: int = 8) -> list[str]:
    """What the user said himself always stands first and can not be dropped by the model."""
    own = wishes(texts)
    return [*own, *(r for r in from_model or [] if str(r).strip() and not any(alike(r, o) >= .6 for o in own))][:most]


def show_first(rules) -> bool:
    return any(_SHOW.search(str(r)) for r in rules)


# ---------- words ----------
def _bag(text) -> set[str]:
    return set(re.findall(r"[^\W_]{4,}|\d+", str(text or "").lower())) - {"with", "from", "this", "that", "into", "then", "them", "have", "each", "folder", "work", "file", "files", "user", "years"}


def alike(a, b) -> float:
    """Words both have, of all words."""
    one, two = _bag(a), _bag(b)
    return len(one & two) / len(one | two) if one and two else 0.0


def held(a, b) -> float:
    """Words both have, of the shorter one."""
    one, two = _bag(a), _bag(b)
    return len(one & two) / min(len(one), len(two)) if one and two else 0.0


def same(a: dict, b: dict) -> bool:
    """The same work again? Strict for run and find_out (a second, larger program is not the first one)."""
    if a.get("set") != b.get("set") or (a.get("each") or "") != (b.get("each") or ""):
        return False
    if a["set"] == "make":
        return a.get("job") == b.get("job") == "make a new" and held(a.get("what"), b.get("what")) >= .8
    if a["set"] == "get_ready":
        return held(a.get("what"), b.get("what")) >= .75
    return alike(f"{a.get('what')} {a.get('with_what') or ''}", f"{b.get('what')} {b.get('with_what') or ''}") >= .8


# ---------- what the model filled in ----------
_TAIL = re.compile(r",?\s+on (?:one thing|many things)\b.*$|\.?\s+This (?:changes nothing|makes new files|changes or moves files|changes a setting or a device|sends or posts something|deletes something|spends money)\b.*$|"
                   r"\.?\s+Then (?:go on|let me pick|ask me before going on)\b.*$", re.I | re.S)


def tidy(row: dict) -> dict:
    """Only the words for the blank stay in it; a place is named once."""
    row = madlib.clean(dict(row))
    for name, (_about, choice) in madlib.LIB[row["set"]][1].items():
        if choice is None and isinstance(row.get(name), str):
            text = _TAIL.sub("", row[name]).strip()
            row[name] = re.sub(r"^use an? [^()]{3,40}\([^()]*\) to\s+", "", text, flags=re.I) or row[name]
        elif isinstance(row.get(name), list):
            row[name] = list(dict.fromkeys(row[name]))
    return row


def empty(rows) -> list[str]:
    """Blanks that were not really filled in: {what}, "?", or a word for the blank itself."""
    bad = []
    for i, r in enumerate(rows, 1):
        for name, (_about, choice) in madlib.LIB[r["set"]][1].items():
            text = str(r.get(name) or "")
            if choice is None and (re.search(r"\{\w+\}", text) or text.strip(" .?").lower() in ("", name, "its name")):
                bad.append(f"sentence {i} ({r['set']}): the blank {name} is not filled in")
    return bad


# ---------- what is risky ----------
_SENDS = re.compile(r"\b(?:sen[dt]|e?-?mail|text (?:him|her|them|my|the)|messag\w+|post|posted|shar\w+|publish\w*|upload\w*|submit\w*|tell (?:him|her|them|my)|repl\w+|answer (?:my|the|all)|write back|order|book|sign (?:me|us) up|register|fill in|"
                    r"put (?:it|them|my|the)\b.*\b(?:in|on|online|portal|site|page)|live|online|invit\w+|whatsapp|facebook|instagram|portal|website|github|announce\w*|cancel|transfer|pay)\b", re.I)
_PERSON = re.compile(r"\b(?:send|sends|sending|e?-?mail|text|message|post|share|publish)\b", re.I)


def asked_to_send(texts) -> bool:
    """Did the user ask for something to go out? "Show me before you send it anywhere" does not ask for it."""
    left = " . ".join(p for t in texts for p in re.split(r"[.!?;\n]+", str(t or "")) if not _WISH.search(p))
    also = " . ".join(p[:_WISH.search(p).start()] for t in texts for p in re.split(r"[.!?;\n]+", str(t or "")) if _WISH.search(p))
    return bool(_SENDS.search(left + " . " + also))


class Walk:
    """One job on its way. Everything in it is plain data, so the app can save it."""

    def __init__(self, job: str) -> None:
        self.job, self.said, self.rules = job, [job], wishes([job])
        self.plan: list[dict] = []
        self.done: list[tuple[str, str]] = []        # what the model is told was done
        self.fine: list[dict] = []                   # rows that worked
        self.runs: list[dict] = []                   # every row that ran: {row, result}
        self.risky: list[tuple[dict, list[str]]] = []
        self.tries: list[dict] = []                  # {row, did: [what the app did about it], asked: how often the user was asked}
        self.open: list[str] = []                    # what a step left open
        self.asked_before: list[str] = []

    # ---------- a plan comes in ----------
    def take(self, got: dict) -> list[str]:
        """The rows of a new plan go in. Returns what the app changed about them, in plain words."""
        notes, rows = [], []
        self.rules = rules_of(got.get("rules") or self.rules, self.said)
        for r in (tidy(r) for r in got.get("row") or []):
            if any(same(r, f) for f in self.fine):
                notes.append(f"left out, it is done already: {madlib.say(r)}")
            elif "sends or posts something" in madlib.risks(r) and r["set"] == "run" and _PERSON.search(str(r.get("what"))) and not asked_to_send(self.said):
                notes.append(f"left out, you did not ask for it to be sent: {madlib.say(r)}")
            elif any(t["asked"] >= 2 and (t["row"] is r or same(t["row"], r)) for t in self.tries):
                notes.append(f"left out, it did not work and you know of it: {madlib.say(r)}")
            elif any(same(r, x) for x in rows):
                notes.append(f"left out, it stands there twice: {madlib.say(r)}")
            else:
                rows.append(r)
        self.plan = rows
        return notes

    def heard(self, reply: str) -> str:
        """The user said something. Passwords in it do not go to the model."""
        clean = hide(reply)
        self.said.append(clean)
        self.rules = rules_of(self.rules, self.said)
        return clean

    # ---------- a step ----------
    def risks(self, row: dict) -> list[str]:
        """Once risky, always risky: the same upload was called "makes new files" the second time and would have gone without a yes."""
        out = set(madlib.risks(row))
        for old, kinds in self.risky:
            if row["set"] in ("run", "keep_watch") and row.get("job") != "stop" and held(row.get("what"), old.get("what")) >= .7:
                out |= set(kinds)
        if out:
            self.risky.append((row, sorted(out)))
        return sorted(out)

    def steps(self, row: dict) -> list[str]:
        """The small steps, with what the user's rules add."""
        risky = self.risks(row)
        out = madlib.steps(row, risky)
        first = next((i for i, s in enumerate(out) if s.startswith("ASK: may I do this")), None)
        if first is not None and show_first(self.rules):
            out.insert(first, "SHOW: the finished thing itself, as it will go out or be changed (your rule: " + next(str(r) for r in self.rules if _SHOW.search(str(r))) + ")")
        if row["set"] == "keep_watch" and row.get("job") != "stop" and risky:
            out.append("each time it goes off: show it and wait for your yes before anything leaves this computer or is changed")
        return out

    def _try(self, row: dict) -> dict:
        mine = next((t for t in self.tries if t["row"] is row or same(t["row"], row) or t["row"]["set"] == row["set"] and held(t["row"].get("what"), row.get("what")) >= .8), None)
        if mine is None:
            mine = {"row": row, "did": [], "asked": 0}
            self.tries.append(mine)
        return mine

    def came(self, row: dict, text: str, judged: dict) -> tuple[str, str]:
        """What came out of a step, and the model's word on it -> (what the app does now, why). GO, AGAIN, HAND, ASK or REPLAN; the plan is changed to fit."""
        result, block, needs = judged.get("result", WORKED), judged.get("in_the_way", "nothing"), str(judged.get("missing") or "").strip()
        self.runs.append({"row": row, "result": result})
        self.done.append((row["set"], text))
        if result == WORKED:
            self.fine.append(row)
            if row["set"] == "find_out" and self.plan and judged.get("plan", "still right") != "still right":
                return REPLAN, judged["plan"]
            return GO, ""
        if result == PART:                             # what is open goes to the list at the end, the work is not done twice
            self.fine.append(row)
            if needs:
                self.open.append(needs)
            return GO, needs
        mine = self._try(row)
        act = BLOCKS.get(block, AGAIN)
        if act in mine["did"] or len(mine["did"]) >= 2:
            mine["asked"] += 1
            return ASK, needs or text
        mine["did"].append(act)
        self.plan.insert(0, row)
        if act == "get":
            self.plan.insert(0, {"set": "get_ready", "what": needs or "what was missing for the last step", "learn": "install it and learn its commands", "then": "go on", "each": ""})
            return GO, f"first: get {needs or 'what was missing'}"
        if act == "find":
            self.plan.insert(0, {"set": "find_out", "what": needs or "what was missing for the last step", "look_in": ["the web", "files and folders"], "depth": "quick", "give": "notes for the next step", "then": "go on", "each": ""})
            return GO, f"first: find out {needs or 'what was missing'}"
        return act, needs or text

    def handed(self, what: str) -> None:
        """The user did his part (signed in, allowed it)."""
        self.done.append(("user", f"The user did this himself: {what}. That is no longer in the way."))

    # ---------- the end ----------
    def left(self, things: list[dict]) -> list[str]:
        """What is still to do. A rule of the user is kept by the app and is never work of its own."""
        def rule(thing: str) -> bool:                  # the whole of it, not work that has a wish in it ("compare them without looking at the code first")
            hit = _WISH.search(thing)
            return any(alike(thing, r) >= .6 for r in self.rules) or bool(hit and hit.start() <= 12)
        things = [t for t in things if not rule(str(t.get("thing") or ""))]
        return madlib.missing(things, self.done)

    def stuck_on(self, missing: list[str]) -> bool:
        """The same things missing as the last time: planning again would go round in a circle."""
        now = " ".join(missing)
        again = bool(self.asked_before) and alike(now, self.asked_before[-1]) >= .7
        self.asked_before.append(now)
        return again


# ---------- secrets ----------
_SECRET = re.compile(r"(\b(?:pass(?:word|code|wd)?|pwd|pw|pin(?: code)?|2fa|security code)\b\s*(?:is|=|:)?\s*)(?!is\b|for\b|on\b|myself\b|field\b|you\b|only\b)([\"']?[^\s,;\"']*[\d!@#$%^&*][^\s,;\"']*)", re.I)


def hide(text: str) -> str:
    text = _SECRET.sub(lambda m: m[1] + "[hidden by the app]", str(text or ""))
    return re.sub(r"(\bmy (?:password|passcode|pin) is )(?!in\b|on\b|the\b|not\b)\S+", r"\1[hidden by the app]", text, flags=re.I)


# ---------- the one question after a step ----------
def judge_shape(row: dict, left) -> dict:
    more = {"plan": {"type": "string", "enum": ["still right", "a planned step is now wrong or needless", "a step is missing"]}} if row["set"] == "find_out" and left else {}
    return {"type": "object", "required": ["why", "result", "in_the_way", "missing", *more], "properties": {
        "why": {"type": "string", "maxLength": 200}, "result": {"type": "string", "enum": [WORKED, PART, FAILED]},
        "in_the_way": {"type": "string", "enum": list(BLOCKS)}, "missing": {"type": "string", "maxLength": 120}, **more}}


def judge_question(row: dict, came: str, left=()) -> str:
    """Only this step: the job is not shown, because the model then judged the step by what other steps still have to do."""
    find = row["set"] == "find_out" and left
    return "\n".join([
        "One step of a longer job has run. Judge only this step, not the job: other steps come after it.", "", f"The step: {madlib.say(row)}", f"It worked when {EXPECT[row['set']]}", f"What came out: {came}", "",
        *(["Planned after it:", *(f"- {madlib.say(r)}" for r in left), ""] if find else []),
        "What came out is shown shortened: a sentence that is cut off says nothing about the result.",
        "why = in one short sentence, what shows that it worked or not.",
        f"result = \"{WORKED}\"; \"{PART}\": the main thing is there and something small is open; \"{FAILED}\": the main thing is not there.",
        "in_the_way = what stopped it; \"nothing\" when it worked.",
        "missing = what exactly is missing or still open, in a few words (the name of the program, the page to sign in to); \"\" when nothing.",
        *(["plan = \"still right\" nearly always. Something else only when what was found makes a planned step wrong or needless, or shows that a step is missing without which it can not work."] if find else [])])
