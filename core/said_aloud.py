"""What he dictated, made into writing by plain code, no model: signs he says by name ("comma", "period", "quote ... end quote", "new line"), and the ums taken out (his wish, 12-26 15:44).
Careful: "a period of time", "the colon", "a dash of salt" stay words. Nothing else is changed, his meaning is his."""
from __future__ import annotations

import re

from . import tidy

FILLERS = re.compile(r"(?<![\w'-])(?:u+h+m*|u+m+|e+r+m+|h+m+|mhm)(?![\w'-])", re.I)
# a word before or behind it that shows it is meant as a word
_AS_WORD = r"(?<!\ba )(?<!\ban )(?<!\bthe )(?<!\bthis )(?<!\bthat )(?<!\bone )(?<!\bno )(?<!\bper )(?<!\beach )(?<!\bevery )(?<!\btrial )(?<!\btime )(?<!\blong )(?<!\bshort )(?<!\bword )(?<!\bsay )(?<!\bcalled )(?<!\bnew )(?<!\bsecond )(?<!\bfirst )(?<!\blast )"
_NOT_OF = r"(?!\s+(?:of|to|for|between|in|is|was|key|button|sign|character|mark|separated)\b)"
SIGNS = [(r"question mark", "?"), (r"exclamation (?:mark|point)", "!"), (r"semi[- ]?colon", ";"), (r"comma", ","), (r"full stop|period", "."), (r"colon", ":")]
LINES = [(r"new paragraph", "\n\n"), (r"new line|newline|next line", "\n")]
OPEN, CLOSE = r"(?:open(?:ing)? )?quotes?(?: marks?)?|open quotation marks?", r"(?:end|closed?|closing) quotes?(?: marks?)?|un ?quote"
_END = r"[\s,.;:]*"
CLOSES = "\ue010"                                     # a closing quote that belongs to the words before it; core/said_orders.py join makes a " of it


_PAREN, _SHUT = r"(?:parenthes[ie]s|parens?|brackets?)", r"(?:closed?|closing|end)"
_START = "\ue011"                                     # stands before a piece that begins with a sign


def _halves(text: str) -> str:
    """One half of a pair, because he paused in the middle: "open parentheses is that right" ... "closed parentheses is working" (his second try, 12-27 18:08). And a sign as the first word of a piece: "period it does not"."""
    text = re.sub(rf"[\s,.]*\bopen(?:ing)? {_PAREN}(?!\w)[\s,.:]*", " (", text, flags=re.I)
    text = re.sub(rf"[\s,]*(?<!\bthe )\b{_SHUT} {_PAREN}(?!\w)[,.]?", ")", text, flags=re.I)
    text = re.sub(r"[\s,]*\b(?:(?:end|closed?|closing) quotes?(?: marks?)?|un ?quote)(?!\w)[,.]?", CLOSES, text, flags=re.I)
    text = re.sub(r"^\s*(?:open(?:ing)? )?quote\b(?!\s+(?:from|of|by|for|is|was|marks? (?:is|are))\b)[\s,.:]*(?=\S)", '"', text, flags=re.I)
    return _START + " " + text if re.match(r"\s*(?:question mark|exclamation (?:mark|point)|semi ?colon|comma|full stop|period|colon[,.])\b", text, re.I) else text


def _pairs(text: str) -> str:
    """quote ... end quote, open parenthesis ... close parenthesis: only when both were said."""
    text = re.sub(rf"(?<!\w)(?:{OPEN})\b(?!\s+(?:from|of|by|for)\b)[\s,.:]*(.+?){_END}\b(?:{CLOSE})\b", lambda m: f'"{m[1].strip()}"', text, flags=re.I | re.S)
    return re.sub(rf"(?<!\w)open (?:parenthes[ie]s|bracket)\b[\s,.:]*(.+?){_END}\bclosed? (?:parenthes[ie]s|bracket)\b", lambda m: f"({m[1].strip()})", text, flags=re.I | re.S)


# while his own signs are looked for they stand as these, so that the listener's guesses can be told apart
_OWN = {sign: chr(0xE000 + n) for n, sign in enumerate(",.;:?!")}
_BACK = {v: k for k, v in _OWN.items()}


def low(word: str) -> str:
    """The capital the listener gave a word because it thought a sentence begins. "I", "USB" and "iPhone" keep theirs; his own names are put right by write()."""
    return word.lower() if word[:1].isupper() and word[1:] == word[1:].lower() and not re.fullmatch(r"I(?:'\w+)?", word) else word


