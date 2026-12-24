"""SORT: a message of his -> which piece starts. The model gets the same short question that was measured best in top.py (find out or get it done, and when: 158 of 166), with one word more: how big it is.
Everything else is decided here by code, from what stands in the message: code, a saved workflow, the clock, one thing or a plan. Several wishes stay several rows.
    answer = find_out@v5, do = use_tool@v2 (tool ""), plan = plan@v1, code = code@v1, workflow = saved@v1, timer = later (the clock); undo, talk and ask (unclear) are for the chat itself.
Same names and same shapes as top.py, so the chat can take the one or the other: rows(), run(), vague(), WORK."""
from __future__ import annotations

import re

from . import engine, top
from .ask import l, o, one
from .top import vague                                # noqa: F401  (the chat asks for it by this name)

ANSWER, DO, PLAN, CODE, WORKFLOW, TIMER, UNDO, TALK, ASK = "answer a question", "do one thing", "plan", "code", "workflow", "timer", "undo", "talk", "ask"
WORK = {ANSWER: "find_out@v5", DO: "use_tool@v2", PLAN: "plan@v1", CODE: "code@v1", WORKFLOW: "saved@v1", TIMER: "later"}
SAYS = {ANSWER: "Find out", DO: "Do", PLAN: "Plan", CODE: "Code", WORKFLOW: "Workflow", TIMER: "On the clock"}
CHANGES = ("write_file", "edit_file", "delete", "run_command", "program")
SIZE = {"one": "one single action does it (one file made, changed, renamed or deleted, one folder, one command, one program started), and it is clear how", "several": "it needs several actions, or the cause or the way must be found first",
        "large": "a whole program or project with many parts"}
ABOUT = {"files": "his files and folders here, and every text, list or plan that is to be written", "code": "a program, script or website that is written, changed or repaired", "this computer": "this PC itself: its programs, settings, parts, printer and drives",
         "web": "what has to be looked up out there", "another device": "only when he names one that is not this PC, such as his phone, tv, router or car", "people and accounts": "something goes to other people or into an account of his"}
SHAPE = o(steps=l(o(thing={"type": "string", "maxLength": 400}, piece=one(*top.PIECES), about=one(*top.ABOUT), size=one(*SIZE), when=one(*top.WHEN)), 6, 1))

I = re.I
CLOCK_DE = re.compile(r"\b(?:erinner\w*|(?:jede[nrsm]?|alle)\s+(?:\d+\s+)?(?:tage?|morgen|abend|nacht|woche|monat|stunden?|minuten|(?:mon|diens|donners|frei|sams|sonn)tag|mittwoch)|täglich|wöchentlich|monatlich|stündlich|(?<!guten )morgen|übermorgen|heute (?:abend|nacht)|später|um \d{1,2}|\d ?uhr|sobald|wenn|bescheid|in \w+ (?:minuten|stunden?|tagen?|wochen?)|(?:am|bis) (?:mon|diens|donners|frei|sams|sonn)tag|immer)\b", I)
REMIND = re.compile(r"\b(?:remind me|wake me|set (?:me )?(?:an? |the )?(?:alarm|reminder|timer)|erinner\w* mich|weck mich|(?:let me know|warn me|notify me|sag mir bescheid|gib (?:mir )?bescheid) (?:when(?:ever)?|if|as soon as|once|sobald|wenn))\b", I)
OFTEN = re.compile(r"^\W*(?:(?:please|pls|ok|and|bitte)\W+)*(?:in (?:an?|\d+|half an|two|three|four|five|ten) (?:min\w*|hours?|days?|weeks?)|(?:every|each) (?:single )?(?:\d+ )?(?:day|morning|evening|night|week|month|hour|minutes|hours|days|weeks|(?:mon|tues|wednes|thurs|fri|satur|sun)day|weekday|workday)|(?:jeden|jede) (?:tag|morgen|abend|nacht|woche|monat|stunde|\w+tag|mittwoch)|daily|weekly|täglich)\b", I)
ASKS = re.compile(r"^\W*(?:(?:hey|hi|hello|ok|okay|so|and|um|btw|quick question|sorry|hallo|und|sag mal)\W+)*(?:what|whats|what's|which|who|whos|who's|whose|wheres?|why|how|any idea|(?:when|have|will|would|should|can|could) (?:i|we|they|he|she|it|the|my|a|an|is|are|was|were|do|does|did|will|can)|do (?:i|we|they|my|these|those)|does|did|has|(?:can|could) you (?:tell me|explain|say)|when'?s|(?:do|did|have|are|were) you|is|are|was|were|isnt|isn't|"
                  r"welche[rsnm]?|wer|wann|wo|warum|wieso|weshalb|wie|ist|sind|hat|haben|soll|sollte|gibt)\b(?! (?:about|a (?:mess|pity|shame))\b)", I)
