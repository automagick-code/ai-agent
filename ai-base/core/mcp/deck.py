"""Every tool of an MCP server is one of the app's own cards (kind "mcp"), and a server is a pack of them.

The card keeps the wording the user accepted ("def"). What the server says now is in config/mcp_seen.json. When the two differ the tool
is off until the user accepts the new wording: a server can otherwise slip new orders into a description that was fine yesterday."""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from agent_memory import db

from .. import cards
from ..store import JsonStore
from . import config, schema

MARK = "__"                      # <server>__<tool>: a dot is not allowed in a tool's name for the model
_seen_cache: dict[str, tuple] = {}


def model_name(server: str, tool: str) -> str:
    """At most 64 letters, digits, _ and -. A name that had to be changed gets a short code, so two never become one."""
    plain = re.sub(r"[^A-Za-z0-9_-]+", "_", tool)
    name = f"{server}{MARK}{plain}"
    if plain != tool or len(name) > 64:
        name = f"{name[:58]}_{hashlib.sha256(tool.encode('utf-8', 'replace')).hexdigest()[:5]}"
    return name


def looks_mcp(name) -> bool:
    return MARK in str(name or "")


# ---------- what the servers say now ----------

def _store(base: Path) -> JsonStore:
    return JsonStore(base / "config" / "mcp_seen.json")


def seen(base: Path) -> dict[str, dict]:
    path = base / "config" / "mcp_seen.json"
    try:
        stat = path.stat()
        mark = (stat.st_mtime_ns, stat.st_size)
    except OSError:
        return {}
    have = _seen_cache.get(str(path))
    if not have or have[0] != mark:
        have = _seen_cache[str(path)] = (mark, _store(base).load())
    return have[1]


def _def(tool: dict) -> dict:
    return {k: tool.get(k) or ("" if k != "inputSchema" else {}) for k in ("title", "description", "inputSchema")}


def _same(a, b) -> bool:
    return json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


# ---------- the cards ----------

def card_of(name: str) -> dict | None:
    """The tool's own card (not a project's additions to it)."""
    return next((r for r in cards.find(name, None, exact=True) if r["kind"] == "mcp"), None)


def _last_gone(name: str) -> dict | None:
    with db.conn() as c:
        row = c.execute("SELECT card FROM tool_cards WHERE name=? AND kind='mcp' AND project_id IS NULL AND status='gone' ORDER BY id DESC LIMIT 1", (name,)).fetchone()
    return json.loads(row["card"]) if row else None


def _facts(server: str, tool: dict) -> dict:
    said = tool["description"] or tool["title"] or tool["name"]
    return {"server": server, "tool": tool["name"], "about": schema.plain(said, 300), "inputs": schema.explain(tool["inputSchema"]), "def": _def(tool)}


def sync(base: Path, server: str, tools: list[dict]) -> dict:
    """After every tools/list. New tools get a card; changed ones are only written down. Returns what is new, changed and gone."""
    cards.open_db(base)
    now, out = {}, {"new": [], "changed": [], "gone": []}
    for tool in tools:
        name = model_name(server, tool["name"])
        now[name] = dict(_def(tool), name=tool["name"], annotations=tool.get("annotations") or {})
        row = card_of(name)
        if not row:
            old = _last_gone(name)
            facts = dict(_facts(server, tool), **({"def": old["def"]} if old and old.get("def") else {}))       # removing a card is not accepting a change
            row = cards.save(name, "mcp", facts, "found on the server", "", "the app", None, "kept")
            out["new"].append(name)
        if not _same(row["card"].get("def"), _def(tool)):
            out["changed"].append(name)
    out["gone"] = [r["name"] for r in rows(server) if r["name"] not in now]
    if not _same(seen(base).get(server), now):
        _store(base).update(**{server: now})
    return out


