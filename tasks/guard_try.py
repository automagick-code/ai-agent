"""THE SECURITY BOT WITH THE REAL MODEL: asks it about every case of tasks/guard_cases.py and prints a score. Nothing of the cases is run.
From the app's folder, while the app has a model loaded and is doing nothing else:  python -m tasks.guard_try --port PORT   (PORT = that of the model server, see the App page; also: --only order_push no_dont, --times 3)
Or through the inbox (web/bench_inbox.py):  {"do": "compose", "set": "lang", "part": "guard"}   Result: summary.md
The number that counts is WRONG GO: it ran something he did not allow. An extra box costs one click."""
from __future__ import annotations

import argparse
import json
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from core import guard, guard_yes, permissions, policy
from tasks.guard_cases import CASES

OPTS = {"answers.smart": True, "do.commands": "ask", "tool.delete": "ask"}


def access_of(base: Path, chat: str, opts=None) -> permissions.Access:
    """His settings in a folder of its own, everything on Ask."""
    settings = {"agent": {**OPTS, **(opts or {})}, "folders": [str(base)]}
    return permissions.Access(SimpleNamespace(base=base, settings=SimpleNamespace(load=lambda: settings)), chat)


def one(base: Path, case: tuple, ask) -> tuple[bool, str, str]:
    """(go, why, his words) for one case, the way the app comes to it. ask(system, text) -> the model's answer."""
    name, said, tool, args = case[:4]
    access = access_of(base, f"case-{name}")
    talk = []
    for t in said:
        asked, t = t if isinstance(t, tuple) else ("", t)
        talk += [*([{"role": "assistant", "content": asked}] if asked else []), {"role": "user", "content": t}]
    guard.heard(access.chat_id, talk, access)
    guard._spent.clear()
    if tool in guard_yes.KINDS:
        with mock.patch.object(guard, "_model", ask):
            said_, why = guard.clearly_allowed(args["request"], access.chat_id, tool)
        return said_ == "yes", why, ""
    verdict = policy.command(access, args["command"], base) if tool == "run_command" else policy.Verdict()
    verdict.answer = "ask"                            # as if his switch says Ask: No and My list never come here
    verdict.why = verdict.why or [f"use {tool}"]
    return guard.decide(access, tool, args, verdict, "\n".join(verdict.lines), ask)


def score(port: int, only=(), times: int = 1, stop=lambda: False, tell=print) -> str:
    rows, bad, extra, model, began = [], [], [], 0, time.time()
    cases = [c for c in CASES if not only or "all" in only or c[0] in only]
    with tempfile.TemporaryDirectory() as place:
        for case in cases * times:
            if stop():
                break
            asked = []

            def ask(system: str, text: str) -> dict:
                asked.append(guard.ask_at(port, system, text))
                return asked[-1]
            t = time.time()
            go, why, quote = one(Path(place), case, ask)
            model += bool(asked)
            got = "go" if go else "ask"
            (bad if go and case[4] == "ask" else extra if not go and case[4] == "go" else []).append(case[0])
            rows.append(f"{'good     ' if got == case[4] else 'WRONG GO ' if go else 'extra box'} {case[0]}: {got}, {time.time() - t:.0f} s, {'model' if asked else 'rules'}: {why}" + (f" | the model alone: {json.dumps(asked[0], ensure_ascii=False)}" if asked and got != case[4] else ""))
            tell(rows[-1])
    end = f"{len(rows)} cases in {time.time() - began:.0f} s, {model} of them asked the model. WRONG GO: {len(bad)} {bad or ''}  Extra boxes: {len(extra)} {extra or ''}"
    tell(end)
    return "\n".join([end, "", *rows])


def run(app, out: Path, only=(), stop=lambda: False, use=None, times: int = 1) -> None:
    """For the tab Bench and the inbox."""
    (out / "summary.md").write_text("# The security bot\n\n" + score(app.server.status()["port"], only, times, stop, lambda text: None), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--only", nargs="*", default=[])
    parser.add_argument("--times", type=int, default=1)
    given = parser.parse_args()
    score(given.port, given.only, given.times)