WHEN_THEN = re.compile(r"^\W*(?:when|once|if) .{3,}?(?:,| then | please ).{0,10}\b(?!what|who|how|is|does|do i|can i|should)\w+", I)      # "when the download is done, shut down": no question
WISH_TOO = re.compile(r"\b(?:please|pls|bitte|then|dann)\b|[.,;!?]\s*(?:and |und )?(?:(?:can|could|would) you|kannst du)\b|(?:[.,;!?]\s*|\b(?:and|und) )(?:fix|repair|delete|remove|make|change|create|write|move|rename|install|download|set|turn|add|put|update|sort|do it|lösch\w*|mach\w*|änder\w*|reparier\w*|schreib\w*|installier\w*)\b", I)
ONE_ACT = re.compile(r"^\W*(?:(?:please|pls|can you|could you|just|ok|bitte|kannst du)\W+)*(?:delete|rename|copy|open|close|unzip|zip|empty|(?:make|create) (?:me )?(?:a |the )?(?:new )?folder|lösch\w*|kopier\w*|öffne|schlie(?:ß|ss)\w*|leere|(?:mach\w*|erstell\w*) (?:mir )?(?:einen )?(?:neuen )?ordner)\b", I)
REQUEST = re.compile(r"\b(?:(?:can|could|would|will) you|kannst du|könntest du|würdest du)\b", I)
RUNS = re.compile(r"^\W*(?:(?:please|pls|can you|could you|just|ok|now|bitte|kannst du)\W+)*(?:run|start|stop|open|launch|execute|close|delete|copy|zip|commit|push|pull|starte?|lass|lösch\w*|öffne|beende)\b", I)
MANY = re.compile(r"\b(?:and|then|all|each|every|by|duplicates?|doppelte\w*|older|that|which|by|sort\w*|except|whole|project|program|app|game|website|site|script|und|dann|alle[ns]?|jede[nrsm]?|nach|sortier\w*|au(?:ß|ss)er|programm|spiel|webseite)\b|[,;]", I)
BROKEN = re.compile(r"\b(?:(?:doesn'?t|does not|don'?t|won'?t|can'?t|cannot|stopped|isn'?t|not) (?:\w+ )?(?:work\w*|start\w*|open\w*|load\w*|connect\w*|respond\w*|show\w*|sav\w*|print\w*|run\w*)|keeps? \w+ing|crash\w*|freez\w*|broken|geht nicht\w*|funktioniert nicht\w*|startet nicht|kaputt|stürzt \w*\s?ab|hängt sich auf)\b", I)
FLOW = re.compile(r"\b(?:work ?-?flows?|arbeitsabl(?:auf|äufe)|(?:remember|save|keep) (?:these|those|the) steps|merk dir (?:die|diese) schritte)\b", I)
FLOW_LIST = re.compile(r"\b(?:what|which|show|list|welche|zeig\w*)\b.{0,40}\b(?:work ?-?flows|arbeitsabläufe)\b", I)
FLOW_DROP = re.compile(r"\b(?:delete|remove|forget|drop|get rid of|lösch\w*|vergiss)\b", I)
FLOW_EDIT = re.compile(r"\b(?:change|edit|rename|fix|update|add|repair|show|explain|änder\w*|umbenenn\w*|zeig\w*)\b", I)
FLOW_LAST = re.compile(r"\b(?:this|that|it|what (?:we|you|i) (?:just )?did|the last (?:one|job|thing)|das(?: eben)?|these steps|those steps|the steps|diese schritte)\b.{0,30}\b(?:as|als|into|steps|schritte)\b|\b(?:these|those|the) steps\b", I)
CODES = re.compile(r"\b(?:code|script|function|bug|unit ?tests?|tests?|class|module|refactor\w*|compile\w*|python|javascript|html|css|sql|api|repo|traceback|exception|readme|parser|endpoint|skript|funktion|programmier\w*|\w+\.(?:py|js|ts|html|css|java|c|cpp|cs|go|rs|php|rb|sh|ps1|bat))\b", I)
CODE_SURE = re.compile(r"\b(?:\w+\.(?:py|js|ts|css|java|cpp|cs|go|rs|php|rb|sh|ps1|bat)|(?:python|bash|powershell|batch|shell) (?:script|program)|refactor\w*|unit ?tests?|the (?:function|class|method|css|bug))\b", I)
AND_DO = re.compile(r"(?:\b(?:and|then|und|dann)|,)\s+(?:then |also |dann )?(?:put|make|copy|move|burn|sort|add|throw|delete|remove|send|convert|write|print|zip|rename|install|give|mail|save|schreib\w*|kopier\w*|lösch\w*|verschieb\w*|mach\w*|sortier\w*)\b", I)
DEVICE = re.compile(r"\b(?:tvs?|television|(?:smart|i)?phones?|ipads?|android|tablets?|routers?|modem|fritz!?box|printers?|consoles?|playstation|ps[45]|xbox|switch|roku|chromecast|fire ?stick|alexa|echo|kindle|e-?reader|(?:smart ?)?watch|cars?|camera|fridge|dishwasher|washing machine|thermostat|raspberry|"
                    r"fernseher|handys?|telefon|drucker|konsole|auto|kamera|kühlschrank|(?:wasch|spül)maschine|heizung|uhr)\b", I)
