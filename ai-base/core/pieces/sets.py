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
    "keep_watch": "Do something again by itself at set times, or whenever something new is there, and tell the user when it matters.",
}
SYSTEM = "You keep a plan for the user, made of step sets. After every message of the user you say what is left to do. Answer only in the asked form."


def question(message: str, done: list[tuple[str, str]], left: list[tuple[str, str]], talk: list[str] = ()) -> str:
    """done / left = (set, what); done's text says what came out."""
    rows = ["The step sets:"] + [f"- {n}: {a}" for n, a in SETS.items()] + [""]
    rows += (["Done so far:"] + [f"{i}. {n}: {w}" for i, (n, w) in enumerate(done, 1)] if done else ["Done so far: nothing."]) + [""]
    rows += (["Still planned:"] + [f"- {n}: {w}" for n, w in left] if left else ["Still planned: nothing."]) + [""]
    if talk:
        rows += ["The talk before:"] + [f"- {t}" for t in talk] + [""]
    rows += ["The user says now:", "<<<", message, ">>>", "",
             "Give the row of step sets that is left to do from here, in order. For each: set = its name, what = what exactly, in one sentence, with the names from the talk; "
             "ask = true when the user must say yes before it starts; each = \"\" or what it is repeated for (each step of the plan, each file).",
             "- The first set is what happens right now. It must fit what the user says now.",
             "- The user talks in short, loose words. Work out what they are after from what was done so far.",
             "- As few sets as possible. Do not add what they did not ask for, and do not repeat what is done.",
             "- When they say go on, give what is still planned. When they change their mind, change the plan.",
             "- When they only ask how things stand, chat, or ask something you can answer from the talk: now = answer, and give what is still planned unchanged.",
             "- Otherwise now = work."]
    return "\n".join(rows)


SHAPE = {"type": "object", "required": ["now", "sets"], "properties": {"now": {"type": "string", "enum": ["work", "answer"]}, "sets": {"type": "array", "maxItems": 10, "items": {
    "type": "object", "required": ["set", "what", "ask", "each"], "properties": {"set": {"type": "string", "enum": list(SETS)}, "what": {"type": "string"},
                                                                                 "ask": {"type": "boolean"}, "each": {"type": "string"}}}}}}
