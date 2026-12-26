"""WHERE HIS OWN THINGS ARE KEPT (his word, 12-25 19:21 and 19:23): nothing of his real chats and jobs stays in the agent's own folder.
- AgentChats (beside the agent's folder, in his user folder): chats, thinking, plans, memory, undo copies.
- AgentWork: the files of real jobs, and only those. No chat and no thinking is ever written there.
- The agent's folder: the program and TEST RUNS. While the switch "Test run" is on, a job works in <agent>/trials/work and a copy of the chat, the thinking and the plan goes to <agent>/trials/runs, to be reviewed.
config/home.json says where; without it (tests, a copy of the app elsewhere) everything stands in config/ as before."""
from __future__ import annotations

import json
import logging
import os
import re
import shutil
import time
from pathlib import Path

NAMES = ("chats.json", "chat_projects.json", "transcripts", "thinking", "stack", "undo", "trash", "memory.db*", "notes.json", "notes.broken-*", "made.json", "maps", "timers.json", "held.json", "checks", "prompts")
CHATS, WORK = "AgentChats", "AgentWork"
_seen: dict = {}


def _told(base) -> dict:
    file = Path(base) / "config" / "home.json"
    try:
        stamp = file.stat().st_mtime_ns
    except OSError:
        return {}
    if _seen.get(str(file), (0,))[0] != stamp:
        try:
            _seen[str(file)] = stamp, json.loads(file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
    return _seen[str(file)][1]


def kept(base) -> Path:
    """The folder of his chats and all that hangs on them."""
    chats = _told(base).get("chats")
    return Path(chats) if chats else Path(base) / "config"


def work(base, trial: bool = False) -> Path | None:
    """Where a job without a folder of its own puts its files. None = not set up, as before."""
    if not _told(base).get("work"):
        return None
    return Path(base).parent / "trials" / "work" if trial else Path(_told(base)["work"])


def settle(base, top: Path | None = None) -> str:
    """Once, at the start, before anything is opened: his things move out of the agent's folder. All or nothing: goes one of them wrong, they all go back and everything is as before. The text says what was done."""
    base, top = Path(base), Path(top or Path.home())
    file, chats = base / "config" / "home.json", top / CHATS
    if file.is_file():
        return ""
    moved = []
    try:
        chats.mkdir(parents=True, exist_ok=True)
        (top / WORK).mkdir(parents=True, exist_ok=True)
        for pattern in NAMES:
            for old in sorted((base / "config").glob(pattern)):
                new = chats / old.name
                if new.exists():
                    raise OSError(f"{new} is there already")
                os.rename(old, new)                   # on one drive this is one step: nothing is copied, nothing can be half
                moved.append((old, new))
        tmp = file.with_suffix(".tmp")
        tmp.write_text(json.dumps({"chats": str(chats), "work": str(top / WORK), "moved": [p.name for p, _ in moved], "when": time.strftime("%Y-%m-%d %H:%M")}, indent=1), encoding="utf-8")
        os.replace(tmp, file)
    except OSError as exc:
        for old, new in reversed(moved):
            os.rename(new, old)
        logging.getLogger(__name__).warning("his things stay in config/: %s", exc)
        return f"not moved: {exc}"
    return f"moved to {chats}: {len(moved)} things"


def review(base, chat: str, title: str, plan=None) -> Path | None:
    """A TEST RUN is over: the chat, what it thought and its plan, side by side in one folder for the review."""
    name = re.sub(r"[^A-Za-z0-9_-]", "_", str(chat))[:80]
    if not name:
        return None
    out = Path(base).parent / "trials" / "runs" / f"{time.strftime('%Y-%m-%d')}_{re.sub(r'[^a-z0-9]+', '-', title.lower())[:40].strip('-') or 'run'}_{name[-6:]}"
    out.mkdir(parents=True, exist_ok=True)
    for source, there in ((kept(base) / "transcripts" / f"{name}.json", "chat.json"), (kept(base) / "thinking" / f"{name}.jsonl", "thinking.jsonl"), (kept(base) / "stack" / name, "plan")):
        if source.is_dir():
            shutil.copytree(source, out / there, dirs_exist_ok=True)
        elif source.is_file():
            shutil.copy2(source, out / there)
    return out