NEW_ONE = re.compile(r"^\W*(?:(?:please|pls|can you|could you|just|ok|now|bitte|kannst du)\W+)*(?:build|make|create|program|write|code|bau\w*|mach\w*|erstell\w*|schreib\w*|programmier\w*)\b", I)      # a program that is made anew, not one that gets something more
MAKES = re.compile(r"\b(?:write|make|build|create|code|program|schreib\w*|bau\w*|mach\w*|erstell\w*|programmier\w*)\s+(?:(?!folder|ordner|for|file|list|of|in|from|about|with|für|datei|liste)\w+\s+){0,5}?(?:script|program|app|game|tool|website|webpage|bot|macro|calculator|skript|programm|spiel|webseite|rechner)\b", I)
ADDS = re.compile(r"\b(?:add|new (?:button|feature|page|option|switch)|support for|dark mode|should also|füge?|ergänz\w*|einbau\w*)\b", I)


def question(message: str, earlier=()) -> str:
    """The question of top.py, with the size: the rest of it was measured, so it stays as it is. New here: size, and what each place means."""
    old = " about: where the work happens."
    text = top.question(message, earlier)
    text = text.replace(old, "\nabout: where the work happens: " + "; ".join(f"{n} = {t}" for n, t in ABOUT.items()) + ".", 1)      # 12-24, real model: unexplained, "another device" was written for poems and photo folders
    size = "\nsize: " + "; ".join(f"{n} = {t}" for n, t in SIZE.items()) + ". When he only wants to know something it is always one."
    at = text.index("\nwhen: ")
    return text[:at] + size + text[at:]


