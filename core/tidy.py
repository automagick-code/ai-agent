"""DICTATION THAT CLEANS UP AFTER ITSELF (his words, 12-28 20:08 and 21:49), the light way: plain code, no model, at once.
- stops(): a pause to think makes the listener put a full stop, and the sentence stands there cut in two: "the ones that have a. possibility", "a benchmark. of". Such a stop goes when the words show that the sentence went on.
- light(): what he said twice while he looked for the word ("I want to I want to"), words he broke off ("th- the"), "you know" between commas.
Careful: when it is not clear, it stays. Numbers, "no" and "very" are never taken for a stutter."""
from __future__ import annotations

import re

NUMBER = r"\d[\w.,:]*|zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|(?:thir|four|fif|six|seven|eigh|nine)teen|(?:twen|thir|for|fif|six|seven|eigh|nine)ty|hundred|thousand|million"
# no sentence ends with these
_OPEN = set("a an the and or but nor because if than of my your our their every into from very i to at as is are was were be with who whose which when while until unless whether although i'm it's that's there's he's she's let's a's".split())
_OPEN -= {"at", "is", "are", "was", "were", "be", "with", "from", "when", "who", "which", "whose"}      # "that is what it was.", "what is it from."
_HANG = re.compile(r"\w'(?:m|re|ll|ve)$")             # "I'm.", "we'll."
_LEAD = {"so", "well", "also", "now", "then", "anyway", "plus", "like"}      # alone before a stop: "So. You know" -> "So, you know"
_LATE = {"of", "than"}                                # no sentence begins with these
_ENDINGS = set("py js ts md txt json csv pdf exe bat html css png jpg jpeg mp3 mp4 wav zip com org net io dev ini log xml yaml toml docx xlsx".split())      # "main. py" is a file, no two sentences
_SHORT = {"mr", "mrs", "ms", "dr", "st", "vs", "etc", "e.g", "i.e", "no", "approx", "inc"}
_STOP = re.compile(r"(?P<word>[^\W_][\w'\u2019.-]*?)(?P<stop>\.{2,}|\u2026|\.)\s+(?P<next>[^\W\d_](?:[\w'\u2019-]|\.(?=\w))*)(?P<after>(?:\s+[\w']+)?)")
ONCE = "a|the|to|I|and|of|in|it|is|we|you|my|so|but|or|if|for|on|with|at|can|this|they|he|she|was|are|when|because|don't"


def _plain(word: str) -> str:
    return word.lower().replace("\u2019", "'")


def goes_on(before: str, next_: str, after: str = "") -> str | None:
    """before: the sentence that has a full stop behind it. What stands there instead: " " or ", ". None = the stop is right."""
    words = re.findall(r"[\w'\u2019.-]+", before)
    if not words or not next_:
        return None
    last, alone = _plain(words[-1]), len(words) == 1
    if last in _SHORT or next_ in _ENDINGS or len(last) == 1 and last not in "ai":
        return None
    if alone and last in _LEAD:
        return ", "
    if last in _OPEN or _HANG.search(last) or next_ == next_.lower() or _plain(next_) in _LATE and _plain(after.strip()) != "course":
        return " "
    return None


def _begin(text: str, at: int) -> int:
    """Where the sentence begins that ends at this place."""
    return max((m.end() for m in re.finditer(r"[.?!:;]+\s+|\n", text[:at])), default=0)


def stops(text: str, names: list[str] = ()) -> str:
    """Only for the listener's own full stops; core/said_aloud.py calls it before the signs he says by name are put in."""
    from .said_aloud import low
    mine, at = {n.lower() for n in names if n[:1].islower()}, 0
    while m := _STOP.search(text, at):
        way = None if _plain(m["next"]) in mine or re.search(r"[a-z][A-Z]", m["next"]) else goes_on(text[_begin(text, m.start("word")):m.end("word")], m["next"], m["after"])
        if way is None:
            at = m.end("stop")
            continue
        head = text[:m.end("word")] + way
        text, at = head + low(m["next"]) + text[m.end("next"):], len(head)
    return text


def between(box: str, text: str, names: list[str] = ()) -> str | None:
    """A new piece after a pause: does it go on with the sentence in the box? Gives the box without its false stop, None = it is a new sentence."""
    m, n = re.search(r"([\w'\u2019])(\.{1,3}|\u2026)\s*$", box), re.match(r"([^\W\d_][\w'\u2019-]*)((?:\s+[\w']+)?)", text)
    if not m or not n or _plain(n[1]) in {x.lower() for x in names}:
        return None
    way = goes_on(box[_begin(box, m.start()):m.end(1)], n[1], n[2])
    return None if way is None else box[:m.end(1)] + way.strip()


def light(text: str) -> str:
    """Behind the signs. The ums are gone already (core/said_aloud.py fillers)."""
    first = text[:1]
    dash = r"(?:-{1,2}|[\u2013\u2014])[,.]?\s+"
    text = re.sub(rf"\b((?:[\w']+ ){{1,3}})([A-Za-z]{{1,8}}){dash}(?=\1\2)", "", text, flags=re.I)      # "I wan- I want"
    text = re.sub(rf"\b([A-Za-z]{{1,8}}){dash}(?=\1)", "", text, flags=re.I)                             # "th- the"
    text = re.sub(r"\b(you know),? \1\b,?", ",you know,", text, flags=re.I)
    text = re.sub(r"\s*,\s*you know\s*,\s*(?=\w)", " ", text, flags=re.I)
    text = re.sub(rf"\b({ONCE})(?:,?\s+\1\b)+", r"\1", text, flags=re.I)

    def twice(m):
        words = m[1].split()
        return m[0] if all(re.fullmatch(NUMBER, w, re.I) or len(w) == 1 for w in words) or len(set(map(str.lower, words))) == 1 else m[1]
    text = re.sub(r"\b([\w']+(?: [\w']+){1,7})(?:[.,\u2026]{0,3}\s+\1\b)+", twice, text, flags=re.I)      # "I want to I want to"
    return text[:1].upper() + text[1:] if first.isupper() else text
