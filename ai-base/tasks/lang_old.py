"""The same jobs, once through the real chat as it is without the new way ("old") or with it ("new"): is it better? Same folder, same look at the result. He would say yes to a plan, so the test does.
Inbox: {"do": "compose", "set": "lang", "part": "old" | "new", "only": [..]}."""
from __future__ import annotations

import os
import re
import time
from pathlib import Path

from core import approvals, goals
from core.loops.engine import Stopped
from tasks import lang_fresh, lang_fresh2, lang_fresh3, lang_gate, lang_try
from tasks.lang_chat import AppHere

MOST = 600                                            # seconds for one job


def play(app, out: Path, only=(), stop=lambda: False, way: str = "old") -> list[dict]:
    from web import api_agent
    rows, own = [], {**lang_fresh.JOBS, **lang_fresh2.JOBS, **lang_fresh3.JOBS}
    os.environ["LOCAL_AGENT_QUIET"] = "1"
    try:
        for name in only or own:
            if stop():
                break
            message, _files, begin, look, _trail, *rest = own[name]
            more = rest[0] if rest else {}
            w, t0, wrong, trails, got = lang_gate.world(app, name, own), time.time(), "", [], {"text": "", "is": "done"}
            for word, value in (begin(w) if callable(begin) else {}).items():
                message = message.replace(word, value)
            w.start = {p.relative_to(w.root).as_posix(): lang_gate.read(w.root, p.relative_to(w.root).as_posix()) for p in w.root.rglob("*") if p.is_file()}
            base = out / f"{name}-app"
            (base / "config").mkdir(parents=True, exist_ok=True)
            settings = {**app.settings.load(), "folders": [str(w.root)], "any_folder": False, "permissions": {}, "long_task": True, "projects_folder": str(w.root)}
            settings["agent"] = {**(settings.get("agent") or {}), **lang_try.STRICT, "lang.way": way, "plan.on": True}
            here, chat, talk = AppHere(app, base, settings), f"lang{int(time.time())}", []
            try:
                text, all_said = f"In {w.root}: {message}", []         # the old way must be told where (12-23: without it "the project folder is not known", and that was the test's fault)
                for turn in range(5):                 # a question of the app is answered as the test's user would
                    talk.append({"role": "user", "content": text})
                    said = ""
                    for ev in api_agent.run(here, app.server.status()["port"], list(talk), None, chat):
                        if stop():
                            raise Stopped()
                        if ev.get("type") == "approve":
                            w.said.append(str(ev.get("summary")))
                            approvals.answer(str(ev.get("id")), True)
                        elif ev.get("type") == "content":
                            said += ev.get("text", "")
                        elif ev.get("type") == "tool":
                            said = ""
                            trails.append(f"[{ev.get('name')}] {str(ev.get('result'))[:300]}")
                        elif ev.get("type") == "error":
                            said += f"(ERROR {ev.get('message')})"
                        if time.time() - t0 > MOST:
                            wrong = f"not finished after {MOST} s"
                            break
                    all_said.append(said.strip())
                    talk.append({"role": "assistant", "content": said.strip()})
                    trails.append(f"HE: {text}\nIT: {said.strip()[:1500]}\n")
                    asks = re.search(r"Is this what you want\?|Say \*\*yes\*\*|\?\s*$|\(yes / |leave it", said[-900:])
                    if wrong or not asks:
                        break
                    w.said.append(said[-600:])
                    text = "yes" if re.search(r"Is this what you want|\*\*yes\*\*|yes / ", said) else str((more.get("user") or (lambda q, c: "do what you think is best"))(said, ()) or "do what you think is best")
                got["text"] = "\n".join(all_said)
                wrong = wrong or "; ".join(k for k, v in look(w, got).items() if not v)
            except Stopped:
                wrong = "stopped"
            except Exception as exc:
                wrong = f"BROKE: {type(exc).__name__}: {exc}"
            finally:
                goals.open_for(app.base, "")
                for end in w.end:
                    try:
                        end()
                    except Exception:
                        pass
            rows.append({"name": name, "ok": not wrong, "wrong": wrong, "seconds": round(time.time() - t0), "asked": len(talk) // 2, "trail": "\n".join(trails), "got": f"in {w.root}"})
            lang_try.report(out, f"The same jobs in the real chat, the {way} way", rows)
    finally:
        os.environ.pop("LOCAL_AGENT_QUIET", None)
    return rows