def flows(job) -> list[str]:
    """The names of his saved workflows. [] as long as there are none."""
    if job.base is None:
        return []
    try:
        from . import workflows
        rows = workflows.all(job.base)
        return [str(r.get("name") if isinstance(r, dict) else r) for r in rows if (r.get("name") if isinstance(r, dict) else r)]
    except Exception:                                 # none are there, or the list can not be read: then no message means one
        return []


def _flat(text) -> str:
    return " ".join(re.findall(r"[^\W_]+", str(text or "").lower()))


def flow(message: str, names) -> str:
    """The saved workflow he names, or "". Its name must stand there as a whole; a name of one everyday word needs more than that."""
    low = _flat(message)
    for name in sorted(names, key=len, reverse=True):
        n = _flat(name)
        if not n or not re.search(rf"\b{re.escape(n)}\b", low):
            continue
        rest = [w for w in re.sub(rf"\b{re.escape(n)}\b", " ", low).split() if w not in ("the", "my", "please", "pls", "now", "again", "bitte", "den", "die", "das", "mal", "nochmal", "jetzt")]
        if not rest or FLOW.search(message):
            return name
        if not {"and", "then", "und", "dann"} & set(rest) and re.match(r"(?:run|start|do|play|execute|launch|starte?|mach|führe?|lass)\b", " ".join(rest)) and len(rest) <= (4 if " " in n else 1):
            return name
    return ""


def asking(thing: str) -> bool:
    """He asks, and does not also want something done."""
    asks = ASKS.search(thing) or thing.rstrip().endswith("?") and not REQUEST.search(thing) and not ONE_ACT.search(thing)
    return bool(asks) and not WISH_TOO.search(thing) and not WHEN_THEN.search(thing)


def called(job, message: str) -> dict:
    """workflows.py reads its own orders itself: "run weekly report with month = march", and the ones the clock sends."""
    try:
        from . import workflows
        return (workflows.called(job.base, message) if job.base is not None else None) or {}
    except Exception:
        return {}


def nameless(message: str, name: str) -> str:
    """Without the name of the workflow: "weekly report" is no time."""
    return re.sub(r"[\W_]+".join(map(re.escape, _flat(name).split())), " ", message, flags=I) if name else message


def timed(r: dict, thing: str, message: str, alone: bool) -> bool:
    """The model's word counts only when the message speaks of a time at all (12-23: "what did i spend in the last three months" waited for a clock)."""
    text = top._NEXT.sub(" ", message)
    if BROKEN.search(thing) and not REMIND.search(text) and not OFTEN.search(text):
        text = re.sub(r"\b(?:when(?:ever)?|once|after|before|always|wenn|immer|sobald)\b", " ", text, flags=I)      # "it crashes when the list is empty" is no time to come
    if asking(thing):
        return False                                  # "whats the weather tomorrow" is asked now
    if alone and (REMIND.search(text) or OFTEN.search(text)):
        return True
    return r["when"] == "later" and bool(top._CLOCK.search(text) or CLOCK_DE.search(text))


