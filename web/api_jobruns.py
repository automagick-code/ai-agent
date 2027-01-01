"""The chat of a timed job (static/js/job_run.js): what a run did, and the files it left. A file is only opened or shown when it stands in the result of a run."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

from core import job_results, job_runs, sheet_look

PROGRAM = (*sheet_look.OPENS, ".ods", ".docx", ".odt", ".pdf", ".md", ".txt", ".json", ".png", ".jpg", ".jpeg", ".webp")      # opened with its own program; anything else: only its folder


def get(app, req):
    """here=1: he has it in front of him, so the run may ask him something."""
    q = req.get("query") or {}
    if q.get("here") == "1":
        job_runs.sees(str(q.get("run") or ""))
    return job_runs.look(app.base, str(q.get("run") or ""), int(q["after"]) if str(q.get("after") or "").isdigit() else 0)


def _path(app, b: dict) -> Path:
    row = next((r for r in job_results.listing(app.base) if r["id"] == b.get("result")), None)
    files = (row or {}).get("files") or []
    n = b.get("n")
    if not isinstance(n, int) or isinstance(n, bool) or not 0 <= n < len(files):
        raise ValueError("That file is not in the list any more.")
    return Path(files[n]["path"])


def post(app, req):
    """{do: show, open or folder, result: id, n: which file}"""
    b = req["body"]
    path = _path(app, b)
    if b.get("do") == "show":
        return sheet_look.look(path)
    if not path.exists():
        raise ValueError("The file is not there any more.")
    if os.name != "nt":
        raise ValueError("Only on Windows.")
    if b.get("do") == "open" and path.suffix.lower() in PROGRAM:
        os.startfile(str(path))
    else:
        subprocess.Popen(["explorer", f"/select,{path}"])
    return {"ok": True}


ROUTES = {("GET", "/api/jobrun"): get, ("POST", "/api/jobfile"): post}
