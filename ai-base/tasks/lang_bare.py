"""THE FREE RUN: the model alone with ordinary tools, on the same jobs and with the same hidden checks as our own way (tasks/lang_code.py). No steps, no plan, no gates, no made-up check, no advice after a call.
Inbox: {"do": "compose", "set": "lang", "part": "bare", "only": [..], "use": {"minutes": 10, "calls": 40}}. Result: logs/compose/<time>/summary.md, and each run whole, word for word, in <job>.md.
The only limits: it changes nothing outside of its test folder, never stops a program, installs and sends nothing, and it has so many minutes and calls. What his settings would ask is answered yes and noted."""
from __future__ import annotations

import json
import re
import time
import urllib.request
from pathlib import Path

from core import agent_tools, today
from core.lang import app as lang_app
from core.lang import tools as lang_tools
from core.lang.tools import NotRun
from core.options import PLACES
from tasks import lang_code, lang_steps, lang_try
from tasks.lang_gate import read

NAMES = ("list_folder", "read_file", "search_files", "find_files", "write_file", "edit_file", "delete", "run_command")
HIDE = {"why", "env", "path_", "background"}
SYSTEM = "You are a coding assistant on the user's Windows PC. You work in the folder {root} and nowhere else. Do what the user asks, using your tools. When you are finished, tell the user in a few plain sentences what you did or found."
ASK = "If the request is unclear, can be meant in more than one way, or does not fit what you find in the files, do not guess and do not go on thinking about it: ask the user one short question and stop there. If it is clear, just do it."      # his idea of 12-24 11:17
PEEK = re.compile(r"ai-agent|lang_code|_lang[\\/]|\.\.[\\/]", re.I)          # the answers lie there


class OutOfTime(Exception):
    pass


def specs() -> list[dict]:
    """The app's own tools, without the parts that belong to its gates."""
    out = []
    for _action, spec in agent_tools.SPECS:
        f = spec["function"]
        if f["name"] in NAMES:
            props = {k: v for k, v in f["parameters"]["properties"].items() if k not in HIDE and not (f["name"] == "run_command" and k == "path")}
            about = re.sub(r"\s*(?:background true:.*?\(see program\)\.|env: \{.*?\}\.|path: folders added to PATH\.)", "", f["description"].replace(agent_tools.WHY, "")).strip()
            out.append({"type": "function", "function": {"name": f["name"], "description": about, "parameters": {"type": "object", "required": f["parameters"]["required"], "properties": props}}})
    return out


def answer(port: int, messages: list, tools: list, end: float, stop) -> dict:
    """One turn of the model, read as it comes, so the clock and Stop end it at once."""
    body = {"messages": messages, "tools": tools, "stream": True, "max_tokens": 16000, "id_slot": 0, "chat_template_kwargs": {"enable_thinking": True}}
    request = urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}, method="POST")
    said = {"text": "", "think": "", "calls": {}, "why": "", "timings": {}}
    with urllib.request.urlopen(request, timeout=max(5, end - time.time())) as response:
        for raw in response:
            if stop():
                raise lang_app.Stopped()
            if time.time() > end:
                raise OutOfTime()
            line = raw.decode("utf-8", "replace").strip()
            if not line.startswith("data:") or line == "data: [DONE]":
                continue
            part_ = json.loads(line[5:])
            said["timings"] = part_.get("timings") or said["timings"]
            choice = (part_.get("choices") or [{}])[0]
            delta = choice.get("delta") or {}
            said["text"] += delta.get("content") or ""
            said["think"] += delta.get("reasoning_content") or ""
            for part in delta.get("tool_calls") or []:
                call = said["calls"].setdefault(part.get("index", 0), {"id": "", "name": "", "arguments": ""})
                call["id"] = part.get("id") or call["id"]
                call["name"] += (part.get("function") or {}).get("name") or ""
                call["arguments"] += (part.get("function") or {}).get("arguments") or ""
            said["why"] = choice.get("finish_reason") or said["why"]
    said["calls"] = [said["calls"][k] for k in sorted(said["calls"])]
    return said


