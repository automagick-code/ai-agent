"""Step sets: whole groups of steps that belong together (user 12-21 23:14; claude/DESIGN-SETS.md). The level the user and the model plan in.
At every message the model gives what is left to do, as a row of sets. Under test (tasks/sets_try.py); the app does not run on it yet."""
from __future__ import annotations

SETS = {
    "find_out": "Learn what is not known yet. Looks at what is already here (files, folders, earlier results), searches the web when needed, checks facts "
                "against a second source, compares, writes up the answer and recommends. Also: explain code, read a log, look through what a program gave out. Changes nothing.",
    "plan": "Cut a big goal into small steps in the right order, each with how to tell that it is done. Only when the work is too big to make in one go.",
    "get_ready": "Get the programs and tools that are needed: says what to install and why, waits for the user's go, installs, checks that it starts, learns its commands.",
    "make": "Make or change something: a program, a tool, a document, a letter. Looks at what is there, makes it, tests or checks it, fixes it until it is right. "
            "Also: repair something broken, add to or shorten something made before.",
    "run": "Use a program or tool on something: finds the right settings, tries it on one small thing, then does all of it, and checks what came out. Also: move, rename or delete files.",
    "keep_watch": "Everything that must happen again by itself: every night, every week, regularly, whenever something new is there. Sets up the schedule or the watch, changes it, and tells the user when it matters. "
                  "A script for it, if one is needed, is a make before it; the repeating itself is always keep_watch.",
}
# The blanks of each set (user 12-22 00:34: "fixed steps that can be modified with some simple variables that the user provides or can be defaulted").
# name: (what it means, what is used when the user said nothing about it). Stand-ins for the test: in the app the defaults come from its own settings page.
BLANKS = {
    "find_out": {"question": ("what must be known at the end", ""), "look_in": ("own files, the web, or both", "both, own files first"),
                 "good_means": ("what makes one result better than another, or what is left out", "fits what the user said; safe; free before paid"),
                 "depth": ("quick (one or two sources) or thorough (many sources, every option compared)", "quick"),
                 "hand_over": ("short answer, list, or long write-up", "short answer")},
    "plan": {"goal": ("what is there when it is finished", ""), "limits": ("what must not happen, what to leave out", "nothing special")},
    "get_ready": {"needed": ("which programs or tools", ""), "where": ("where they go", "the program's normal place")},
    "make": {"thing": ("what is made or changed", ""), "where": ("folder or file", "the folder of this work"),
             "done_when": ("how to tell that it is right", "it runs, and does what the user asked"), "limits": ("what must not happen", "nothing special")},
    "run": {"with_what": ("the program or tool", "the one from the step before"), "on_what": ("the files, program or input", ""),
            "goes_to": ("where the results go", "a new folder; the originals stay as they are"), "good_when": ("how to tell the result is right", "no errors, and the first result looks right")},
    "keep_watch": {"what": ("what is done again", ""), "when": ("how often, or after what", "once a day"),
                   "tell_when": ("when the user gets a message", "only when something new fits"), "until": ("when it ends", "until the user stops it")},
}
# User 12-22 00:43: outside a test place nothing of this without his OK; in a test place it gets free rein, to see what it does with his instructions.
ASK = ("ask = \"yes\" when the set installs something, costs money, deletes, or changes a device, the network or an account: the user says yes first, always, also when it seems obvious; "
       "\"choice\" when there is more than one way to go: the user picks; else \"no\". What the user has just said yes to is \"no\". ")
ASK_FREE = "ask = \"no\": this is a test place, nothing waits for a yes unless the user's own words ask for it. "
SYSTEM = "You keep a plan for the user, made of step sets. After every message of the user you say what is left to do. Answer only in the asked form."


def state(message: str, done: list[tuple[str, str]], left: list[tuple[str, str]], talk: list[str] = ()) -> list[str]:
    rows = (["Done so far:"] + [f"{i}. {n}: {w}" for i, (n, w) in enumerate(done, 1)] if done else ["Done so far: nothing."]) + [""]
    rows += (["Still planned:"] + [f"- {n}: {w}" for n, w in left] if left else ["Still planned: nothing."]) + [""]
    if talk:
        rows += ["What the user said before:"] + [f"- {t}" for t in talk] + [""]
    return rows + ["The user says now:", "<<<", message, ">>>", ""]


