"""A NEW FILE OF A MODEL HE HAS: fetched beside the old one, tested like a model of the race, and used in its place when it is as good or better (core/model_news.py found it).
While it is on trial it lies in a folder of its own, "Symphony new files", under another name in the list. That folder is the only place this file ever deletes from by itself. His old file stays until HE deletes it; "Go back" uses it again."""
from __future__ import annotations

import os
import shutil
import time
from pathlib import Path

from core import model_news, model_roles, timers

FOLDER, FREE, EARLY, SLOWER = "Symphony new files", 30, 6, 1.25


def trial(app) -> tuple[str, dict] | None:
    """(key of his model, line) of the one under way."""
    return next(((k, r) for k, r in model_news.store(app.base).load()["rows"].items() if r.get("state") in ("getting", "testing")), None)


def _waits(app) -> tuple[str, dict] | None:
    from . import model_watch
    return next(((k, r) for k, r in model_news.store(app.base).load()["rows"].items() if r.get("state") == "found" and (r.get("go") or model_watch.how(app) == "switch") and time.time() > r.get("later", 0)), None)


def wants(app) -> bool:
    return bool(trial(app) or _waits(app))


def runner(app) -> dict | None:
    """For web/idle_tests.py: {"key", "old"} of what is to be tested."""
    got = trial(app)
    return {"key": got[1]["trial"], "old": got[0]} if got and got[1].get("trial") else None


def _clear(app, row: dict) -> None:
    """Only the trial's own folder, never anything else."""
    home, folder = (Path(app.models_dir()) / FOLDER).resolve(), Path(row.get("folder") or "")
    if row.get("folder") and folder.resolve().parent == home:
        shutil.rmtree(folder, ignore_errors=True)
        app.invalidate_scan()


def fetch(app, key: str, row: dict) -> str:
    if not app.find_quant(key):
        model_news.drop(app.base, key)
        return ""
    if shutil.disk_usage(app.models_dir()).free / 1e9 < row["gb"] + FREE:
        model_news.put(app.base, key, later=time.time() + 86400, text=f"Not enough room on the disk: it needs {row['gb']} GB, and {FREE} GB stay free.")
        return ""
    folder = Path(app.models_dir()) / FOLDER / f"{row['repo'].replace('/', '--')}--{row['sha'][:8]}"
    try:
        app.downloader.start(app.models_dir(), row["repo"], row["quant"], folder)
    except (ValueError, OSError) as exc:
        model_news.put(app.base, key, later=time.time() + 86400, text=f"It could not be fetched: {str(exc)[:200]}")
        return ""
    model_news.put(app.base, key, state="getting", trial="", folder=str(folder), text="", again=row.get("again", 0))
    return f"gets the new file of {row['repo']}"


def _arrived(app, key: str, row: dict) -> str:
    st, folder = app.downloader.status, Path(row["folder"]).resolve()
    if st["state"] == "running":
        return "a download is running"
    app.invalidate_scan()
    here = next((q["key"] for m in app.get_scan()["models"] for q in m["quants"] if folder in Path(q["path"]).resolve().parents), "") if st["state"] != "error" else ""
    if here:
        from . import api, idle_tests
        try:
            api.api_copy_values(app, {"body": {"from": key, "to": here, "sure": True}})      # both are tested with his settings
        except ValueError:
            pass
        old = lambda d, name: {k: v for k, v in d[name].items() if not k.startswith(here)}      # noqa: E731  what a trial before this one left under the same name
        idle_tests._store(app).change(lambda d: {"tried": old(d, "tried"), "bad": old(d, "bad")})
        model_roles.instead(here, [])
        model_news.put(app.base, key, state="testing", trial=here)
        return "it is here"
    if row.get("again", 0) < 3 and st["state"] != "cancelled":      # hung up, or the app was closed in between: goes on where it stopped
        model_news.put(app.base, key, state="found", go=True, again=row.get("again", 0) + 1, later=time.time() + (600 if st["state"] == "error" else 0))
        return "it did not come"
    model_news.put(app.base, key, state="found", go=False, later=time.time() + 7 * 86400, text=f"It did not come: {st.get('error') or 'the download was stopped'}.")
    return "it did not come"


def compare(base, new: str, old: str) -> tuple[bool | None, str]:
    """(as good or better?, the numbers in words). None = it can not be said. Speed: by the same tests with the same settings."""
    rows, tests = model_roles.results(), [t for r in model_roles.roles(base) for t in r["tests"]]
    a, b = model_roles._of(rows, new, tests), model_roles._of(rows, old, tests)
    same = [t for t in a if t in b]
    if len(same) < min(EARLY, len({" ".join(t) for t in tests})):
        return None, f"Only {len(same)} tests were done by both"
    x, y = (sum(d[t]["right"] for t in same) / len(same) for d in (a, b))
    took, was = (sum(d[t]["minutes"] for t in same) for d in (a, b))
    wrong = any(a[t]["wrong_yes"] for t in same) and not any(b[t]["wrong_yes"] for t in same)
    return x >= y - model_roles.CLOSE and took <= SLOWER * max(was, 1) and not wrong, f"{100 * x:.0f}% right instead of {100 * y:.0f}% in the same {len(same)} tests, {took:.0f} minutes instead of {was:.0f}"


