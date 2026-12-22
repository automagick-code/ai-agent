"""The separate things one message asks for (12-21 stand-in: "add due_date(), explain it in the README and bump the version to 1.1":
the version never got a step, and nobody said so). Code only; careful on the side of not splitting: "find the cause, add a test, then
fix it" is one job, and so is a part that only speaks of "it"."""
from __future__ import annotations

import re

_CHANGE = ("add|implement|build|create|make|write|fix|repair|correct|change|rename|remove|delete|drop|update|set|bump|raise|lower|increase|"
           "decrease|replace|move|refactor|extend|sort|split|merge|clean up|tidy up|turn|convert|translate|shorten")
_LOOKS = ("find|look|check|see|tell|show|explain|describe|say|list|give|run|test|try|reset|use|document|mention|note|save|keep|ask|"
          "work out|figure out|let|do|don'?t|never|leave|read|summari[sz]e|compare|recommend|investigate|draft|commit|send|verify|open|count|put")
_LEAD = r"(?:please\s+|also\s+|then\s+|finally\s+|afterwards?,?\s+|next,?\s+|just\s+|now\s+|(?:can|could|would|will)\s+(?:you|u)\s+(?:please\s+|also\s+)?|(?:i|we)(?:'d| would)?\s+(?:like|want|need)\s+(?:you\s+)?to\s+|don'?t forget to\s+|remember to\s+|you should\s+)*"
_START = re.compile(rf"(?:^|(?<=[.!?;:])\s|\n|,\s*(?:and\s+|but\s+|plus\s+)?|\b(?:and|then|plus|also|but)\s+)(?:and\s+|also\s+)?{_LEAD}\b({_CHANGE}|{_LOOKS})\b(?=\s)", re.I)
_WHERE = re.compile(r"^\s*(?:in|for)\s+[^,\n]*[\\/][^,\n]*,\s*|^\s*(?:in|for)\s+(?:the|my|our)\s+[\w -]{2,40},\s*", re.I)
_ITSELF = re.compile(r"^\W*(?:it|them|this|that|these|those|its|their|everything|all of (?:it|them)|sure|do|work|use)\b"
                     r"|^\W*the (?:code|bug|problem|issue|cause|change|fix|same)s?(?=\W*$|\s+(?:so|and|there|first|you|in it)\b)", re.I)
_TESTY = re.compile(r"^\W*(?:(?:an?|the|some|one|any|new|more|unit|small|missing|failing|matching|good|\w+ing)\s+){0,3}tests?\b", re.I)   # its object is a test
_CODE = re.compile(r"\b(?:function|method|class|module|feature|option|flag|field|command|parameter|argument|support)s?\b|\w\(", re.I)
_DOCUMENT = re.compile(r"\breadme\b|\bchange ?log\b|\.(?:md|txt|rst|html?)\b|\bdocs?\b|\bdocumentation\b", re.I)
_SAME = re.compile(r"\b(?:accordingly|as well as its|so (?:that )?(?:it|they)|to match|for (?:it|this|that))\b", re.I)


def words(message: str) -> str:
    """The user's own words: without pasted output (a traceback, a ``` block), which names files nobody asks about."""
    text = re.sub(r"```.*?(?:```|\Z)", "\n", str(message or ""), flags=re.S)
    text = re.sub(r"^[ \t]*Traceback \(most recent call last\).*?(?:^[ \t]*[\w.]+(?:Error|Exception|Interrupt|Exit)\b[^\n]*(?:\n|\Z)|\n\s*\n|\Z)", "\n", text, flags=re.S | re.M)
    return re.sub(r"^[ \t]*(?:File \"[^\n]*|[\w.]+(?:Error|Exception):[^\n]*)$", "", text, flags=re.M)


def split(message: str) -> list[dict]:
    """Every order in the message, in order: {"verb", "text", "changes": it asks to change something}."""
    text = _WHERE.sub("", words(message), count=1).strip()
    hits = list(_START.finditer(text))
    out = []
    for i, hit in enumerate(hits):
        end = hits[i + 1].start() if i + 1 < len(hits) else len(text)
        part = text[hit.start(1):end]
        stop = re.search(r"[.!?](?:\s|$)|\n", part)
        part = part[:stop.start()] if stop else part
        part = re.sub(r"(?:\s*,|\s+(?:and|then|plus|also|but))+\s*$", "", " ".join(part.split()), flags=re.I)
        if part:
            said = re.split(r"[.!?]\s|\n", text[:hit.start(1)])[-1]
            detail = bool(out) and bool(re.search(r":\s", said))     # "build a tracker: add habits, tick them off" spells out one thing (12-21 habits)
            out.append({"detail": detail, "verb": hit.group(1).lower(), "text": part, "changes": bool(re.fullmatch(_CHANGE, hit.group(1), re.I))})
    return out


def _own(part: dict) -> bool:
    """A change with its own object: not "it", not a test, not a document (those have steps of their own)."""
    rest = part["text"][len(part["verb"]):].strip()
    if not part["changes"] or len(rest) < 4 or _ITSELF.search(rest) or _SAME.search(rest):
        return False
    if part["verb"] == "make" and re.search(r"\b(?:work|pass|sure)\b", rest, re.I):
        return False
    return not _DOCUMENT.search(rest) and not (_TESTY.search(rest) and part["verb"] not in ("fix", "repair", "rename", "delete", "remove"))


def code_parts(message: str) -> bool:
    """It asks for a change in code too, next to a document (12-21: "add lending: lend(), give_back(). Write docs/LENDING.md" made only the document)."""
    return any(_own(p) and (p["verb"] in ("fix", "repair", "rename", "implement", "bump", "refactor", "replace", "delete", "remove")
                            or _CODE.search(p["text"])) for p in split(message))


def only_tests(message: str) -> bool:
    """Every change it asks for is a test."""
    parts = [p for p in split(message) if p["changes"]]
    return bool(parts) and all(p["verb"] in ("add", "write", "create", "make", "extend") and _TESTY.search(p["text"][len(p["verb"]):]) for p in parts)


def extras(message: str, job: str, classify) -> list[str]:
    """The changes asked for on top of the job's own one. classify: jobs.classify, to see which part the job came from."""
    parts = [p for p in split(message) if _own(p) and not p["detail"]]
    if len(parts) < 2:
        return []
    main = next((p for p in parts if classify(p["text"]) == job), parts[0])
    return [p["text"] for p in parts if p is not main][:5]


def deletes(message: str) -> list[str]:
    """The files the message asks to delete (or to move / rename: then the old one goes)."""
    out = []
    for p in split(message):
        if p["verb"] in ("delete", "remove", "drop", "rename", "move"):
            rest = p["text"]
            if p["verb"] in ("rename", "move"):          # "rename slug in utils.py" is an edit too: only when the file itself is its object
                rest = (re.match(r"\w+\s+(?:the\s+)?(?:(?:file|module|script)\s+)?[`\"']?[\w./\\-]+", rest) or [""])[0]
            else:                                        # "remove the title field from store.py" is an edit
                rest = re.split(r"\b(?:from|in|out of|where|which|that|because|since|if|as)\b", rest, maxsplit=1)[0]
            names = re.findall(r"(?<![\w/\\.-])((?:[\w.-]+[\\/])*[\w-]+\.[A-Za-z]\w{0,5})\b(?!\()", rest)
            out += names[:1] if p["verb"] in ("rename", "move") else names
    return list(dict.fromkeys(out))
