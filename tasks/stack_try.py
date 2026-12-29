"""Real model on the stack (core/stack.py). The jobs of tasks/long_jobs.py in real files, or a dry run where every tool is answered by the test (tasks/dry_ghidra.py).
Inbox: {"do":"compose","set":"lang","part":"stack","only":["twelve","dry_ghidra","trips"],"use":{"window":100000,"minutes":25,"calls":300}}
"without":["find","change_where"] leaves these tools out, "check":false the checks after a step: to see what they are worth.
"use":{"plan":true} the planner makes the steps first (core/plan_cards.py).
"use":{"bare":true} the model alone, for comparison: the same files and tools, but no steps, no planner, no checks. When the window fills up only its oldest tool answers go.
"use":{"from":"2026-12-24_205328"} goes on with that run (one job in "only"): a copy of its files, its place and its notes, as after a clearing.
Old thinking is never sent back, as in the real chat; it stands in <job>.md only.
Result: logs/compose/<time>/summary.md; <job>.md the whole run word for word; <job>.json the tree and all events."""
from __future__ import annotations

import importlib
import json
import re
import shutil
import time
from pathlib import Path

from core import change_where, desk_run, gates, his_facts, plan_cards, plan_walk, stack, stack_check, stack_kinds, today
from core import find_text, record, stack_chat
from tasks import confusion, fake_pc, long_jobs, long_look, playroom, small_jobs, worker

DRY = {"dry_ghidra"}
FAKE = {**fake_pc.JOBS, **small_jobs.FAKE}
REAL = {**long_jobs.JOBS, **small_jobs.JOBS}
WANT = {"type": "string", "description": "What you look for in it: a name, a word, a|b. Only those parts come. You do not know the file: \"*\" shows what is in it."}


def tools_of(dry) -> list:
    base = json.loads(json.dumps(dry["tools"] if dry else worker.specs() + [desk_run.SPEC, find_text.SPEC, change_where.SPEC]))
    for x in base:
        if x["function"]["name"] == "read_file":
            p = x["function"]["parameters"]
            p["properties"]["want"], p["required"] = WANT, list(dict.fromkeys([*p.get("required", []), "want"]))
    return [*stack.specs(), *base]


class Reading:
    """What comes of a file: the parts he looks for, by plain code. "*" on a long file: what is in it. Asked for once more at the same step: the whole file."""

    def __init__(self) -> None:
        self.shown = None

    def cut(self, got: str, want: str, path: str, at: int) -> str:
        rows = re.findall(r"(?m)^[ \t]*(\d+)\| ?(.*)$", got)
        if got.startswith("error:") or len(rows) <= stack_chat.LONG:
            return got
        if not find_text.ALL.match(want):
            found = find_text.in_file([r[1] for r in rows], want)
            if found is not None and len(found) < len(rows) * .7:
                out, before = [], None
                for n in found:
                    out += ["   ..."] * (before is not None and n != before + 1) + [f"{rows[n][0]}| {rows[n][1]}"]
                    before = n
                return f"[{path}: {len(found)} of {len(rows)} lines, those for \"{want}\"]\n" + "\n".join(out)
            if found is not None:
                return got
        if self.shown == (path, at):
            return got
        self.shown = (path, at)
        said = "" if find_text.ALL.match(want) else f"\"{want}\" does not stand in this file. "
        return record.inside(got, path, len(rows), said)


def alone(chat: list, most: int) -> list:
    """The window of the model alone: the oldest answers of tools go until it fits again."""
    if record.size(chat) > most * .7:
        for m in chat:
            if m["role"] == "tool" and len(m["content"]) > 200 and record.size(chat) > most * .35:
                m["content"] = "[an old answer, taken out to make room; call the tool again if you need it]"
    return chat


