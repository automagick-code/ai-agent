"""WHAT TAKES UP HOW MUCH, and deleting chats (his wish, 12-26 18:47). What stays of a chat: the talk (chats.json, chats_old), every tool step with its result (transcripts), what the model thought (thinking), the plan (stack), the pictures he put in (pictures), copies of changed files (undo)."""
from __future__ import annotations

import json
import re
import shutil
import time
from pathlib import Path

from . import chatstore, home, llama_same, old_chats, pictures, trash

PARTS = {"steps": "transcripts", "thinking": "thinking", "plan": "stack", "pictures": pictures.FOLDER}      # what hangs on a chat, besides the talk
OLD_LOGS = 14                                         # days


def _id(text) -> str:
    return re.sub(r"[^\w\-]", "", str(text))[:60]


def _of(folder: Path, id_: str) -> list[Path]:
    """Files and folders of this chat: 17.json, 17.jsonl, 17.plan.json, or the folder 17."""
    return [p for p in folder.glob(f"{id_}*") if p.name == id_ or p.name.startswith(id_ + ".")] if id_ and folder.is_dir() else []


def _size(paths) -> int:
    return sum(trash.size(p) for p in paths)


def _all(base) -> list[tuple[dict, bool]]:
    return [(c, old) for c, old in old_chats._all(base) if c.get("id")]


def _when(chat: dict) -> float:
    times = [m.get("done") or m.get("time") or 0 for m in chat.get("messages") or [] if isinstance(m, dict)]
    return max([t for t in times if isinstance(t, (int, float))], default=0) / 1000


def _runtime(base: Path) -> int:
    """The app's own folder, and the one he chose for llama.cpp when it lies elsewhere. Symphony's folder does not count for the workshop."""
    own, other = base / "runtime", Path(llama_same.chosen(base) or base / "runtime")
    return trash.size(own) + (trash.size(other) if own.resolve() not in (other.resolve(), *other.resolve().parents) else 0)


def view(base, models: Path) -> dict:
    kept, base = home.kept(base), Path(base)
    chats = [{"id": str(c["id"]), "title": str(c.get("title") or "Chat")[:80], "at": _when(c), "talk": len(json.dumps(c, ensure_ascii=False)), **{name: _size(_of(kept / part, _id(c["id"]))) for name, part in PARTS.items()}} for c, _old in _all(base)]
    logs = [p for p in (base / "logs").glob("*") if p.is_dir()] if (base / "logs").is_dir() else []
    return {"chats": sorted(chats, key=lambda c: -c["at"]), "kinds": [
        {"id": "models", "name": "Models", "size": trash.size(Path(models)), "about": "Take one away under Models, Hub."},
        {"id": "runtime", "name": "llama.cpp and the listener", "size": _runtime(base), "about": "Older versions go by themselves."},
        {"id": "undo", "name": "Copies of changed files (undo)", "size": trash.size(kept / "undo"), "about": "How long they stay is set under General, Storage."},
        {"id": "trash", "name": "Trash of the app", "size": trash.size(kept / "trash"), "about": "What the model deleted. Look, put back or empty it under General, Storage."},
        {"id": "logs", "name": "Logs and test runs", "size": trash.size(base / "logs"), "about": f"Those older than {OLD_LOGS} days can go.", "can": bool(_old_logs(logs))},
        {"id": "versions", "name": "Earlier versions of the app", "size": trash.size(base / "versions"), "about": "For going back."},
        {"id": "cache", "name": "Pages and pictures kept from the web", "size": trash.size(base / "cache"), "about": "They are fetched again when needed.", "can": (base / "cache").is_dir()}]}


def _old_logs(folders: list[Path]) -> list[Path]:
    out = []
    for folder in folders:
        out += [p for p in folder.iterdir() if p.stat().st_mtime < time.time() - OLD_LOGS * 86400]
    return out


def _gone(path: Path) -> None:
    shutil.rmtree(path, ignore_errors=True) if path.is_dir() else path.unlink(missing_ok=True)


def drop_chats(base, ids: list[str], only: str = "", busy=()) -> int:
    """The chats for good; only "thinking" or "steps": just that part, the talk stays. busy: chats that work now, they stay."""
    kept, ids = home.kept(base), {str(i) for i in ids} - {str(b) for b in busy}
    here = {str(c["id"]) for c, _old in _all(base)}
    ids &= here
    for id_ in ids:
        for name, part in PARTS.items():
            if not only or only == name:
                for path in _of(kept / part, _id(id_)):
                    _gone(path)
        if not only:
            for path in _of(kept / "undo", _id(id_)):
                _gone(path)
            old_chats.drop(base, id_)
    if not only and ids:
        chatstore.save(base, [c for c in chatstore.load(base) if str(c.get("id")) not in ids])
    return len(ids)


def older(base, days: int) -> list[str]:
    return [str(c["id"]) for c, _old in _all(base) if _when(c) < time.time() - days * 86400]


def tidy(base, what: str) -> None:
    base = Path(base)
    if what == "logs":
        for path in _old_logs([p for p in (base / "logs").glob("*") if p.is_dir()]):
            _gone(path)
    elif what == "cache":
        for path in (base / "cache").glob("*"):
            _gone(path)
    else:
        raise ValueError("That is not cleared here.")
