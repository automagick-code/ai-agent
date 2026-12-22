"""A stand-in for the local model: somebody else (a helper AI, a script, or a set of bad habits) answers in its place, while the
REAL app code runs one task the way the bench does. Finds bugs of the app (wrong job, missing steps, untrue notes, loops) without a GPU.

    python tasks/standin.py start --test bug_hunt [--name hunt]              a bench test (start state, message, then, checks)
    python tasks/standin.py start --message "In {PLAY}, add ..." [--then "yes"] [--start round4 | --project FOLDER]
    python tasks/standin.py next NAME                                        what the app sends the model now (waits for it)
    python tasks/standin.py turn NAME 'REPLY or FILE or -'                   answer, then wait for the next one (reply = answer only)
    python tasks/standin.py show NAME [N]                                    prompt N in full (default: the newest)
    python tasks/standin.py end NAME [--stop]                                what the user saw, plan, calls, files, checks
    python tasks/standin.py run --test T --policy FILE.json|FILE.py|HABIT    no waiting: a script answers (see standin_policies.py)
    python tasks/standin.py list

REPLY is plain text, JSON or a Python literal: {"thinking": "", "content": "text", "calls": [["read_file", {"path": "{PLAY}/shelf/store.py"}]]}
("tool_calls": [{"name", "arguments"}] works too; "json": {...} answers a question that wants JSON; {PLAY} = the playground's path).

Every session is a folder (STANDIN_DIR, default ~/standin/NAME) with its own copy of the app's code, config, memory, home folder and
playground, so several can run at the same time and nothing of yours is touched. NNN.request.json is what the app sent."""
from __future__ import annotations

import argparse
import ast
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve()
BASE = HERE.parents[1]                                     # ai-base
sys.path.insert(0, str(BASE))
from tasks.standin_view import calls_of, forced, render, suspect, tidy  # noqa: E402

ROOT = Path(os.environ.get("STANDIN_DIR") or Path.home() / "standin")
SKIP = shutil.ignore_patterns("__pycache__", "config", "logs", "*.pyc", ".git", "Models", "runtime", "python3152")
PC_PYTHON = r"C:\Users\Ghost\ai-agent\python3152\python.exe"          # as the user's own playground writes it
CTX = 100000


