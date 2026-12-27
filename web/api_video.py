"""Page Videos (core/video): get ffmpeg, find copies, look through a folder, the list of what is known, sorting and undo. Every button starts one job of core/video/work.py; the page asks for the progress."""
from __future__ import annotations

import threading
from pathlib import Path

from core import options, permissions, policy, undo
from core.store import JsonStore
from core.video import about, ffmpeg, jobs, overview, sorting, tool, words, work

from . import idle_tests

jobs.untouched = lambda: idle_tests.untouched()
CHAT = "videos"                                       # under this name undo keeps what the page moved
_get = {"running": False, "text": "", "error": "", "stop": False}
_lock = threading.Lock()


def _store(app) -> JsonStore:
    """folder: the last one he looked at. open: a folder that is not looked through to its end yet. moved: for Undo."""
    return JsonStore(Path(app.base) / "config" / "videos.json", {"folder": "", "open": [], "moved": "", "copies": "", "sorted": ""})


def _port(app) -> int:
    st = app.server.status()
    return int(st.get("port") or 0) if st.get("state") == "ready" else 0


def _place(access, path, way: str = "read") -> Path:
    """The same rules as for the model; his click counts as the yes, a No in the table does not turn into one."""
    full, verdict = access._full(str(path).strip().strip('"')), policy.Verdict()
    policy.place(access, verdict, full, way)
    if verdict.answer == "no":
        raise ValueError(f"{'; '.join(verdict.why)}. That is set to No on the page Permissions.")
    return full


def _folder(access, text) -> Path:
    if not str(text or "").strip():
        raise ValueError("Choose a folder first.")
    path = _place(access, text)
    if not path.is_dir():
        raise ValueError(f"There is no folder {path}.")
    return path


def state(app, req):
    opt, kept = options.Options(app.settings.load()), _store(app).load()
    heard = words.ready(app.base, str(opt("voice.model")))
    return {"on": opt("video.on") is True, "ffmpeg": {**ffmpeg.status(app.base), **{k: _get[k] for k in ("running", "text", "error")}}, "listens": heard[1].name if heard else "", "job": jobs.now.view() if jobs.now else None,
            "folder": kept["folder"], "open": kept["open"] if not jobs.busy() else [], "undo": bool(kept["moved"]), "copies": bool(kept["copies"]) and Path(kept["copies"]).is_file(), "sorted": kept["sorted"] if kept["sorted"] and Path(kept["sorted"]).is_file() else "",
            "model": bool(_port(app)), "out": str(Path(permissions.Access(app).roots[0]) / "videos")}


def sees(app, req):
    """Asked for once when the page opens: it goes to the model server."""
    return {"sees": about.can_see(_port(app))}


def fetch(app, req):
    """{do: get | stop | remove}: ffmpeg, only by his click."""
    do = req["body"].get("do")
    if do == "stop":
        _get["stop"] = True
    elif do == "remove":
        if jobs.busy():
            raise ValueError("It is at work right now. Stop that first.")
        ffmpeg.remove(app.base)
    elif do == "get":
        with _lock:
            if _get["running"]:
                raise ValueError("It is being downloaded already.")
            _get.update(running=True, text="Starting", error="", stop=False)

        def go():
            try:
                ffmpeg.install(app.base, lambda t: _get.update(text=t), lambda: _get["stop"])
            except Exception as exc:
                _get["error"] = str(exc)
            finally:
                _get.update(running=False, text="")
        threading.Thread(target=go, daemon=True).start()
    return state(app, req)


def act(app, req):
    """{do: stop | copies | look | sort | move | undo | trash | cut, folder, ...}"""
    b, access = req["body"], permissions.Access(app)
    do, opt, store = b.get("do"), access.opt, _store(app)
    if do == "stop":
        jobs.stop()
        return state(app, req)
    if opt("video.on") is not True:
        raise ValueError("Switch \"Work with videos\" on first.")
    if jobs.busy():
        raise ValueError(f"Something is running already: {jobs.now.name}. Only one at a time.")
    out, port, away, end = tool.out_folder(access), (lambda: _port(app)), False, lambda job: None
    if do in ("copies", "look", "sort"):
        folders = [_folder(access, f) for f in (b.get("folders") or [b.get("folder")])]
        store.update(folder=str(folders[0]))
    if do == "copies":
        if b.get("alike"):
            ffmpeg.need(app.base)
        name, run = f"Looking for copies in {', '.join(map(str, folders))}", work.find_copies(app.base, folders, out, b.get("videos") is True, b.get("alike") is True)
        end = lambda job: store.update(copies=str(out / "copies.json"))      # noqa: E731
    elif do == "look":
        ffmpeg.need(app.base)
        store.update(open=[str(f) for f in folders])
        name, away = f"Looking at the videos in {', '.join(map(str, folders))}", opt("video.when") == "away"
        run = lambda job: overview.folder(app.base, folders, job, pictures=int(opt("video.pictures")), voice_model=str(opt("voice.model")))      # noqa: E731
        end = lambda job: store.update(open=[])       # noqa: E731
    elif do == "sort":
        to = _place(access, b["to"], "change") if str(b.get("to") or "").strip() else folders[0]
        name, run = f"Sorting {folders[0]}", work.sort(app.base, folders[0], to, str(b.get("wish") or "")[:500], out)
        end = lambda job: store.update(sorted=next((f for f in job.files if f.endswith(".sort.json")), ""))      # noqa: E731
    elif do == "move":
        rows = sorting.read(Path(store.load()["sorted"] or "."))
        for r in rows:
            _place(access, r["from"], "change"), _place(access, r["to"], "change")
        changes = undo.Changes(app.base, CHAT)
        changes.step(f"moved {len(rows)} videos")
        name, run = f"Moving {len(rows)} files", work.move(app.base, rows, changes, lambda p: access.writable(str(p)))
        store.update(moved=changes.id, sorted="")
    elif do == "undo":
        moved = store.load()["moved"]
        if not moved:
            raise ValueError("There is nothing to undo.")

        def run(job):
            got = undo.switch(app.base, CHAT, moved, True, tell=False)
            store.update(moved="")
            return f"{len(got['done'])} files are back where they were." + (" Left alone: " + "; ".join(got["left"][:6]) if got["left"] else "")
        name = "Putting the files back"
    elif do == "trash":
        wanted = [str(p) for p in b.get("paths") or []]
        if not wanted:
            raise ValueError("Nothing is ticked.")
        for p in wanted:
            _place(access, p, "delete")
        name, run = f"{len(wanted)} copies to the trash", work.to_trash(app.base, Path(store.load()["copies"]), wanted, lambda p: access.writable(str(p)))
    else:
        raise ValueError("Nothing to do.")

    def whole(job):
        said = run(job)
        end(job)
        return said
    jobs.start(name, whole, away=away, port=port)
    return state(app, req)


from . import api_video_lists as more  # noqa: E402  (it uses what stands above)

ROUTES = {("GET", "/api/video"): state, ("GET", "/api/video/sees"): sees, ("POST", "/api/video/ffmpeg"): fetch, ("POST", "/api/video"): act, ("GET", "/api/video/copies"): more.found, ("GET", "/api/video/list"): more.listing, ("GET", "/api/video/one"): more.one,
          ("GET", "/api/video/plan"): more.plan, ("GET", "/api/video/lists"): more.lists, ("POST", "/api/video/lists"): more.lists}
