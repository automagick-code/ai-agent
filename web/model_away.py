"""Deleting models. TWO doors: by_him() after his click, by_app() for the app itself, which only ever lets go what the race fetched (core/model_origin.py). Nothing else in the app may call api_hub.model_delete by itself (tests/test_manage.py looks)."""
from __future__ import annotations

from pathlib import Path

from core import model_origin, race
from core.scanner import SHARD_RE

from . import api_hub


def model_of(app, key: str) -> dict | None:
    return next((m for m in app.get_scan()["models"] if any(q["key"] == key for q in m["quants"])), None)


def by_app(app, key: str) -> str:
    """"" when it is gone, else why not."""
    model = model_of(app, key)
    if not model:
        return ""
    if why := model_origin.may_go(app.base, model):
        return why
    try:
        api_hub.model_delete(app, {"body": {"model": model["id"]}})
    except (ValueError, OSError) as exc:
        return f"It could not be removed: {str(exc)[:150]}"
    model_origin.forget(app.base, key)
    return ""


def _files(app, quant: dict) -> list[Path]:
    """One size alone: its file or its parts, and where a link points to when no other link does. Never outside the models folder."""
    root, file = Path(app.models_dir()).resolve(), Path(quant["path"])
    parts = [file]
    if m := SHARD_RE.match(file.stem):
        parts = [p for p in file.parent.glob("*.gguf") if (o := SHARD_RE.match(p.stem)) and o["base"] == m["base"] and o["total"] == m["total"]]
    home = next((a for a in file.parents if a.name.startswith("models--")), None)
    same = [p for part in parts for p in (home.glob(f"snapshots/*/{part.relative_to(home / 'snapshots').as_posix().split('/', 1)[1]}") if home and home / "snapshots" in part.parents else [part])]      # older ones of the same name would come back to life
    out = []
    links = [p for p in home.rglob("*.gguf") if p.is_symlink()] if home else []
    for p in same:
        real = p.resolve()
        if root not in real.parents:
            raise ValueError(f"{real} is outside the models folder: not deleted.")
        out.append(p)
        if p.is_symlink() and not any(x.resolve() == real for x in links if x not in same):
            out.append(real)
    return list(dict.fromkeys(out))


def by_him(app, key: str, dry: bool = False) -> dict:
    """He pressed Delete. One of several sizes goes alone; the only one goes with its folder. dry: only what would go, and how big."""
    model = model_of(app, key)
    if not model:
        raise ValueError("That model is not in the list. Rescan and try again.")
    st = app.server.status()
    if st.get("state") != "idle" and st.get("key") == key:
        raise ValueError("This model is loaded. Unload it first.")
    if len(model["quants"]) == 1:
        got = api_hub.model_delete(app, {"body": {"model": model["id"], "dry": dry}})
    else:
        files = _files(app, next(q for q in model["quants"] if q["key"] == key))
        got = {"what": f"{len(model['quants']) - 1} other size{'s' if len(model['quants']) > 2 else ''} of it stay{'' if len(model['quants']) > 2 else 's'}", "gb": round(sum(p.stat().st_size for p in files if p.is_file() and not p.is_symlink()) / 1024 ** 3, 1)}
        if not dry:
            for p in files:
                p.unlink(missing_ok=True)
            app.invalidate_scan()
    if not dry:
        model_origin.forget(app.base, key)
        for r in [r for r in race.rows(app.base) if r.get("key") == key]:
            race.put(app.base, r["repo"], state="gone")
    return got
