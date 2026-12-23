"""How long a program may take: as long as it does something. Not a clock but its processor time, what it reads and writes, and its output decide.
A 20-minute silent calculation goes on; one that stands still, or waits for an answer nobody gives, is stopped."""
from __future__ import annotations

import time

from .. import procs
from . import signs

QUIET, ASKS, MOST = 300, 12, 12 * 3600                # seconds: standing still; standing still with a question on the screen; at all
LITTLE_CPU, LITTLE_BYTES = 0.02, 2000                 # per look: less than this is nothing


class Patience:
    said = ""

    def __init__(self, quiet: float = QUIET, asks: float = ASKS, most: float = MOST, stopped=lambda: False, say=lambda text: None, look: float = 2.0) -> None:
        self.quiet, self.asks, self.most, self.stopped, self.say, self.look = quiet, asks, most, stopped, say, look
        self.last = self.told = time.monotonic()
        self.next, self.cpu, self.moved, self.size = 0.0, None, 0, 0

    def __call__(self, programs, out, spent: float) -> str:
        if self.stopped():
            self.said = "Stopped by the user."
            return "user"
        if spent < self.next:
            return ""
        self.next = spent + self.look
        now = time.monotonic()
        cpu, moved = procs.work(programs())
        try:
            size = out.stat().st_size
        except OSError:
            size = 0
        if self.cpu is None or cpu < 0 or abs(cpu - self.cpu) > LITTLE_CPU or abs(moved - self.moved) > LITTLE_BYTES or size != self.size:
            self.last = now                           # a program of the family that ended takes its numbers away: that is a change too
        self.cpu, self.moved, self.size = cpu, moved, size
        idle = now - self.last
        if now - self.told > 60:
            self.told = now
            self.say(f"Still running after {int(spent // 60)} min" + (f", quiet for {int(idle)} s" if idle > 30 else ""))
        if idle >= self.asks:
            end = self._end(out)
            if end and signs.QUESTION.search(end):
                self.said = f"Stopped: it asks something and nobody can answer it there: \"{end[-200:]}\""
                return "question"
        if idle >= self.quiet:
            self.said = f"Stopped: it did nothing at all for {int(idle)} seconds (no output, no work, nothing read or written)."
            return "silent"
        if spent > self.most:
            self.said = f"Stopped after {self.most / 3600:g} hours."
            return "silent"
        return ""

    @staticmethod
    def _end(out) -> str:
        """The unfinished last line on its screen."""
        try:
            with open(out, "rb") as f:
                f.seek(max(0, out.stat().st_size - 400))
                text = f.read().decode("utf-8", "replace")
        except OSError:
            return ""
        return "" if text.endswith("\n") else text.rsplit("\n", 1)[-1].strip()
