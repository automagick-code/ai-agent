"""HIS OWN WORDS FOR A TOOL, and the job flow it follows (his word 12-27 00:58: "there's nowhere to put a workflow in a web search", "I don't see anywhere I can edit these tools").
config/tool_words.json {tool: his words}; which flow belongs to what stands in flows.py (uses). Both go behind the tool's description, so the model reads them in every new chat; a chat under way keeps what it began with."""
from __future__ import annotations

import json
from pathlib import Path

from . import flows

MOST = 2000


def _file(base) -> Path:
    return Path(base) / "config" / "tool_words.json"


def load(base) -> dict:
    try:
        return {str(k): str(v) for k, v in json.loads(_file(base).read_text(encoding="utf-8")).items() if str(v).strip()}
    except (OSError, ValueError, AttributeError):
        return {}


def put(base, name: str, text: str) -> None:
    text, now = str(text or "").strip(), load(base)
    if len(text) > MOST:
        raise ValueError(f"At most {MOST} letters: the model reads this in every chat. Put longer things into a job flow and choose it here.")
    now[str(name)] = text
    file = _file(base)
    file.parent.mkdir(parents=True, exist_ok=True)
    temp = file.with_suffix(".tmp")
    temp.write_text(json.dumps({k: v for k, v in now.items() if v}, ensure_ascii=False, indent=1), encoding="utf-8")
    temp.replace(file)


def add(base, specs: list[dict]) -> list[dict]:
    words, out = load(base), []
    for s in specs:
        name = s["function"]["name"]
        more = " ".join(filter(None, (f"The user's own words for this tool: {words[name]}" if name in words else "", flows.way_for(base, f"tool:{name}"))))
        out.append(dict(s, function=dict(s["function"], description=f"{s['function']['description']} {more}")) if more else s)
    return out
