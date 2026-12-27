"""LONG WORK WITH VIDEOS: one at a time, in a thread of its own, with progress and Stop. It gives way: while a chat works, or has just worked, the model is his; measuring and listening go on, for they run on the processor.
A tool call may wait for its own job (watched): then the chat's model is idle anyway, and the job may use it."""
from __future__ import annotations

import threading
import time

from core import awake, hands, turns

from . import ffmpeg

REST = 20                                             # seconds after the last chat before the job takes the model
_lock = threading.Lock()
untouched = lambda: 1e9                               # noqa: E731  seconds since mouse or keyboard; set by web/api_video.py
now: "Job | None" = None                              # the one that works, or the last one


class Job:
    def __init__(self, name: str, chat: str = "", away: bool = False) -> None:
        self.name, self.chat, self.away = name, chat, away
        self.text, self.part, self.said, self.error = "Starting", None, "", ""
        self.running, self.stop_, self.watched, self.begun, self.ended = True, False, 0, time.time(), 0.0
        self.port = lambda: hands.port_of[0]
        self.files: list[str] = []                    # what it made
        self._front, self._from, self._size = "", 0.0, 1.0

    def stopped(self) -> bool:
        return self.stop_

    def tell(self, text: str, part: float | None = None) -> None:
        self.text, self.part = self._front + text, self._from + self._size * (part or 0) if self._front else part

    def inside(self, n: int = 0, of: int = 0, what: str = "Video") -> None:
        """What is told from now on belongs to number n of so many. Without numbers: to the whole again."""
        self._front, self._from, self._size = (f"{what} {n + 1:,} of {of:,}. ", n / of, 1 / of) if of else ("", 0.0, 1.0)

    def look(self) -> None:
        if self.stop_:
            raise ffmpeg.Stopped("Stopped.")

    def _others(self) -> bool:
        line = turns.line()                           # the first one works; the ones behind it wait for it, not for the job
        return bool(line) and not (self.watched and line[0] == self.chat)

    def turn(self, model: bool = True) -> None:
        """Comes back when it may go on. model: it wants the model now."""
        last, before = 0.0, self.text
        while True:
            self.look()
            if self._others():
                last, why = time.monotonic(), "Waiting: the model works in a chat"
                if not model:
                    why = ""
            elif model and last and time.monotonic() - last < REST:
                why = "Waiting: a chat has just worked"
            elif self.away and not self.watched and untouched() < 600:
                why = "Waiting until you are away (nobody at mouse and keyboard for 10 minutes)"
            else:
                why = ""
            if not why:
                self.text = before
                return
            self.text = why
            time.sleep(.5)

    def view(self) -> dict:
        return {"name": self.name, "running": self.running, "text": self.text, "part": self.part, "said": self.said, "error": self.error, "files": self.files, "minutes": round(((self.ended or time.time()) - self.begun) / 60, 1)}


def busy() -> bool:
    return bool(now and now.running)


def start(name: str, work, chat: str = "", away: bool = False, port=None) -> Job:
    """work(job) -> the text that says what came out."""
    global now
    with _lock:
        if busy():
            raise ValueError(f"Something is running already: {now.name} ({now.text}). Wait for it (op wait) or stop it (op stop). Only one at a time.")
        now = job = Job(name, chat, away)
        job.port = port or job.port

    def run():
        awake.begin()
        try:
            job.said = work(job) or "Done."
        except ffmpeg.Stopped:
            job.error = "Stopped. What was done is kept; started again it goes on from there."
        except Exception as exc:                      # shown to him and to the model
            job.error = str(exc) or type(exc).__name__
        finally:
            job.ended, job.running = time.time(), False
            awake.end()
    threading.Thread(target=run, daemon=True, name="video").start()
    return job


def wait(job: Job, seconds: float) -> str:
    """For a tool call: the result, or how far it is."""
    end, job.watched = time.monotonic() + seconds, job.watched + 1
    try:
        while job.running and time.monotonic() < end:
            time.sleep(.1)
    finally:
        job.watched -= 1
    if job.running:
        return f"STILL RUNNING: {job.name}. {job.text}{f' ({job.part:.0%})' if job.part else ''}. It goes on by itself. Call op wait to wait for more, op stop to end it, or tell the user that it runs and how far it is: he sees it on the page Videos."
    if job.error:
        raise ValueError(job.error)
    return job.said


def stop() -> str:
    if not busy():
        return "Nothing is running."
    now.stop_ = True
    return f"Stopping: {now.name}. What is done already is kept."