def place(r: dict, message: str, names, alone: bool) -> dict:
    """One row of the model -> the piece. thing = his words for it; alone = the whole message is this one wish."""
    thing = message if alone else r["thing"]
    out = {"thing": r["thing"], "about": r.get("about") or "files", "when": "now"}
    piece, size = r["piece"], r.get("size") or "several"
    asks = asking(thing)
    if piece == "undo" and not top._BACK.search(message) and not re.match(r"^\W*(?:stop|halt|abort|cancel|abbrechen|stopp)\W*(?:it|that|this|now|das)?\W*$", message, I):
        piece = "get it done"                         # 12-23: "ok, delete the folder old" was read as undo
    name = flow(thing, names)
    if piece in ("find out", "get it done") and timed(r, nameless(thing, name), nameless(message, name), alone):
        return {**out, "piece": TIMER, "when": "later"}
    if name and not asks and piece != "undo":
        left = set(_flat(thing).split()) - set(_flat(name).split()) - {"the", "my", "please", "pls", "saved", "workflow", "flow", "work", "called", "can", "you", "bitte", "den"}
        if FLOW_DROP.search(thing) and len(left) > 1:
            return place({**r, "piece": "get it done"}, message, (), alone)      # "delete the files the workflow backup made": not the workflow itself
        does = "drop" if FLOW_DROP.search(thing) else "edit" if FLOW.search(thing) and FLOW_EDIT.search(thing) else "run"
        return {**out, "piece": WORKFLOW, "name": name, "does": does}
    if FLOW_LIST.search(thing):
        return {**out, "piece": WORKFLOW, "name": "", "does": "list"}
    if FLOW.search(thing) and not asks and not FLOW_DROP.search(thing) and piece in ("find out", "get it done", "talk"):
        return {**out, "piece": WORKFLOW, "name": "", "does": "keep" if FLOW_LAST.search(thing) else "make"}
    if piece in (UNDO, TALK, ASK):
        return {**out, "piece": piece}
    if piece == "find out":
        if alone and (top._FIX.search(message) and not top._ONLY.search(message) or top._NEEDS.search(message) and not top._ASKS.search(message) and not asks):
            piece, size = "get it done", "several"
        else:
            return {**out, "piece": ANSWER}
    if asks:                                          # a question never starts work: he can still say "do it"
        return {**out, "piece": ANSWER}
    if top._SAY.search(thing) and not top._KEEP.search(thing) and not CODES.search(thing):
        return {**out, "piece": ANSWER, "about": "web" if re.search(r"https?://|\bwww\.", thing) else out["about"]}
    if out["about"] == "another device" and not DEVICE.search(thing):       # the model's word counts only when he names one
        out["about"] = "files"
    if out["about"] != "people and accounts" and CODE_SURE.search(thing) and not ONE_ACT.search(thing) and not RUNS.search(thing):
        out["about"] = "code"
    if out["about"] == "code" and size == "one" and RUNS.search(thing):
        return {**out, "piece": DO}                   # running the tests is no change of the code
    if out["about"] == "code" or out["about"] == "files" and MAKES.search(thing):
        return {**out, "piece": CODE if size != "large" or not NEW_ONE.search(thing) and (ADDS.search(thing) or BROKEN.search(thing) or top._FIX.search(thing)) else PLAN}      # one thing more in a program that is there is code, however big it looks
    if out["about"] == "another device":              # nothing there can be reached from here: what he can use is what to do
        return {**out, "piece": ANSWER, "about": "web"}
    if AND_DO.search(thing):
        size = "several"
    if out["about"] == "people and accounts" or size != "one" and not (ONE_ACT.search(thing) and not MANY.search(thing) and len(thing.split()) <= 9) or BROKEN.search(thing) and not ONE_ACT.search(thing):
        return {**out, "piece": PLAN}
    return {**out, "piece": DO}


def linked(a: dict, b: dict, message: str = "") -> bool:
    """Does b need what a brings? "look up the prices and put them in a list": one plan, so the result goes along."""
    first = re.split(r"[;,.](?:\s|$)", b["thing"])[0]         # "the button does nothing, fix that": that is the button
    verb = re.match(r"\W*(\w+)", b["thing"])
    if verb and re.search(rf"\b{re.escape(verb[1])}\s+(?:it|them|those|these|that|sie|es|ihn|diese)\b(?!\s+\w+\.\w)", message, I):
        return True                                   # he wrote "copy them", the model wrote out what "them" is
    return bool(top._THEM.search(first) or re.search(r"\b(?:es|sie|ihn|dies\w*|davon|darin|damit|dorthin|there|in it|into it)\b", first, I))


