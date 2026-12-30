"""Did HE ask for it, in his own words in this chat? For making tools (his word, 12-26: "I don't want the app to just randomly start building a bunch of tools unless I'm telling it to").
Plain code, no model. Only what he typed is looked at, never a web page, a file or an answer of a tool; what he quotes does not count either. His newest word counts. Not sure = no."""
from __future__ import annotations

import re

from . import pictures

_VERB = r"(?:make|create|build|write|save|keep|turn|convert|develop|give|want|need)"
_SMALL = r"(?:me|us|yourself|it|this|that|them|these|those|command|commands|script|scripts|you|to|make|build|create|write|have|into|as|a|an|one|two|three|some|any|new|own|your|my|small|little|simple|quick|reusable|another|more|out|of (?=it|this|that|them))"
_THING = r"tools?(?!\.\w|[\w-]|\s+(?:list|page|box|bar|tip|tab|call|use|chain|name|button|menu|settings?)s?\b)"
_ASK = (re.compile(rf"\b{_VERB}\s+(?:{_SMALL}\s+)*(?:(?!the\b|of\b|from\b|with\b|for\b|about\b|and\b|list\b)[\w-]+\s+){{0,2}}?(?<!\bthis )(?<!\bthat )(?<!\bthe )(?<!\bmy ){_THING}", re.I),      # make (me) a (csv) tool
        re.compile(rf"\b{_VERB}\s+(?:[\w'-]+\s+){{1,8}}?(?:as|into)\s+(?:an?\s+|your own\s+|one\s+)?(?:new\s+|own\s+)?(?:{_THING}|recipes?\b)", re.I),      # save this command as a tool
        re.compile(r"\b(?:make|create|write|save)\s+(?:me\s+)?(?:an?\s+)?recipes?\s+(?:of|from|out of|for)\s+(?:it|this|that|these|the (?:command|tests?|build))\b", re.I),
        re.compile(rf"\b(?:make|create|build)\s+(?:the|that)\s+tool\s*(?:now|then|please)?\W*$", re.I))      # "yes, make the tool"
_NOT = r"(?:don'?t|do not|never|no|not|without|stop|avoid|instead of|rather than|won'?t|shouldn'?t)"
_NO = re.compile(rf"\b{_NOT}\b.{{0,80}}?\b(?:mak|creat|build|writ|sav)\w*\b.{{0,60}}?\b(?:tools?|recipes?)\b|\b(?:no|without)\s+(?:more\s+|new\s+|own\s+|extra\s+)*tools?\b", re.I)
_QUESTION = re.compile(r"^\W*(?:did|does|didn'?t)\b|\b(?:why|did you|didn'?t you|should (?:i|we)|how (?:do|to|can|would) (?:i|we|you)|how to)\b", re.I)
_QUOTED = re.compile(r"```.*?(?:```|\Z)|^\s*>.*$|\"[^\"\n]*\"|\u201c[^\u201d]*\u201d", re.S | re.M)


def _sentences(texts) -> list[str]:
    out = []
    for text in texts:
        text = _QUOTED.sub(" it ", str(text).replace("\u2019", "'"))
        for part in re.split(r"(?<=[.!?;])\s+|\n|\bbut\b", text):
            out.append(re.sub(r"^\W*no\s*,\s*", "", part.strip(), flags=re.I))      # "no, make a tool of it"
    return [s for s in out if s]


def tool(texts) -> str:
    """texts: his messages, the oldest first. yes = he said that a tool is to be made, no = that none is, "" = nothing about it."""
    said = ""
    for s in _sentences(texts):
        if _NO.search(s):
            said = "no"
        elif not _QUESTION.search(s) and any(p.search(s) for p in _ASK):
            said = "yes"
    return said


def may_make(texts, nobody_there: bool = False) -> str:
    """THE ONE PLACE that decides whether the model may make a tool: yes = at once, ask = Allow or Deny in the chat, no = not at all."""
    return "no" if nobody_there else tool(texts) or "ask"


_made: dict[tuple, set] = {}                          # (chat, which message of his) -> the tools made on that word


def _order(texts) -> int:
    """Which of his messages asked for a tool last (-1 = none)."""
    return next((n for n in range(len(texts) - 1, -1, -1) if tool([texts[n]]) == "yes"), -1)


def used_up(chat: str, texts, name: str) -> bool:
    """"Make a tool" is a yes for one tool: a second one needs his word again. The same name again (a better version) is fine, and so are several when he said "tools"."""
    at = _order(texts)
    done = _made.get((chat, at), set())
    return bool(done) and name not in done and not re.search(r"\btools\b|\brecipes\b", str(texts[at]), re.I)


def was_made(chat: str, texts, name: str) -> None:
    if (at := _order(texts)) >= 0:
        _made.setdefault((chat, at), set()).add(name)


def names(name: str, texts) -> bool:
    """Does he name this tool ("run say_it", "use say it")?"""
    word, said = re.compile(rf"(?<!\w){re.escape(name).replace('_', '[ _-]?')}(?!\w)", re.I), False
    for s in _sentences(texts):
        if m := word.search(s):
            said = not re.search(rf"\b{_NOT}\b", s[:m.start()], re.I)
    return said


def by_him(messages) -> list[str]:
    """What he typed, out of the chat as the page sends it (there only his own messages have the role user)."""
    return [pictures.words(m.get("content") or "") for m in messages if m.get("role") == "user"]


def on_the_way(messages) -> list[str]:
    """What he added while the model worked (core/steer.py). The app speaks to the model as user too, so only these."""
    from .steer import PREFIX
    return [text[len(PREFIX):] for text in by_him(messages) if text.startswith(PREFIX)]
