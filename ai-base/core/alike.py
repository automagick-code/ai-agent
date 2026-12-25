"""Do two saved texts say the same? Used before a rule is added to a tool's card.

same()  one of them adds nothing: all its words are in the other, in the same order, and so is every number, path,
        name and "not".
close() about the same thing, but maybe newer, or really different: somebody has to decide."""
from __future__ import annotations

import re

_SMALL = {"a", "an", "the", "and", "or", "of", "to", "in", "on", "at", "is", "are", "was", "were", "be", "been", "it", "its",
          "this", "that", "these", "those", "for", "with", "as", "by", "from", "i", "you", "me", "my", "your", "so", "if",
          "then", "than", "but", "do", "does", "did", "has", "have", "had", "will", "would", "can", "could", "should",
          "rather", "really", "actually", "just", "only", "also", "any", "global", "project", "goal", "keep", "always", "fact",
          "lesson", "note", "user", "agent"}
_NOT = {"not", "no", "never", "cannot", "dont", "doesnt", "isnt", "wont", "without", "cant", "didnt", "wasnt", "arent", "shouldnt"}
_LABEL = re.compile(r"\((?:[^()]*\bkeep\s*=\s*\w+[^()]*)\)|\b20\d\d-\d\d-\d\d\b|\bsession \d+\b", re.I)


_COMMON = {"that", "this", "with", "then", "from", "have", "make", "file", "files", "task", "tasks", "your", "what",
           "create", "please", "users", "into", "will", "when"}


def words(text: str) -> set[str]:
    """The longer words of a text, for a quick search."""
    return {w for w in re.findall(r"[a-z0-9_]{4,}", str(text).lower())} - _COMMON


def _stem(word: str) -> str:
    for end in ("ing", "ies", "ed", "es", "s"):
        if word.endswith(end) and len(word) - len(end) >= 4:
            return word[:-len(end)]
    return word


def parts(text: str) -> tuple[frozenset, frozenset, tuple]:
    """(the words that carry meaning, the exact things: numbers, paths, code names, "not", the words in order)."""
    text = _LABEL.sub(" ", str(text)).replace("’", "'").replace("n't", "nt")
    raw = re.findall(r"[^\s`'\"(),;:!?\[\]{}<>|=—–]+", text)
    exact, words = set(), []
    for token in raw:
        token = token.strip(".*#-").replace("\\", "/")
        low = token.lower()
        if not low:
            continue
        if low in _NOT:
            exact.add("not")
        elif re.search(r"[\d_/]|\w\.\w", low) or re.search(r"[a-z][A-Z]", token):
            exact.add(low.rstrip("/"))
            words.append(low)
        else:
            words += [_stem(w) for w in re.findall(r"[^\W_]{2,}", low) if w not in _SMALL]
    return frozenset(words), frozenset(exact), tuple(words)


def overlap(a: frozenset, b: frozenset) -> float:
    return len(a & b) / (len(a | b) or 1)


def covers(old: tuple, new: tuple) -> bool:
    """Does new say nothing that old does not say already?"""
    if not new[0] or not new[0] <= old[0] or not new[1] <= old[1] or ("not" in new[1]) != ("not" in old[1]):
        return False
    if new[0] != old[0] and (len(new[0]) < 5 or overlap(old[0], new[0]) < 0.6):
        return False
    rest = iter(old[2])
    return all(any(x == w for x in rest) for w in new[2])


def same(a: tuple, b: tuple) -> bool:
    return covers(a, b) or covers(b, a)


def close(a: tuple, b: tuple) -> float:
    """0 = not about the same thing, else how close (0..1)."""
    short = min(len(a[0]), len(b[0]))
    if short < 3:
        return 0.0
    inside, both = len(a[0] & b[0]) / short, overlap(a[0], b[0])
    return max(both, inside * 0.8) if both >= 0.42 or (inside >= 0.6 and len(a[0] & b[0]) >= 5) else 0.0