def _use(app, key: str, row: dict, said: str) -> str:
    """The new file takes the place of the old one: the same name, all his settings. The list shows the newest file of a name, so the old one stays on the disk unseen."""
    old = model_news.parts(app.find_quant(key)[1]["path"])
    version = Path(*old[0].parts[:old[0].parts.index("snapshots") + 1]) / row["sha"]
    folder, now, moved = Path(row["folder"]), time.time(), []
    try:
        for p in sorted(folder.rglob("*.gguf")):
            to = version / p.relative_to(folder)
            to.parent.mkdir(parents=True, exist_ok=True)
            if not to.exists():
                os.replace(p, to)
                moved.append((p, to))
            os.utime(to, (now, now))
    except OSError as exc:
        for p, to in moved:
            os.replace(to, p)
        model_news.put(app.base, key, text=f"The new file could not be put in place yet: {str(exc)[:150]}")
        return "it could not be put in place"
    rows = model_roles.results()
    before = [r for r in rows if r["model"] == key]
    model_roles.instead(key, [r for r in rows if r["model"] == row["trial"]])
    model_roles.instead(row["trial"], [])
    _clear(app, row)
    model_news.put(app.base, key, state="in", text=said, ended=now, back=False, more=False, old=[str(p) for p in old], old_gb=round(sum(p.stat().st_size for p in old) / 1e9, 1), was=before)
    return "it is used now"


def judge(app, key: str, row: dict) -> str:
    good, said = compare(app.base, row["trial"], key)
    if good:
        done = _use(app, key, row, said)
        if done == "it is used now":
            timers.tell(app.base, "", f"**The new file of {row['label']} is in use**\n\n{said}. Your old file is still here; delete it, or go back to it, under Models, Model management.", "Models")
        return done
    _end(app, key, row, "The new file was not taken: " + (said if good is False else f"{said}, that is too few to compare") + ". You keep yours.")
    return "it goes again"


def _end(app, key: str, row: dict, said: str) -> None:
    _clear(app, row)
    model_roles.instead(row.get("trial") or f"{key}#new", [])
    model_news.put(app.base, key, state="worse", text=said, go=False, ended=time.time())


def step(app, missing) -> str | None:
    """One look of web/idle_tests.py. None = nothing of this kind; "" = go on with the tests that are missing."""
    from . import idle_tests
    got = trial(app)
    if not got:
        nxt = _waits(app)
        return (fetch(app, *nxt) or None) if nxt else None
    key, row = got
    if row["state"] == "getting":
        return _arrived(app, key, row)
    bad = idle_tests._store(app).load()["bad"].get(row["trial"])
    if not bad and any(k in (row["trial"], key) for k, _part, _name in missing(app)):
        return ""
    st = app.server.status()
    if st.get("key") in (row["trial"], key) and st.get("state") != "idle":      # an open file can not be moved
        app.server.stop()
        return "unloads it"
    if bad:
        _end(app, key, row, f"The new file does not load on this PC: {bad} You keep yours.")
        return "it did not load"
    return judge(app, key, row)


# ---------- his clicks ----------
def stop(app, key: str) -> None:
    row = model_news.store(app.base).load()["rows"].get(key) or {}
    if row.get("state") == "getting":
        app.downloader.cancel()
        app.downloader.wait(10)
    if row.get("state") in ("getting", "testing"):
        if app.server.status().get("key") == row.get("trial"):
            app.server.stop()
        _clear(app, row)
    model_news.drop(app.base, key, no=True)


def _old(app, key: str) -> tuple[dict, list[Path]]:
    row = model_news.store(app.base).load()["rows"].get(key) or {}
    now = {p.resolve() for p in model_news.parts((app.find_quant(key) or ({}, {"path": ""}))[1]["path"])}
    root = Path(app.models_dir()).resolve()
    old = [Path(p) for p in row.get("old") or [] if Path(p).is_file() and Path(p).resolve() not in now and root in Path(p).resolve().parents]
    if row.get("state") != "in" or not old:
        raise ValueError("The old file is not there any more.")
    st = app.server.status()
    if st.get("key") == key and st.get("state") != "idle":
        raise ValueError("This model is loaded. Unload it first.")
    return row, old


def back(app, key: str) -> None:
    """The old file is used again; the new one stays on the disk until he deletes it."""
    row, old = _old(app, key)
    new = model_news.parts(app.find_quant(key)[1]["path"])
    now = time.time()
    for p in old:
        os.utime(p, (now, now))
    model_roles.instead(key, row.get("was") or [])
    model_news.store(app.base).change(lambda d: {"no": {**d["no"], key: [*d["no"].get(key, []), row["oid"]]}})
    model_news.put(app.base, key, old=[str(p) for p in new], old_gb=round(sum(p.stat().st_size for p in new) / 1e9, 1), was=[], back=True, text="Your old file is used again.")
    app.invalidate_scan()


def delete_old(app, key: str) -> float:
    """After his click: the file that is not used goes. GB that are free again."""
    row, old = _old(app, key)
    for p in old:
        real = p.resolve()
        p.unlink()
        if real != p and real.is_file():
            real.unlink()
    model_news.drop(app.base, key)
    app.invalidate_scan()
    return row.get("old_gb") or 0
