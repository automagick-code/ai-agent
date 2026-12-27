"""A tool's inputs: made small and plain for the model, explained for the card, and checked before a call is sent in vain."""
from __future__ import annotations

import difflib
import json
import re

# Characters nobody sees (zero width, reversed text, hidden "tag" letters): a way to hide orders in a text.
HIDDEN = re.compile("[\u200b-\u200f\u202a-\u202e\u2060-\u2069\ufeff\U000e0000-\U000e007f\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
TYPES = {"string": "text", "integer": "whole number", "number": "number", "boolean": "true/false", "array": "list", "object": "object"}
DEEP = 5


def plain(text, limit: int = 0) -> str:
    """One line, without hidden characters, at most so long (cut at the end of a sentence when that is near)."""
    text = " ".join(HIDDEN.sub("", str(text or "")).split())
    if not limit or len(text) <= limit:
        return text
    cut = text[:limit]
    stop = max(cut.rfind(". "), cut.rfind("; "))
    return (cut[:stop + 1] if stop > limit * 0.6 else cut.rsplit(" ", 1)[0]) + " ..."


def _follow(part, root: dict, deep: int = 0):
    """$ref inside the same schema, optional values (this or null) and allOf with one entry become the plain thing."""
    while isinstance(part, dict) and deep < 20:
        deep += 1
        ref = part.get("$ref")
        if isinstance(ref, str) and ref.startswith("#/"):
            found = root
            for key in ref[2:].split("/"):
                found = found.get(key.replace("~1", "/").replace("~0", "~")) if isinstance(found, dict) else None
            part = {**(found if isinstance(found, dict) else {}), **{k: v for k, v in part.items() if k != "$ref"}}
            continue
        for key in ("anyOf", "oneOf", "allOf"):
            rows = part.get(key)
            if isinstance(rows, list):
                rows = [r for r in rows if isinstance(r, dict) and r.get("type") != "null"]
                if len(rows) == 1:
                    part = {**rows[0], **{k: v for k, v in part.items() if k != key}}
                    break
        else:
            return part
    return part if isinstance(part, dict) else {}


def _type(part: dict) -> str:
    kind = part.get("type")
    if isinstance(kind, list):
        kind = next((k for k in kind if k != "null"), "")
    if kind in TYPES:
        return kind
    return "object" if "properties" in part else "array" if "items" in part else ""


def _bounds(part: dict) -> str:
    said = []
    for key, words in (("minimum", "at least"), ("maximum", "at most"), ("exclusiveMinimum", "more than"), ("exclusiveMaximum", "less than")):
        if isinstance(part.get(key), (int, float)) and not isinstance(part.get(key), bool):
            said.append(f"{words} {part[key]}")
    for key, words in (("maxLength", "at most {} characters"), ("minLength", "at least {} characters"), ("maxItems", "at most {} entries"), ("minItems", "at least {} entries")):
        if isinstance(part.get(key), int) and part[key] > (1 if key.startswith("min") else 0):
            said.append(words.format(part[key]))
    if part.get("default") not in (None, "", [], {}):
        said.append(f"default {json.dumps(part['default'], ensure_ascii=False)[:60]}")
    return ", ".join(said)


def for_model(schema: dict, words: int = 160) -> dict:
    """Only what llama-server turns into a grammar without trouble: type, properties, required, items, enum, description."""
    def small(part, deep: int) -> dict:
        part = _follow(part, schema)
        kind, out = _type(part), {}
        if kind:
            out["type"] = kind
        values = part.get("enum") if isinstance(part.get("enum"), list) else [part["const"]] if "const" in part else None
        if values and all(isinstance(v, (str, int, float, bool)) for v in values):
            out["enum"] = values[:60]
        text = "; ".join(x for x in (plain(part.get("description"), words), _bounds(part)) if x)
        if text:
            out["description"] = text
        if kind == "object" and isinstance(part.get("properties"), dict) and part["properties"] and deep < DEEP:
            out["properties"] = {str(k): small(v, deep + 1) for k, v in part["properties"].items()}
            need = [r for r in part.get("required") or [] if r in out["properties"]]
            if need:
                out["required"] = need
        if kind == "array":
            out["items"] = small(part.get("items") if isinstance(part.get("items"), dict) else {}, deep + 1) if deep < DEEP else {}
        return out
    made = small(schema if isinstance(schema, dict) else {}, 0)
    made.pop("description", None)
    return {"type": "object", "properties": made.get("properties") or {}, "required": made.get("required") or []}


def explain(schema: dict) -> dict[str, str]:
    """For the card: name -> what it is, in words."""
    top = _follow(schema if isinstance(schema, dict) else {}, schema)
    need, out = top.get("required") or [], {}
    for name, part in (top.get("properties") or {}).items():
        part = _follow(part, schema)
        said = [TYPES.get(_type(part), "anything"), "needed" if name in need else "may be left out"]
        if isinstance(part.get("enum"), list):
            said.append("one of " + ", ".join(map(str, part["enum"][:20])))
        said.append(_bounds(part))
        out[str(name)] = "; ".join(x for x in said if x) + (f". {plain(part.get('description'), 300)}" if part.get("description") else "")
    return out


# ---------- before a call ----------

def _turn(value, part: dict, name: str, notes: list):
    """A small model writes "5" for 5. What can only mean one thing is put right; the rest is said."""
    kind = _type(part)
    if isinstance(value, str):
        text = value.strip()
        if kind == "integer" and re.fullmatch(r"[+-]?\d+", text):
            value = int(text)
        elif kind == "integer" and re.fullmatch(r"0[xX][0-9a-fA-F]+", text):
            value = int(text, 16)
        elif kind == "number" and re.fullmatch(r"[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?", text):
            value = float(text) if re.search(r"[.eE]", text) else int(text)
        elif kind == "boolean" and text.lower() in ("true", "false", "yes", "no"):
            value = text.lower() in ("true", "yes")
        elif kind in ("array", "object"):
            try:
                made = json.loads(text)
            except ValueError:
                made = None
            if isinstance(made, list if kind == "array" else dict):
                value = made
            elif kind == "array" and text:
                value = [value]
    elif kind == "string" and isinstance(value, (int, float)):
        value = str(value).lower() if isinstance(value, bool) else str(value)
    elif kind == "string" and isinstance(value, (dict, list)):
        value = json.dumps(value, ensure_ascii=False)
    elif kind == "integer" and isinstance(value, float) and value == int(value):
        value = int(value)
    elif kind == "array" and isinstance(value, (int, float, dict)):
        value = [value]
    good = {"string": str, "integer": int, "number": (int, float), "boolean": bool, "array": list, "object": dict}.get(kind)
    if good and (not isinstance(value, good) or isinstance(value, bool) and kind != "boolean"):
        raise ValueError(f"{name} must be a {TYPES[kind]}, not {json.dumps(value, ensure_ascii=False)[:80]}.")
    values = part.get("enum")
    if isinstance(values, list) and values and value not in values:
        near = [v for v in values if str(v).lower() == str(value).lower()]
        if len(near) != 1:
            raise ValueError(f"{name} must be one of: {', '.join(map(str, values[:30]))}.")
        notes.append(f"{name} was sent as {near[0]}")
        value = near[0]
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        for key, bad in (("minimum", lambda a, b: a < b), ("maximum", lambda a, b: a > b)):
            if isinstance(part.get(key), (int, float)) and bad(value, part[key]):
                raise ValueError(f"{name} is {value}; it must be {'at least' if key == 'minimum' else 'at most'} {part[key]}.")
    if isinstance(value, str) and isinstance(part.get("maxLength"), int) and len(value) > part["maxLength"]:
        raise ValueError(f"{name} has {len(value)} characters; at most {part['maxLength']}. Shorten it and send it again.")
    return value


def ready(schema: dict, args: dict) -> tuple[dict, list[str]]:
    """(the inputs as they are sent, what was put right). ValueError: what is wrong, before the server is asked."""
    top = _follow(schema if isinstance(schema, dict) else {}, schema)
    parts = top.get("properties") if isinstance(top.get("properties"), dict) else {}
    need, notes, out = [str(r) for r in top.get("required") or []], [], {}
    for name, value in args.items():
        if name not in parts and parts:
            free = [p for p in parts if p not in args]
            near = [p for p in free if p.lower().replace("_", "") == name.lower().replace("_", "")] or difflib.get_close_matches(name, free, 1, 0.8)
            if near:
                notes.append(f"{name} was sent as {near[0]}")
                name = near[0]
            elif top.get("additionalProperties") is False:
                raise ValueError(f"There is no input called {name}. The inputs are: {', '.join(parts)}.")
        part = _follow(parts.get(name), schema)
        if value is None and name not in need:
            continue                              # "nothing" for an input that may be left out: leave it out
        out[name] = _turn(value, part, name, notes) if value is not None else value
    missing = [n for n in need if n not in out]
    if missing:
        words = explain(schema)
        raise ValueError("Missing: " + "; ".join(f"{n} ({words.get(n, 'needed')[:160]})" for n in missing) + ". Send the call again with it.")
    return out, notes
