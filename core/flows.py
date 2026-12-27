"""JOB FLOWS (page Jobs, Job flows; his word 12-26 22:53: "I need to be able to give long instructions, do this, do that, run this special tool"). A flow is a text file with a name: one thing, step after step, in his words.
They are the workflows the planner makes and uses too (planner.shared), so there is one place for both. He starts one from the page, by its name in a chat, on a timer, or lets a contact be asked by one.
adds: his own additions to the kinds of steps the planner knows (coding, writing ...), put behind the app's own steps."""
from __future__ import annotations

import json
import re
from pathlib import Path

from . import appdb, plan_cards, planner, trash

LONGEST = 20_000
HIDE = {"later", "timer", "other"}


def folder(base) -> Path:
    return planner.shared(base, False) or Path(base) / "config" / "flows"      # the second only where there is no folder for projects


def _every(base) -> list[dict]:
    rows, own = planner.every_flow(base), folder(base)
    known = {f["path"] for f in rows}
    return [*({"path": str(p), "name": p.stem, "project": "all projects", "folder": ""} for p in sorted(own.glob("*.md")) if str(p) not in known), *rows]


def _file(base, name: str) -> Path:
    name = re.sub(r"[^\w .,()+-]", "", str(name or "")).strip(" .")[:60]
    if not name:
        raise ValueError("Give it a name.")
    return folder(base) / f"{name}.md"


def listing(base) -> list[dict]:
    """[{name, text, path, project}]: his and those that belong to one project."""
    out = []
    for f in _every(base):
        try:
            out.append({**f, "text": Path(f["path"]).read_text(encoding="utf-8", errors="replace"), "own": not f["folder"]})
        except OSError:
            continue
    return out


def save(base, name: str, text: str, was: str = "") -> None:
    text = str(text or "").replace("\r\n", "\n").strip()
    if not text:
        raise ValueError("Write down what is to be done.")
    if len(text) > LONGEST:
        raise ValueError(f"At most {LONGEST:,} characters.")
    file = _file(base, name)
    if file.stem != was and file.exists():
        raise ValueError("There is a flow with this name already.")
    file.parent.mkdir(parents=True, exist_ok=True)
    temp = file.with_suffix(".tmp")
    temp.write_text(text + "\n", encoding="utf-8")
    temp.replace(file)
    if was and was != file.stem:
        _file(base, was).unlink(missing_ok=True)


def remove(base, name: str) -> None:
    file = _file(base, name)
    if file.is_file():
        trash.put(base, file)


def named(base, message: str) -> list[dict]:
    """The flows whose name stands in his message: "do the flow weekly report", "use weekly report on ...". A name of one word counts only beside the word flow or workflow."""
    said, out = " ".join(re.findall(r"\w+", str(message).lower())), []
    for f in _every(base):
        name = " ".join(re.findall(r"\w+", f["name"].lower()))
        if not name or not re.search(rf"(?<!\w){re.escape(name)}(?!\w)", said):
            continue
        if " " in name or re.search(rf"\b(?:work ?)?flow (?:called |named )?{re.escape(name)}\b|\b{re.escape(name)} (?:work ?)?flow\b", said):
            out.append(f)
    return out[:3]


def under(base, message: str) -> str:
    """What the model is told below his message."""
    try:
        appdb.open_db(base)
        hits = named(base, message)
    except OSError:
        return ""
    return "".join(f" He means the job flow \"{f['name']}\": read the file {f['path']} first and follow it, one step after the other, as it stands there." for f in hits)


# ---------- his additions to the kinds of steps ----------
def _adds(base) -> Path:
    return Path(base) / "config" / "flow_adds.json"


def adds(base) -> dict:
    try:
        return {k: str(v) for k, v in json.loads(_adds(base).read_text(encoding="utf-8")).items() if k in plan_cards.CARDS and str(v).strip()}
    except (OSError, ValueError, AttributeError):
        return {}


def add(base, kind: str, text: str) -> None:
    if kind not in plan_cards.CARDS:
        raise ValueError("There is no such kind of step.")
    now = {**adds(base), kind: str(text or "").strip()[:4000]}
    file = _adds(base)
    file.parent.mkdir(parents=True, exist_ok=True)
    temp = file.with_suffix(".tmp")
    temp.write_text(json.dumps({k: v for k, v in now.items() if v}, ensure_ascii=False, indent=1), encoding="utf-8")
    temp.replace(file)


def kinds(base) -> list[dict]:
    mine = adds(base)
    return [{"id": k, "when": c["when"], "steps": c.get("steps") or [], "adds": mine.get(k, "")} for k, c in plan_cards.CARDS.items() if k not in HIDE]
