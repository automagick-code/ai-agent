"""HIS OWN WORDS FOR A TOOL, and the job flow it follows (his word 12-27 00:58: "there's nowhere to put a workflow in a web search", "I don't see anywhere I can edit these tools").
config/tool_words.json {tool: his words, or [{text, when, of}]}; which flow belongs to what stands in flows.py (uses).
When a line counts (his word 12-27 16:00): always and in one project = behind the tool's description, so the model reads it in every new chat, a chat under way keeps what it began with; for one role = beside the words of that role (role_cards.extras); when certain words stand in his message = below that message."""
from __future__ import annotations

import json
import re
from pathlib import Path

from . import flows

MOST, LINES = 2000, 20
WHEN = ("always", "project", "role", "words")


def _file(base) -> Path:
    return Path(base) / "config" / "tool_words.json"


def _lines(value) -> list[dict]:
    """A text alone (before 12-27) counts always."""
    rows = value if isinstance(value, list) else [{"text": value}]
    return [{"text": str(r.get("text")).strip(), "when": r["when"] if r.get("when") in WHEN else "always", "of": str(r.get("of") or "").strip()[:300]} for r in rows if isinstance(r, dict) and str(r.get("text") or "").strip()][:LINES]


def lines(base) -> dict:
    """{tool: [{text, when, of}]}; of: the number of a project, the id of a role, or words with a comma between them."""
    try:
        return {str(k): got for k, v in json.loads(_file(base).read_text(encoding="utf-8")).items() if (got := _lines(v))}
    except (OSError, ValueError, AttributeError):
        return {}


def put(base, name: str, text) -> None:
    """text: his words, or a list of lines. "" = none."""
    rows = _lines(text)
    if any(len(r["text"]) > MOST for r in rows):
        raise ValueError(f"At most {MOST} letters: the model reads this in every chat. Put longer things into a job flow and choose it here.")
    if (bad := next((r for r in rows if r["when"] != "always" and not r["of"]), None)):
        raise ValueError({"project": "Choose the project.", "role": "Choose the role.", "words": "Write the words that must stand in your message."}[bad["when"]])
    now = {**lines(base), str(name): rows}
    file = _file(base)
    file.parent.mkdir(parents=True, exist_ok=True)
    temp = file.with_suffix(".tmp")
    temp.write_text(json.dumps({k: v[0]["text"] if len(v) == 1 and v[0]["when"] == "always" else v for k, v in now.items() if v}, ensure_ascii=False, indent=1), encoding="utf-8")
    temp.replace(file)


def add(base, specs: list[dict], project: int | None = None) -> list[dict]:
    """What counts in the whole chat. "Only for Main" is every chat too: its text stands at the start of each."""
    words, out = lines(base), []
    for s in specs:
        name = s["function"]["name"]
        mine = " ".join(r["text"] for r in words.get(name, []) if r["when"] == "always" or (r["when"], r["of"]) in (("role", "main"), ("project", str(project))))
        more = " ".join(filter(None, (f"The user's own words for this tool: {mine}" if mine else "", flows.way_for(base, f"tool:{name}"))))
        out.append(dict(s, function=dict(s["function"], description=f"{s['function']['description']} {more}")) if more else s)
    return out


def for_role(base, role: str) -> str:
    return "\n".join(f"For the tool {name}: {r['text']}" for name, rows in lines(base).items() for r in rows if r["when"] == "role" and r["of"] == role)


def under(base, message: str, names) -> str:
    """Below his message: the lines whose words stand in it, for the tools (names) this chat has."""
    hits = [f"for the tool {name}: {r['text']}" for name, rows in lines(base).items() if name in names for r in rows if r["when"] == "words"
            and any(re.search(rf"(?<!\w){re.escape(w)}(?!\w)", str(message), re.I) for w in map(str.strip, re.split(r"[,\n]", r["of"])) if w)]
    return f"\n\n(The user's own words {'; '.join(hits)})" if hits else ""
