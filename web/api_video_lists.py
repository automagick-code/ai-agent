"""Page Videos, the lists: copies, what goes where, all videos, one video, the edit lists."""
from __future__ import annotations

import base64
from pathlib import Path

from core import permissions
from core.video import copies, edits, facts, ffmpeg, jobs, shelf, sorting, tool, words, work

from . import api_video


def found(app, req):
    """The last list of copies, the biggest first; what is in the trash or gone since is left out."""
    got = copies.load(Path(api_video._store(app).load()["copies"] or "."))
    most, groups = 300, []
    for g in got["groups"]:
        if len(groups) >= most:
            break
        if (rest := [c for c in g["copies"] if Path(c).is_file()]) and Path(g["keep"]).is_file():
            groups.append({"keep": g["keep"], "copies": rest, "size": g["size"], "linked": g["linked"]})
    return {"groups": groups, "more": max(0, len(got["groups"]) - most), "folders": [t for t in got["folders"] if any(Path(c).is_dir() for c in t["copies"])][:100], "only": [o for o in got["only"] if Path(o["folder"]).is_dir()][:100],
            "alike": (got.get("alike") or [])[:100], "files": got["files"], "bytes": got["bytes"], "extra": got["extra"], "missed": got["missed"][:20], "missing": len(got["missed"]), "at": got["at"], "looked": got["looked"]}


def listing(app, req):
    rows = shelf.listing(app.base, req["query"].get("find", ""))
    return {"rows": rows[:300], "count": len(rows)}


def one(app, req):
    """Everything about one video, with a picture of it."""
    got = shelf.video(app.base, str(req["query"].get("id") or ""))
    paths, f = shelf.places(app.base, got["id"]) if got.get("facts") else [], got.get("facts") or {}
    picture = ""
    if paths and ffmpeg.find(app.base):
        try:
            picture = "data:image/jpeg;base64," + base64.b64encode(facts.picture(app.base, paths[0], f["length"] * .15, 480)).decode()
        except (ValueError, OSError):
            pass
    said = words.text((got.get("words") or {}).get("rows") or [])
    return {"paths": paths, "facts": f, "about": got.get("about"), "pictures": (got.get("pictures") or {}).get("rows") or [], "text": said[:200_000], "picture": picture}


def plan(app, req):
    """The table of what goes where."""
    file = Path(api_video._store(app).load()["sorted"] or ".")
    rows = sorting.read(file)
    return {"file": str(file), "rows": [{"from": str(r["from"]), "to": str(r["to"]), "folder": r["to"].parent.name, "name": r["to"].name} for r in rows]}


def lists(app, req):
    """The edit lists in the folder videos of the project; {make | resolve: path} starts one."""
    access = permissions.Access(app)
    out = tool.out_folder(access)
    if req["body"]:
        what = "make" if "make" in req["body"] else "resolve"
        path = api_video._place(access, req["body"].get(what) or "")
        if out not in path.parents:
            raise ValueError("That is not one of the edit lists.")
        ffmpeg.need(app.base)
        edit = edits.read(path)
        jobs.start(f"{'Making the clip' if what == 'make' else 'Files for DaVinci Resolve'}: {edit['name']}", (work.clip if what == "make" else work.to_resolve)(app.base, path, out), port=lambda: api_video._port(app))
    rows = []
    for p in sorted(out.glob("*" + edits.ENDING), key=lambda p: -p.stat().st_mtime)[:60] if out.is_dir() else []:
        try:
            edit = edits.read(p)
            rows.append({"path": str(p), "name": edit["name"], "pieces": len(edit["pieces"]), "length": sum(max(0, x["to"] - x["from"]) for x in edit["pieces"]), "problem": ""})
        except ValueError as exc:
            rows.append({"path": str(p), "name": p.name, "pieces": 0, "length": 0, "problem": str(exc)[:300]})
    return {"rows": rows, "folder": str(out)}
