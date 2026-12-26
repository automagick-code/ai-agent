"""SMALL STEPS THE APP PUTS IN (his yes, 12-25 20:23): what always goes the same way is not left to the model's memory, he sees it in the plan, and each is ticked off alone. By the kind of the step and its words; nothing is judged.
Switch: "Small steps you can see" (plan.parts). Compared with and without: docs/8-WORKING-PLANS.md."""
from __future__ import annotations

import re
import shutil

MANY = re.compile(r"\b(?:all|every|each|\d{2,}|hundreds|thousands|many|the rest|whole folder)\b", re.I)
TOUCHES = re.compile(r"\b(?:delete|remove|throw (?:out|away)|rename|move|overwrite|replace|sort|convert|clean ?up|resize|merge)\w*\b", re.I)
TAKES = re.compile(r"\b(?:over ?night|render|convert|scan|hash|download|encode|analy[sz]e|train|index|copy)\w*\b", re.I)
PROGRAM = re.compile(r"\b(?:program|script|tool|app|function|page|bot|game|code|tests?(?!\.))\b|\.(?:py|js|ts|html|cs|ps1|bat)\b", re.I)


ASKS = re.compile(r"^\W*(?:is|are|does|check|look|see|find out|test)\b.{0,80}?\b(?:whether|if|already|on this pc|what is there)\b", re.I)


def asks(words: str) -> bool:
    """A step that only asks: "no, it is not here" is its answer, not a failure (fake_mp3, 12-25 20:29: three new plans for one missing program)."""
    return bool(ASKS.search(words)) and not re.search(r"\b(?:install|download|set up|get it|otherwise|if not)\b", words[:300], re.I)


LOOKS = re.compile(r"^\W*(?:look|read|find out|check|see|report|confirm|verify|run the tests?|count|compare|decide|tell|show|list)\b", re.I)
ONE = re.compile(r"\b(?:that|this|the|a|only|just) (?:one|single)\b|\bone (?:change|edit|line|file)\b", re.I)


def parts(kind: str, words: str) -> list[str]:
    """The small steps of one step of the plan; [] = it stays one piece."""
    words = re.split(r"\s(?:DONE WHEN|Complete when|Known already)\b", words)[0]      # what else stands there is not the work (12-26: "make that ONE change" got the small steps for hundreds)
    if kind == "get_ready" and not asks(words):
        return ["Is it on this PC already, or another program that does the same? Two or three looks are enough (Get-Command NAME, " + ("winget list NAME, " if shutil.which("winget") else "") + "the usual folder); known from an earlier step: say so. No is an answer too. HE named this program and it is nowhere, here or on the web: ask him what to take in its place, do not choose for him.",
                "Get it and set it up, nothing more. It is here already: not needed. HE named it and it can not be had: write him the question, set up no other in its place.",
                "Start it once and read its own help or README. Say where it stands and how it is called."]
    many = bool(MANY.search(words)) and not ONE.search(words)
    if kind in ("run", "other") and many and TOUCHES.search(words):
        return ["Make sure it can be put back: a copy, or a list of the old names and places.",
                "Do it with ONE, or a few, and look at the result. Not all: that is a step below.",
                *(["Take the time for one and work out how long all will take. Longer than ten minutes: let it run in the background."] if TAKES.search(words) else []),
                "Now all the others.",
                "Count: are as many there as there should be? Look at a few of them."]
    if kind in ("run", "other") and many and TAKES.search(words):
        return ["Do ONE, look at the result and take the time.", "Work out how long all will take. Longer than ten minutes: let it run in the background.", "Now all the others.", "Count, and look at a few of them."]
    if kind == "workflow":
        return ["One small case by hand: note each step that worked. It was done in this job already: say which steps worked, do not write the file yet.",
                "Write it down in workflows/NAME.md: what it is for, what it needs, the exact commands with blanks, what to do when it fails.",
                "Follow what is written there on ANOTHER small case, word by word. Mend in the file what did not fit."]
    if kind == "coding" and PROGRAM.search(words) and not LOOKS.search(words):
        return ["Look what is there already, then make or change it.", "Run it like he would, on a small real example, and see that it does what was asked."]
    return []
