"""The language inside the app: the model that is loaded, the tools of the desk with the user's settings, and cards that are kept."""
from __future__ import annotations

import json
import urllib.request
from pathlib import Path

from .. import cards, closing, today
from ..loops.engine import Stopped
from . import tools

SECONDS = 600                                         # one answer: a long file is written at 30 to 80 words a second


def runaway(text: str) -> bool:
    """It writes the same again and again (12-23: 12,000 tokens, 5 minutes, nothing in them)."""
    end = text[-600:]
    if len(end) < 600:
        return False
    if len(set(end[-300:])) <= 3:
        return True
    for size in range(1, 121):                        # the same piece at least five times in a row, and over 300 characters of it
        piece = end[-size:]
        times = max(5, 300 // size + 1)
        if size * times <= 600 and end.endswith(piece * times) and piece.strip("-=_ *#|\\n"):
            return True
    return False


def asker(port: int, stopped=lambda: False, slot: int | None = None):
    """(question, shape, system, think, tokens) -> answer. Small questions at once, the few that need judgment with a short think. Read as it comes, so Stop and nonsense end it at once."""
    def ask(question: str, shape: dict, system: str = "", think: bool = False, tokens: int = 0) -> dict:
        body = {"messages": [{"role": "system", "content": f"{system}\n{today.say()}"}, {"role": "user", "content": closing.slashes(question)}], "stream": True,
                "max_tokens": tokens or (5000 if think else 2500), "chat_template_kwargs": {"enable_thinking": think}, "response_format": {"type": "json_schema", "json_schema": {"name": "answer", "schema": shape}}}
        if think:
            body["thinking_budget_tokens"] = 900
        if slot is not None:                          # its own place on the server: the worker's saved chat (slot 0) is not pushed out
            body["id_slot"] = slot
        request = urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}, method="POST")
        text, looked = "", 0
        with urllib.request.urlopen(request, timeout=SECONDS) as response:
            for raw in response:                      # leaving the with cuts the connection: the model stops writing
                if stopped():
                    raise Stopped()
                line = raw.decode("utf-8", "replace").strip()
                if not line.startswith("data:") or line == "data: [DONE]":
                    continue
                got = json.loads(line[5:])
                if got.get("error"):
                    raise ValueError(str(got["error"]))
                text += ((got.get("choices") or [{}])[0].get("delta") or {}).get("content") or ""
                if len(text) - looked > 200:
                    looked = len(text)
                    if runaway(text):
                        raise ValueError(f"it wrote the same again and again: ...{text[-60:]!r}")
        try:
            return json.loads(text)
        except ValueError as exc:
            raise ValueError(f"{exc}; it ends with: {text[-80:]!r}") from None
    return ask


def box(base: Path, desk, *, stopped=lambda: False, say=lambda text: None, project_id=None, kept: dict | None = None, **more) -> tools.Box:
    """The desk is the app's runner: its gate, its undo, its automatic fixes. kept: a place for learned cards instead of the memory (tests)."""
    def load(name: str) -> dict | None:
        if kept is not None:
            return kept.get(name)
        return next((r["card"]["program"] for r in cards.find(name, project_id) if r["kind"] == "program" and isinstance(r["card"].get("program"), dict)), None)

    def keep(name: str, card: dict) -> None:
        if kept is not None:
            kept[name] = card
        else:
            cards.save(name, "program", {"program": card}, "how this program is called", "read from its own help", "the app", project_id, "trial" if card.get("trial") else "kept")

    def after(name: str, args: dict, ok: bool, text: str) -> None:
        if kept is None:
            cards.note_call(name, args, ok, text, project_id, desk.access.chat_id, desk.opt)
    return tools.Box(desk.execute, desk.gate, desk=desk, load=load, keep=keep, after=after, stopped=stopped, say=say, **more)
