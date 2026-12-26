"""What he dictated, made into writing by plain code, no model: signs he says by name ("comma", "period", "quote ... end quote", "new line"), and the ums taken out (his wish, 12-26 15:44).
Careful: "a period of time", "the colon", "a dash of salt" stay words. Nothing else is changed, his meaning is his."""
from __future__ import annotations

import re

FILLERS = re.compile(r"(?<![\w'-])(?:u+h+m*|u+m+|e+r+m+|h+m+|mhm)(?![\w'-])", re.I)
# a word before or behind it that shows it is meant as a word
_AS_WORD = r"(?<!\ba )(?<!\ban )(?<!\bthe )(?<!\bthis )(?<!\bthat )(?<!\bone )(?<!\bno )(?<!\bper )(?<!\beach )(?<!\bevery )(?<!\btrial )(?<!\btime )(?<!\blong )(?<!\bshort )(?<!\bword )(?<!\bsay )(?<!\bcalled )(?<!\bnew )(?<!\bsecond )(?<!\bfirst )(?<!\blast )"
_NOT_OF = r"(?!\s+(?:of|to|for|between|in|is|was|key|button|sign|character|mark|separated)\b)"
SIGNS = [(r"question mark", "?"), (r"exclamation (?:mark|point)", "!"), (r"semi[- ]?colon", ";"), (r"comma", ","), (r"full stop|period", "."), (r"colon", ":")]
LINES = [(r"new paragraph", "\n\n"), (r"new line|newline|next line", "\n")]
OPEN, CLOSE = r"(?:open(?:ing)? )?quotes?(?: marks?)?|open quotation marks?", r"(?:end|close|closing) quotes?(?: marks?)?|un ?quote"
_END = r"[\s,.;:]*"


def _pairs(text: str) -> str:
    """quote ... end quote, open parenthesis ... close parenthesis: only when both were said."""
    text = re.sub(rf"(?<!\w)(?:{OPEN})\b(?!\s+(?:from|of|by|for)\b)[\s,.:]*(.+?){_END}\b(?:{CLOSE})\b", lambda m: f'"{m[1].strip()}"', text, flags=re.I | re.S)
    return re.sub(rf"(?<!\w)open (?:parenthes[ie]s|bracket)\b[\s,.:]*(.+?){_END}\bclose (?:parenthes[ie]s|bracket)\b", lambda m: f"({m[1].strip()})", text, flags=re.I | re.S)


def signs(text: str) -> str:
    text = _pairs(text)
    for word, sign in LINES:
        text = re.sub(rf"[ ,.]*{_AS_WORD}\b(?:{word})\b[ ,.]*", sign, text, flags=re.I)
    for word, sign in SIGNS:                          # whisper puts its own signs around the word: they go
        text = re.sub(rf"[\s,.;:]*(?<=[\w\"')\s,.;:]){_AS_WORD}\b(?:{word})\b{_NOT_OF}[,.;:?!]*", sign, text, flags=re.I)
    text = re.sub(r"([.?!]\s+|\n)([a-z])", lambda m: m[1] + m[2].upper(), text)
    return re.sub(r"(?<=[\w\"')])([,;:?!.])(?=[A-Za-z\"(])(?<!\d[.,:])", r"\1 ", text) if any(re.search(w, text, re.I) is None for w, _s in SIGNS) else text


def fillers(text: str) -> str:
    text = re.sub(rf"(^|[.?!]\s+)(?:{FILLERS.pattern}[\s,.]*)+(\w)", lambda m: m[1] + m[2].upper(), text, flags=re.I)      # "Um, so ..." begins with So
    text = re.sub(rf"(?:\s*,)?\s*{FILLERS.pattern}(?:\s*(?:,|\.(?=\s+[a-z])))?", "", text, flags=re.I)
    text = re.sub(r"\b(a|the|to|I|and|of|in|it|is|we|you|my)(?:,?\s+\1\b)+", r"\1", text, flags=re.I)      # "the the lawn mower"
    return re.sub(r"[ \t]{2,}", " ", re.sub(r"\s+([,.?!;:])", r"\1", text)).strip()


def write(text: str, names: str = "", clean: bool = True) -> str:
    """names: how his own words are spelled, one per line or with commas: written his way, capitals and all."""
    if clean:
        text = fillers(signs(text))
    for name in filter(None, (n.strip() for n in re.split(r"[,\n]", str(names or ""))[:100])):
        text = re.sub(rf"(?<!\w){re.escape(name)}(?!\w)", lambda m, n=name: n, text, flags=re.I)
    return text
