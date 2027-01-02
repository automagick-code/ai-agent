"""WHO ASKS THE MODEL (his word 12-30 18:02: every line of the API window said "/chat/completions"). Each request of the app says it in a header of its own: for whom (a chat, a timed job, a test ...) and which part of the app. core/reqlog.py writes it down, core/apiproxy.py does not send it on.
A request without it comes from another program."""
from __future__ import annotations

import sys
from contextvars import ContextVar

HEADER = "X-Symphony-Asks"
TEST = "Test"
_who: ContextVar[str] = ContextVar("asks", default="")      # goes along into the threads of core/live.py
# file -> what it is called in the window; the first one on the way that led to the request counts
PARTS = {"core.chat_name": "name for the chat", "core.guard": "security bot", "core.leave_check": "check before sending", "core.lessons": "notes from a job", "core.day_say": "daily summary", "core.diary_model": "diary",
         "core.switcher": "which model", "core.tidy_model": "clean-up of dictating", "core.outside_plan": "planner", "core.planner": "planner", "core.approvals": "why it asks", "core.job_form": "timed job in plain words", "core.pagepics": "picture on a model's page",
         "core.video.sorting": "videos", "core.video.about": "videos", "core.research": "settings of a model", "core.summarize": "summing up", "core.hands": "looks at the screen", "core.speed.measure": "speed test", "core.short.ask": "short test", "web.api_teach": "teach a job"}


def tell(chat: str, trial: bool = False) -> None:
    """For whom the work of this thread is from now on. A test stays a test, whatever chat it plays."""
    from . import activity, reach, timers
    if _who.get() != TEST:
        _who.set(TEST if trial or chat.startswith(activity.TEST) else "Timed job" if chat.startswith(timers.MARK) else "From your phone" if chat.startswith(reach.MARK) else "Chat")


def testing() -> None:
    _who.set(TEST)


def headers() -> dict[str, str]:
    """The headers of a request to the model."""
    frame, part = sys._getframe(1), ""
    while frame and not part:
        part, frame = PARTS.get(frame.f_globals.get("__name__", ""), ""), frame.f_back
    return {"Content-Type": "application/json", HEADER: f"{TEST if part in ('short test', 'speed test') else _who.get()}|{part}"}


def read(value: str | None) -> dict[str, str]:
    """{who, part} for the window."""
    if not value or "|" not in value:
        return {"who": "Another program", "part": ""}
    who, part = value.split("|", 1)
    return {"who": who[:40] or "Symphony", "part": part[:60]}
