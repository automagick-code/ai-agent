"""Which versions of llama.cpp stay on this PC (his note 12-27 16:14: every one that was ever fetched lay there, because only what the updater had fetched itself was cleared away).
Kept: of each kind (official, Unsloth) the newest and the one before (the number can be changed), and whatever is needed: the usual one, one chosen for a model, one that runs, one to go back to, one that waits for the next start.
What the app fetches from now on goes by itself when it is too old (core/updates_switch.py, tidy). The pile from before goes only with his click. A version the app did not fetch is never deleted, only taken off the list."""
from __future__ import annotations

import os
import shutil
from pathlib import Path

from . import llama_builds, llama_same, trash
from .updates import number, pins, same, store

MOST = 50


def count(d: dict) -> int:
    try:
        return max(1, min(MOST, int(d.get("keep") or 2)))
    except (TypeError, ValueError):
        return 2


def fetched(build: dict) -> bool:
    """Did the app download it? Only then the folder has this name and says from which page it came."""
    return bool(build.get("page")) and build["source"] in llama_builds.SOURCES and Path(build["folder"]).name.startswith(f"llama.cpp-{build['source']}-") and not Path(build["folder"]).is_symlink()


def needed(app) -> dict[str, str]:
    """{program: why it stays}, whatever its age."""
    from . import shared_model
    d, out = store(app).load(), {}
    for r in d["ready"].values():
        out[r["exe"]] = "waits for the next start"
    for b in d["back"].values():
        out[b["exe"]] = "kept to go back to"
    for exe in pins(app).values():
        out[exe] = "chosen for a model"
    for st in (app.server.status(), shared_model.other(app).get("model") or {}):
        if st.get("exe"):
            out[str(st["exe"])] = "runs now"
    out[app.server_path()] = "the usual one"
    return {k: v for k, v in out.items() if k}


def newest(app, rows: list[dict]) -> list[str]:
    """The programs of the newest ones of each kind; one that did not work here does not count."""
    d = store(app).load()
    n, out = count(d), []
    for source in llama_builds.SOURCES:
        out += [b["exe"] for b in sorted((b for b in rows if b["source"] == source and b["tag"] not in d["bad"].get(source, {})), key=lambda b: (number(b["tag"]), str(b["at"])), reverse=True)[:n]]
    return out


def view(app) -> list[dict]:
    """Every version with why it stays ("" = nobody needs it), whether the app fetched it, and whether the button removes it."""
    rows, need = llama_builds.installed(app.base, app.server_path()), needed(app)
    new = newest(app, rows)
    out = []
    for b in rows:
        why = next((w for x, w in need.items() if same(x, b["exe"])), "")
        out.append({**b, "why": why, "ours": fetched(b), "old": fetched(b) and not why and b["exe"] not in new})
    return out


def old(app) -> list[dict]:
    """What the button would remove, with its size."""
    return [{"folder": b["folder"], "name": f"{llama_builds.SOURCES[b['source']][1].split(' (')[0]} {b['tag']}", "bytes": trash.size(Path(b["folder"]))} for b in ([] if llama_same.follows(app.base) else view(app)) if b["old"]]


def away(folder: Path) -> bool:
    """Deletes one version, all or nothing: while one of its files is in use nothing happens."""
    gone = folder.with_name(f".old-{folder.name}")
    try:
        if folder.is_dir():
            os.replace(folder, gone)
    except OSError:
        return False
    shutil.rmtree(gone, ignore_errors=True)
    return True


def remove(app, folders: list[str]) -> dict:
    """Only what he was shown AND what is still too old and not needed at this moment."""
    done, left = [], []
    for b in old(app):
        if b["folder"] in folders:
            (done if away(Path(b["folder"])) else left).append(b)
    return {"text": f"Removed: {', '.join(b['name'] for b in done) or 'nothing'} ({sum(b['bytes'] for b in done) / 1e9:.1f} GB)." + (f" Still in use, so left alone: {', '.join(b['name'] for b in left)}." if left else "")}


def hide(app, exe: str, off: bool = True) -> None:
    """Takes a version he added himself off the list, or puts it back. Its folder is not touched."""
    if off:
        b = next((b for b in view(app) if b["exe"] == exe), None)
        if not b or b["ours"]:
            raise ValueError("Only a version that the app did not fetch itself can be taken off the list.")
        if b["why"]:
            raise ValueError(f"This version is still needed ({b['why']}). Choose another one there first.")
    store(app).change(lambda d: {"hidden": [*(x for x in d["hidden"] if not same(x, exe)), *([exe] if off else [])]})