def rows(server: str | None = None) -> list[dict]:
    return [r for r in cards.every(None) if r["kind"] == "mcp" and r["project_id"] is None and (server is None or r["card"].get("server") == server)]


def state(base: Path, row: dict) -> str:
    """ok, changed (since the user accepted it) or gone (the server has it no more)."""
    now = seen(base).get(str(row["card"].get("server")), {}).get(row["name"])
    if not now:
        return "gone"
    return "ok" if _same(row["card"].get("def"), _def(now)) else "changed"


def accept(base: Path, name: str) -> str:
    """The user read the new wording and says it is fine."""
    row = card_of(name)
    now = seen(base).get(str((row or {}).get("card", {}).get("server")), {}).get(name)
    if not row or not now:
        raise ValueError("This tool is not on the server any more.")
    card = dict(row["card"], **_facts(row["card"]["server"], dict(now)))
    made = cards.save(name, "mcp", card, "the server changed its description or inputs; accepted", "", "user", None, "kept")
    return f"{name}: accepted (version {made['version']})."


def difference(base: Path, row: dict) -> list[str]:
    """What changed, in words, for the page."""
    now = seen(base).get(str(row["card"].get("server")), {}).get(row["name"]) or {}
    old, out = row["card"].get("def") or {}, []
    for part, word in (("title", "Title"), ("description", "Description")):
        if (old.get(part) or "") != (now.get(part) or ""):
            out.append(f"{word} was: {old.get(part) or '(empty)'}\n{word} is now: {now.get(part) or '(empty)'}")
    a, b = schema.explain(old.get("inputSchema") or {}), schema.explain(now.get("inputSchema") or {})
    out += [f"New input {k}: {v}" for k, v in b.items() if k not in a] + [f"Input {k} is gone" for k in a if k not in b]
    out += [f"Input {k} was: {a[k]}\nInput {k} is now: {b[k]}" for k in a if k in b and a[k] != b[k]]
    return out or ["The technical description of its inputs changed."]


def limit_of(name: str, conf: dict, opt, project_id=None) -> tuple[float, str]:
    """(seconds, who set it): the tool's own, else the server's, else the app's."""
    own = cards.merged(name, project_id)["with"].get("seconds")
    for value, whose in ((own, "tool"), (conf.get("seconds"), "server"), (opt("mcp.seconds"), "app")):
        try:
            if value and float(value) > 0:
                return float(value), whose
        except (TypeError, ValueError):
            continue
    return 120.0, "app"


def set_limit(name: str, value) -> None:
    """The user's time limit for one tool. Empty = the server's again."""
    row = card_of(name)
    if not row:
        raise ValueError(f"There is no tool called {name}.")
    use = {k: v for k, v in (row["card"].get("with") or {}).items() if k != "seconds"}
    text = str(value if value is not None else "").strip()
    if text:
        use["seconds"] = config.seconds(text)
    card = {k: v for k, v in row["card"].items() if k != "with"} | ({"with": use} if use else {})
    if not _same(card, row["card"]):
        cards.save(name, "mcp", card, f"time limit {use['seconds']} seconds" if text else "time limit: as the server", "", "user", None, "kept")


def spec(row: dict, opt) -> dict:
    """As the model gets it: a short description, simple inputs. The full text stays on the card."""
    card = row["card"]
    made = card.get("def") or {}
    about = schema.plain(made.get("description") or made.get("title") or card.get("tool"), int(opt("mcp.words")))
    return {"type": "function", "function": {"name": row["name"], "description": about, "parameters": schema.for_model(made.get("inputSchema") or {})}}


def forget(base: Path, server: str) -> list[str]:
    """The server was removed: its cards go (their history stays in the database)."""
    names = []
    for row in rows(server):
        names.append(row["name"])
        for one in cards.every():
            if one["name"] == row["name"]:
                cards.remove(one["id"])
    data = _store(base).load()
    if data.pop(server, None) is not None:
        _store(base).save(data)
    return names
