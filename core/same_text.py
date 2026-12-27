"""Is this the text the worker means? Compared by plain code: blanks, indentation, the kind of quotes and line ends may differ, words and signs may not.
Used by core/change_where.py. What does not match is never bent until it fits."""
from __future__ import annotations

import io
import re
import tokenize
from pathlib import Path

from .code import index

TOKEN = re.compile(r"\w+|[^\w\s]|\s+")
OPENS = tuple(":{([")
# strings and comments, near enough for every language that is not Python
STRING = r"\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*'"
SLASH = re.compile(rf"//[^\n]*|/\*.*?\*/|`(?:\\.|[^`\\])*`|{STRING}", re.S)
HASH = re.compile(rf"#[^\n]*|{STRING}", re.S)
HASHED = {".rb", ".ps1", ".sh", *index.PY}
NO_CODE = {".html", ".bat", ".vbs", ".lua"}           # their comments look different: every place is shown before it is changed


def rows(text: str) -> list[str]:
    """Its lines without empty ones at the edges."""
    lines = str(text).replace("\r\n", "\n").split("\n")
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    return lines


def indent(line: str) -> str:
    return line[:len(line) - len(line.lstrip())]


def pattern(text: str) -> re.Pattern:
    """Finds this text whole: never as a part of a longer word."""
    lines = []
    for line in rows(text):
        out, before, gap = [], "", False
        for t in TOKEN.findall(line.strip()):
            if t.isspace():
                gap = True
                continue
            if before:
                out.append(r"[ \t]+" if gap and before[-1].isalnum() and t[0].isalnum() else r"[ \t]*")
            out.append("[\"']" if t in "\"'" else re.escape(t))
            before, gap = t, False
        if out:
            lines.append("".join(out))
    if not lines:
        raise ValueError("There is no text to look for.")
    whole = r"[ \t]*\r?\n(?:[ \t]*\r?\n)*[ \t]*".join(lines)
    text = text.strip()
    return re.compile((r"(?<![\w$])" if re.match(r"[\w$]", text) else "") + whole + (r"(?![\w$])" if re.search(r"[\w$]$", text) else ""))


def _moved(line: str, have: str, want: str) -> str:
    """A line written for the indentation want, as it stands where have is the indentation."""
    if not line.strip():
        return ""
    own = indent(line)
    if own.startswith(want):
        return have + line[len(want):]
    return have[:max(0, len(have) - (len(want) - len(own)))] + line.lstrip()


def _ending(text: str, at: int) -> str:
    """The line end that is used here."""
    n = text.find("\n", at)
    n = n if n >= 0 else text.rfind("\n")
    return "\r\n" if n > 0 and text[n - 1] == "\r" else "\n"


def fit(text: str, start: int, end: int, old: str | None, new: str) -> tuple[int, int, str] | None:
    """(from, to, what comes there) for a place that was found: new in the file's own indentation and line ends. old None: the whole lines are replaced, whatever stood in them.
    None = the lines are the same, but they stand differently deep to each other: in Python that is another program."""
    head = text.rfind("\n", 0, start) + 1
    lead = text[head:start]
    alone = not lead.strip()                          # nothing stands before it in its line
    here = lead if alone else indent(text[head:])
    if old is None:
        here = indent(text[head:])
    was, put = rows(old) if old is not None else [], rows(new)
    if not put:
        tail = re.compile(r"[ \t]*(?:\r?\n|$)").match(text, end)
        return (head, tail.end(), "") if alone and tail else (start, end, "")
    base = indent(was[0]) if was else indent(put[0])
    rest = [indent(x) for x in was[1:] if x.strip()]
    if rest:
        stands = [indent(x) for x in text[start:end].replace("\r\n", "\n").split("\n")[1:] if x.strip()]
        moves = {len(a) - len(b) for a, b in zip(stands, rest)}
        if len(moves) > 1 or any(not (a.endswith(b) or b.endswith(a)) for a, b in zip(stands, rest)):
            return None
        if alone and base and len(here) - len(base) not in moves:
            return None
        have, want = stands[0], rest[0]
        if len(have) < len(want):                     # only how far it moves counts
            have, want = "", want[len(have):]
        else:
            have, want = have[:len(have) - len(want)], ""
    else:
        have, want = here, base
        below = next((len(indent(x)) for x in put[1:] if x.strip()), 0)
        if base != here and below > (len(here) if put[0].rstrip().endswith(OPENS) else len(indent(put[0]))):
            have, want = "", ""                       # only its first line was written without the indentation of the file
    first = _moved(put[0], here, base) if alone or old is None else put[0].lstrip()
    out = _ending(text, start).join([first, *(_moved(x, have, want) for x in put[1:])])
    return (head if alone or old is None else start), end, out


def is_code(path: Path) -> bool:
    return path.suffix.lower() in index.CODE - NO_CODE


def no_code(path: Path, text: str) -> list[tuple[int, int]]:
    """Where strings and comments stand. A file that is no program is one long text."""
    if not is_code(path):
        return [(0, len(text))]
    kind = path.suffix.lower()
    if kind in index.PY:
        try:
            starts, out = [0], []
            for line in text.split("\n"):
                starts.append(starts[-1] + len(line) + 1)
            words = {tokenize.STRING, tokenize.COMMENT, getattr(tokenize, "FSTRING_MIDDLE", tokenize.STRING)}
            for t in tokenize.generate_tokens(io.StringIO(text, newline="").readline):
                if t.type in words:                   # what stands in the braces of an f-string is code
                    out.append((starts[t.start[0] - 1] + t.start[1], starts[t.end[0] - 1] + t.end[1]))
            return out
        except (tokenize.TokenError, SyntaxError, IndexError):
            pass                                      # a broken file: near enough will do
    return [m.span() for m in (HASH if kind in HASHED else SLASH).finditer(text)]
