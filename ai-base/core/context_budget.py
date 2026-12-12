"""Keeps a long tool session inside the model's context. Does nothing until it is getting full,
then trims hard (so the server's prompt cache is not broken on every step)."""
from __future__ import annotations

import json

START, TARGET = 0.70, 0.50     # begin trimming at 70% of context, trim down to about 50%
KEEP_RESULTS = 3               # newest tool results stay complete
SHORT = 300


def estimate(messages: list, specs: list | None = None) -> int:
    return int(len(json.dumps(messages)) + len(json.dumps(specs or []))) // 3


def _groups(messages: list) -> list[list]:
    """A tool request and its results must stay together."""
    groups: list[list] = []
    for m in messages:
        if m["role"] == "tool" and groups:
            groups[-1].append(m)
        else:
            groups.append([m])
    return groups


def fit(messages: list, specs: list, ctx: int | None) -> list:
    if not ctx or estimate(messages, specs) < ctx * START:
        return messages
    results = [i for i, m in enumerate(messages) if m["role"] == "tool"]
    old = set(results[:-KEEP_RESULTS])
    messages = [dict(m, content=m["content"][:SHORT] + "\n[trimmed. Run the tool again if you need it.]")
                if i in old and len(m["content"]) > SHORT + 60 else m for i, m in enumerate(messages)]
    head = [m for m in messages if m["role"] == "system"][:1]
    groups = _groups(messages[len(head):])
    goal = next((g for g in groups if g[0]["role"] == "user"), [])
    asked = next((g for g in reversed(groups) if g[0]["role"] == "user"), [])
    keep = [g for g in groups if g is not goal]
    dropped = False

    def build() -> list:
        note = [{"role": "user", "content": "[Older steps were removed to save space. Follow your plan.]"}] if dropped else []
        return head + goal + note + [m for g in keep for m in g]

    while estimate(build(), specs) > ctx * TARGET:
        victim = next((g for g in keep[:-2] if g is not asked), None)
        if victim is None:
            break
        keep = [g for g in keep if g is not victim]
        dropped = True
    return build()