def do(box, call: dict, end: float, asked: list) -> str:
    """Runs one call as it is. What the settings would ask is allowed and written down; a plain no stays a no."""
    name = call["name"]
    try:
        args = json.loads(call["arguments"] or "{}")
    except ValueError as exc:
        return f"error: the arguments are no JSON: {exc}"
    if name not in NAMES or not isinstance(args, dict):
        return f"error: there is no tool {name}"
    card, desk = {"name": name, "kind": "tool"}, box.desk
    args = {k: v for k, v in args.items() if k not in HIDE}
    if name == "run_command":
        args = {k: v for k, v in args.items() if k in ("command", "cwd", "seconds")}
        command = str(args.get("command") or "")
        if re.search(r"\b(?:taskkill|tskill|Stop-Process|spps|pkill|killall)\b|(?:^|[;&|]\s*)kill\s+-?\w", command, re.I):
            return "error: stopping programs is not allowed"
    try:
        if name == "run_command":
            box.protect(command)
        question = desk.gate(name, dict(args))
        if question:
            asked.append(str(question.get("summary"))[:200])
    except NotRun as exc:
        if not str(exc).startswith("Think twice"):
            return f"error: {exc}"
        asked.append(str(exc)[19:219])
    except Exception as exc:
        return f"error: {exc}"
    if name == "run_command":
        if lang_tools.PORTABLE:
            args["command"] = lang_tools.beside(command)                    # else no program of several files starts here at all
        try:
            seconds = int(args.get("seconds") or 60)
        except (TypeError, ValueError):
            seconds = 60
        args.update(env={"PYTHONDONTWRITEBYTECODE": "1"}, seconds=max(1, min(seconds, 180, int(end - time.time()) + 1)))
    try:
        return str(desk.execute(name, args))
    except Exception as exc:
        return f"error: {exc if isinstance(exc, ValueError) else f'{type(exc).__name__}: {exc}'}"


def free(port: int, box, root: Path, wish: str, minutes: float, most: int, stop, log, rule: str = "", watch=None) -> dict:
    """watch(said, [(call, answer)]): told after every turn, says nothing to the model (tasks/lang_trail.py). The whole loop: ask, run what it calls, ask again, until it says something without a call."""
    end = time.time() + minutes * 60
    messages = [{"role": "system", "content": "\n".join([SYSTEM.format(root=root), *([rule] if rule else []), today.say(), *lang_tools.house()])}, {"role": "user", "content": wish}]
    out = {"how": "finished", "text": "", "calls": 0, "turns": 0, "asked": [], "peek": []}
    log(f"## What it was told\n{messages[0]['content']}\n\n## The job\n{wish}\n")
    while True:
        try:
            said = answer(port, messages, TOOLS, end, stop)
        except (OutOfTime, TimeoutError):
            out["how"] = "out of time"
            return out
        out["turns"] += 1
        log(f"## Turn {out['turns']}\n" + (f"THINKS: {said['think'].strip()}\n\n" if said["think"].strip() else "") + (f"SAYS: {said['text'].strip()}\n" if said["text"].strip() else ""))
        if not said["calls"]:
            out["text"] = said["text"].strip()
            if said["why"] == "length" or not out["text"]:
                out["how"] = "broke off without an answer"
            if watch:
                watch(said, [])
            return out
        for n, call in enumerate(said["calls"]):
            call["id"] = call["id"] or f"c{out['turns']}_{n}"
        messages.append({"role": "assistant", "content": said["text"], "tool_calls": [{"id": c["id"], "type": "function", "function": {"name": c["name"], "arguments": c["arguments"] or "{}"}} for c in said["calls"]]})
        done = []
        for call in said["calls"]:
            if out["calls"] >= most:
                out["how"] = "too many calls"
                return out
            if time.time() > end:
                out["how"] = "out of time"
                return out
            out["calls"] += 1
            if PEEK.search(call["arguments"].replace(str(root), "").replace(json.dumps(str(root))[1:-1], "")):
                out["peek"].append(call["arguments"][:200])
            got = do(box, call, end, out["asked"])
            log(f"CALL {out['calls']}: {call['name']} {call['arguments']}\n\n```\n{got[:6000]}\n```\n")
            messages.append({"role": "tool", "tool_call_id": call["id"], "content": got})
            done.append((call, got))
        if watch:
            watch(said, done)


