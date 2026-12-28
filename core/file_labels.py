"""What a model file is called when its name says no size ("Model-APEX-Quality.gguf"): the part in which the files of that repository differ ("Quality").
All such files were one entry "unknown", and a download fetched every one of them (12-27). Used for the list from Hugging Face (hf.py) and for the files on this PC (scanner.py), so that both say the same."""
from __future__ import annotations

import re

CUT = re.compile(r"[-_ ]+|\.(?=[A-Za-z])")            # not the dot in "Qwen3.8"


def _words(text: str) -> list[tuple[str, int]]:
    """[(word in small letters, where it begins)]"""
    out, at = [], 0
    for m in [*CUT.finditer(text), None]:
        end = m.start() if m else len(text)
        if end > at:
            out.append((text[at:end].lower(), at))
        at = m.end() if m else at
    return out


def _same(lists: list[list[str]]) -> int:
    n = 0
    for row in zip(*lists):
        if len(set(row)) > 1:
            break
        n += 1
    return n


def rest(stem: str, bases: list[str]) -> str:
    """What stands behind the name of the model; "" = nothing, or the file is called quite differently."""
    words = _words(stem)
    n = max((_same([[w for w, _ in words], [w for w, _ in _words(b)]]) for b in bases), default=0)
    return stem[words[n][1]:] if 0 < n < len(words) else ""


def labels(stems: list[str], bases: list[str]) -> list[str]:
    """One label for each name, "" = nothing to be said about it. bases: the name of the repository and of the files in it that can be read."""
    if len(stems) < 2:
        return [rest(s, bases) for s in stems]
    words = [_words(s) for s in stems]
    least, plain = min(map(len, words)), [[w for w, _ in row] for row in words]
    front = min(_same(plain), least - 1)
    back = min(_same([row[::-1] for row in plain]), least - 1 - front)
    if front < 0:
        return stems
    out = [s[row[front][1]:row[-1 - back][1] + len(row[-1 - back][0])] for s, row in zip(stems, words)]
    return out if len({x.lower() for x in out}) == len(out) else stems


def repo_name(repo: str) -> str:
    return re.sub(r"[-_.]GGUF$", "", repo.rsplit("/", 1)[-1], flags=re.I)
