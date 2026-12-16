"""Keeps a conversation inside the model's context. Does nothing until it is getting full."""
from __future__ import annotations

import json
import re
from typing import Callable

KEEP_RESULTS = 3               # newest tool results stay complete
SHORT = 300


def estimate(messages: list, specs: list | None = None) -> int:
    return (len(json.dumps(messages)) + len(json.dumps(specs or []))) // 3


def _groups(messages: list) -> list[list]:
    """A tool request and its results stay together."""
    groups: list[list] = []
    for m in messages:
        if m["role"] == "tool" and groups:
            groups[-1].append(m)
        else:
            groups.append([m])
    return groups


def _calls(messages: list) -> dict:
    """call id -> "read_file db.py", so whatever is removed can be named."""
    names = {}
    for m in messages:
        for c in m.get("tool_calls") or []:
            call = c.get("function") or {}
            try:
                args = json.loads(call.get("arguments") or "{}")
                what = args.get("path") or args.get("command") or args.get("query") or args.get("url") or args.get("name") or ""
            except (ValueError, AttributeError):
                what = ""
            names[c.get("id")] = f"{call.get('name', 'tool')} {str(what)[:100]}".strip()
    return names


def _kind(name: str, content: str) -> int:
    """How early an old result goes: 0 a failed try, 1 something that can be read again, 2 the rest."""
    if re.match(r"\[\w+, call \d+: (FAILED|NOT RUN)", content):
        return 0
    content = re.sub(r"^\[\w+, call \d+: [^\]]*\]\n", "", content)
    if content.startswith("ERROR") or (content.startswith("exit code ") and not content.startswith("exit code 0")):
        return 0
    return 1 if name.startswith(("read_file", "list_folder", "search_files", "query_database", "web_", "code")) else 2


def fit(messages: list, specs: list, ctx: int | None, start: float = 0.70, keep_first: bool = True,
        summarize: Callable[[list], str] | None = None, keep: float = 0.15) -> list:
    """start = how full (0-1) before it acts; keep = how full it is after one cut (0.15: 70% -> 15%).
    A big, rare cut: the prompt's start changes, and is re-read, only once per cut.
    keep_first keeps the original request (agent jobs).
    summarize turns the removed messages into short notes; without it they are just dropped."""
    if not ctx or estimate(messages, specs) < ctx * start:
        return messages
    target = min(max(keep, 0.05), start)
    results = [i for i, m in enumerate(messages) if m["role"] == "tool"]
    names = _calls(messages)
    messages = list(messages)
    for kind in (0, 1, 2):          # old failed tries, then old file reads and searches, then other old output
        for i in results[:-KEEP_RESULTS]:
            m = messages[i]
            name = names.get(m.get("tool_call_id"), "this result")
            if len(m["content"]) > SHORT + 60 and _kind(name, m["content"]) == kind:
                messages[i] = dict(m, content=m["content"][:SHORT] + f"\n[the rest of {name} was removed to save "
                                   "space; run it again if you need it]")
        if estimate(messages, specs) <= ctx * target:
            return messages
    head = [m for m in messages if m["role"] == "system"][:1]
    groups = _groups([m for m in messages if m not in head])
    goal = next((g for g in groups if g[0]["role"] == "user"), []) if keep_first else []
    latest = next((g for g in reversed(groups) if g[0]["role"] == "user"
                   and not str(g[0].get("content", "")).startswith("[app note]")), [])
    keep = [g for g in groups if g is not goal]
    dropped: list[list] = []
    reserve = getattr(summarize, "reserve", None)
    placeholder = [{"role": "user", "content": "x" * (reserve(messages) * 3 if reserve else 2400)}]

    def build(note: list) -> list:
        return head + goal + note + [m for g in keep for m in g]

    while estimate(build(placeholder), specs) > ctx * target:
        victim = next((g for g in keep[:-2] if g is not latest), None)
        if victim is None:
            break
        keep = [g for g in keep if g is not victim]
        dropped.append(victim)
    if not dropped:
        return build([])
    summary = ""
    if summarize:
        try:
            summary = summarize([m for g in dropped for m in g]).strip()
        except Exception:                 # a failed summary must never stop the chat
            summary = ""
    text = ("[Notes on the older part of this conversation, which was removed to save space]\n" + summary
            if summary else "[Older messages were removed to save space. Follow your plan.]")
    gone = list(_calls([m for g in dropped for m in g]).values())
    if gone:
        text += "\n[Results no longer visible, run again only if needed: " + "; ".join(gone[-30:]) + "]"
    return build([{"role": "user", "content": text}])
