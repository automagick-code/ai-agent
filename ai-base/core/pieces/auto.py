"""Tools that are on become pieces by themselves: every MCP tool of a pack that is on, and the agent's own saved commands and scripts.
Nothing has to be made by hand; a card in config/pieces with the same name replaces one of these."""
from __future__ import annotations

import re

_FILEISH = re.compile(r"\b(?:file|path)\b|_path$|_file$|^path$|^file$", re.I)


def _slot(name: str, spec: dict, needed: bool) -> dict:
    about = " ".join(str(spec.get("description") or spec.get("title") or name.replace("_", " ")).split())[:140]
    if spec.get("enum"):
        about += " (one of: " + ", ".join(map(str, spec["enum"][:8])) + ")"
    kind = "file" if spec.get("type", "string") == "string" and _FILEISH.search(name) else "text"
    return {"type": kind, "about": about, "optional": not needed}


def from_schema(name: str, about: str, schema: dict, careful: bool = False) -> dict:
    props = {k: v for k, v in (schema.get("properties") or {}).items() if isinstance(v, dict)}
    need = set(schema.get("required") or [])
    slots = {("what_text" if k == "what" else k): _slot(k, v, k in need) for k, v in props.items() if re.fullmatch(r"\w+", k)}
    args = {k: "{" + ("what_text" if k == "what" else k) + "}" for k in props if re.fullmatch(r"\w+", k)}
    types = {k: v["type"] for k, v in props.items() if isinstance(v.get("type"), str) and v["type"] != "string"}
    return {"name": name, "about": " ".join(str(about or name).split())[:200], "in": {"what": {"type": "text", "about": "what exactly, in words"}, **slots},
            "out": "output", "do": {"tool": [{"tool": name, "args": args, "types": types, "ok": {"not": r"^\s*(?:error|failed)\b"}}]}, "by": "tool", "version": 1, "careful": careful}


def mcp_pieces(base) -> dict[str, dict]:
    from .. import mcp
    from . import knowhow
    out, know = {}, knowhow.load(base)
    for spec in mcp.pack_specs(base):
        f = spec["function"]
        out[f["name"]] = from_schema(f["name"], f.get("description", ""), f.get("parameters") or {})
        note = (know.get(f["name"]) or {}).get("note")
        if note:
            out[f["name"]]["about"] = (out[f["name"]]["about"].rstrip(". ") + ". " + note)[:400]
    return out


def own_tools(base) -> dict[str, dict]:
    """Saved commands and scripts (made with the tool called "tool"): op use, name, inputs."""
    from .. import cards, recipes
    cards.open_db(base)
    out = {}
    for row in recipes.listing(None, lambda key: None):
        card = row["card"]
        inputs = card.get("inputs") if isinstance(card.get("inputs"), dict) else {}
        slots = {k: _slot(k, {"description": str(v)}, True) for k, v in inputs.items() if re.fullmatch(r"\w+", str(k)) and k != "what"}
        out[row["name"]] = {"name": row["name"], "about": " ".join(str(card.get("about") or row["name"]).split())[:200],
                            "in": {"what": {"type": "text", "about": "what exactly, in words"}, **slots}, "out": "output", "by": "tool", "version": 1,
                            "do": {"tool": [{"tool": "tool", "args": {"op": "use", "name": row["name"], "inputs": {k: "{" + k + "}" for k in slots}}, "ok": {"not": r"^\s*(?:error|failed)\b"}}]}}
    return out


def pieces(base) -> dict[str, dict]:
    out = {}
    for make in (own_tools, mcp_pieces):
        try:
            out.update({n: c for n, c in make(base).items() if re.fullmatch(r"[A-Za-z][\w-]{1,80}", n)})
        except Exception:                             # a broken server or database must never take the other pieces away
            continue
    return out
