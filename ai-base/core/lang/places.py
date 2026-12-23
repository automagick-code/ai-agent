"""Where a question can be looked up. "about" is what the model filled in at the top; the order is the app's."""
from __future__ import annotations

import re

from ..loops import files, web
from . import pc

ABOUT = {"web": ["web"], "files": ["files"], "code": ["files"], "this computer": ["pc", "web"], "another device": ["web"], "people and accounts": ["files"]}
SAID = {"web": "on the web", "files": "in the files", "pc": "on this PC"}


def of(about: str) -> list[str]:
    return list(ABOUT.get(about) or ["web"])


def named_here(job, text: str) -> str:
    """ "files" when his words name a file or folder of the job's folder: that is what it is about, whatever the top said. (12-23: "the lists are in bank" was looked up on the PC and on the web.)"""
    if not job.root or not job.root.is_dir():
        return ""
    words = set(re.findall(r"[a-z0-9_]{3,}", str(text).lower()))
    names = {n for p in job.root.iterdir() if not p.name.startswith(".") for n in (p.name.lower(), p.stem.lower())}
    return "files" if words & names or any(n in str(text).lower() for n in names if "." in n) else ""


def source(job, place: str):
    """How to look there. Tests bring their own (job.sources)."""
    if place in job.sources:
        return job.sources[place]()
    if place == "web":
        def allowed(tool, args) -> bool:
            try:
                return job.box is None or job.box.asked_gate(tool, args) is None
            except ValueError:
                return False
        return web.Web(job.base, job.opt, allowed)
    return pc.ThisPC(job.box) if place == "pc" else files.Files(job.root)