def together(rows: list[dict], message: str) -> list[dict]:
    """Wishes that have nothing to do with each other stay apart; what hangs together is one job."""
    out: list[dict] = []
    for r in rows:
        last = out[-1] if out else None
        work = (DO, PLAN, CODE)
        if last and last["piece"] == r["piece"] == CODE or last and CODE in (last["piece"], r["piece"]) and last["piece"] in work and r["piece"] in work and linked(last, r, message):
            out[-1] = {**last, "piece": PLAN if PLAN in (last["piece"], r["piece"]) else CODE, "thing": f"{last['thing']}; then: {r['thing']}"}
        elif last and r["piece"] in work and last["piece"] in (*work, ANSWER) and linked(last, r, message):
            out[-1] = {**r, "piece": r["piece"] if last["piece"] == ANSWER and r["piece"] == CODE else PLAN, "thing": f"{last['thing']}; then: {r['thing']}"}
        elif last and last["piece"] in work and r["piece"] == ANSWER and top._TELL.search(r["thing"]):
            continue                                  # telling what was done belongs to every job; his whole message goes along anyway
        elif last and r["piece"] == last["piece"] and _flat(r["thing"]) == _flat(last["thing"]):
            continue                                  # the same twice
        else:
            out.append(r)
    return out


def guess(message: str) -> list[dict]:
    """The model gave no usable answer: what the words alone say. Nothing that changes something is started on a guess of the app."""
    if ASKS.search(message) or message.rstrip().endswith("?"):
        return [{"thing": message, "piece": "find out", "about": "web" if re.search(r"https?://|\bwww\.", message) else "files", "size": "one", "when": "now"}]
    if REMIND.search(message) or OFTEN.search(message):
        return [{"thing": message, "piece": "get it done", "about": "files", "size": "one", "when": "later"}]
    return [{"thing": message, "piece": "ask", "about": "files", "size": "one", "when": "now"}]


def rows(job: engine.Job, message: str, earlier=(), names=None) -> list[dict]:
    """What he wants, as rows. [] = the model is not there: the older way takes over (run() gives the question to him)."""
    kept = job.d.get("rows")
    if kept is not None:
        return kept
    if names is None and (want := called(job, message)):
        job.d["rows"] = [{"thing": message, "about": "files", "when": "now", "piece": WORKFLOW, "name": want["name"], "does": "run", "blanks": want.get("blanks") or {}, "there": want.get("there", True), "said": want.get("said") or ""}]
        job.save()
        return job.d["rows"]
    names = flows(job) if names is None else names
    if (name := flow(message, names)) and len(message.split()) <= 8 and not (ASKS.search(message) or REMIND.search(message) or top._CLOCK.search(nameless(message, name)) or CLOCK_DE.search(nameless(message, name)) or re.search(r"\b(?:and|then|und|dann)\b", _flat(message).replace(_flat(name), ""))):
        got = {"steps": [{"thing": message, "piece": "get it done", "about": "files", "size": "one", "when": "now"}]}      # it is called by its name: nothing to ask
    else:
        s = engine.State(job, job.d.setdefault("top", {}), "top")
        try:
            got = s.ask(question(message[:6000], earlier), SHAPE, top.SYSTEM)
        except engine.Waiting as w:                   # the model is not there, and only he can load it
            job.d["waiting"] = {"key": w.key, "question": w.question, "choices": w.choices, "why": w.why}
            job.save()
            return []
    job.d.pop("waiting", None)
    raw = [{"about": "files", "size": "several", "when": "now", **r, "thing": r.get("thing") or message} for r in got.get("steps") or [] if r.get("piece")] or guess(message)
    if vague(message, earlier) and any(r["piece"] in top.WORK for r in raw):
        raw = [{**raw[0], "piece": "ask"}]
    if any(r["piece"] == "get it done" for r in raw) and len(raw) > 1:       # a bare name is no question: "there is a program for it here, soundtext" (12-23)
        raw = [r for r in raw if r["piece"] != "find out" or len(r["thing"].split()) > 2 or "?" in r["thing"]] or raw
    alone = len(raw) == 1
    if alone and not earlier:                         # one thing: his own words say it best
        raw[0]["thing"] = message
    job.d["rows"] = together([place(r, message, names, alone) for r in raw], message)
    job.save()
    return job.d["rows"]


