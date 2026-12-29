"""WHAT HE CALLED REAL IS NOT MADE UP (tests of 12-28: a price list was missing, he said "you decide", and the model wrote one with prices of its own, four times of four, and put them into his goods).
A file he told it to read, and that is not there, is not written by the model under that name. And "you decide" leaves it the way, never the facts. Plain code reads his words, no model is asked."""
from __future__ import annotations

import re
from pathlib import Path

_FROM = r"(?:out of|from|according to|based on|read(?: through)?|open|us(?:e|ing)|with|take|look (?:into|at|in|through)|check|summari[sz]e|compare|import|parse|convert|translate|sort|count|in)"
_FILE = r"(?P<file>[\w./\\:-]*[\w-]\.[A-Za-z][A-Za-z0-9]{0,5})"
GIVEN = re.compile(rf"\b{_FROM}\s+(?:(?:the|my|this|our|new|old|file|files|list|table|folder|prices?|notes?|data)\s+){{0,3}}[\"'`]?{_FILE}(?![\w/\\])", re.I)
MAKES = re.compile(r"\b(?:make|create|write|build|save|put|store|export|collect|add)\b[^.\n]{0,80}?\b(?:to|into|in|as|called|named|file)?\s*[\"'`]?$", re.I)
CODE = re.compile(r"\.(?:py|pyw|js|mjs|ts|tsx|jsx|css|html?|ps1|bat|cmd|sh|exe|com|dll|c|cpp|h|cs|java|go|rs|rb|php|lua|net|org|io)$", re.I)      # programs are the model's to write; and websites
SAMPLE = re.compile(r"\b(?:sample|example|dummy|pretend|test (?:data|file|prices)|make (?:one|it|some|them) up|made[- ]up|invent|placeholder|make (?:the|that|this) file|create (?:the|that|this|one|it))\b", re.I)
NOTE = ("[app note: he leaves you the WAY: which tool, which order, which name, how it looks. That is no leave to make up FACTS. A price, date, number, name, address or file that is not there stays open: do all that works without it, "
        "and say at the end in one line what is missing and what you need from him.]")

LEFT = re.compile(r"\b(?:you (?:decide|choose|pick)|up to you|your (?:choice|call|decision)|whatever you (?:think|want|like|prefer)|(?:take|do|use) (?:the simplest|what(?:ever)? you think|whichever)|i (?:do not|don.?t) (?:care|mind) (?:which|how|what)|surprise me)\b", re.I)      # he left it to the model


def under(text: str) -> str:
    """Behind his message, when he leaves it to the model."""
    return f"\n\n{NOTE}" if LEFT.search(str(text)) else ""


def given(words: list[str]) -> set[str]:
    """Names of files his words call something that is there: "take the prices out of import/prices.csv". Not "write it to prices.csv"."""
    out = set()
    for text in words:
        for m in GIVEN.finditer(str(text)):
            before = str(text)[max(0, m.start() - 60):m.start("file")].splitlines()[-1] if m.start("file") else ""
            if re.match(r"in\b", m[0], re.I) and MAKES.search(before):      # "put them in list.csv"
                continue
            if CODE.search(m["file"]):
                continue
            out.add(m["file"].replace("\\", "/").lower().removeprefix("./"))
    return out


def missing(words: list[str], path) -> bool:
    """Is this the file he meant to be there? Then it is not for the model to write. He may still say so: "make a sample"."""
    return not Path(path).exists() and named(words, path)


def named(words: list[str], path) -> bool:
    if any(SAMPLE.search(str(t)) for t in words):
        return False
    here = Path(path).as_posix().lower()
    return any(here == name or here.endswith("/" + name) for name in given(words))


def why(path) -> str:
    return (f"Not written: the user named {Path(path).name} as a file that is there, and it is not. What stands in it only he knows, so it is not made up, also not as a sample under that name. "
            "Look once whether it has a slightly other name in this project. Is there one of that name somewhere else on the PC, do not take it by yourself: say where it lies and ask. Do everything that works without it, leave what needs it open, and say in one line that it is missing. "
            "To try your code out, make a small file with another name in a folder for tests, and never let it change his own files.")
