"""SMALL STEPS THE APP PUTS IN (his yes, 12-25 20:23): what always goes the same way is not left to the model's memory, he sees it in the plan, and each is ticked off alone. By the kind of the step and its words; nothing is judged.
Switch: "Small steps you can see" (plan.parts). Compared with and without: docs/8-WORKING-PLANS.md."""
from __future__ import annotations

import re

MANY = re.compile(r"\b(?:all|every|each|\d{2,}|hundreds|thousands|many|the rest|whole folder)\b", re.I)
TOUCHES = re.compile(r"\b(?:delete|remove|throw (?:out|away)|rename|move|overwrite|replace|sort|convert|clean ?up|resize|merge)\w*\b", re.I)
TAKES = re.compile(r"\b(?:over ?night|render|convert|scan|hash|download|encode|analy[sz]e|train|index|copy)\w*\b", re.I)
PROGRAM = re.compile(r"\b(?:program|script|tool|app|function|page|bot|game|code|tests?)\b|\.(?:py|js|ts|html|cs|ps1|bat)\b", re.I)


def parts(kind: str, words: str) -> list[str]:
    """The small steps of one step of the plan; [] = it stays one piece."""
    if kind == "get_ready":
        return ["Is it on this PC already, or another program that does the same? Look, do not install. Say where it stands.",
                "Install it. It is here already: this is not needed.",
                "Start it once and read its own help or README. Say where it stands and how it is called."]
    many = bool(MANY.search(words))
    if kind in ("run", "other") and many and TOUCHES.search(words):
        return ["Make sure it can be put back: a copy, or a list of the old names and places.",
                "Do it with ONE, or a few, and look at the result.",
                *(["Take the time for one and work out how long all will take. Longer than ten minutes: let it run in the background."] if TAKES.search(words) else []),
                "Now all the others.",
                "Count: are as many there as there should be? Look at a few of them."]
    if kind in ("run", "other") and many and TAKES.search(words):
        return ["Do ONE, look at the result and take the time.", "Work out how long all will take. Longer than ten minutes: let it run in the background.", "Now all the others.", "Count, and look at a few of them."]
    if kind == "workflow":
        return ["Do the small case by hand and note each step that worked.",
                "Write it down in workflows/NAME.md: what it is for, what it needs, the exact commands with blanks, what to do when it fails.",
                "Follow what is written there on ANOTHER small case, word by word. Mend in the file what did not fit."]
    if kind == "coding" and PROGRAM.search(words):
        return ["Look what is there already, then make or change it.", "Run it like he would, on a small real example, and see that it does what was asked."]
    return []
