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
TELLS = re.compile(r"^\W*(?:report|tell|say|show|count|list|make (?:a|the) list|write (?:down|up|out|the names)|note|name|summari[sz]e|(?:write|draft|update|create|add|make)\b[^.:;]{0,60}?\b(?:readme|report|notes?|summary|document|letter|list|table|index|overview|text|\w+\.(?:md|txt))\b(?![^.:;]{0,25}\b(?:program|script|tool|command)))", re.I)      # a report, a count or a text goes in one piece
THEN = re.compile(r"(?:\band|\bthen|,|;)\s+(?:then\s+)?(?:delete|remove|rename|move|overwrite|replace|sort|convert|clean ?up|resize|merge)\b", re.I)      # "count the words in all files and rename them" does touch them
COMMAND = re.compile(r"\b(?:python|py|node|npm)\s+\S+\.\w+|\b(?:get|post|put|delete)\s+/\w|`[^`]+`", re.I)
FEATURE = re.compile(r"\b(?:command|function|endpoint|argument|option|button|page) (?:to|that|which|for)\b|\bplaceholder", re.I)
ONE = re.compile(r"\b(?:that|this|the|a|only|just) (?:one|single)\b|\bone (?:change|edit|line|file)\b", re.I)


# one set only once in a job: the workflow set came three times in one (12-26). When its turn comes again this line stands there instead: his files keep their way back
AGAIN = {"many": "Many files again: try it with ONE, then all, then count.", "get_ready": "Is it on this PC already? Else get it, start it once and read its own help.",
         "workflow": "The way was worked out in this job already: only what is new goes into workflows/, no second file for the same thing."}


# "Look what is there already, then make or change it" was read as "only look": closed as "planned the rename", and at "now run it" nothing was there to run. The longest confusion of 12-27 (test "school": 3,800 tokens, five times)
MAKE = "MAKE THE WHOLE CHANGE now, not only a plan for it:"


# his word 12-30: "it's supposed to run tests after it changes code": the app runs those that are there, somebody has to write them
TEST = "A change of behavior gets a small test too, with unittest unless the project uses pytest already; a tiny script of one use gets none."


def name(kind: str) -> str:
    """Which set a kind of step gets."""
    return "many" if kind in ("run", "other") else kind


def program(words: str) -> str:
    """The name of the program an install step is about: "ffmpeg: is it here, else install it" -> ffmpeg. "" = it names none ("Once you know the tools, get a disassembler")."""
    m = re.match(r"\W*(?:(?:get|install|set up|have|check)\s+)?([\w.+#-]*[\w+#](?: \d[\d.]*\d)?)\s*(?::|\.(?:\s|$)|,|$|\(|ready\b)", str(words), re.I)
    return m[1] if m and len(m[1]) > 1 else ""


def parts(kind: str, words: str, his: str = "") -> list[str]:
    """The small steps of one step of the plan; [] = it stays one piece. his: his own words, to see whether HE named the program."""
    words = re.split(r"\s(?:DONE WHEN|Complete when|Known already)\b", words)[0]      # what else stands there is not the work (12-26: "make that ONE change" got the small steps for hundreds)
    if kind == "get_ready" and not asks(words):
        it = program(words) or "the program for this"
        named = bool(program(words)) and re.search(rf"(?<!\w){re.escape(it)}(?!\w)", his, re.I)      # the line for "he named it" stood there always: on 12-26 the worker thought 6,000 words about which program "HE" had named, nobody had
        return [f"Is {it} on this PC already, or something else that does the same? Two or three looks are enough (Get-Command, " + ("winget list, " if shutil.which("winget") else "") + "the usual folder). No is an answer too.",
                f"Get {it} and set it up, nothing more. It is here already: found = not needed." + (" It can not be had: ask the user what to take in its place, he named it himself." if named else " It can not be had: take another one that does the same, and say which."),
                "Start it once and read its own help or README. Say where it stands and how it is called."]
    if kind in ("run", "other", "coding") and TELLS.search(words) and not THEN.search(words):
        return []
    many = bool(MANY.search(words)) and not ONE.search(words)
    if kind in ("run", "other") and (COMMAND.search(words) or FEATURE.search(words)):      # "make `python main.py customers` list all customers, sorted" is a change of a program, no work on many files (5 of 7 such sets, 12-27)
        return []
    if kind in ("run", "other") and many and TOUCHES.search(words):      # no step for a copy: the app keeps every changed or deleted file itself (core/undo.py), and it made second copies of copies
        return ["Do it with ONE, or a few, and look at the result. Not all: that is a step below.",
                *(["Take the time for one and work out how long all will take. Longer than ten minutes: let it run in the background."] if TAKES.search(words) else []),
                "Now all the others.",
                "Count: are as many there as there should be? Look at a few of them."]
    if kind in ("run", "other") and many and TAKES.search(words):
        return ["Do ONE, look at the result and take the time.", "Work out how long all will take. Longer than ten minutes: let it run in the background.", "Now all the others.", "Count, and look at a few of them."]
    if kind == "workflow":
        return ["Do one small case by hand and say which commands worked. The file with the way is written in the next step.",
                "Write it down in workflows/NAME.md: what it is for, what it needs, the exact commands with blanks, what to do when it fails.",
                "Follow what is written there on ANOTHER small case, word by word. Mend in the file what did not fit."]
    if kind == "coding" and PROGRAM.search(words) and not LOOKS.search(words):
        return [MAKE + " " + re.split(r"\s(?:what|where|right[ _]when):", words)[0].strip().rstrip(".")[:160] + ". Look at what is there first, then write it. " + TEST, "Run it like he would, on a small real example, and see that it does what was asked."]
    return []
