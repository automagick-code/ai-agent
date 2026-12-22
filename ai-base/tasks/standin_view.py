"""For tasks/standin.py: a model request as something to read, a reply in any shape as the server needs it, and what looks wrong at the end."""
from __future__ import annotations

import hashlib
import json
import re
import time
from collections import Counter
from pathlib import Path


def calls_of(reply: dict) -> list[dict]:
    return [{"index": i, "id": f"call_{time.time_ns()}_{i}", "type": "function",
             "function": {"name": c["name"], "arguments": c["arguments"] if isinstance(c["arguments"], str) else json.dumps(c["arguments"])}}
            for i, c in enumerate(reply["tool_calls"])]


def forced(body: dict) -> str:
    """"" = free to choose; else the tool (or "any") this reply must call: a real llama-server allows nothing else."""
    choice = body.get("tool_choice")
    if isinstance(choice, dict):
        return (choice.get("function") or {}).get("name") or "any"
    return "any" if choice == "required" else ""


def tidy(reply, play: str) -> dict:
    """Any way of writing a reply -> {"thinking", "content", "tool_calls": [{"name", "arguments"}]}; {PLAY} filled in."""
    if isinstance(reply, str):
        reply = {"content": reply}
    if isinstance(reply, list):
        reply = {"calls": reply}
    if "json" in reply:
        reply = dict(reply, content=json.dumps(reply["json"]))
    calls = [{"name": c[0], "arguments": c[1] if len(c) > 1 else {}} if isinstance(c, (list, tuple)) else
             {"name": c["name"], "arguments": c.get("arguments", {})} for c in reply.get("tool_calls") or reply.get("calls") or []]

    def fill(x):
        if isinstance(x, str):
            return x.replace("{PLAY}", play)
        if isinstance(x, dict):
            return {k: fill(v) for k, v in x.items()}
        return [fill(v) for v in x] if isinstance(x, (list, tuple)) else x
    return fill({"thinking": reply.get("thinking") or "", "content": reply.get("content") or "", "tool_calls": calls})


# ---------- a request as something to read ----------
def _key(m: dict) -> str:
    return hashlib.sha1(json.dumps([m.get("role"), m.get("content"), [c["function"] for c in m.get("tool_calls") or []]]).encode()).hexdigest()


def _tool_line(t: dict) -> str:
    f = t["function"]
    props = (f.get("parameters") or {}).get("properties") or {}
    need = set((f.get("parameters") or {}).get("required") or [])
    args = ", ".join(f"{k}{'' if k in need else '?'}: {v.get('type', '')}{' ' + '|'.join(map(str, v['enum'])) if v.get('enum') else ''}"
                     f"{' (' + v['description'] + ')' if v.get('description') else ''}" for k, v in props.items())
    return f"- {f['name']}({args})\n    {f.get('description', '')}"


def _fresh(text: str, seen: set) -> str:
    """The text without lines the model was sent a turn ago already (runs of 3 or more)."""
    out, held = [], []
    for line in text.splitlines() + [None]:
        if line is not None and line.strip() and line in seen:
            held.append(line)
            continue
        out += held if len(held) < 3 else [f"   (... {len(held)} lines as last time)"]
        held = []
        if line is not None:
            out.append(line)
    return "\n".join(out)


def render(n: int, body: dict, last: dict | None, cfg: dict) -> str:
    """The first request in full; after that only what is new since the one before (same kind)."""
    msgs, before = body["messages"], (last or {}).get("messages") or []
    out = [f"===== {cfg['name']} request {n:03} ({'the chat' if body.get('stream') else 'a question of the app, outside the chat'}) ====="]
    had, gone = Counter(_key(m) for m in before), 0
    new = []
    for m in msgs:
        if had[_key(m)] > 0:
            had[_key(m)] -= 1
        else:
            new.append(m)
    gone = sum(had.values())
    if last:
        out.append(f"({len(msgs) - len(new)} messages as before" + (f", {gone} earlier ones taken out or rewritten by the app" if gone else "") + ")")
    seen = {l for m in before if m.get("role") in ("user", "system") for l in str(m.get("content") or "").splitlines()}
    for m in new:
        text = str(m.get("content") or "")
        if last and m.get("role") in ("user", "system"):
            text = _fresh(text, seen)
        out.append(f"--- {m.get('role')}{' (tool answer)' if m.get('role') == 'tool' else ''}")
        if text:
            out.append(text)
        out += [f"CALL {c['function']['name']} {c['function']['arguments']}" for c in m.get("tool_calls") or []]
    tools, old = body.get("tools") or [], {json.dumps(t) for t in (last or {}).get("tools") or []}
    if tools:
        names = [t["function"]["name"] for t in tools]
        if [json.dumps(t) for t in tools] == [json.dumps(t) for t in (last or {}).get("tools") or []]:
            out.append(f"--- tools offered: as before ({', '.join(names)})")
        else:
            out += [f"--- tools offered: {', '.join(names)}", *[_tool_line(t) for t in tools if json.dumps(t) not in old]]
    shape = ((body.get("response_format") or {}).get("json_schema") or {}).get("schema")
    if shape:
        out.append("--- must answer with JSON of this shape: " + json.dumps(shape))
    if forced(body):
        out.append(f"--- FORCED: this reply must be a call of {forced(body)}")
    return "\n".join(out) + "\n"


# ---------- the end ----------
_NAMED = re.compile(r"(?<![\w/\\.])((?:[\w-]+[\\/])*[\w-]+\.(?:md|txt|rst|py|json|csv|html|toml))\b")
_MAKE = re.compile(r"\b(?:write|create|add|make|update|put|document|describe|explain|mention|bump|change)\b", re.I)


def suspect(steps: list, calls: list, shown: str, message: str, old: dict, now: dict) -> list[str]:
    """What the app told the user or wrote in its plan that the files do not bear out. Hints for the reader: each one needs a look."""
    out, edits = [], [c for c in calls if c["tool"] in ("write_file", "edit_file", "undo", "delete") and c["ok"]]
    changed = {n for n in {*old, *now} if old.get(n) != now.get(n)}
    for s in steps:
        mine = [c for c in calls if c.get("task_id") == s["id"]]
        if s["kind"] in ("write", "change") and s["done"] and s["sure"] in ("high", "medium") and not str(s["answer"]).startswith("ALREADY RIGHT") and not any(c in edits or c["changed"] for c in mine):
            named = any(Path(str(c["what"])).name.lower() in str(s["answer"]).lower() for c in edits)
            out += [] if named else [f"step \"{s['title'][:60]}\" counts as done ({s['sure']}), but no file was changed in it"]
    listed = re.search(r"Files changed: (.*)", shown)
    for name in (listed[1].split(", ") if listed else []):
        name = name.removesuffix(" (new)")
        if name in now and name not in changed:
            out.append(f"the app says {name} changed, but it is as it was")
    if re.search(r"don'?t (?:change|touch|edit)|leave the code", message, re.I):
        out += [f"{n} was changed though the user said not to" for n in sorted(changed)] if re.search(r"any files|the code", message, re.I) else []
    else:
        for part in re.split(r"[,;]\s|\.\s|\band\b|\bthen\b", message):
            if _MAKE.search(part):
                out += [f"the user asked for {n}; it was not written, and the app does not say so" for n in dict.fromkeys(_NAMED.findall(part))
                        if not any(c.endswith(n.replace("\\", "/")) for c in changed) and n not in shown.split("Checked by the app:")[-1]]
    if re.search(r"<tool_call>|<function=", shown):
        out.append("tool calls written as text were shown to the user")
    return list(dict.fromkeys(out))
