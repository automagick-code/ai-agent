"""The model goes round in circles in its own thinking: "let me reconsider ... wait, let me re-read the question ...". The thought is broken off, and it is told what that nearly always means.
Measured 12-26 on 150 test runs: at most 4 such turns of phrase in one thought when all went well, 43 and 50 in the two where he asked for "the one person" and it was all four (up to 11 minutes)."""
from __future__ import annotations

import re

MOST = 10                                             # so many in one thought
TIMES = 3                                             # so often in one reply, then it is left alone
AGAIN = re.compile(r"\b(?:let me|i should|i'll) (?:just )?(?:re-?read|reconsider|re-?think|step back|look at (?:this|it|the \w+) (?:\w+ )?differently|think (?:about this )?(?:again|differently))", re.I)
SAY = ("[app note] The app broke off your thinking: you asked yourself {n} times whether the question means something else. It does not, there is no trick and no hidden meaning. The user talks loosely and can be wrong about his own files: "
       "he may say one where there are several, or something that is not there. What you found out so far is how it is. Can you answer with it? Then do that now: do what he asked for with the true answer (all the names instead of one, or \"none\"), and tell him in one sentence where it is otherwise than he thought. "
       "Is a fact missing? Get that one fact. Is it really open what he wants? Ask him one short question.")


class Watch:
    """One for each reply to him. new() before every turn, feed(text) -> True: break this thought off."""

    def __init__(self) -> None:
        self.cut, self.count, self.tail = 0, 0, ""

    def new(self) -> None:
        self.count, self.tail = 0, ""

    def feed(self, text: str) -> bool:
        self.tail += text
        for m in AGAIN.finditer(self.tail):
            self.count, end = self.count + 1, m.end()
        if AGAIN.search(self.tail):
            self.tail = self.tail[end:]
        self.tail = self.tail[-80:]
        return self.count >= MOST and self.cut < TIMES

    def say(self) -> str:
        self.cut += 1
        return SAY.format(n=self.count)
