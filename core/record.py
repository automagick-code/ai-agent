"""THE RECORD: what the worker did, one line for each call, written down by the app from the call itself. No model is asked. Also the small things everybody needs who reads or measures a chat."""
from __future__ import annotations

import json
import re

from . import pictures

NOTE = "[app note, not from the user]"


def cut(text, most: int) -> str:
    text = str(text).strip()
    return text if len(text) <= most else f"{text[:most * 2 // 3]} [...] {text[-most // 3:]}"


def size(messages: list) -> int:
    """In tokens, roughly, with the pictures the messages name."""
    return pictures.estimate(messages)


def letters(messages: list) -> int:
    """The same without pictures: what gets less when a text is cut."""
    return len(json.dumps(messages, ensure_ascii=False)) // 3


def number(x) -> int:
    try:
        return int(x)
    except (TypeError, ValueError, OverflowError):
        return 0


def by_him(m: dict) -> bool:
    """Did the user write this message? The app speaks in his place too: [check], [app note."""
    return m.get("role") == "user" and bool(m.get("content")) and not str(m.get("content")).lstrip().startswith(("[app note", "[check]"))


NAMED = re.compile(r"(?m)^\s*(\d+)\| ?((?:class|def|async def|function|const|let|export)\b[^:{=\n]{0,70}|[A-Z_]{3,}\s*=.{0,60}|#+ .{0,60})")


def inside(answer: str, path: str, lines: int, said: str = "") -> str:
    """What the worker gets of a long file it wants "all" of: the names in it. A table or a log has none: its first lines stand there as lines (they came joined into one, and it took 300 lines for one, score 12-27)."""
    if NAMED.search(answer):
        return f"[{path}: {said}It has {lines} lines. The names in it, with line numbers:]\n{outline(answer, 3000)}\n[Say in want what you need of it, or give start_line and end_line. The same call once more gives the whole file.]"
    rows = [r for r in answer.split("\n") if re.match(r"[ \t]*\d+\|", r)][:12]
    return f"[{path}: {said}It has {lines} lines, these are the first {len(rows)}:]\n" + "\n".join(r[:300] for r in rows) + "\n[Say in want what you need of it, or give start_line and end_line. The same call once more gives the whole file.]"


def outline(answer: str, most: int = 900) -> str:
    """What stays of a file that is put away: the names in it with their lines, so nobody has to read it again to know where something is."""
    found = [f"{m[1]} {m[2]}" for m in re.finditer(r"(?m)^\s*(\d+)\| ?((?:class|def|async def|function|const|let|export)\b[^:{=\n]{0,70}|[A-Z_]{3,}\s*=.{0,60}|#+ .{0,60})", answer)]
    if not found:
        found = [x.split("|", 1)[-1].strip() for x in answer.split("\n")[1:5]]
    text = "; ".join(x.strip() for x in found if x.strip())
    return text if len(text) <= most else text[:most] + " ..."


class Record:
    """calls: the number of the newest one. rows: a line for each. kept: number -> its whole answer."""

    def __init__(self) -> None:
        self.calls, self.rows, self.kept = 0, [], {}

    def note(self, call: dict, got: str, root: str = "") -> str:
        """One call goes into the record. The answer is its line."""
        self.calls += 1
        try:
            a = json.loads(call["arguments"] or "{}")
        except (ValueError, TypeError):
            a = {}
        a, got = a if isinstance(a, dict) else {}, str(got)
        here = lambda t: re.sub(re.escape(root) + r"[\\/]?", "", str(t)) if root else str(t)
        name, bad = call["name"], got.startswith("error:")
        self.kept[self.calls] = got
        files = a.get("files") if name == "change_where" else None      # which ones it really changed: the app wrote that in
        if name == "edit_file":
            said = f"changed {here(a.get('path'))}: {cut(a.get('old_text', ''), 300)!r} -> {cut(a.get('new_text', ''), 700)!r}"
        elif files:
            said = f"changed {', '.join(files)}: {cut(a.get('old') or a.get('what', ''), 300)!r} -> {cut(a.get('new', ''), 700)!r}"
        elif name == "change_where":
            said = f"looked for {cut(a.get('what', ''), 200)!r}" + (", nothing was changed" if a.get("new") is not None else "")
        elif name == "write_file":
            said = f"wrote {here(a.get('path'))}: {cut(a.get('content', ''), 700)!r}"
        elif name == "run_command":
            said = f"ran: {cut(here(a.get('command')), 400)}\n    it said: {cut(here(re.sub(r'\[(?:Files in|You ran exactly).*', '', got, flags=re.S)), 700)}"
        else:
            said = f"{'deleted' if name == 'delete' else 'looked at'} {here(a.get('path') or a.get('query') or a.get('url') or a.get('text') or a.get('name') or a.get('call'))}"
        self.rows.append(f"call {self.calls}: {said}{'  -> FAILED' if bad else ''}")
        return self.rows[-1]
