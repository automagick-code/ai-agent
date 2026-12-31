"""Anything slow runs on the side, so the screen always shows what is happening.

While it runs, a status goes to the screen every second. That also lets the server notice Stop.
Work that takes very long writes where it is stuck to logs/stuck.txt."""
from __future__ import annotations

import contextvars
import logging
import queue
import socket
import sys
import threading
import time
import traceback
import urllib.request
from pathlib import Path

log = logging.getLogger("live")
TICK = 1.0
STUCK_AFTER = 180
STUCK_FILE = Path(__file__).resolve().parents[1] / "logs" / "stuck.txt"


def status(text: str, seconds: float = 0) -> dict:
    return {"type": "status", "text": text, "seconds": int(seconds)}


def _note_stuck(label: str, thread: threading.Thread) -> None:
    frame = sys._current_frames().get(thread.ident)
    if frame is None:
        return
    try:
        STUCK_FILE.parent.mkdir(exist_ok=True)
        with STUCK_FILE.open("a", encoding="utf-8") as out:
            out.write(f"{time.ctime()} still busy after {STUCK_AFTER}s: {label}\n")
            out.write("".join(traceback.format_stack(frame)) + "\n")
    except OSError:
        pass


def stopped() -> bool:
    """Asked by long work inside call(): the user pressed Stop, nobody waits for the result any more."""
    return bool(getattr(threading.current_thread(), "gone", False))


def say(text: str) -> None:
    """Long work inside call() says what it is doing now; shown in place of the label."""
    threading.current_thread().doing = text


def call(label: str, fn, *args):
    """Generator: yields status while fn(*args) runs, returns what fn returned."""
    done, box = threading.Event(), {}

    def work() -> None:
        try:
            box["value"] = fn(*args)
        except BaseException as exc:          # handed to the caller below
            box["error"] = exc
        finally:
            done.set()

    thread = threading.Thread(target=contextvars.copy_context().run, args=(work,), daemon=True)      # who asks (core/asker.py) goes along
    started, noted = time.monotonic(), False
    thread.start()
    while not done.wait(TICK):
        spent = time.monotonic() - started
        if spent >= STUCK_AFTER and not noted:
            noted = True
            _note_stuck(label, thread)
        try:
            yield status(getattr(thread, "doing", "") or label, spent)
        except GeneratorExit:
            thread.gone = True
            raise
    if time.monotonic() - started > 10:
        log.info("%s took %.0f seconds", label, time.monotonic() - started)
    if "error" in box:
        raise box["error"]
    return box.get("value")


def lines(request: urllib.request.Request, timeout: float = 900):
    """The reply's lines as they arrive, and None for each silent second.

    Closing this generator (Stop) cuts the connection, so the model stops writing."""
    found: queue.Queue = queue.Queue()
    stop, box, end = threading.Event(), {}, object()

    def read() -> None:
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                box["response"] = response
                for raw in response:
                    if stop.is_set():
                        break
                    found.put(raw)
        except BaseException as exc:
            found.put(exc)
        finally:
            found.put(end)

    threading.Thread(target=read, daemon=True).start()
    finished = False
    try:
        while True:
            try:
                item = found.get(timeout=TICK)
            except queue.Empty:
                yield None
                continue
            if item is end:
                finished = True
                return
            if isinstance(item, BaseException):
                raise item
            yield item
    finally:
        stop.set()
        if not finished and "response" in box:
            try:
                box["response"].fp.raw._sock.shutdown(socket.SHUT_RDWR)
            except (OSError, AttributeError):
                pass
