"""WORDS THE LISTENER WAS NOT SURE OF (his words, 12-28 21:49: "I don't always notice when that happens, which could be dangerous when I'm dictating to a model on what to do"). whisper-server says for every piece of a word how likely it was. The unsure ones are marked in the message box (static/js/doubts.js), and the model is told which they are, so that it asks before a step that can not be undone rests on one.
Only words that carry something: an unsure "the" would only be noise. How low is unsure was measured, see docs/2-APP.md."""
from __future__ import annotations

import difflib
import json
import re

from .tidy_check import NOT

LOW, RISKY = .5, .65                                  # less sure than this; for "not", "delete", "send" and numbers a bit sooner
DANGER = set("delete remove erase clear wipe buy order pay purchase send mail email post publish upload install uninstall overwrite format reset kill deploy push".split())
MOST = 12                                             # so many in one message; with more the sound was bad as a whole, then the least sure count
SMALL = set("a an the and or but so to of in on at by for from as is are was were be been it its that this these those there here i you he she we they me him her us them my your his our their do does did have has had if then than with just like well okay ok oh yeah um uh i'm it's that's what which who how when where will would could should "
            "can get got go going want need know think".split())


class Heard(str):
    """What was heard; words = [(word, how sure 0 to 1)], empty when the listener did not say it."""
    words: list = []

    def __new__(cls, text: str, words=()):
        out = super().__new__(cls, text)
        out.words = list(words)
        return out


def read(answer: str) -> Heard:
    """The answer of whisper-server: verbose_json when it knows that, else plain text. An older or newer one may leave the numbers out or name them otherwise: then there are no doubts, only text."""
    try:
        got = json.loads(answer)
        if not isinstance(got, dict) or not isinstance(got.get("text"), str):
            return Heard(answer)
    except ValueError:
        return Heard(answer)
    words: list[list] = []
    try:
        for part in (w for s in got.get("segments") or [] for w in s.get("words") or []):
            piece, sure = str(part.get("word") or ""), part.get("probability")
            if not isinstance(sure, (int, float)) or piece.startswith("[_"):
                continue
            if piece[:1].isspace() or not words:
                words.append([piece.strip(), float(sure)])
            else:                                     # the rest of a word, or the sign behind it: how sure it is of a comma does not count
                words[-1] = [words[-1][0] + piece, min(words[-1][1], float(sure)) if re.search(r"\w", piece) else words[-1][1]]
    except (AttributeError, TypeError):
        words = []
    return Heard(got["text"], [(w, round(p, 3)) for w, p in words if re.search(r"\w", w)])


def bare(word: str) -> str:
    return re.sub(r"^\W+|\W+$", "", word.replace("\u2019", "'")).lower()


def risky(word: str) -> bool:
    w = bare(word)
    return w in NOT or w in DANGER or w.endswith("n't") or bool(re.search(r"\d", w))


def unsure(word: str, sure: float) -> bool:
    w = bare(word)
    if risky(w):
        return sure < RISKY
    return sure < LOW and w not in SMALL and len(w) > 1


def find(words: list, box: str, begin: int = 0) -> list[dict]:
    """words: as heard, in order. box: the message box, the new text from letter begin on. -> [{word, before, after, sure}] as they stand there now; what the clean-up took away needs no mark."""
    there = re.findall(r"\S+", box)
    first = len(re.findall(r"\S+", box[:begin]))
    a, b = [bare(w) for w, _p in words], [bare(w) for w in there[first:]]
    out = []
    for m in difflib.SequenceMatcher(None, a, b, False).get_matching_blocks():
        for k in range(m.size):
            word, sure = words[m.a + k]
            if unsure(word, sure):
                n = first + m.b + k
                out.append({"word": re.sub(r"^\W+|\W+$", "", there[n]), "before": bare(there[n - 1]) if n else "", "after": bare(there[n + 1]) if n + 1 < len(there) else "", "sure": sure})
    return sorted(sorted(out, key=lambda d: d["sure"])[:MOST], key=out.index)


def near(word: str, names: list[str]) -> list[str]:
    """Names of his that sound or look like it: "or knit" -> "Ornith"."""
    flat = lambda t: re.sub(r"(.)\1+", r"\1", re.sub(r"[^a-z]", "", t.lower()).replace("ph", "f").replace("ck", "k").replace("th", "t"))      # noqa: E731
    return [n for n in names if n.lower() != word.lower() and difflib.SequenceMatcher(None, flat(word), flat(n)).ratio() >= .6][:3]


def instead(old: list[str], new: list[str], word: str) -> list[str]:
    """Two listenings of the same sound: what stands in the second where the first has this word."""
    a, b, out = [bare(w) for w in old], [bare(w) for w in new], []
    for kind, i, j, k, n in difflib.SequenceMatcher(None, a, b, False).get_opcodes():
        if kind == "replace" and bare(word) in a[i:j] and n - k <= 3 and (j - i == 1 or j - i == n - k):
            out.append(" ".join(new[k:n]).strip(" .,;:!?") if j - i == 1 else new[k + a[i:j].index(bare(word))].strip(" .,;:!?"))
    return [x for x in out if x]