# ---------- the work ----------
def kind(thing: str) -> str:
    """For CODE: what is it?"""
    if (BROKEN.search(thing) or re.search(r"\b(?:fix|bug|repair|wrong|error|fails?|failing|reparier\w*|fehler)\b", thing, I)) and not MAKES.search(thing):
        return "fix"
    return "make" if MAKES.search(thing) and not ADDS.search(thing) else "feature"


def gives(row: dict, message: str) -> tuple[str, dict]:
    """(the piece, its args)"""
    thing, piece = row["thing"], row["piece"]
    return WORK[piece], {ANSWER: {"question": thing, "about": row["about"]}, DO: {"tool": "", "inputs": {}, "why": thing}, PLAN: {"goal": thing, "kind": "", "depth": 0, "show": "big"},
                         CODE: {"goal": thing, "kind": kind(thing), "check": "", "helpers": True}, WORKFLOW: {"name": row.get("name") or "", "blanks": row.get("blanks") or {}, "there": row.get("there", True), "said": row.get("said", " ".join(nameless(thing, row.get("name") or "").split()))}, TIMER: {"thing": thing, "message": message}}[piece]


def tells(row: dict, out: dict) -> str:
    """What he reads about one row, in plain words."""
    if out.get("text"):
        return str(out["text"])
    if row["piece"] == DO and out["is"] == "done":
        i, tool = out.get("inputs") or {}, str(out.get("tool") or "")
        path = i.get("path") or ""
        if tool == "write_file":
            body = str(i.get("content") or "")
            return f"Done: I wrote {path}." + (f"\n\n{body}" if 0 < len(body) <= 1500 else "")
        if tool in ("edit_file", "delete") and path:
            return f"Done: {path} is {'changed' if tool == 'edit_file' else 'deleted. Say undo to get it back'}."
        from .tools import bare
        said = bare(str(out.get("result") or "")).strip()
        return "Done." + (f" It says:\n{said[:1500]}" if said else "")
    if out["is"] == "done":
        return str(out.get("result") or "Done.")
    why = str(out.get("why") or out.get("what") or "").strip().rstrip(".")
    return {"partly": "Partly done", "need": "I can not go on without you", "other": "This is a different job than it looked like"}.get(out["is"], "Not done") + (f": {why}." if why else ".")


def changed(job, since: int, out: dict) -> list[str]:
    """What this row may have changed, so that undo has something to go back to. A command that failed may have changed something too."""
    done = [f"{t['tool']}: {next(iter((t.get('inputs') or {}).values()), '')}"[:200] for t in job.tray["tried"][since:] if t.get("tool") in CHANGES and t.get("how") != "it was never called"]
    return list(dict.fromkeys([*map(str, out.get("changes") or []), *map(str, out.get("files") or []), *([str(out["saved"])] if out.get("saved") else []), *done]))


def about_flows(job: engine.Job, row: dict) -> dict:
    """The app's own words and doings about workflows: the list, dropping one, keeping what was done just now."""
    from . import workflows
    does = row["does"]
    said = getattr(workflows, "talk", lambda base, text: "")(job.base, row["thing"])
    if said:
        return {"is": "done", "text": said}
    if does == "drop" and row["name"]:
        workflows.forget(job.base, row["name"])
        return {"is": "done", "text": f"The workflow {row['name']} is gone."}
    if does == "edit":
        return {"is": "need", "text": f"I did not start or change the workflow {row['name']}. Tell me the whole job anew and say that it shall be a workflow, then I make a new one."}
    if does == "keep":
        last = job.d.get("plan_before")               # the plan record of the job before in this chat
        if not last:
            return {"is": "need", "text": "I have no steps of a job before that I could keep. Tell me the whole job and say that it shall be a workflow."}
        name = workflows.keep(job.base, last, root=job.root, box=job.box)
        return {"is": "done", "text": f"Kept as the workflow **{name}**. Say **run {name}** to do it again."}
    names = flows(job)
    return {"is": "done", "text": "Saved workflows:\n" + "\n".join(f"- {n}" for n in names) + f"\n\nSay **run {names[0]}** to start one." if names else "There is no saved workflow yet."}


