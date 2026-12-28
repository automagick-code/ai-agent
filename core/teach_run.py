"""The thread of a lesson (core/teach_lesson.py): takes what Windows tells, and looks a little when nothing comes: which window is in front, what lies under the mouse, how the text box looks now."""
from __future__ import annotations

import logging
import queue
import threading
import time

from .teach_lesson import Lesson, _one

log = logging.getLogger(__name__)
IDLE = 600                                            # seconds without a click or key, then it pauses


class Run(Lesson):
    # ---------- the thread ----------
    def work(self, ready: threading.Event) -> None:
        try:
            self.eyes.open()
            for w in self.eyes.windows():
                self.know(w)
            self.eyes.start(self.todo.put)
        except (ValueError, OSError) as exc:
            self.wrong, self.over = str(exc), True
            self._shut()
            return ready.set()
        ready.set()
        at, since, seeing = None, 0.0, True
        while True:
            try:
                e = self.todo.get(timeout=.1)
            except queue.Empty:
                e = None
            if e and e["do"] == "end":
                break
            try:
                with _one:
                    if self.paused:
                        self.typing = self.rest = self.press = None
                        if seeing:                    # while it pauses Windows tells it nothing at all
                            self.eyes.stop()
                            seeing = False
                        continue
                    if not seeing:
                        self.eyes.start(self.todo.put)
                        seeing = True
                        continue
                    if e:
                        self.last = time.monotonic()
                        self.take(e)
                        continue
                    if time.monotonic() - self.last > IDLE:
                        self.flush()
                        self.paused = True
                        continue
                    self.window(self.eyes.front())
                    self.look()
                here = self.eyes.cursor()
                if here != at:
                    at, since, self.rest = here, time.monotonic(), None
                elif time.monotonic() - since < 8:
                    self.rest = {"xy": here, "at": time.monotonic(), "control": self.eyes.at(*here), "where": self.eyes.under(*here)}
            except (ValueError, OSError) as exc:      # one thing that is not understood does not end the lesson
                log.warning("teach: %s", type(exc).__name__)
                self.paused = self.paused or not seeing      # it could not go on
        with _one:
            if not self.paused:
                self.flush()
        self._shut()

    def _shut(self) -> None:
        for end in (self.eyes.stop, self.eyes.close):
            try:
                end()
            except (ValueError, OSError):
                pass
