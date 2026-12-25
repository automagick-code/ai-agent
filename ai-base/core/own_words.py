"""The exact words a step comes from. When the worker splits a list it says every line shorter, and details go: "gives the name of the smallest boat" became "returning the smallest boat" (12-25, forty).
So the app remembers the lists it has seen (in his messages, in files that were read) and puts the original line beside the step. Plain code; when it is not clear which line it is, nothing is shown."""
from __future__ import annotations

import re

ITEM = re.compile(r"^\s*(?:(\d+)[.)]|[-*•]|\[[ xX]?\])\s+(?:\[[ xX]?\]\s+)?(\S.*)$")
INLINE = re.compile(r"(?:(?<=\s)|^)\d{1,3}[.)]\s+(?=\S)")
ROW = re.compile(r"^[ \t]*\d+\| ?")                   # read_file puts a number before every line
MANY = re.compile(r"\b(?:tasks?|items?|points?|numbers?|todos?|steps?)\s+\d+\b.*?[,&+]|\b\d+\s*(?:\([^)]*\))?\s*,\s*\d+\b", re.I)      # a step that names several lines by their numbers
MOST = 400


def lines_of(text: str) -> list[str]:
    """The lines of a list in this text, also of one that runs on in a sentence: "1. add cherry 2. write a function"."""
    out = []
    for row in str(text).splitlines():
        row = ROW.sub("", row)
        numbers = [int(re.match(r"\d+", x)[0]) for x in INLINE.findall(row)]
        in_one = len(numbers) > 1 and numbers == list(range(numbers[0], numbers[0] + len(numbers)))      # "1. ... 2. ... 3. ...", not a line in which some number ends a sentence
        parts = [p.strip(" ;,") for p in INLINE.split(row)[1:]] if in_one else []
        found = ITEM.match(row)
        parts = [f"{n}. {p}" for n, p in zip(numbers, parts)]
        out += parts or ([(f"{int(found[1])}. " if found[1] else "") + found[2].strip()] if found else [])
    return [x for x in out if len(x) > 12]


def bare(line: str) -> str:
    return re.sub(r"^\d+\. ", "", line)


def words(text: str) -> set[str]:
    return set(re.findall(r"[^\W_]{2,}", str(text).lower().replace("_", " ")))


def _one(step: str, lines: list[str]) -> str | None:
    """None = no line fits clearly. "" = the step says it word for word already."""
    mine = words(step)
    if len(mine) < 3:
        return None
    rated = sorted(((len(mine & words(bare(x))) / len(mine), n) for n, x in enumerate(lines)), reverse=True)
    if not rated or rated[0][0] < .5 or len(rated) > 1 and rated[1][0] > rated[0][0] - .12 and bare(lines[rated[1][1]]) != bare(lines[rated[0][1]]):
        return None
    line = lines[rated[0][1]]
    return "" if words(bare(line)) <= mine else line[:MOST]


def source(step: str, lines: list[str]) -> str:
    """The line this step was made from, or several for a step like "guests.py: tasks 1 (by_town), 10 (initials)"; "" = nothing to add."""
    step = str(step)
    if not MANY.search(step):
        return _one(step, lines) or ""
    mine, said = words(step), {int(n) for n in re.findall(r"(?<![\w.])\d{1,3}(?![\w.%/])", step)}
    named = [x for x in lines if (n := re.match(r"\d+", x)) and int(n[0]) in said and any(len(w) > 2 for w in mine & words(bare(x)))]
    return "\n".join(f"- {x[:MOST]}" for x in named[:25]) if len(named) > 1 and len(named) >= len(said) * .6 else ""