def question(message: str, done: list[tuple[str, str]], left: list[tuple[str, str]], talk: list[str] = (), free: bool = False) -> str:
    """free = a test place: nothing waits for a yes. done / left = (set, what); done's text says what came out."""
    rows = ["The step sets:"] + [f"- {n}: {a}" for n, a in SETS.items()] + [""] + state(message, done, left, talk)
    rows += ["Fill in, in this order:",
             "wants = what the user is after with this message, in one sentence. They talk in short, loose words: work it out from what was done so far.",
             "written_above = true only when everything needed for the reply already stands in the text above, word for word, and nothing has to be done: "
             "thanks, how far are we, why was this chosen. \"Go on\", \"start\", \"do it\" = false: work is to be done. False when something must be looked up, read, made, changed, deleted or started. "
             "Prices, laws, what is best, what is inside a file, why something fails: never from memory, so false unless it stands above.",
             "sets = the row of step sets that is left to do from here, in order. For each: set = its name; what = what exactly, in one sentence, with the names from the talk; "
             + (ASK_FREE if free else ASK) +
             "each = \"\" nearly always; only when the same work is done many times over, the things it is done for (\"each of the 20 animals\"). "
             "Sets next to each other with the same each are repeated together, as one group.",
             "- The first set is what happens right now. It must fit what the user says now.",
             "- As few sets as possible: one when one is enough. Making, testing and repairing the same thing is one make. Do not add what they did not ask for, and do not repeat what is done.",
             "- Deleting, moving or changing: only exactly what the user named, never more because it would fit too. Something else worth doing: leave it out of the row.",
             "- When they say go on, give what is still planned. When they change their mind, change the plan.",
             "- When written_above is true, give what is still planned unchanged."]
    return "\n".join(rows)


_ROW = {"type": "object", "required": ["set", "what", "ask", "each"], "properties": {
    "set": {"type": "string", "enum": list(SETS)}, "what": {"type": "string"}, "ask": {"type": "string", "enum": ["no", "choice", "yes"]}, "each": {"type": "string"}}}


def _shape(above: bool) -> dict:
    return {"type": "object", "required": ["wants", "written_above", "sets"], "properties": {
        "wants": {"type": "string"}, "written_above": {"type": "boolean", "const": above}, "sets": {"type": "array", "minItems": 0 if above else 1, "maxItems": 12, "items": _ROW}}}


SHAPE = {"anyOf": [_shape(False), _shape(True)]}          # work to do = at least one set (12-22: it left the row empty 4 times)


def only_answer(got: dict) -> bool:
    return got.get("written_above") is True


def blanks_question(name: str, what: str, message: str, done: list[tuple[str, str]] = (), talk: list[str] = (), before: list[str] = ()) -> str:
    """Asked when a set is about to start: the blanks, from what the user said. before = blanks of the earlier sets: "a good deal" was 25% in one set and 20% in the next (12-22)."""
    return "\n".join(state(message, list(done), [], talk) + (["Filled in for the earlier steps (a loose word means the same here as there):"] + [f"- {b}" for b in before] + [""] if before else []) + [f"The next step is {name}: {what}", "Fill in its blanks from what the user said:"]
                     + [f"- {n}: {m}" for n, (m, _d) in BLANKS[name].items()]
                     + ["Keep the user's own limits and wishes, all that belong to this step. "
                        "Where they used a loose word (good, cheap, big, regularly), keep it and add in brackets what you take it to mean here: \"cheap (I take it as: ...)\". "
                        "A loose word that a program will have to check later (cheap, new, big) needs a number in the brackets. Numbers the user gave stay exact: above 32 is not 32. "
                        "What an earlier step has to find out first: \"from the step before\", not from memory. Short: one or two sentences for each blank. "
                        "\"\" when they said nothing about it: do not make anything up."])


def blanks_shape(name: str) -> dict:
    return {"type": "object", "required": list(BLANKS[name]), "properties": {n: {"type": "string"} for n in BLANKS[name]}}


def filled(name: str, got: dict) -> tuple[dict, list[str]]:
    """The blanks with the defaults put in, and the ones the user has to be asked for (no answer and no default)."""
    out = {n: str(got.get(n) or "").strip() or d for n, (_m, d) in BLANKS[name].items()}
    return out, [n for n, v in out.items() if not v]