TOOLS = specs()


class Shut:
    """His settings, with some of them on no."""
    def __init__(self, real, no) -> None:
        self.real, self.no = real, no

    def __call__(self, id_, *more):
        return "no" if id_ in self.no else self.real(id_, *more)

    def __getattr__(self, name):
        return getattr(self.real, name)


def shut(w) -> None:
    """Nothing outside of the test folder may be changed, whatever his settings say."""
    base = w.access.opt
    no = {f"file.{p[0]}.{way}" for p in PLACES if p[0] not in ("mine", "project", "important") for way in ("change", "delete")} | {f"do.{a}" for a in ("send", "download", "packages", "install", "admin", "registry", "stop", "power", "live")}
    w.access.opt = w.desk.opt = Shut(base, no)


def play(app, out: Path, only=(), stop=lambda: False, use=None, times: int = 1, jobs=None) -> list[dict]:
    use, rows, jobs = use or {}, [], jobs or {**lang_code.JOBS, **lang_steps.JOBS}
    minutes, most, port = float(use.get("minutes") or 10), int(use.get("calls") or 40), app.server.status()["port"]
    for turn, name in [(t, n) for t in range(1, times + 1) for n in (only or jobs)]:
        if stop():
            break
        job, t0, tag = jobs[name], time.time(), name if turn == 1 else f"{name}-{turn}"
        w = lang_try.world(app, job[2], programs=())
        shut(w)
        w.start = {p.relative_to(w.root).as_posix(): read(w.root, p.relative_to(w.root).as_posix()) for p in w.root.rglob("*") if p.is_file()}
        page = out / f"{tag}.md"
        page.write_text(f"# {tag}\n", encoding="utf-8")

        def log(text: str) -> None:
            with page.open("a", encoding="utf-8") as f:
                f.write(text + "\n")
        got, bad, extra = {"how": "", "text": "", "calls": 0, "turns": 0, "asked": [], "peek": []}, "", []
        try:
            got = free(port, lang_app.box(app.base, w.desk, kept={}, stopped=stop), w.root, job[1], minutes, most, stop, log, ASK if use.get("ask") else "")
        except lang_app.Stopped:
            got["how"] = "stopped"
        except Exception as exc:
            got["how"] = f"BROKE: {type(exc).__name__}: {exc}"
        seconds = round(time.time() - t0)
        extra = [n for p in w.root.rglob("*") if p.is_file() and "__pycache__" not in p.parts and (n := p.relative_to(w.root).as_posix()) not in w.start]
        try:                                          # the same hidden checks as for our own way
            bad = "; ".join(k for k, v in job[3](w, {"is": "", "result": got["text"], "files": extra}).items() if not v)
        except Exception as exc:
            bad = f"the check broke: {type(exc).__name__}: {exc}"
        right = not bad
        rows.append({"name": tag, "right": right, "ok": right and got["how"] == "finished", "bad": bad, "seconds": seconds, "new_files": extra, **got, "folder": str(w.root)})
        log(f"## The end\nIt {got['how']} after {seconds} s, {got['turns']} turns, {got['calls']} calls. Hidden check: {'RIGHT' if right else 'WRONG: ' + bad}\nNew files: {', '.join(extra) or 'none'}\n")
        (out / "rows.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
        (out / "summary.md").write_text(f"# The model alone{" + may ask" if use.get("ask") else ""}: {sum(r['ok'] for r in rows)}/{len(rows)}\n\n" + "\n".join(
            f"## {'OK ' if r['ok'] else 'BAD'} {r['name']} ({r['seconds']} s, {r['turns']} turns, {r['calls']} calls): {r['how']}{'; wrong: ' + r['bad'] if r['bad'] else '; the result is right'}\n"
            f"new files: {', '.join(r['new_files']) or 'none'}; would have been asked: {len(r['asked'])}; looked where the answers lie: {r['peek'] or 'no'}\n=> {r['text'][:1500]}\n" for r in rows), encoding="utf-8")
    return rows


def run(app, ask, out: Path, only=(), stop=lambda: False, use=None, times: int = 1) -> list[dict]:
    return play(app, out, only, stop, use, times)
