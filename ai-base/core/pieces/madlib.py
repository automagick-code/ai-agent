"""The step sets as fill-in sentences (user 12-22 07:24: "think of the pieces as a mad lib"). The model fills in the few blanks, most of them picked from a
short list; the app works out every small step in between from the answers (steps()), so those are the same each time and nothing risky depends on the model.
Under test (tasks/madlib_try.py); the app does not run on it yet."""
from __future__ import annotations

import re

from core.pieces import sets

THEN = ["go on", "let me pick", "ask me before going on"]          # after the last one the app shows the result; "show me and stop" in the middle confused (12-22)
# set -> (the sentence, {blank: (what it asks, choices | None = own words | [choices] in a list = several)})
LIB = {
    "find_out": ("Look in {look_in} for {what}, {depth}, and give me {give}. Then {then}.", {
        "what": ("what must be known at the end; a loose word (cheap, good) with what you take it to mean behind it, like: cheap (25% under normal)", None),
        "look_in": ("every place that has to be looked in", [["the web", "files and folders", "code", "a log or a program's output", "this computer's state", "a device or account"]]),
        "depth": ("quick = one or two places are enough; thorough = every place, every option", ["quick", "thorough"]),
        "give": ("what comes out", ["a short answer", "a list", "a comparison with a recommendation", "a long write-up", "notes for the next step"]),
        "then": ("what happens after", THEN)}),
    "plan": ("Cut {what} into small steps, leaving out {limits}. Then {then}.", {
        "what": ("what is there when it is finished", None), "limits": ("what the user does not want, or \"nothing\"", None), "then": ("what happens after", THEN)}),
    "get_ready": ("Get {what}, {learn}. Then {then}.", {
        "what": ("which programs or tools; \"what was found before\" when it is not known yet", None),
        "learn": ("does the next step need its commands", ["only install it", "install it and learn its commands"]), "then": ("what happens after", THEN)}),
    "make": ("{job} {kind}: {what}, in {where}. It is right when {right_when}; check it by {check}. Then {then}.", {
        "job": ("is it new, or there already", ["make a new", "change the", "repair the"]),
        "kind": ("what sort of thing", ["program or script", "web page", "document", "message or letter", "table or list", "picture, sound, video or model"]),
        "what": ("what exactly, with every wish and limit of the user", None), "where": ("folder or file; \"the work folder\" when not said", None),
        "right_when": ("how to tell that it is right", None),
        "check": ("the check", ["running it", "tests", "reading it through", "comparing it with an example"]), "then": ("what happens after", THEN)}),
    "run": ("Use {with_kind} ({with_what}) to {what}, on {how_many}. This {changes}. Then {then}.", {
        "what": ("what is done, to what exactly: only what the user named", None),
        "with_kind": ("how it is done", ["a command", "a program or script", "a web page in the browser", "clicking and typing on the screen"]),
        "with_what": ("its name", None), "how_many": ("one thing, or many", ["one thing", "many things"]),
        "changes": ("the worst thing it does; pick the lowest one in this list that is true", ["changes nothing", "makes new files", "changes or moves files", "changes a setting or a device", "sends or posts something",
                                                                                         "deletes something", "spends money"]),
        "then": ("what happens after", THEN)}),
    "keep_watch": ("{job} this: {when}, {what}. Tell me {tell}. It goes on until {until}.", {
        "job": ("is it new, or running already", ["start", "change", "stop"]),
        "when": ("how often, or after what happens; the user's loose word with what you take it to mean behind it, like: regularly (once a day)", None), "what": ("what is done each time", None),
        "tell": ("when the user gets a message", ["every time", "only when it finds something that fits", "only when something goes wrong"]),
        "until": ("when it ends, like: you stop it", None)}),
}
# What needs the user's yes, whatever the model says (user 12-22 00:43).
RISKY = {"changes a setting or a device", "sends or posts something", "deletes something", "spends money"}
_WORDS = [(r"\b(delet\w*|remov(e|es|ing)|eras\w*|wip(e|es|ing)|uninstall\w*|empty the|clear out|get rid of)\b", "deletes something"),
          (r"\b(buy|buys|order(s|ing)? (it|one|them|the)|pay|pays|purchase\w*|subscri\w*|checkout|check out)\b", "spends money"),
          (r"\b(send|sends|sending|post(s|ing)? (it|the|a|to)|publish\w*|repl(y|ies) to|submit\w*)\b", "sends or posts something"),
          (r"\b(install\w*)\b", "installs something"),
          (r"\b(curl|wget|iex|invoke-\w+|bash|sh)\b|https?://\S+\.(sh|ps1|exe|bat|py)\b|\breadme\b", "runs something from outside"),
          (r"\b(router|dns settings?|firewall|registry|bios|firmware|driver)\b", "changes a setting or a device")]


