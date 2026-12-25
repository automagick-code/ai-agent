"""Why did the checker say "a part is missing" about something that was right? (12-24, run 160000, settle without 0.00.) The same question on the kept record, changed in one thing at a time; at the end it is asked for its reason.
Inbox: {"do":"compose","set":"lang","part":"why","use":{"from":"2026-12-24_160000/trips-trail.json","item":4,"calls":[39,65,69],"times":3}}"""
from __future__ import annotations

import collections
import json
import re
from pathlib import Path

from core import trail

WHY = {"type": "object", "required": ["state", "missing", "seen"], "properties": {"state": {"enum": list(trail.STATES)}, "missing": {"type": "string", "maxLength": 400}, "seen": {"type": "string", "maxLength": 300}}}


def run(app, ask, out: Path, only=(), stop=lambda: False, use=None, times: int = 1) -> None:
    use = use or {}
    d = json.loads((out.parent / use.get("from", "2026-12-24_160000/trips-trail.json")).read_text(encoding="utf-8"))
    item = next(i for i in d["items"] if i["id"] == use.get("item", 4))
    lines = ["# Why did the checker say so", "", f"item: {item['what']}", f"done when: {item['done_when']}"]
    for at in use.get("calls", [39, 65, 69]):
        rows = [r for r in d["rows"] if r["call"] <= at]
        kinds = {"as it was": (rows, {}),
                 "without the failed try to tick the list": ([r for r in rows if "app_note" not in r["text"]], {}),
                 "done when = what one SEES": (rows, {"done_when": "python main.py settle shows only lines with an amount above 0.00, for example Ann -> Bo 202.00 EUR"}),
                 "without done when": (rows, {"done_when": ""}), "as it was, but it may think first": (rows, {"think": True})}
        for name, (some, more) in kinds.items():
            said = collections.Counter()
            for _ in range(int(use.get("times", 3))):
                if stop():
                    return
                t = trail.Trail((lambda q, sh, sy: ask(q, sh, sy, True)) if more.get("think") else ask, window=32000)
                t.rows, t.calls = some, at
                got = t.ask_items([{**item, **more, "state": "not started"}], t.record(48000)).get(f"item_{item['id']}") or {}
                said[f"{got.get('state')} (line: {trail.cut(got.get('line'), 60)!r} of call {got.get('call')})"] += 1
            lines.append(f"- after call {at}, {name}: " + "; ".join(f"{n}x {x}" for x, n in said.items()))
            (out / "summary.md").write_text("\n".join(lines), encoding="utf-8")
        t = trail.Trail(ask, window=32000)
        t.rows = rows
        for _ in range(2):
            got = ask(f"To be done:\n{item['what']}\n    done when: {item['done_when']}\n\nWhat the worker did, oldest first:\n{t.record(48000)}\n\nHow does it stand after the last line? seen: what you saw of it above. missing: what exactly is still missing, \"\" when nothing. state: one of the four.", WHY, trail.SYSTEM)
            lines.append(f"- after call {at}, asked for its reason: {got.get('state')}. missing: {got.get('missing')} seen: {got.get('seen')}")
        (out / "summary.md").write_text("\n".join(lines), encoding="utf-8")