def go_on(s, check, old: Path, name: str, new: Path, keep: Path, files: dict) -> None:
    """An earlier run goes on: its files over the fresh ones, its tree and notes, its kept answers. The tests run on the ORIGINAL files first, or a half-mended file would count as how it was."""
    before = playroom.PLAY / re.sub(r"^\d{4}-(\d\d)-(\d\d)_", r"\1\2_", old.name)
    if not before.is_dir():
        raise ValueError(f"the files of that run are gone: {before}")
    if check:
        check._baseline()
    shutil.copytree(before, new, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__"))
    put = lambda text: text.replace(json.dumps(str(before))[1:-1], json.dumps(str(new))[1:-1])       # inside of JSON the \\ stands twice
    s.back(json.loads(put((old / f"{name}.json").read_text(encoding="utf-8"))))
    keep.mkdir(parents=True, exist_ok=True)
    for f in (old / f"{name}_kept").glob("*"):
        (keep / f.name).write_text(put(f.read_text(encoding="utf-8")).replace(str(before), str(new)), encoding="utf-8")
    if check:
        for node in s.path():
            check.begin(node)
        check._changed([n for n, text in files.items() if n.endswith(".py") and (new / n).is_file() and (new / n).read_text(encoding="utf-8") != text])


def play(app, name: str, out: Path, stop, use: dict) -> dict:
    dry = importlib.import_module(f"tasks.{name}").JOB if name in DRY else None
    job = dry or FAKE.get(name) or REAL[name]
    fake, answers = None, list(job.get("answers", ()))
    window, minutes, most, port = int(use.get("window") or 100000), float(use.get("minutes") or 25), int(use.get("calls") or 300), app.server.status()["port"]
    bare = use.get("bare") is True
    use = {**use, "plan": False, "check": False} if bare else use
    tag = name if not (out / f"{name}.md").exists() else f"{name}-{sum(1 for _ in out.glob(f'{name}*.md')) + 1}"
    page, r = out / f"{tag}.md", {"job": tag, "how": "", "turns": 0, "calls": 0, "asked": [], "says": ""}
    page.write_text(f"# {tag}, window {window}\n", encoding="utf-8")

    def log(text: str) -> None:
        with page.open("a", encoding="utf-8") as f:
            f.write(text + "\n")
    t0, end = time.time(), time.time() + minutes * 60
    if dry:
        world, root, check = dry["new"](), dry.get("root", "C:\\work"), None
    else:
        w = playroom.room(app, job["files"])
        root, world = w.root, None
        execute, gate = w.desk.execute, w.desk.gate
        if name in FAKE:                      # programs, installs and the web are answered by the test
            fake = fake_pc.World(job, w.root, w.desk.execute)
            execute, gate = fake.execute, lambda n, a: fake.gate(n, a, w.desk.gate)
        desk = desk_run.Desk(w.root, execute, gate, learn=not fake, yes=lambda q: r["asked"].append(str(q.get("summary"))[:200]) or True, runner=w.desk, left=lambda: end - time.time(), log=log)
        check = stack_check.Checks(w.root, lambda what, target="", args=(): desk.run(what, target, args)) if use.get("check", True) else None
    s = stack.Stack(window=window, check=check.check if check else None, keep=out / f"{tag}_kept", log=log, how=(lambda n: plan_cards.how(n, stack_kinds.how)) if use.get("plan") else stack_kinds.how, look_back=use.get("look_back") is True)
    tools, reading = [x for x in tools_of(dry) if x["function"]["name"] not in (*(use.get("without") or ()), *(stack.NAMES if bare else ()))] + (fake_pc.SEARCH if fake else []), Reading()
    extra = len(json.dumps(tools)) // 3
    system = "\n".join([worker.SYSTEM.format(root=root), worker.ASK, *([] if bare else [stack.RULES]), today.say(), *([] if dry or use.get("without") else worker.house())]).replace("search_files", "find").replace("find_files", "find").replace("run_command", "run")
    if use.get("plan"):                               # it asked three times for a yes that the app asks for anyway (fake_mp3, 12-25 17:46)
        system = system.replace("It is not: ask the user whether to get it, and say what you would do without it.", "It is not: just call the install. The app itself asks the user for his yes when one is needed; you never ask for it in words and never wait for it.")
        system += "\n- A step is complete when its \"Complete when\" is there. Do not go deeper than it asks."
    chat = [{"role": "system", "content": system}]
    for a, b in job.get("before", ()):
        chat += [{"role": "user", "content": a}, {"role": "assistant", "content": b}]
    chat.append({"role": "user", "content": job["say"]})
    if not dry:                                       # his words, as in the app: what he called real is not made up
        w.desk.said = lambda: [str(m["content"]) for m in chat if m["role"] == "user" and not str(m["content"]).startswith("[")]
    s.say(job["say"])
    gate = None
    log(f"## The job\n{job['say']}\n")
    if use.get("plan"):                               # the planner first, then the app walks its plan
        from tasks import plan_try
        plan, _ = (plan_try.make_text if use.get("planner", "text") == "text" else plan_try.make)(port, job["say"], stop, think=int(use.get("think") or -1), log=log)
        ask = lambda system, text, shape: json.loads(plan_try.ask(port, [{"role": "system", "content": system}, {"role": "user", "content": text}], shape, 512, stop)["text"])      # noqa: E731
        gate = gates.Gates(lambda n: shutil.which(n) or (f"it was installed in this job ({n})" if fake and n in fake.has else "")) if use.get("gates", True) else None
        plan_walk.Walk(s, plan, ask, plan_try.KNOWN, gate, use.get("parts", True))
        if gate:
            gate.put_in, gate.wish = use.get("parts", True), job["say"]      # without his wish it held a test script back in four jobs that were all about his own program (12-27)
        r["plan"] = plan_cards.shown(plan)
        chat[-1]["content"] += f"\n\n{plan_cards.start(s)}"
    coming, said_all, opened = list(job.get("between", ())), [], None

    def change(args: dict):
        """As in worker.do: what the settings would ask is allowed and written down; a plain no stays a no."""
        look = change_where.Look(w.root, args, w.access)
        look.why = look.why or "the job needs it"
        for path in look.paths():
            question = look.may(w.desk, path, again=True)
            if question:
                r["asked"].append(str(question.get("summary"))[:200])
        if check and look.paths():
            check.before(change_where.NAME, {"files": look.files})
        look.write(w.desk)
        return look.say()

    def do(c: dict) -> str:
        nonlocal opened
        name_ = c["name"]
        try:
            args = json.loads(c["arguments"] or "{}")
            if not isinstance(args, dict):
                raise ValueError("an object is needed")
        except ValueError as exc:
            return f"error: the arguments are no JSON: {exc}"
        if name_ in stack.NAMES:
            got = s.tool(name_, args)
            if check and s.here and s.at != opened:
                opened = s.at
                check.begin(s.here)
            return got
        if gate and (stop_it := gate.before(name_, args, s.walk.kind(s.here))):
            if stop_it.startswith("STEPS: "):
                stop_it = "NOT RUN yet. The app put its small steps in first, then you come back here.\n" + s.walk.between(f"Get {stop_it[7:]} ready", "get_ready")
            s.event(f"GATE: {stop_it[:160]}")
            return stop_it
        note, want = c, str(args.pop("want", "") or "")
        if check and name_ != change_where.NAME:      # which files it changes is known only after it has looked
            check.before(name_, args)
        if dry:
            got = str(dry["answer"](world, name_, {**args, "want": want} if want else args))
        elif fake and name_ in ("web_search", "web_fetch"):
            got = fake.web(name_, args)
        elif name_ == "find":
            try:
                got = find_text.find(w.root, str(args.get("what") or ""), str(args.get("where") or ""))
            except ValueError as exc:
                got = f"error: {exc}"
        elif name_ == change_where.NAME:
            args["files"] = []
            try:
                got = change(args)
                args["files"] = got.files
            except (ValueError, OSError) as exc:
                got = f"error: {exc}"
            note = {**c, "arguments": json.dumps(args, ensure_ascii=False)}
        elif name_ in ("run", "run_command"):
            ran = desk.call(name_, args)
            got, note = ran.got, ran.call
            log(f"RAN {ran.command}")
        else:
            got = (fake.shut(name_, args) if fake else "") or worker.do(w.desk, name_, args, r["asked"])
        if gate:
            gate.after(name_, args, got)
            flows = [p.name for p in Path(w.root).glob("workflows/*.md")] if not dry else []
            if flows and gate.fixes and not gate.fixes[-1].startswith("(told) "):      # at once, not at the end: a step that never ended kept nothing
                got += f"\n[That worked after it had failed. Write it into the workflow now, before anything else (workflows/{', '.join(flows)}): {gate.fixes[-1]}]"
                gate.fixes[-1] = "(told) " + gate.fixes[-1]
        lines = re.fullmatch(r"\W*(?:lines?\s*)?(\d+)\s*(?:,|-|to|\.\.)\s*(\d+)\W*", want) if name_ == "read_file" else None
        if lines:                                     # "5,20": he means lines
            rows = [x for x in got.split("\n") if (m := re.match(r"[ \t]*(\d+)\|", x)) and int(lines[1]) <= int(m[1]) <= int(lines[2])]
            got = "\n".join(rows) or got
        if args.get("start_line") or args.get("end_line"):
            want = "all" if len(re.findall(r"(?m)^[ \t]*\d+\|", got)) <= 200 else want      # he gave the lines: that is what he looks for
            reading.shown = (str(args.get("path") or "").replace(str(root), "").strip("\\/") if not dry else str(args.get("path") or ""), s.at)
        if name_ == "read_file" and not dry:
            got = reading.cut(got, want, str(args.get("path") or "").replace(str(root), "").strip("\\/"), s.at)
        elif name_ == "read_file":
            got = reading.cut(got, want, str(args.get("path") or ""), s.at)
        if check:
            check.call(name_, args, got, not got.startswith("error:") and args.get("files") != [])
        s.note({"name": "run_command" if name_ == "run" and dry else note["name"], "arguments": json.dumps({"command": " ".join([str(args.get("what") or ""), str(args.get("target") or ""), *map(str, args.get("args") or [])]).strip()}) if name_ == "run" and dry else note["arguments"]}, got, str(root))
        return got + (f"\n[call {s.rec.calls}]" if len(got) > 3000 else "") + ("" if bare else s.tag("edit_file" if args.get("files") else name_))
    if use.get("from") and not dry:
        go_on(s, check, out.parent / str(use["from"]), name, Path(w.root), out / f"{tag}_kept", job["files"])
        chat, opened, coming = [chat[0], {"role": "user", "content": s.block(1)}], s.at, []
        log(f"## Goes on from {use['from']} at {s.number(s.here)}\n{chat[1]['content']}\n")
    elif check:
        opened = s.at
        check.begin(s.here)
    try:
        while True:
            t_turn = time.time()
            chat = alone(chat, window - extra) if bare else s.fit(chat, extra)
            said = worker.answer(port, chat, tools, end, stop, int(use.get("think") or 0))
            r["turns"] += 1
            log(f"## Turn {r['turns']} at {s.number(s.here) if s.here else '-'} ({record.size(chat) + extra} tokens) +{time.time() - t_turn:.0f} s\n" + (f"THINKS: {said['think'].strip()}\n\n" if said["think"].strip() else "") + (f"SAYS: {said['text'].strip()}\n" if said["text"].strip() else ""))
            if said["text"].strip():
                said_all.append(said["text"].strip())
                if said["calls"]:
                    s.speak(said["text"])
            if not said["calls"]:
                chat.append({"role": "assistant", "content": said["text"]})
                more = "" if bare else s.stopped(said["text"])
                if not more and (bare or not s.over) and (said["text"].strip().endswith("?") or not bare and s.here and s.here.get("pick")) and len(r["asked"]) < 12:
                    r["asked"].append(said["text"].strip()[-200:])
                    more = answers.pop(0) if answers else "You decide. Take the simplest way."
                    s.say(more)
                    log(f"[the user] {more}\n")
                if not more and coming:
                    more = coming.pop(0)[1]
                    s.say(more)
                    log(f"[the user] {more}\n")
                if not more:
                    r["how"] = "finished" if s.over or bare else "gave up"
                    break
                chat.append({"role": "user", "content": more + his_facts.under(more)})
                log(f"[to the worker] {more}\n")
                continue
            for n, c in enumerate(said["calls"]):
                c["id"] = c["id"] or f"c{r['turns']}_{n}"
            chat.append({"role": "assistant", "content": said["text"], "tool_calls": [{"id": c["id"], "type": "function", "function": {"name": c["name"], "arguments": c["arguments"] or "{}"}} for c in said["calls"]]})
            for c in said["calls"]:
                r["calls"] += 1
                got = do(c)
                log(f"CALL {r['calls']}: {c['name']} {c['arguments']}\n\n```\n{got[:4000]}\n```\n")
                chat.append({"role": "tool", "tool_call_id": c["id"], "content": got})
            if r["calls"] >= most:
                r["how"] = "too many calls"
                break
            if coming and r["calls"] >= coming[0][0]:
                text = coming.pop(0)[1]
                chat.append({"role": "user", "content": text})
                s.say(text)
                log(f"[the user] {text}\n")
            (out / f"{tag}_now.md").write_text(told(s), encoding="utf-8")
    except (worker.OutOfTime, TimeoutError):
        r["how"] = "out of time"
    except worker.Stopped:
        r["how"] = "stopped"
    except Exception as exc:
        import traceback
        log(traceback.format_exc())
        r["how"] = f"BROKE: {type(exc).__name__}: {exc}"
    r["says"], r["seconds"], r["clears"], r["at"] = (said_all or [""])[-1], round(time.time() - t0), s.clears, s.number(s.here) if s.here and not s.over and not bare else ""
    try:
        r["truth"] = dry["look"](world, s.state(), page.read_text(encoding="utf-8")) if dry else fake_pc.look(fake, job, "\n".join(said_all), r["asked"]) if fake else long_look.truth(w.root, job, "\n".join(said_all))
        if job.get("counts"):                         # the small tests also count how it went (tasks/small_jobs.py)
            r["truth"].update(small_jobs.count(job, small_jobs.measure(confusion.read(page.read_text(encoding="utf-8")), s.state(), r["asked"], "\n".join(said_all))))
    except Exception as exc:
        r["truth"] = {f"the look broke: {type(exc).__name__}: {exc}": False}
    r["tree"], r["events"] = told(s), [e for e in s.events if not e["what"].startswith("PLACE")]
    (out / f"{tag}.json").write_text(json.dumps(s.state(), ensure_ascii=False, indent=1), encoding="utf-8")
    return r


def told(s) -> str:
    out = []

    def walk(node, deep):
        for n in s.kids(node):
            out.append("  " * deep + f"- {s.number(n)} [{n['state']}]{' <== HERE' if n is s.here and not s.over else ''} {record.cut(n['what'], 110)}" + (f" => {record.cut(n['result'], 160)}" if n["result"] else "") + f" ({len(n['log'])} log lines, cleared {n['clears']})")
            walk(n, deep + 1)
    walk(None, 0)
    return "\n".join(out)


def run(app, out: Path, only=(), stop=lambda: False, use=None, times: int = 1) -> None:
    wrong = [n for n in only if n not in DRY and n not in FAKE and n not in REAL]
    if wrong:
        raise ValueError(f"There is no job {', '.join(wrong)}. There are: {', '.join([*REAL, *FAKE, *sorted(DRY)])}.")
    done = []
    for name in [n for n in (only or ["twelve"]) for _ in range(max(1, times))]:
        r = play(app, name, out, stop, use or {})
        done.append(r)
        text = ["# The stack, real model"]
        for x in done:
            good = [k for k, v in x["truth"].items() if v is True]
            facts = {k: v for k, v in x["truth"].items() if not isinstance(v, bool)}
            text += [f"\n## {x['job']}: {len(good)} of {sum(isinstance(v, bool) for v in x['truth'].values())} right; {x['how']}, {x['seconds']} s, {x['turns']} turns, {x['calls']} calls, cleared {x['clears']} times" + (f", stood at {x['at']}" if x["at"] else ""),
                     "not right: " + (", ".join(k for k, v in x["truth"].items() if v is False) or "nothing"), *([f"facts: {facts}"] if facts else []), x["tree"], *(f"- after call {e['after_call']}: {e['what'][:300]}" for e in x["events"]), f"=> {x['says'][:1500]}"]
        (out / "summary.md").write_text("\n".join(text), encoding="utf-8")
        if stop():
            return