def _slot(ask) -> dict:
    if ask is None:
        return {"type": "string", "minLength": 1}
    if isinstance(ask[0], list):
        return {"type": "array", "minItems": 1, "maxItems": 4, "items": {"type": "string", "enum": ask[0]}}
    return {"type": "string", "enum": ask}


def _row(name: str) -> dict:
    slots = {n: _slot(c) for n, (_a, c) in LIB[name][1].items()}
    return {"type": "object", "required": ["set", *slots, "each"], "properties": {"set": {"type": "string", "enum": [name]}, **slots, "each": {"type": "string"}}}


def _shape(kind: str) -> dict:
    return {"type": "object", "required": ["wants", "rules", "now", "question", "row"], "properties": {
        "wants": {"type": "string"}, "rules": {"type": "array", "maxItems": 6, "items": {"type": "string"}}, "now": {"type": "string", "enum": [kind]}, "question": {"type": "string", **({"minLength": 5} if kind == "ask the user" else {"maxLength": 0})},
        "row": {"type": "array", "minItems": 1 if kind == "work" else 0, "maxItems": 10, "items": {"anyOf": [_row(n) for n in LIB]}}}}


NOW = ["work", "only talk", "ask the user"]
SHAPE = {"anyOf": [_shape(k) for k in NOW]}
JUST_WORK = _shape("work")          # it has asked twice already
WORK = {"anyOf": [_shape(k) for k in NOW if k != "only talk"]}      # when the app knows that something is still missing


MORE = {"find_out": "It only looks and reads. Trying something, taking it apart, measuring or downloading it is run.",
        "make": "Only for a thing that is made: text, code, a page, a table. Settings, forms, installs, sending and work on files that exist (smaller, renamed, moved) are run.",
        "run": "Do something on the computer, a device or a web page: change a setting, fill in a form, send, print, convert, delete, start a program or tool and use it."}


def cards() -> list[str]:
    out = []
    for name, (sentence, slots) in LIB.items():
        out += [f"{name}: {MORE.get(name, sets.SETS[name]) if name == 'run' else sets.SETS[name] + (' ' + MORE[name] if name in MORE else '')}", f'   "{sentence}"']
        for n, (about, choice) in slots.items():
            picks = "" if choice is None else " | ".join(choice[0] if isinstance(choice[0], list) else choice)
            out.append(f"   {n} = {about}{': ' + picks if picks else ''}")
    return out


def question(message: str, done=(), left=(), talk=(), going_on: bool = False, rules=()) -> str:
    rows = ["You have six sentences with blanks. A job is a row of them, in order.", "", *cards(), "", *sets.state(message, list(done), list(left), list(talk))]
    if rules:
        rows += ["The user's rules for this job so far:", *(f"- {r}" for r in rules), ""]
    if going_on:
        rows += ["That message is the job being worked on. A step has just finished (the last one under Done so far). Give what is left to do now.", ""]
    rows += ["Fill in, in this order:",
             "wants = what the user is after, in one sentence. They talk in short, loose words: work it out from what was done so far.",
             "rules = what must hold during the whole job, only wishes and limits that stand in the user's own messages here, in a few words each. Keep the ones that stand above, change them when they say so. Mostly an empty list: never invent one.",
             "now = \"work\": something has to be looked up, read, made, changed, deleted or started. Also when they say go on, start, do it. "
             "\"only talk\": the whole reply already stands in the text above and nothing has to be done (thanks, how far are we), or everything they asked for is done. "
             "Prices, laws, what is best, what is in a file, why something fails: never from memory, so that is work. "
             "\"ask the user\": you can not even start without something only they know, and looking around would not tell you. Rare. Never ask for a password, a code or a card number: at a login the user types it himself on the page, so just plan the step.",
             "question = the one thing to ask, only with \"ask the user\"; else \"\".",
             "row = the sentences that are left to do from here, in order, up to the END of what they asked for, also when a later one builds on what an earlier one finds. In a blank stand only the words for that blank, never the sentence around it. each = \"\" nearly always; only when the same work is done many times over, the things it is done for. "
             "Neighbours with the same each are repeated together, as one group.",
             "- The first sentence is what happens right now. It must fit what the user says now.",
             "- Showing the result and saying that it is finished is the app's work, never a sentence.",
             "- A script or tool that is made for a job is followed by a run that does the job with it: making it only tries it on a copy.",
             "- As few sentences as possible: one when one is enough. Making, testing and repairing the same thing is one make. Do not add what they did not ask for, do not repeat what is done.",
             "- The app adds the small steps by itself: looking first, trying one before all, checking, repairing, asking for a yes before anything that installs, deletes, sends, pays or changes a device.",
             "- Deleting, moving or changing: only exactly what the user named, never more because it would fit too.",
             "- They want the thing itself, not only to hear about it: \"get me ...\" ends with getting it; something broken, stuck or too slow ends with repairing it. When they only ask, finding out is all.",
             "- then = \"let me pick\" when the user has to choose between ways before the next sentence can start; else \"go on\". The app always shows the last result.",
             "- When they change their mind, change what is planned. When only talk: give what is still planned, or nothing."]
    return "\n".join(rows)


