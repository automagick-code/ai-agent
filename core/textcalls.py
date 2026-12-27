"""Tool calls a model writes as plain text (it forgets the real call): found, kept out of the answer, and named back to the model.
Forms seen: <tool_call>{"name": .., "arguments": {..}}</tool_call>, <function=NAME>..., the same JSON bare or in a ``` block, and
NAME(...) / NAME {...} on a line of its own. Code and JSON that names no tool stays text."""
from __future__ import annotations

import json
import re

_TAG = re.compile(r"<\|?(?:tool_calls?|function_call|toolcall|invoke|function)\b[^>\n]{0,120}\|?>", re.I)
_NAME_KEY = re.compile(r'"(?:name|tool|function|tool_name|action)"\s*:\s*(?:\{\s*"name"\s*:\s*)?"([\w.-]+)"')
_ARGS_KEY = re.compile(r'"(?:arguments|args|parameters|params|input|action_input|tool_input)"\s*:')
_LEAD = re.compile(r"^[ \t]*(?:(?:call|calling|tool|action|assistant|functions?|tools?)[ \t]*[:.]?[ \t]*)?`?([a-z][\w.-]*)[ \t]*([({])", re.I)


def _json_at(text: str, at: int) -> tuple[object, int]:
    try:
        return json.JSONDecoder(strict=False).raw_decode(text, at)
    except ValueError:
        return None, at


def find(text: str, names) -> tuple[list[str], str]:
    """(names of the tools it tried to call, the text without those calls)."""
    text, names = str(text or ""), set(names)
    spans, hits = [], []

    def add(start: int, end: int, name: str) -> None:
        if not any(a <= start < b for a, b, _ in spans):
            spans.append((start, end, name))

    for m in _TAG.finditer(text):
        close = re.search(r"</\|?(?:tool_calls?|function_call|toolcall|invoke|function)\|?>", text[m.end():], re.I)
        end = m.end() + close.end() if close else len(text)
        tail = re.match(r"(?:\s*</\|?(?:tool_calls?|parameter|function)\|?>)+", text[end:], re.I)
        end += tail.end() if tail else 0
        inner = text[m.start():end]
        name = (_NAME_KEY.search(inner) or re.search(r"(?:function|invoke)(?:=|\s+name=[\"']?)([\w.-]+)", inner, re.I)
                or re.search(r">\s*([\w.-]+)\s*[({\n]", inner))
        if name and (name[1] in names or _ARGS_KEY.search(inner) or "=" in m[0]):
            add(m.start(), end, name[1])
    for m in re.finditer(r"[\[{]", text):
        if any(a <= m.start() < b for a, b, _ in spans):
            continue
        data, end = _json_at(text, m.start())
        rows = data if isinstance(data, list) else [data]
        called = []
        for row in rows:
            if isinstance(row, dict):
                f = row.get("function") if isinstance(row.get("function"), dict) else row
                name = next((f[k] for k in ("name", "tool", "function", "tool_name", "action") if isinstance(f.get(k), str)), "")
                if name in names and (any(k in f for k in ("arguments", "args", "parameters", "params", "input", "action_input", "tool_input")) or len(f) == 1):
                    called.append(name)
        if called and len(called) == len(rows):
            add(m.start(), end, called[0])
    pos = 0
    for line in text.splitlines(keepends=True):
        lead = _LEAD.match(line)
        if lead and lead[1].split(".")[-1] in names and not any(a <= pos < b for a, b, _ in spans):
            end = _closed(text, pos + lead.start(2))
            rest = text[end:].split("\n", 1)[0].strip() if end else "x"
            if end and rest in ("", "`", ";", "`."):
                add(pos, end + len(text[end:].split("\n", 1)[0]), lead[1].split(".")[-1])
        pos += len(line)
    spans.sort()
    out, at = [], 0
    for a, b, name in spans:
        hits.append(name)
        out.append(text[at:max(a, at)])
        at = max(at, b)
    out.append(text[at:])
    left = "".join(out)
    if hits:                                          # the empty ``` block a call stood in, and the words that led up to it
        left = re.sub(r"```[ \t]*\w*[ \t]*\n\s*```", "", left)
        left = re.sub(r"\n{3,}", "\n\n", left).strip()
    return hits, left


