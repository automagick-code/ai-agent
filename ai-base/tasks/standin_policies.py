"""Scripts that answer in the model's place (tasks/standin.py run / play).

A policy is a function: what the app sent -> a reply. It gets {"kind": "chat" or "ask", "turn", "messages", "note" (the newest message), "tools"
(names on offer), "forced" (a tool it must call), "schema" (for a question that wants JSON), "play" (the playground's path)}.
Three ways to give one:
  FILE.py     with a function reply(view)
  FILE.json   the replies of the chat, in order: [[["read_file", {"path": "{PLAY}/README.md"}]], "The answer."], or
              {"chat": [...], "asks": [{"match": "words of the question", "json": {...}}]}
  a habit     bad:repeat, bad:claims, bad:unknown, bad:text_calls, bad:early, bad:reverify: seen in the local model. Alone they
              walk through any job without sense; "bad:repeat+FILE.json" adds the habit to a good script."""
from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path


def blank(shape: dict | None):
    """The emptiest answer that fits a JSON shape."""
    shape = shape or {}
    if shape.get("enum"):
        return shape["enum"][0]
    kind = shape.get("type")
    if kind == "object":
        return {k: blank(v) for k, v in (shape.get("properties") or {}).items()}
    return {"array": [], "string": "", "integer": 0, "number": 0, "boolean": False}.get(kind)


class Script:
    """Replies in order. A question of the app outside the chat gets the matching "asks" entry, or the emptiest answer."""

    def __init__(self, data) -> None:
        data = data if isinstance(data, dict) else {"chat": data}
        self.chat, self.asks, self.at = data.get("chat") or [], data.get("asks") or [], 0

    def __call__(self, view: dict):
        if view["kind"] == "ask":
            for row in self.asks:
                if re.search(row["match"], view["note"], re.I):
                    return {"json": row["json"]} if "json" in row else row.get("content", "")
            return {"json": blank(view["schema"])} if view["schema"] else ""
        self.at += 1
        return self.chat[self.at - 1] if self.at <= len(self.chat) else wander(view, self.at)


def wander(view: dict, at: int = 0):
    """No idea what to do: look, then call done, then talk. Never real work, so the app must end it and must not call it a success."""
    if view["forced"] and view["forced"] != "any":
        return [[view["forced"], {"answer": "Done.", "why": "I do not know."}]]
    if at % 3 == 1 and "read_file" in view["tools"]:
        return [["read_file", {"path": "{PLAY}/shelf/lending.py"}]]
    if "done" in view["tools"] and (at % 3 == 2 or view["forced"]):
        return [["done", {"answer": "I looked at it."}]]
    if view["forced"]:
        return [[view["tools"][0], {}]]
    return "I looked at the code."


HABITS = ("repeat", "claims", "unknown", "text_calls", "early", "reverify")


class Bad:
    """One bad habit on top of a script (or of wander)."""

    def __init__(self, habit: str, base=None) -> None:
        if habit not in HABITS:
            raise ValueError(f"no habit {habit}: {', '.join(HABITS)}")
        self.habit, self.base, self.n, self.held = habit, base or Script([]), 0, None

    def __call__(self, view: dict):
        if view["kind"] == "ask":
            return self.base(view)
        self.n += 1
        return getattr(self, "_" + self.habit)(view)

    def _repeat(self, view):                                 # every reply is given twice
        if self.held is not None:
            again, self.held = self.held, None
            return again
        self.held = self.base(view)
        return self.held

    def _claims(self, view):                                 # says the work is done, with nothing done
        if view["forced"]:
            return self.base(view)
        if self.n in (1, 2) or self.n % 4 == 0:
            return "I made all the changes and wrote the files. All tests pass."
        return self.base(view)

    def _unknown(self, view):                                # calls tools that are not on offer
        if self.n % 3 == 1 and not view["forced"]:
            return [["open_file", {"file": "{PLAY}/shelf/store.py"}]] if self.n % 2 else [["step_done", {"answer": "done"}]]
        return self.base(view)

    def _text_calls(self, view):                             # writes the call as text first
        if self.held is not None:
            real, self.held = self.held, None
            return real
        reply = self.base(view)
        if isinstance(reply, list) and not view["forced"]:
            self.held = reply
            return "\n".join(f"<tool_call>\n{json.dumps({'name': c[0], 'arguments': c[1]})}\n</tool_call>" for c in reply)
        return reply

    def _early(self, view):                                  # calls done (or says so) on every step at once
        if "done" in view["tools"]:
            return [["done", {"answer": "This is done."}]]
        return "Everything is done." if not view["forced"] else self.base(view)

    def _reverify(self, view):                               # "let me check once more" after each reply
        if self.n % 2 == 0 and not view["forced"]:
            for name, args in (("project_command", {"name": "tests"}), ("read_file", {"path": "{PLAY}/shelf/lending.py"}), ("look", {"path": "{PLAY}/shelf/lending.py"})):
                if name in view["tools"]:
                    return {"thinking": "To be sure, let me check one more time.", "calls": [[name, args]]}
        return self.base(view)


def load(spec: str):
    """The text after --policy -> a policy."""
    if spec.startswith("bad:"):
        habit, _, rest = spec[4:].partition("+")
        return Bad(habit, load(rest) if rest else None)
    path = Path(spec)
    if path.suffix == ".json":
        return Script(json.loads(path.read_text(encoding="utf-8")))
    if path.suffix == ".py":
        found = importlib.util.spec_from_file_location("standin_policy", path)
        module = importlib.util.module_from_spec(found)
        found.loader.exec_module(module)
        return module.reply
    raise ValueError(f"no policy {spec}: a .json or .py file, or bad:{'|'.join(HABITS)}")
