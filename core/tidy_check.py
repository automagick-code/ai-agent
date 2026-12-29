"""Did the model keep to what he said? It may only leave words out and set signs. Plain code (core/tidy_model.py asks here, web/voice_again.py takes the light text when the answer is no).
The rule: every word of the new text stands in the old one, in the same order; so nothing can be added, changed or turned round. And what was left out must be no number, no name, no path, no "not" and no order."""
from __future__ import annotations

import re

NOT = {"not", "no", "never", "none", "nothing", "nobody", "neither", "nor", "without", "except", "unless", "only", "instead", "stop", "avoid", "cannot"}
ORDERS = set("delete remove erase clear wipe buy order pay purchase send mail email post publish upload share install uninstall download move rename overwrite replace format reset restore cancel close kill stop start run execute open create make write change edit fix add save keep "
             "ask wait check test copy push merge commit deploy call reply answer allow deny accept print".split())
NUMBERS = set("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty thirty forty fifty sixty seventy eighty ninety hundred thousand million first second third half twice".split())
FREE = {"a", "an", "the", "and", "that", "is", "are", "it", "to", "of", "so", "then"}      # the model may set or leave these: they carry nothing alone
LOOSE = {"um", "uh", "you", "know", "i", "mean", "like", "well", "okay", "ok", "yeah", "actually", "basically", "just", "really", "kind", "sort", "guess", "so", "anyway", "right", "please", "now", "also", "maybe", "thing", "stuff"}
_SHORT = [(r"\bcan(?:'|no)t\b", "can not"), (r"\bwon't\b", "will not"), (r"\bshan't\b", "shall not"), (r"n't\b", " not"), (r"'m\b", " am"), (r"'re\b", " are"), (r"'ll\b", " will"), (r"'ve\b", " have"), (r"\b(it|that|there|he|she|what|who|here)'s\b", r"\1 is"), (r"\blet's\b", "let us"), (r"\bgonna\b", "going to"),
          (r"\bwanna\b", "want to"), (r"\bgotta\b", "got to")]
_WORD = re.compile(r"[^\W_]+(?:[._/\\:@-]+[^\W_]+)*(?:'\w+)?")
_ODD = re.compile(r"[\d_/\\@]|\w[.:]\w|[a-z][A-Z]")    # numbers, paths, file names, addresses, names such as iPhone


def words(text: str) -> list[str]:
    text = text.replace("\u2019", "'")
    for find, put in _SHORT:
        text = re.sub(find, put, text, flags=re.I)
    return _WORD.findall(text)


def _names(text: str, names: list[str]) -> set[str]:
    """Words that are a name: his own list, and what has a capital in the middle of a sentence."""
    own = {w.lower() for n in names for w in _WORD.findall(n)}
    return {w.lower() for w in _WORD.findall(text) if w.lower() in own} | {m[1].lower() for m in re.finditer(r"(?<=[\w,;)\"'] )([A-Z][\w'-]*)", text) if not re.fullmatch(r"I(?:'\w+)?", m[1])}


def wrong(old: str, new: str, names: list[str] = ()) -> str:
    """old: the light text, new: what the model made of it. "" = it is the same, only easier to read; else why not."""
    a, b, left, at = words(old), words(new), [], 0
    if not b:
        return "it gave nothing back"
    for w in b:
        low = w.lower()
        n = next((n for n in range(at, len(a)) if a[n].lower() == low), None)
        if n is None:
            if low in FREE:
                continue
            return f"\"{w}\" is new, or stands in another place"
        if low in FREE and n - at > 3:                # an "and" far away is not this one
            continue
        left += a[at:n]
        at = n + 1
    left += a[at:]
    has, named = [w.lower() for w in b], _names(old, names)
    for w in left:
        low = w.lower()
        if low in NOT or _ODD.search(w) or low in NUMBERS:
            return f"\"{w}\" is missing"
        if low in named and low not in has or low in ORDERS and low not in has:
            return f"\"{w}\" is missing"
    lost = [w for w in left if w.lower() not in FREE | LOOSE and w.lower() not in has]
    if len(lost) > max(2, len(a) // 5):
        return f"{len(lost)} words are missing"
    if ("?" in old) != ("?" in new):
        return "a question became something else"
    if old.count('"') != new.count('"') or old.count("\n") > new.count("\n"):
        return "a quote or a new line is missing"
    return ""
