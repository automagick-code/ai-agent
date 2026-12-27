"""What goes to the model server, as bytes it can read. A half sign (one of the two halves of an emoji alone) is no text: the server refuses the whole chat, and the job ends there (12-26: the planner meant "night3\\odd" and its JSON made half a sign of it)."""
from __future__ import annotations

import json
import re

_HALF = re.compile(r"(?<!\\)((?:\\\\)*)(\\ud[89ab][0-9a-f]{2}\\ud[c-f][0-9a-f]{2})|(?<!\\)((?:\\\\)*)\\ud[89a-f][0-9a-f]{2}")
_PATH = re.compile(r"(?<=[\w)])([\t\b\f])(?=\w)")
_LETTER = {"\t": "t", "\b": "b", "\f": "f"}


def body(value) -> bytes:
    """json.dumps, without half signs."""
    return _HALF.sub(lambda m: m[0] if m[2] else f"{m[3] or ''}\\ufffd", json.dumps(value)).encode()


def mended(value):
    """An answer in JSON whose paths were written with one backslash: \\t in C:\\work\\trials has become a tab. In plans no tab stands inside a word."""
    if isinstance(value, str):
        text = _PATH.sub(lambda m: "\\" + _LETTER[m[1]], value) if re.search(r"[A-Za-z]:[\\\t\b\f]", value) or "\\" in value else value
        return "".join("\ufffd" if 0xD800 <= ord(c) <= 0xDFFF else c for c in text)
    if isinstance(value, list):
        return [mended(v) for v in value]
    if isinstance(value, dict):
        return {k: mended(v) for k, v in value.items()}
    return value