def write(path: Path, data) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(data if isinstance(data, str) else json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    for _ in range(50):
        try:
            return os.replace(tmp, path)
        except PermissionError:                            # Windows: the other side is just reading it
            time.sleep(0.05)
    os.replace(tmp, path)


def read(path: Path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


# ---------- a session ----------
def make(name: str = "", test: str = "", message: str = "", then=(), start: str = "round4", project: str = "", policy=None,
         code: str = "", agent: dict | None = None, approve: str = "no", max_turns: int = 0, ctx: int = CTX, root: Path | None = None) -> Path:
    """Copies the app, starts it in the background on one task. Returns the session's folder."""
    if not test and not message:
        raise SystemExit("Give --test or --message.")
    root = Path(root or ROOT)
    name = re.sub(r"[^\w-]", "_", name or test or "task")
    if (root / name).exists():
        name = next(f"{name}-{i}" for i in range(2, 10000) if not (root / f"{name}-{i}").exists())
    s, repo = root / name, Path(code or BASE.parent).resolve()
    app, home = s / "ai-agent", s / "home"
    home.mkdir(parents=True)
    for part in ("ai-base", "agent_memory", "docs"):
        if (repo / part).is_dir():
            shutil.copytree(repo / part, app / part, ignore=SKIP)
    if (repo / "AGENTS.md").is_file():
        shutil.copy2(repo / "AGENTS.md", app / "AGENTS.md")
    for mine in ("standin.py", "standin_policies.py", "standin_view.py"):      # --code may be a copy of the app that has no stand-in yet
        shutil.copy2(HERE.with_name(mine), app / "ai-base" / "tasks" / mine)
    try:                                                    # the playground's README names the app's own Python
        (app / "python3152").mkdir()
        (app / "python3152" / "python.exe").symlink_to(sys.executable)
    except OSError:
        pass
    if isinstance(policy, (list, dict)):
        write(s / "policy.json", policy)
        policy = str(s / "policy.json")
    elif policy and Path(policy).is_file():
        policy = str(Path(policy).resolve())
    write(s / "session.json", {"name": name, "test": test, "message": message, "then": list(then), "start": start, "approve": approve,
                               "project": str(Path(project).resolve()) if project else "", "policy": policy or "", "agent": {"plan.route": "rules", **(agent or {})},
                               "max_turns": max_turns or (60 if policy else 400), "ctx": ctx})
    env = dict(os.environ, HOME=str(home), USERPROFILE=str(home), PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8", PYTHONPATH="")
    how = {"creationflags": subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
    with (s / "app.log").open("wb") as log:
        child = subprocess.Popen([sys.executable, str(app / "ai-base" / "tasks" / "standin.py"), "_child", str(s)], cwd=app / "ai-base",
                                 env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=log, **how)
    write(s / "pid.json", child.pid)
    make.child = child                                      # play() waits on it
    return s


def alive(s: Path) -> bool:
    pid = read(s / "pid.json")
    if not pid:
        return False
    from core import procs
    try:
        if os.name != "nt":
            if Path(f"/proc/{pid}/stat").exists() and Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[-1].split()[0] == "Z":
                return False
            os.kill(pid, 0)
            return True
        return pid in procs.family(pid) or str(pid) in subprocess.run(["tasklist", "/FI", f"PID eq {pid}"], capture_output=True, text=True,
                                                                      creationflags=subprocess.CREATE_NO_WINDOW).stdout
    except (OSError, AttributeError):
        return False


# ---------- the fake llama-server (inside the session's own process) ----------
class Desk:
    """Numbers the requests, writes them down, and gets each one answered (by a file, or by a policy)."""

    def __init__(self, s: Path, cfg: dict, play: Path) -> None:
        self.s, self.cfg, self.play = s, cfg, str(play)
        self.count, self.turns, self.last, self.runaway = 0, 0, {}, False
        self.lock = threading.Lock()
        self.policy = None
        if cfg["policy"]:
            from tasks import standin_policies
            self.policy = standin_policies.load(cfg["policy"])

    def ask(self, body: dict, still_there) -> dict:
        with self.lock:
            self.count += 1
            n = self.count
            kind = "chat" if body.get("stream") else "ask"      # the last answer of a job is asked for without tools
            self.turns += kind == "chat"
            turn = self.turns
            text = render(n, body, self.last.get(kind), self.cfg)
            self.last[kind] = body
            write(self.s / f"{n:03}.request.json", body)
            write(self.s / f"{n:03}.prompt.md", text)
        if self.turns > self.cfg["max_turns"]:              # nobody is watching a script: end the run, and say so
            self.runaway = True
            from core import steer
            from web import api_bench
            api_bench._state["stop"] = True
            steer.add(api_bench._state["chat"], "stop")
            return {"content": "stop."}
        if self.policy:
            shape = (((body.get("response_format") or {}).get("json_schema")) or {}).get("schema")
            reply = self.policy({"n": n, "turn": turn, "kind": kind, "messages": body["messages"], "schema": shape, "play": self.play,
                                 "tools": [t["function"]["name"] for t in body.get("tools") or []], "forced": forced(body),
                                 "note": str(body["messages"][-1].get("content") or "")})
            reply = tidy(reply, self.play)
            write(self.s / f"{n:03}.reply.json", reply)
            return reply
        path, beat = self.s / f"{n:03}.reply.json", time.time()
        while True:
            reply = read(path)
            if reply is not None:
                return tidy(reply, self.play)
            time.sleep(0.1)
            if time.time() - beat > 3:
                beat = time.time()
                if not still_there():
                    write(self.s / f"{n:03}.gone", "the app no longer waits for this one")
                    raise ConnectionError("the app went away")


def serve(desk: Desk) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _json(self, code: int, data) -> None:
            raw = json.dumps(data).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            path = self.path.split("?")[0]
            if path == "/health":
                return self._json(200, {"status": "ok"})
            if path == "/props":
                return self._json(200, {"default_generation_settings": {"n_ctx": desk.cfg["ctx"]}, "total_slots": 1, "model_path": "stand-in"})
            if path == "/v1/models":
                return self._json(200, {"object": "list", "data": [{"id": "stand-in", "object": "model"}]})
            self._json(404, {"error": {"code": 404, "message": "File Not Found", "type": "not_found_error"}})

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
            if self.path.split("?")[0] != "/v1/chat/completions":
                return self._json(501, {"error": {"code": 501, "message": "The stand-in has no embeddings.", "type": "not_supported_error"}})
            stream = bool(body.get("stream"))
            if stream:
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()

            def beat() -> bool:
                if not stream:
                    return True
                try:
                    self.wfile.write(b": waiting\n\n")
                    self.wfile.flush()
                    return True
                except OSError:
                    return False
            try:
                reply = desk.ask(body, beat)
                self._stream(body, reply) if stream else self._whole(body, reply)
            except OSError:
                pass

        def _usage(self, body, reply) -> dict:
            a, b = len(json.dumps(body)) // 4, len(json.dumps(reply)) // 4
            return {"prompt_tokens": a, "completion_tokens": b, "total_tokens": a + b}

        def _whole(self, body, reply) -> None:
            message = {"role": "assistant", "content": reply["content"], "reasoning_content": reply["thinking"]}
            if reply["tool_calls"]:
                message["tool_calls"] = calls_of(reply)
            self._json(200, {"object": "chat.completion", "choices": [{"index": 0, "message": message, "finish_reason": "stop"}], "usage": self._usage(body, reply)})

        def _stream(self, body, reply) -> None:
            def send(delta, end=None, **more):
                data = {"object": "chat.completion.chunk", "choices": [{"index": 0, "delta": delta, "finish_reason": end}], **more}
                self.wfile.write(b"data: " + json.dumps(data).encode() + b"\n\n")
                self.wfile.flush()
            send({"role": "assistant", "content": None})
            if reply["thinking"]:
                send({"reasoning_content": reply["thinking"]})
            if reply["content"]:
                send({"content": reply["content"]})
            for call in calls_of(reply):                    # name first, then the arguments in pieces, like llama-server
                whole, call["function"] = call["function"]["arguments"], dict(call["function"], arguments="")
                send({"tool_calls": [call]})
                for at in range(0, len(whole), 2000):
                    send({"tool_calls": [{"index": call["index"], "function": {"arguments": whole[at:at + 2000]}}]})
            send({}, "tool_calls" if reply["tool_calls"] else "stop")
            self.wfile.write(b"data: " + json.dumps({"object": "chat.completion.chunk", "choices": [], "usage": self._usage(body, reply)}).encode()
                             + b"\n\ndata: [DONE]\n\n")

    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


# ---------- the session's process ----------
def files_of(folder: Path) -> dict[str, str]:
    return {p.relative_to(folder).as_posix(): p.read_text(encoding="utf-8", errors="replace") for p in sorted(folder.rglob("*"))
            if p.is_file() and "__pycache__" not in p.parts}


def child(s: Path) -> None:
    import difflib
    cfg = read(s / "session.json")
    from core import agent_web, apiproxy, approvals, closing
    from core.app import App
    from web import api as _api                             # noqa: F401  (loads the web modules in the right order)
    from web import api_agent, api_bench
    from tasks import bench as b
    app = App(BASE)
    app.settings.update(long_task=True, agent=cfg["agent"])
    desk = Desk(s, cfg, b.PLAY)
    srv = serve(desk)
    port = srv.server_address[1]
    app.server.status = lambda: {"state": "ready", "port": port, "ctx": cfg["ctx"], "message": "", "error": "", "key": "stand-in", "label": "stand-in"}
    apiproxy.PORT = 0                                       # any free port: several sessions at once
    closing.ASK_SECONDS = 24 * 3600                         # an AI at the keyboard is slower than a GPU
    b.selftest = lambda out: "left out by the stand-in"
    if os.name != "nt":                                     # its own version knows Windows paths only
        inside = (str(b.PLAY), str(BASE.parent / "python3152"))
        b._paths = lambda args: [p for p in re.findall(r"(?<![\w.:/}])/(?:home|root|tmp|etc|usr|var|opt)/[^\s\"'|<>\\,;)]*", args or "") if not p.startswith(inside)]
    if cfg["policy"]:
        b.time = type("NoWait", (), dict(vars(time), sleep=staticmethod(lambda _n: None)))
        agent_web.search = lambda q, opt=None: "1. Stand-in page\nhttps://example.com/a\nThe stand-in has no web."
        agent_web.fetch = lambda u, browser=False: "The stand-in has no web."
    events = (s / "events.jsonl").open("a", encoding="utf-8", buffering=1)
    real_run, real_one, start = api_agent.run, api_bench._one, {}

    def run(*a, **k):                                       # what the user would see on the page, and the answer to Allow / Deny
        flow = real_run(*a, **k)
        try:
            for ev in flow:
                if ev.get("type") not in ("status", "ping", "usage", "reasoning"):
                    events.write(json.dumps(dict(ev, after=desk.count), default=str) + "\n")
                if ev.get("type") == "approve" and cfg["approve"] != "wait":
                    threading.Timer(0.2, approvals.answer, (ev["id"], cfg["approve"] == "yes")).start()
                yield ev
        finally:
            flow.close()

    def one(app_, chat_id, message, minutes, then=()):
        start.update(files=files_of(b.PLAY), chat=chat_id, message=message)
        return real_one(app_, chat_id, message, minutes, then)

    api_agent.run, api_bench._one = run, one
    minutes = 24 * 60
    fill = lambda text: text.replace("{PLAY}", str(b.PLAY))
    if cfg["test"]:
        out = BASE / "logs" / "bench" / "standin"
        out.mkdir(parents=True)
        api_bench._state["folder"] = str(out)
        api_bench._loop(app, b, [cfg["test"]], ["driver"], 1, minutes, out)
    else:
        if cfg["project"]:
            shutil.copytree(cfg["project"], b.PLAY, ignore=shutil.ignore_patterns("__pycache__", ".git"))
            for p in b.PLAY.rglob("*.*"):
                if p.suffix in (".md", ".txt") and PC_PYTHON in p.read_text(encoding="utf-8", errors="replace"):
                    p.write_text(p.read_text(encoding="utf-8").replace(PC_PYTHON, b.PY_FOR_RESET), encoding="utf-8")
        else:
            b.reset(cfg["start"])
        api_bench.start_task(app, {"name": cfg["name"], "message": fill(cfg["message"]), "then": [fill(t) for t in cfg["then"]], "minutes": 240})
        while api_bench._state["running"]:
            time.sleep(0.2)
        out = Path(api_bench._state["folder"])
    rows = [json.loads(l) for l in (out / "results.jsonl").read_text(encoding="utf-8").splitlines()] if (out / "results.jsonl").is_file() else []
    row, now, old, diff = rows[-1] if rows else {}, files_of(b.PLAY), start.get("files") or {}, []
    for name in sorted({*now, *old}):
        if now.get(name) != old.get(name):
            diff += difflib.unified_diff((old.get(name) or "").splitlines(), (now.get(name) or "").splitlines(), "before/" + name, "after/" + name, lineterm="")
    write(s / "changes.diff", "\n".join(diff) + "\n")
    seen = b.read_run(start["chat"]) if start else {"calls": [], "steps": []}
    shown = "".join(e.get("text", "") for e in map(json.loads, (s / "events.jsonl").read_text(encoding="utf-8").splitlines()) if e.get("type") == "content")
    write(s / "end.json", {
        "name": cfg["name"], "message": start.get("message", ""), "shown": shown, "answer": row.get("answer_start", ""), "checks": row.get("checks", {}),
        "numbers": row.get("numbers", {}), "flags": row.get("flags", {}), "error": api_bench._state["error"], "runaway": desk.runaway, "turns": desk.turns,
        "steps": plan_of(seen, b), "suspect": suspect(plan_of(seen, b), seen["calls"], shown, start.get("message", ""), old, now), "calls": [{k: c.get(k) for k in ("number", "tool", "what", "found", "ok", "by_app")} for c in seen["calls"]],
        "files": {n: "new" if n not in old else "deleted" if n not in now else "changed" for n in sorted({*now, *old}) if now.get(n) != old.get(n)},
        "report": str(out / row["report"]) if row.get("report") else ""})
    events.close()


def plan_of(run: dict, b) -> list[dict]:
    from core import memo
    from core.workplan import store
    if not run["calls"]:
        goal = None
        import sqlite3
        try:
            db = sqlite3.connect(BASE / "config" / "memory.db")
            goal = db.execute("SELECT max(goal_id) FROM wp_jobs").fetchone()[0]
            db.close()
        except sqlite3.Error:
            pass
    else:
        goal = run["calls"][0]["goal_id"]
    if not goal:
        return []
    memo.open_db(BASE)
    return [{k: s.get(k) for k in ("id", "title", "kind", "done", "sure", "by_app", "answer")} for s in store.steps(goal)]


# ---------- for the one who answers ----------
def waiting(s: Path) -> int:
    """The number of the oldest request without an answer (0 = none)."""
    for p in sorted(s.glob("[0-9]*.prompt.md")):
        n = p.name.split(".")[0]
        if not (s / f"{n}.reply.json").exists() and not (s / f"{n}.gone").exists():
            return int(n)
    return 0


def said_since(s: Path, n: int) -> str:
    """What the app itself wrote into the reply after the last answer (the model never sees some of it)."""
    try:
        rows = [json.loads(l) for l in (s / "events.jsonl").read_text(encoding="utf-8").splitlines()]
    except (OSError, ValueError):
        return ""
    mine = (read(s / f"{n - 1:03}.reply.json") or {}).get("content", "").strip()
    text = "".join(r.get("text", "") for r in rows if r.get("type") == "content" and r.get("after") == n - 1).replace(mine, "").strip()
    asks = [f"The app asked the user: {json.dumps({k: v for k, v in r.items() if k not in ('type', 'id', 'after')})[:400]}" for r in rows
            if r.get("type") == "approve" and r.get("after") == n - 1]
    return "\n".join(([f"[the app itself told the user: {text}]"] if text else []) + asks)


def upcoming(s: Path, wait: float = 100, brief: bool = False, cut: int = 7000) -> str:
    end = time.time() + wait
    while time.time() < end:
        n = waiting(s)
        if n:
            text = (s / f"{n:03}.prompt.md").read_text(encoding="utf-8")
            if brief and n == 1:
                text = re.sub(r"--- system\n.*?\n(?=--- user)", "--- system (left out, see show)\n", text, count=1, flags=re.S)
            parts = [p if len(p) <= cut else f"{p[:cut // 2]}\n[... {len(p) - cut} characters left out here, see: standin.py show {s.name} {n} ...]\n{p[-cut // 2:]}"
                     for p in re.split(r"(?m)^(?=--- )", text)]
            told = said_since(s, n)
            return "".join(parts) + (told + "\n" if told else "")
        if (s / "end.json").exists():
            return "THE RUN HAS ENDED.\n" + ended(s)
        if not alive(s):
            return "THE APP STOPPED WITHOUT A RESULT:\n" + (s / "app.log").read_text(encoding="utf-8", errors="replace")[-3000:]
        time.sleep(0.2)
    return "The app is still working (no question for the model yet). Call next again."


def answer(s: Path, text: str) -> str:
    """Hands in a reply. Returns what is wrong with it, or ""."""
    n = waiting(s)
    if not n:
        return "Nothing is waiting for an answer."
    if text == "-":
        text = sys.stdin.read()
    elif len(text) < 300 and "\n" not in text and Path(text).is_file():
        text = Path(text).read_text(encoding="utf-8")
    try:
        reply = json.loads(text)
    except ValueError:
        try:
            reply = ast.literal_eval(text.strip())
        except (ValueError, SyntaxError) as exc:
            if text.lstrip()[:1] in ("{", "["):
                return f"Not JSON and not a Python literal: {exc}"
            reply = text                                    # plain words: what the model says
    reply = tidy(reply, str(s / "home" / "playground"))
    must = forced(read(s / f"{n:03}.request.json"))
    if must and not reply["tool_calls"] or must not in ("", "any") and any(c["name"] != must for c in reply["tool_calls"]):
        return f"Here the app forces a call of {must}: a real llama-server would allow nothing else."
    write(s / f"{n:03}.reply.json", reply)
    return ""


def ended(s: Path) -> str:
    r = read(s / "end.json")
    if not r:
        return "Still running." if alive(s) else "No result. See " + str(s / "app.log")
    out = ["## What the user saw", r["shown"].strip(), "", "## Plan"]
    out += [f"{i}. [{'done' if x['done'] else 'OPEN'}{', ' + x['sure'] if x['sure'] else ''}{', by app' if x['by_app'] else ''}] {x['kind']}: {x['title']}"
            + (f"\n     -> {' '.join(str(x['answer']).split())[:200]}" if x.get("answer") else "") for i, x in enumerate(r["steps"], 1)]
    out += ["", "## Calls"] + [f"{c['number']}. {c['tool']} {str(c['what'])[:110]} {'(closes the step)' if c['tool'] == 'step_done' else 'ok' if c['ok'] else 'FAILED'}{' (by the app)' if c['by_app'] else ''}" for c in r["calls"]]
    out += ["", "## Files: " + (", ".join(f"{k} ({v})" for k, v in r["files"].items()) or "none changed") + f"   (diff: {s / 'changes.diff'})"]
    if r["checks"]:
        out.append("## Checks: " + ", ".join(f"{k} {'OK' if v else 'FAILED'}" for k, v in r["checks"].items()))
    out.append(f"## Numbers: {r['turns']} turns, " + ", ".join(f"{k} {v}" for k, v in {**r["numbers"], **r["flags"]}.items() if v and k != "model_turns"))
    out += [f"## SUSPECT: {x}" for x in r.get("suspect") or []]
    if r["runaway"]:
        out.append("## RUNAWAY: the turn limit was reached, the stand-in ended the run")
    if r["error"]:
        out.append("## ERROR in the app: " + r["error"])
    return "\n".join(out + [f"Full report: {r['report']}"])


def stop(s: Path) -> None:
    """Ends this session's own process (and what it started)."""
    from core import procs
    pid = read(s / "pid.json")
    if pid and alive(s):
        procs.stop(procs.family(pid) or [pid])


def play(wait: float = 240, keep: bool = False, **task) -> dict:
    """For tests: runs one task with a policy to its end and returns end.json (plus "folder"). task: see make(). The folder goes unless keep."""
    import tempfile
    root = Path(task.pop("root", None) or tempfile.mkdtemp(prefix="standin-"))
    s = make(root=root, **task)
    proc = make.child
    try:
        proc.wait(timeout=wait)
        log = (s / "app.log").read_text(encoding="utf-8", errors="replace")
        got = read(s / "end.json")
        if got is None:
            raise RuntimeError("The app stopped without a result:\n" + log[-3000:])
        prompts = [p.read_text(encoding="utf-8") for p in sorted(s.glob("[0-9]*.prompt.md"))]
        return dict(got, folder=str(s), prompts=prompts, diff=(s / "changes.diff").read_text(encoding="utf-8"))
    finally:
        stop(s)
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        if not keep:
            shutil.rmtree(root, ignore_errors=True)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="do", required=True)
    for do in ("start", "run"):
        p = sub.add_parser(do)
        for flag in ("name", "test", "message", "project", "code", "policy"):
            p.add_argument("--" + flag, default="")
        p.add_argument("--start", default="round4")
        p.add_argument("--then", action="append", default=[])
        p.add_argument("--approve", default="no", choices=["yes", "no", "wait"], help="what the user answers when the app asks for permission")
        p.add_argument("--set", action="append", default=[], metavar="KEY=JSON", help="a setting of core/options.py, e.g. learn.on=true")
        p.add_argument("--max-turns", type=int, default=0)
        p.add_argument("--ctx", type=int, default=CTX)
        p.add_argument("--brief", action="store_true", help="leave the system prompt out of the first answer")
    for do in ("next", "reply", "turn", "show", "end", "_child"):
        p = sub.add_parser(do)
        p.add_argument("session")
        if do in ("reply", "turn", "show"):
            p.add_argument("text", nargs="?", default="" if do == "show" else "-")
        if do in ("next", "turn"):
            p.add_argument("--wait", type=float, default=100)
        if do == "end":
            p.add_argument("--stop", action="store_true")
    sub.add_parser("list")
    a = ap.parse_args(argv)
    if a.do == "_child":
        child(Path(a.session))
        return 0
    if a.do == "list":
        for s in sorted(p.parent for p in ROOT.glob("*/session.json")):
            print(f"{s.name}: " + ("ended" if (s / "end.json").exists() else f"waiting for a reply to {waiting(s)}" if alive(s) and waiting(s) else "running" if alive(s) else "dead"))
        return 0
    if a.do in ("start", "run"):
        if a.do == "run" and not a.policy:
            ap.error("run needs --policy")
        from tasks import bench
        if a.test and a.test not in bench.TESTS:
            ap.error(f"no bench test {a.test}. Tests: {', '.join(bench.TESTS)}")
        agent = {}
        for pair in a.set:
            key, _, value = pair.partition("=")
            agent[key] = json.loads(value)
        s = make(a.name, a.test, a.message, a.then, a.start, a.project, a.policy, a.code, agent, a.approve, a.max_turns, a.ctx)
        print(f"Session {s.name}  ({s})")
        if a.do == "run":
            make.child.wait()
        print(upcoming(s, brief=a.brief))
        return 0
    s = ROOT / a.session
    if not (s / "session.json").is_file():
        print(f"No session {a.session} in {ROOT}")
        return 2
    if a.do in ("reply", "turn"):
        wrong = answer(s, a.text)
        if wrong:
            print("NOT SENT: " + wrong)
            return 1
    if a.do in ("next", "turn"):
        print(upcoming(s, a.wait))
    elif a.do == "show":
        names = sorted(p.name[:3] for p in s.glob("[0-9]*.request.json"))
        body = read(s / f"{int(a.text or names[-1]):03}.request.json")
        print(render(int(a.text or names[-1]), body, None, read(s / "session.json")))
    elif a.do == "end":
        if a.stop:
            stop(s)
        print(ended(s))
    return 0


if __name__ == "__main__":
    sys.exit(main())
