"""Where a question can be looked up. "about" is what the model filled in at the top; the order is the app's."""
from __future__ import annotations

from ..loops import files, web
from . import pc

ABOUT = {"web": ["web"], "files": ["files"], "code": ["files"], "this computer": ["pc", "web"], "another device": ["web"], "people and accounts": ["files"]}
SAID = {"web": "on the web", "files": "in the files", "pc": "on this PC"}


def of(about: str) -> list[str]:
    return list(ABOUT.get(about) or ["web"])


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