def signs(text: str, only: bool = False) -> str:
    """only: the listener's own full stops and commas go, just those he says by name stay (his word, 12-26 16:54: it puts one at every pause). Question marks stay, they are mostly right."""
    text = _halves(_pairs(text))
    for word, sign in LINES:
        text = re.sub(rf"[ ,.]*{_AS_WORD}\b(?:{word})\b[ ,.]*", sign, text, flags=re.I)
    for word, sign in SIGNS:                          # whisper puts its own signs around the word: they go
        text = re.sub(rf"[\s,.;:]*(?<=[\w\"')\s,.;:]){_AS_WORD}\b(?:{word})\b{_NOT_OF}[,.;:?!]*", _OWN[sign], text, flags=re.I)
    if only:
        text = re.sub(r"(?<=[\w\"')])[.,;:\u2026]+\s+([A-Z][\w']*)", lambda m: " " + low(m[1]), text)
        text = re.sub(r"(?<=[\w\"')])[.,;:\u2026]+(?=\s|$)", "", text)
    text = re.sub(f"[{''.join(_BACK)}](?=[^\\s{''.join(_BACK)}])", lambda m: m[0] + " ", text)
    text = re.sub("[" + "".join(_BACK) + "]", lambda m: _BACK[m[0]], text)
    text = text.replace(_START, "").strip(" ") if text.startswith(_START) else text
    return re.sub(r"([.?!]\s+|\n)([a-z])", lambda m: m[1] + m[2].upper(), text)


_ALONE = [(r"question mark", "?"), (r"exclamation (?:mark|point)", "!"), (r"semi ?colon", ";"), (r"comma", ","), (r"full stop|period", "."), (r"colon", ":"), (r"(?:end|closed?|closing|un) ?quotes?(?: marks?)?", CLOSES), (r"(?:open(?:ing)? )?quotes?(?: marks?)?", ' "'),
          (r"open(?:ing)? (?:parenthes[ie]s|parens?|brackets?)", " ("), (r"(?:closed?|closing|end) (?:parenthes[ie]s|parens?|brackets?)", ")"), (r"(?:a )?(?:space|blank)", " "), (r"new paragraph", "\n\n"), (r"new line|newline|next line", "\n")]


def alone(text: str) -> str:
    """He pauses before and behind a sign, so it comes as a piece of its own: "Period." (his first try, 12-27 17:44: it stood there as a word). "" = there are other words in it."""
    rest, out = " ".join(re.sub(r"[.,;:!?\u2026\"-]+", " ", text).split()), ""
    while rest:
        for word, sign in _ALONE:
            if m := re.match(rf"(?:{word})(?!\w)\s*", rest, re.I):
                out, rest = out + sign, rest[m.end():]
                break
        else:
            return ""
    return out.lstrip(" ") or out[:1]


def fillers(text: str) -> str:
    text = re.sub(rf"(^|[.?!]\s+)(?:{FILLERS.pattern}[\s,.]*)+(\w)", lambda m: m[1] + m[2].upper(), text, flags=re.I)      # "Um, so ..." begins with So
    text = re.sub(rf"(?:\s*,)?\s*{FILLERS.pattern}(?:\s*(?:,|\.(?=\s+[a-z])))?", "", text, flags=re.I)
    text = tidy.light(text)
    return re.sub(r"[ \t]{2,}", " ", re.sub(r"\s+([,.?!;:])", r"\1", text)).strip()


def write(text: str, names: str = "", clean: bool = True, only: bool = False, tidied: bool = True) -> str:
    """names: how his own words are spelled, one per line or with commas: written his way, capitals and all. clean: the signs he says. tidied: ums, stutters and false full stops go (core/tidy.py)."""
    if clean and (sign := alone(text)):
        return sign
    if tidied:
        text = tidy.stops(text, listed(names))
    if clean:
        text = signs(text, only)
    if tidied:
        text = fillers(text)
        if only:                                      # what an um left standing between two pauses
            text = re.sub(r"(?<=[a-z])\s+[.,]\s+(?=[a-z])", " ", text)
    for name in listed(names):
        text = re.sub(rf"(?<!\w){re.escape(name)}(?!\w)", lambda m, n=name: n, text, flags=re.I)
    return text


def listed(names: str) -> list[str]:
    return [n.strip() for n in re.split(r"[,\n]", str(names or "")) if n.strip()][:200]