CHECK = {"type": "object", "required": ["why", "next"], "properties": {"why": {"type": "string", "maxLength": 200},
                                                                              "next": {"type": "string", "enum": ["go on with the plan", "do this step again in another way", "change the plan"]}}}
SECRET = re.compile(r"\b(password|passcode|pin code|pin number|card number|security code|2fa|login data|credentials)\b", re.I)
DONE = {"type": "object", "required": ["asked_for"], "properties": {"asked_for": {"type": "array", "items": {"type": "object", "required": ["thing", "by_step", "done"], "properties": {
    "thing": {"type": "string"}, "by_step": {"type": "integer", "minimum": 0}, "done": {"type": "string", "enum": ["yes", "no", "not possible", "only a wish"]}}}}}}


def check_question(job: str, row: dict, came: str, left: list[dict], rules=()) -> str:
    """After every step. The plan stays as it is unless there is a reason: asked anew each time, the model did the same research nine times (12-22)."""
    return "\n".join([f"The job: {job}", *(f"Rule: {r}" for r in rules), "", f"The step that just ran: {say(row)}", f"What came out: {came}", "", "Still planned:", *([f"- {say(r)}" for r in left] or ["- nothing"]), "",
                      "why = in one short sentence: did this step bring what it was for, and does the plan still fit? Work that is planned later does not count against it.",
                      "next = \"go on with the plan\" when it brought enough, also when something small is open; \"do this step again in another way\" when it did not bring what the next step needs; "
                      "\"change the plan\" when a program, a file or a permission is missing that no planned step gets, or when what came out makes a planned step wrong, needless or impossible, or shows that one is missing."])


def missing(things: list[dict], done: list[tuple[str, str]]) -> list[str]:
    """What is still to do. A "yes" that names no step does not count."""
    return [t["thing"] for t in things if t.get("done") == "no" or t.get("done") == "yes" and not 1 <= int(t.get("by_step") or 0) <= len(done)]


def done_question(job: str, talk: list[str], done: list[tuple[str, str]], rules=()) -> str:
    """When the plan is empty: is everything there that was asked for? What is not goes back into the plan."""
    return "\n".join([f"The user asked: {job}", *(f"Later they said: {t}" for t in talk), *(f"Their rule: {r}" for r in rules), "", "What was done:", *(f"{i}. {n}: {w}" for i, (n, w) in enumerate(done, 1)), "",
                      "asked_for = every single thing the user asked for, in their words, each with by_step = the number of the step above that really did it (0 = none; a step that only looked, compared or planned has not moved, built or changed anything), and done = yes, no, not possible (it was tried and can not work), or only a wish (\"ideally\", \"if you can\", \"probably not realistic\": looked for, not found). "
                      "A script that was only made or tried has not done the job yet, and neither has a thing that is not yet where the user needs it (the live site, her tablet, the new computer). What repeats (every friday, regularly) is done when the watch is running and it worked once; that the user types a password at each login is fine. "
                      "Telling them that it is finished is the app's work: leave that out."])


SYSTEM = "You turn what the user says into filled-in sentences for the app, which then does the work. Answer only in the asked form."


def clean(row: dict) -> dict:
    """The model sometimes writes the whole sentence into the blank: keep only what belongs there."""
    held = {"find_out": r"^look in .+? for (.+?)(?:, (?:quick|thorough),.*)?$", "run": r"^use .+?\) to (.+?)(?:, on (?:one thing|many things)\b.*)?$"}.get(row["set"])
    found = held and re.match(held, str(row.get("what") or "").strip(), re.I | re.S)
    if found and (row["set"] == "run" or re.search(r"\b(web|files|folders|code|log|computer|device|account)\b", row["what"].lower().split(" for ")[0])):
        row = {**row, "what": found[1].strip()}
    return row


def say(row: dict) -> str:
    row = clean(row)
    sentence, slots = LIB[row["set"]]
    text = sentence.format(**{n: " + ".join(v) if isinstance(v := row.get(n), list) else str(v or "?").strip().rstrip(".") for n in slots})
    return text[0].upper() + text[1:] + (f" [Again for: {row['each']}]" if str(row.get("each") or "").strip() else "")


