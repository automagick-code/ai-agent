"""TEACH A JOB (his wish, 12-27: "train an agent how to do a task", not a macro). He does the job once, this turns each thing he does into a sentence, and core/teach_flow.py makes a job flow of them.
Nothing is watched unless a lesson runs, and it pauses by itself after ten minutes without a click or key. What goes into a password box is never kept; when it is not sure what box it is, the text is dropped too and he is asked at the end.
The notes stay on this PC: in memory while it runs, then in config/teach.json until he keeps the flow or throws it away. This app's own window is not watched."""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

from . import teach_words as words
from .teach_lesson import _one
from .teach_run import Run

_now: list = [None]                                   # the lesson that runs


def eyes():
    import os
    if os.name != "nt":
        raise ValueError("Watching works only on Windows.")
    from . import teach_eyes
    return teach_eyes.Eyes()


# ---------- start, pause, end ----------
def running() -> bool:
    return bool(_now[0])


def start(name: str = "") -> None:
    with _one:
        if _now[0]:
            raise ValueError("A lesson runs already.")
        lesson = _now[0] = Run(" ".join(str(name or "").split())[:60], eyes())
    ready = threading.Event()
    lesson.thread = threading.Thread(target=lesson.work, args=(ready,), daemon=True)
    lesson.thread.start()
    ready.wait(8)
    if lesson.over:
        _now[0] = None
        raise ValueError(lesson.wrong)


def pause(on: bool) -> None:
    if lesson := _now[0]:
        with _one:
            if on and not lesson.paused:
                lesson.flush()
            lesson.paused, lesson.last = on, time.monotonic()


def say(text: str) -> bool:
    """His remark, between the steps. False = no lesson runs."""
    text = " ".join(str(text or "").split())[:1000]
    if not (lesson := _now[0]):
        return False
    if text:
        with _one:
            lesson.flush()
            lesson.add("said", text)
    return True


def last() -> dict:
    """For the red sign."""
    if not (lesson := _now[0]):
        return {"running": False}
    with _one:
        return {"running": True, "paused": lesson.paused, "name": lesson.name, "count": len(lesson.steps), "last": words.line(lesson.steps[-1]) if lesson.steps else ""}


def stop(base, keep: bool = True) -> None:
    lesson = _now[0]
    if not lesson:
        return
    lesson.todo.put({"do": "end"})
    lesson.thread.join(10)
    _now[0] = None
    if keep and lesson.steps:
        put(base, {"name": lesson.name, "lines": [{"text": words.line(s) if s["kind"] != "said" else s["text"], "said": s["kind"] == "said", "ask": bool(s.get("ask")), "field": s.get("field", "")} for s in lesson.steps], "questions": [], "state": "lines"})


# ---------- the notes ----------
def _file(base) -> Path:
    return Path(base) / "config" / "teach.json"


def get(base) -> dict | None:
    try:
        d = json.loads(_file(base).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) and d.get("lines") else None
    except (OSError, ValueError):
        return None


def put(base, draft: dict) -> None:
    file = _file(base)
    file.parent.mkdir(parents=True, exist_ok=True)
    temp = file.with_suffix(".tmp")
    temp.write_text(json.dumps(draft, ensure_ascii=False, indent=1), encoding="utf-8")
    temp.replace(file)


def drop(base) -> None:
    _file(base).unlink(missing_ok=True)