def _closed(text: str, at: int) -> int:
    """The place behind the bracket that closes the one at *at* (0 = it never closes). Brackets in quotes do not count."""
    pairs, stack, quote, i = {"(": ")", "{": "}", "[": "]"}, [], "", at
    while i < len(text):
        ch = text[i]
        if quote:
            if ch == "\\":
                i += 1
            elif ch == quote:
                quote = ""
        elif ch in "\"'":
            quote = ch
        elif ch in pairs:
            stack.append(pairs[ch])
        elif stack and ch == stack[-1]:
            stack.pop()
            if not stack:
                return i + 1
        i += 1
    return 0


class Screen:
    """Between the model and the page: text goes through at once; a line that may be a written tool call waits until that is clear.
    Once one is seen, the rest of the reply waits too (*rest*)."""
    _START = re.compile(r"^(?:(?:call|calling|tool|action|assistant|functions?|tools?)[ \t]*[:.]?[ \t]*)?`?([a-z][\w.-]*)?$", re.I)
    _WORDS = ("call", "calling", "tool", "action", "assistant", "function", "functions", "tools")

    def __init__(self, names) -> None:
        self.names = {str(n) for n in names}
        self.line, self.held, self.found = "", "", False

    def _may_be(self, line: str) -> bool:
        """Can this start of a line still become a written tool call?"""
        low = line.lstrip()
        if not low:
            return False
        if low[0] == "<":
            return bool(_TAG.match(low)) or bool(re.match(r"<\|?\w{0,14}$", low))
        if low[0] == "`" and low.startswith("``"):
            return "```".startswith(low) or bool(re.match(r"```[ \t]*[a-z_]*[ \t]*$", low, re.I))
        if low[0] in "{[":
            return len(low) == 1 or bool(re.match(r"[\[{]\s*(?:[\[{\"]|$)", low))
        lead = _LEAD.match(low)
        if lead:
            return lead[1].split(".")[-1] in self.names
        start = self._START.match(low)
        word = (start[1] or "").lower().split(".")[-1] if start else ""
        return bool(start) and (not word or any(n.startswith(word) for n in (*self.names, *self._WORDS)))

    def _over(self) -> bool:
        """At the end of a line: is what is held complete, and no call? (Then it may go out.)"""
        text = self.held.strip()
        if find(self.held, self.names)[0]:
            self.found = True
            return False
        if text.startswith("```"):
            return "```" in text[3:]
        if text[:1] in ("{", "["):
            return _closed(text, 0) > 0 or len(text) > 20000
        if text[:1] == "<":
            return False
        at = re.search(r"[({]", text)
        return not at or _closed(text, at.start()) > 0

    def feed(self, piece: str) -> str:
        """What may be shown now."""
        out = []
        for ch in piece:
            if self.found:
                self.held += ch
                continue
            if self.held and "\n" in self.held.lstrip("\n"):      # inside a block that began as a possible call
                self.held += ch
                if ch == "\n" and self._over():
                    out.append(self.held)
                    self.held, self.line = "", ""
                continue
            self.line += ch
            if ch == "\n":
                self.held += ch
                if not self.held.strip() or not self._may_be(self.line.rstrip("\n")) or self._over():
                    out.append(self.held)
                    self.held = ""
                self.line = ""
            elif self._may_be(self.line):
                self.held += ch
            else:
                out.append(self.held + ch)
                self.held = ""
        return "".join(out)

    def rest(self) -> str:
        """The reply is over: what was still held."""
        held, self.held, self.line, self.found = self.held, "", "", False
        return held


def say(called: list[str], offered) -> str:
    """The note to the model."""
    names = list(dict.fromkeys(called))
    open_now = [n for n in names if n in set(offered)]
    text = ("[check] From the app, not the user. You wrote " + ("a tool call" if len(called) == 1 else f"{len(called)} tool calls")
            + f" ({', '.join(names)}) as text in your message. Text does nothing: no tool ran, and the user does not see it. ")
    if open_now:
        return text + f"Call {open_now[0]} now as a real tool call (the way you call every other tool), with no text around it."
    if offered:
        return text + f"{names[0]} is not one of your tools in this step. Your tools now: {', '.join(offered)}. Call one of these as a real tool call."
    return text + "All steps are done and there are no tools now. Write the answer to the user in plain words."