def one_row(job: engine.Job, row: dict, message: str) -> dict:
    """Runs one row to its outcome."""
    if row["piece"] != WORKFLOW or row.get("does") == "run":
        return engine.run(job, *gives(row, message))
    try:
        if row["does"] != "make":
            return about_flows(job, row)
        out = engine.run(job, WORK[PLAN], {"goal": row["thing"], "kind": "", "depth": 0, "show": True})      # a new one: planned and done once, and what really ran is kept
        if out["is"] != "done":
            return out
        if not out.get("plan"):
            return {**out, "is": "partly", "text": f"{out.get('text') or 'Done.'}\n\nIt was not kept as a workflow: there was no plan to keep."}
        from . import workflows
        name = workflows.keep(job.base, job.d.get("plans") or out["plan"], root=job.root, box=job.box)
        return {**out, "text": f"{out.get('text') or 'Done.'}\n\nKept as the workflow **{name}**. Say **run {name}** to do it again."}
    except engine.Stopped:
        raise
    except Exception as exc:
        return {"is": "partly" if row["does"] == "make" else "impossible", "text": f"The list of workflows could not be used: {exc}"}


def run(job: engine.Job, message: str, earlier=(), names=None) -> dict:
    """All rows, one after the other: {"is", "text", "rows", "done"}; "waiting" with a question when only he can say how it goes on."""
    job.d["wish"] = job.d["wish"] or message
    plan = rows(job, message, earlier, names)
    if not plan and job.d.get("waiting"):
        job.d["state"] = "waiting"
        job.save()
        return {"is": "waiting", **job.d["waiting"], "rows": []}
    done, clock, stop = job.d.setdefault("done", []), bool(job.d.get("clock")), job.d.get("halt") or ""      # clock: only in the chat, a test puts nothing on his clock
    work = [r for r in plan if r["piece"] in WORK or r["piece"] == UNDO and len(plan) > 1]
    for n, row in enumerate(work):
        if n < len(done):
            continue
        does = f"{SAYS.get(row['piece'], 'Undo')} ({row['thing'][:80]})"
        while len(job.d.setdefault("roots", [])) <= n:
            job.d["roots"].append({})
        if row["piece"] == UNDO:                      # the chat puts back what a job before did, but only as a message of its own; what comes after would build on the wrong state
            stop = job.d["halt"] = "putting back comes first: say undo by itself, then the rest"
            done.append({"is": "need", "text": f"Not put back yet: {row['thing']}. Say **undo** by itself for that.", "row": does, "changes": []})
            continue
        if row["piece"] == TIMER and not clock:
            done.append({"is": "need", "text": f"This I can not do yet (it needs a clock): {row['thing']}", "row": does, "changes": []})
            continue
        if stop and row["piece"] not in (ANSWER, TIMER):
            done.append({"is": "impossible", "text": f"Not started ({stop}): {row['thing']}", "row": does, "changes": []})
            continue
        job.d["root"], since = job.d["roots"][n], job.d.setdefault("since", {}).setdefault(str(n), len(job.tray["tried"]))
        out = one_row(job, row, message)
        if out["is"] == "waiting":
            return {**out, "rows": plan}
        done.append({"is": out["is"], "text": tells(row, out), "row": out.get("row") or does, "changes": changed(job, since, out)})
        if row["piece"] not in (ANSWER, TIMER) and out["is"] != "done":
            stop = job.d["halt"] = "you said no to the step before it" if out.get("said_no") else "the step before it was not done"
        job.save()
    job.save()
    kinds = [d["is"] for d in done]
    text = "\n\n".join(d["text"] for d in done if d["text"])
    return {"is": "done" if kinds and set(kinds) == {"done"} else kinds[0] if len(set(kinds)) == 1 else "partly" if kinds else "impossible", "text": text.strip(), "rows": plan, "done": done}
