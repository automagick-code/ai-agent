"""Talking back and forth (static/js/talk.js): what the model is told when he speaks and hears the answer, and whether a piece the microphone heard is only the app's own voice."""
from __future__ import annotations

import re

SPOKEN = ("He is talking with you: he said this aloud and your answer is read aloud to him. Begin with what he wants to know, in one to three short sentences as one speaks, without lists, signs, code or paths. "
          "Is there more to see (a list, code, numbers, links): put it below a line that holds only ---, that part he reads on the screen. Is something unclear, ask one short question. The work itself you do as thoroughly as always.")
_on: set[str] = set()


def heard(chat: str, on: bool) -> None:
    (_on.add if on else _on.discard)(str(chat))


def under(chat: str) -> str:
    return " " + SPOKEN if str(chat) in _on else ""


def _words(text: str) -> list[str]:
    return re.findall(r"[^\W_]+", str(text).lower())


def echo(raw: str, spoken: str) -> bool:
    """While it reads aloud the microphone hears that too. raw is it, when most of its words stand in what was just read. One or two words count as echo: only orders like "stop" are taken then."""
    mine, its = _words(raw), set(_words(spoken))
    return len(mine) < 3 or sum(w in its for w in mine) >= .5 * len(mine)
