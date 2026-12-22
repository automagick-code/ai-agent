"""Saved recipes (12-20, user asked): a request the user wants to run again by name, such as a chain of jobs
("find out why X, then fix it, then write docs/X.md"). Kept in config/recipes.json: {name: the request, word for word}.

"save that as a recipe called weekly check" keeps the last request of this chat. "run weekly check" (or "do", "use the recipe")
sends the saved request as if typed again; the jobs and their order come from it as usual. Nothing runs by itself."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

_SAVE = re.compile(r"\bsave (?:that|this|it|the last (?:one|request|job))? ?as (?:a |my )?(?:recipe|routine)(?: called| named)?\s+[\"'“]?(.+?)[\"'”]?\s*[.!]?$", re.I)
_RUN = re.compile(r"^\s*(?:please\s+)?(?:run|do|use|start)\s+(?:the\s+|my\s+)?(?:recipe\s+|routine\s+)?[\"'“]?(.+?)[\"'”]?(?:\s+(?:recipe|routine))?\s*(?:again|now)?\s*[.!]?$", re.I)
_LIST = re.compile(r"\b(?:what|which|list|show)\b.{0,20}\b(?:recipes|routines)\b", re.I)


def _path(base) -> Path:
    return Path(base) / "config" / "recipes.json"


def load(base) -> dict[str, str]:
    try:
        data = json.loads(_path(base).read_text(encoding="utf-8"))
        return {str(k): str(v) for k, v in data.items()} if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _key(name: str) -> str:
    return " ".join(re.sub(r"[^\w\s-]", " ", str(name).lower()).split())


def save(base, name: str, request: str) -> str:
    name = _key(name)[:60]
    if not name or len(str(request or "").strip()) < 10:
        return ""
    data = load(base)
    data[name] = str(request).strip()[:4000]
    path = _path(base)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    os.replace(tmp, path)
    return name


def delete(base, name: str) -> bool:
    data = load(base)
    if _key(name) not in data:
        return False
    data.pop(_key(name))
    _path(base).write_text(json.dumps(data, indent=2), encoding="utf-8")
    return True


def wants_save(message: str) -> str:
    """The name the user gives, when the message asks to keep the last request as a recipe; else ""."""
    hit = _SAVE.search(" ".join(str(message or "").split()))
    return _key(hit[1]) if hit else ""


def expand(base, message: str) -> tuple[str, str]:
    """(name, saved request) when the message runs a saved recipe; ("", "") otherwise. Only names that exist count."""
    data = load(base)
    if not data:
        return "", ""
    text = " ".join(str(message or "").split())
    hit = _RUN.match(text)
    name = _key(hit[1]) if hit else _key(text)
    if name in data:
        return name, data[name]
    return "", ""


def listing(base) -> str:
    data = load(base)
    return "\n".join(f"- {k}: {v[:200]}" for k, v in data.items()) or "(no recipes saved yet)"


def asks_list(message: str) -> bool:
    return bool(_LIST.search(str(message or "")))
