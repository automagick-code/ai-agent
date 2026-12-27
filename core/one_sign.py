"""One sign wrong and the whole program is dead: a quote left out, two closing brackets the wrong way round. When the file does not run because of ONE line, and exactly ONE small change of a sign there makes it valid, the app puts it in and says so.
Seen in the test "logs" (12-27): print(f"visits: {visits.how_many(entries)}") came out of the model without its last quote every time, also in a script it wrote to get around that; the last ten things of the job were never done, and 10 done ones did not run.
Two ways to mend it, or anything else wrong: nothing is touched and the model hears the error as always. Only Python, the only language the app can read itself."""
from __future__ import annotations

import re
import time
import warnings
from pathlib import Path

CLOSE = ")]}"
SAID = re.compile(r"unterminated|unmatched|does not match")      # "was never closed" is often a file that is written in parts: not ours
SECONDS = 1.5


def _error(text: str):
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            compile(text, "x.py", "exec", dont_inherit=True)
    except SyntaxError as exc:
        return exc
    except (ValueError, RecursionError, MemoryError):
        return ValueError
    return None


def _ways(line: str):
    """First two closing brackets that change places, then one sign more."""
    yield {line[:i] + line[i + 1] + line[i] + line[i + 2:] for i in range(len(line) - 1) if line[i] in CLOSE and line[i + 1] in CLOSE and line[i] != line[i + 1]}
    spots = [i for i in range(1, len(line) + 1) if not line[i - 1].isalnum() and not line[i - 1].isspace() or i < len(line) and line[i] in CLOSE + "\"'"]
    yield {line[:i] + sign + line[i:] for i in spots for sign in "\"'" + CLOSE if sign in CLOSE or sign not in (line[i - 1:i], line[i:i + 1])}      # 'it's' is no 'it''s'


def mend(path: Path, text: str) -> tuple[str, str]:
    """(the text, what was put right), or (text, "")."""
    if path.suffix.lower() not in (".py", ".pyw") or len(text) > 300_000:
        return text, ""
    exc = _error(text)
    if not isinstance(exc, SyntaxError) or not SAID.search(str(exc.msg)) or "triple-quoted" in exc.msg:
        return text, ""
    lines, end = text.splitlines(keepends=True), time.monotonic() + SECONDS
    at = (exc.lineno or 0) - 1
    if not 0 <= at < len(lines) or len(lines[at]) > 300:
        return text, ""
    line = lines[at].rstrip("\r\n")
    for ways in _ways(line):
        good = []
        for new in sorted(ways):
            if time.monotonic() > end:
                return text, ""
            if _error("".join([*lines[:at], new + lines[at][len(line):], *lines[at + 1:]])) is None:
                good.append(new)
        if len(good) == 1:
            return ("".join([*lines[:at], good[0] + lines[at][len(line):], *lines[at + 1:]]),
                    f"\nOne sign was wrong in line {at + 1}, the app put it right. It now reads:\n{at + 1}| {good[0]}\nNot what you meant? Then change it.")
        if good:
            return text, ""
    return text, ""