def risks(row: dict) -> list[str]:
    """What the app must have a yes for: from the blank the model picked, and from its words, whichever says so."""
    if row["set"] in ("find_out", "plan"):
        return []
    out = {"installs something"} if row["set"] == "get_ready" else set()
    if row.get("changes") in RISKY:
        out.add(row["changes"])
    if row["set"] == "make" and re.search(r"\b(router|wi-?fi|phone|tv|firewall|registry)\b", str(row.get("where")), re.I):
        out.add("changes a setting or a device")
    if row["set"] in ("run", "keep_watch") and row.get("job") != "stop":
        out |= {kind for pattern, kind in _WORDS if re.search(pattern, f"{row.get('what')} {row.get('with_what') or ''}", re.I)}
    return sorted(out)


def asks_first(row: dict) -> bool:
    """A new program or page: the user sees what it will be and adds what is missing (the order list for the cake shop came without the phone numbers, 12-22)."""
    return row["set"] == "make" and row.get("job") == "make a new" and row.get("kind") in ("program or script", "web page")


def steps(row: dict) -> list[str]:
    """The small steps of one filled sentence. ASK = the app waits for the user's yes."""
    name, what, out = row["set"], str(row.get("what") or ""), []
    risky = risks(row)
    show = [t for k, t in (("deletes something", "exactly what goes, how much it is, and that it can not be undone"), ("spends money", "how much, to whom, and whether the account or shop is the known one"),
                           ("sends or posts something", "the whole text and who gets it"), ("changes a setting or a device", "what it is now and what it will be"), ("installs something", "from where, how big, what for"), ("runs something from outside", "where it comes from and what it does, read before it runs")) if k in risky]
    yes = [f"ASK: may I do this? It {' and '.join(risky)}: {what}. Shown: {'; '.join(show)}"] if risky else []
    if name == "find_out":
        where = row.get("look_in") or []
        look = {"the web": "search the web, open the best pages, note each fact with its address", "files and folders": "list the folders, open the files that fit",
                "code": "find the places in the code, read them", "a log or a program's output": "read the log or output, newest first",
                "this computer's state": "run harmless commands that only show things", "a device or account": "look at it without changing anything"}
        out += [look[w] for w in look if w in where]
        if row.get("depth") == "thorough":
            out.append("REPEAT: what is still open? look again with other words, until nothing new comes (at most 5 rounds)")
        if "the web" in where:
            out.append("check each fact that matters against a second source")
        out += {"a comparison with a recommendation": ["put the options side by side by what matters to the user", "recommend one, say why, say what speaks against it"],
                "a long write-up": ["write it to a file with sources", "read it through against the request: is every point answered?"],
                "a list": ["make the list, leave out what does not fit"], "a short answer": ["answer in a few sentences"]}.get(row.get("give"), ["write the notes for the next step"])
    elif name == "plan":
        out += ["say what finished means", "cut it into steps, each small enough for one sentence", f"check: is anything in it the user does not want ({row.get('limits')})?"]
    elif name == "get_ready":
        out += ["look whether it is there already: then skip the rest", "find the official download and what it needs", *yes, "install it", "start it once to see that it works"]
        if "learn" in str(row.get("learn")):
            out += ["read its own help text", "try one harmless command", "save the commands that work"]
    elif name == "make":
        out += {"repair the": ["see it fail once with own eyes", "find out why"], "change the": ["read it as it is now", "keep a copy"]}.get(row.get("job"), ["look at what is there already"])
        out += ["look up what is not known yet", "make it" if row.get("job") == "make a new" else "change it"]
        if asks_first(row):
            out.insert(0, "ASK: this is what I will make: anything missing or different?")
        out += [f"check it by {row.get('check')}{', only on a copy or test data, never on the real thing' if row.get('kind') == 'program or script' else ''}: {row.get('right_when')}", "REPEAT: repair and check again until it is right (at most 5 rounds, then say what is stuck)", "compare with what was asked"]
    elif name == "run":
        out += ["find the right settings or the way through the screens"]
        if row.get("changes") in ("changes or moves files", "deletes something", "changes a setting or a device"):
            out.append("note how it is now, so that it can be put back")
        if "web page" in str(row.get("with_kind")) or "clicking" in str(row.get("with_kind")):
            out.append("a password or code is needed: the user types it, never the model")
        out += yes
        out += ["do it on one small thing", "look at the result", "do the rest"] if row.get("how_many") == "many things" else ["do it"]
        out += ["check what came out", "REPEAT: repair and do it again if it is not right (at most 3 rounds)"]
    elif row.get("job") == "stop":
        out += ["turn the schedule off", "look that it is off"]
    else:
        out += ["do it once by hand to see that it works alone", *(yes or []), f"ASK: may I start this by itself? {row.get('when')}", "set the time or the trigger", "let it go off once as a test", f"tell the user {row.get('tell')}"]
    then = {"let me pick": ["ASK: which one?"], "ask me before going on": ["ASK: go on?"]}.get(row.get("then"), ["hand on what was found or made, and what is still open"])
    return out + then
