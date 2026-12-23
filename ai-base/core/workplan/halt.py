"""STOP is the app's own command (user 12-22 20:11), not something the model plans. What runs for this chat is ended, no further step starts, and the user is told what was done and what was not.
The job stays where it is: "continue" goes on, "undo that" puts the files back."""
from __future__ import annotations

import re

from .. import shell
from . import before, store

_STOP = re.compile(r"^\W*(?:(?:please|ok(?:ay)?|no|wait|hey|just)\W+)*(?:stop|halt|abort|cancel|quit|that'?s enough|enough)(?:\W+(?:it|that|this|everything|all|now|please|right|the job|working|here|doing that))*\W*$", re.I)


def asked(message: str) -> bool:
    """The whole message is a stop. "stop checking the price" and "stop the tv from asking" are wishes of their own."""
    return bool(_STOP.match(str(message or "")))


def programs(goal) -> tuple[list[str], list[str], list[str]]:
    """(ended, would not end, left alone because another job started them)."""
    mine = {str(c["what"]).strip() for c in store.job_calls(goal)} if goal is not None else set()
    ended, stuck, others = [], [], []
    for number, job in list(shell._jobs.items()):
        if not shell._alive(job):
            continue
        name = str(job["command"]).strip()
        if not any(name.startswith(m[:80]) or m.startswith(name[:80]) for m in mine if m):
            others.append(name[:80])
            continue
        try:
            shell.program("stop", number)
            ended.append(name[:80])
        except Exception:
            stuck.append(name[:80])
    return ended, stuck, others


def now(chat: str, reviewing: bool) -> str:
    goal = store.unfinished(chat)
    ended, stuck, others = programs(goal)
    if goal is None and not ended and not stuck:
        said = "Stopped. The plan is dropped, nothing was started." if reviewing else "Nothing of this chat is running."
    else:
        steps = store.steps(goal) if goal is not None else []
        done, left = [s["title"][:110] for s in steps if s["done"]], [s["title"][:110] for s in steps if not s["done"]]
        files = [p for p, how in before.state(goal).items() if how != "same"] if goal is not None else []
        said = "\n".join(["Stopped. No further step runs.", *([f"**Done:** {'; '.join(done)}"] if done else []), *([f"**Not done:** {'; '.join(left)}"] if left else []), *([f"**Files changed so far:** {', '.join(files[:12])}"] if files else []),
                          *([f"**Programs ended:** {'; '.join(ended)}"] if ended else []), *([f"**These would not end, close them yourself:** {'; '.join(stuck)}"] if stuck else []),
                          "Say **continue** to go on" + (", or **undo that** to put the files back." if files else ".")])
    return said + (f"\nStill running, started by something else: {'; '.join(others)}." if others else "")
