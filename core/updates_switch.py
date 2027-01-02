"""Updates, last part, at the start of the app before a model is loaded: his settings are fitted to the new version, it is used from now on, and the old one stays for "Go back". Then what nobody needs any more goes."""
from __future__ import annotations

import json
import logging
import os
import shutil
from pathlib import Path

from . import engine, llama_builds, llama_keep, llama_same, updates_flags, voice, voice_server
from .updates import bad, newer, parts, pins, same, say, store

log = logging.getLogger("web")


def at_start(app, entries: list[dict]) -> None:
    """Every version that was fetched and waits."""
    for top in (*([] if llama_same.follows(app.base) else [llama_builds.home(app.base)]), voice.home(app.base)):      # what an ended app left half done
        for left in [*top.glob(".old-*"), *top.glob(".new-*")] if top.is_dir() else ():
            shutil.rmtree(left, ignore_errors=True)
    for p in parts(app):
        got = store(app).load()["ready"].get(p["id"])
        if not got:
            continue
        try:
            if newer(got, p) and Path(got["exe"]).is_file():
                _use(app, p, got, entries)
        except Exception as exc:
            log.exception("update of %s", p["id"])
            bad(app, p["id"], got["tag"], str(exc))
            say(app, f"{p['name']} {got['tag']} was not taken: {str(exc).rstrip('.')}. You keep {p['tag']}.")
        store(app).change(lambda d: {"ready": {k: v for k, v in d["ready"].items() if k != p["id"]}})
    tidy(app)


def _use(app, p: dict, got: dict, entries: list[dict]) -> None:
    """What was is written down before anything changes."""
    kept, words = {"tag": p["tag"], "exe": p["exe"], "folder": p["folder"], "new_tag": got["tag"], "new": got["exe"]}, ""
    if p["id"] == "whisper":
        store(app).change(lambda d: {"back": {**d["back"], p["id"]: kept}})
        _voice(app, Path(got["folder"]).name)
    else:
        own, default = pins(app), same(app.server_path(), p["exe"])
        kept["path"] = app.settings.load().get("server_path", "") if default else None
        mine = lambda key: same(own[key], p["exe"]) if key in own else default   # noqa: E731
        others = [updates_flags.specs(app, x) for x in {app.server_path(), *own.values()} if x and Path(x).is_file() and not same(x, p["exe"])]
        before = app.model_config._data()
        after, other, gone = updates_flags.change(updates_flags.specs(app, p["exe"]), updates_flags.specs(app, got["exe"]), entries, before, mine, others)
        if own:
            after[engine.SCOPE] = {k: got["exe"] if same(x, p["exe"]) else x for k, x in own.items()}
        kept["before"], kept["after"] = _flat(before), _flat(after)
        store(app).change(lambda d: {"back": {**d["back"], p["id"]: kept}, "watch": {"id": p["id"], "exe": got["exe"]}})
        app.model_config._save(after)
        if default:
            app.settings.update(server_path=got["exe"])
        words = (f" Renamed in your settings: {', '.join(other)}." if other else "") + (f" No longer there, so taken out of your settings: {', '.join(gone)}." if gone else "")
    say(app, f"{p['name']} was updated from {p['tag']} to {got['tag']}.{words}", part=p["id"], back=True)


def _voice(app, name: str) -> None:
    path = voice.home(app.base) / "use.json"
    path.with_suffix(".tmp").write_text(json.dumps({"folder": name}), encoding="utf-8")
    os.replace(path.with_suffix(".tmp"), path)
    voice_server.stop()                               # the next sentence starts the new one


# ---------- going back ----------
def _flat(data: dict) -> list:
    """[[part, model or "", setting, value]]: every saved setting on its own."""
    out = [["app", "", k, v] for k, v in (data.get("app") or {}).items()] + [[s, "", k, v] for s in ("custom", engine.SCOPE) for k, v in (data.get(s) or {}).items()]
    return out + [["quants", key, k, v] for key, scope in (data.get("quants") or {}).items() if isinstance(scope, dict) for k, v in scope.items()]


def _restore(app, kept: dict) -> None:
    """Only what the update changed, and only where he has not changed it himself since."""
    was, then = ({tuple(x[:3]): x[3] for x in kept[k]} for k in ("before", "after"))
    data = app.model_config._data()
    for where in [w for w in {**was, **then} if was.get(w) != then.get(w)]:
        scope, key, id_ = where
        place = data.setdefault(scope, {}).setdefault(key, {}) if key else data.setdefault(scope, {})
        if place.get(id_) != then.get(where):
            continue
        if where in was:
            place[id_] = was[where]
        else:
            place.pop(id_, None)
    app.model_config._save(data)


def can_back(app, id_: str, d: dict | None = None) -> dict | None:
    kept = (d or store(app).load())["back"].get(id_)
    if not kept or not Path(kept["exe"]).is_file():
        return None
    now = [voice.program(app.base)] if id_ == "whisper" else [app.server_path(), *pins(app).values()]
    return kept if any(same(x, kept["new"]) for x in now) else None


def go_back(app, id_: str, why: str = "you went back") -> dict:
    """The old version and the old settings. The new version is not taken again by itself."""
    kept = can_back(app, id_)
    if not kept:
        raise ValueError("The version before is not here any more.")
    if id_ == "whisper":
        _voice(app, Path(kept["folder"]).name)
    else:
        if kept["path"] is not None and same(app.server_path(), kept["new"]):
            app.settings.update(server_path=kept["path"])
        _restore(app, kept)
    bad(app, id_, kept["new_tag"], why)
    store(app).change(lambda d: {"back": {k: v for k, v in d["back"].items() if k != id_}, "watch": None if (d["watch"] or {}).get("id") == id_ else d["watch"]})
    return kept


def watch(app) -> str:
    """Does the server start with the new version? If not: back by itself. Returns the model that should be loaded again."""
    w, st = store(app).load()["watch"], app.server.status()
    if not w or not same(st.get("exe"), w["exe"]) or st["state"] not in ("ready", "error"):
        return ""
    if st["state"] == "error" and can_back(app, w["id"]):
        kept = go_back(app, w["id"], "the model did not start with it")
        say(app, f"Your model did not start with {kept['new_tag']}, so the app went back to {kept['tag']}, with your old settings.")
        return st.get("key") or ""
    store(app).change(lambda d: {"watch": None})
    return ""


# ---------- clearing away ----------
def tidy(app) -> None:
    """Deletes a version only when the updater fetched it itself and nothing needs it: not in use, not the one to go back to, not waiting, not one of the newest that stay (core/llama_keep.py)."""
    d = store(app).load()
    needed = [app.server_path(), *pins(app).values(), str(voice.program(app.base) or ""), *(b[k] for b in d["back"].values() for k in ("exe", "new")), *(r["exe"] for r in d["ready"].values()),
              *llama_keep.needed(app), *llama_keep.newest(app, llama_builds.installed(app.base))]
    for folder in map(Path, d["ours"]):
        if folder.parent not in (llama_builds.home(app.base), voice.home(app.base)) or folder.is_symlink() or any(folder.resolve() in Path(x).resolve().parents for x in needed if x):
            continue
        if not llama_keep.away(folder):               # one of its files is in use: then the next time
            continue
        store(app).change(lambda now, folder=folder: {"ours": [x for x in now["ours"] if x != str(folder)]})
