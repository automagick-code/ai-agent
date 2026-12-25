"""One long job in a SMALL window, two ways: "trail" (core/trail.py) and "plain" (the app's compression of today: summary, first and newest message kept).
A chat goes before the job, and a question is thrown in while it runs, as in real life. Inbox: {"do": "compose", "set": "lang", "part": "long", "only": ["trail", "plain"], "use": {"window": 20000, "desk": true}}
desk: commands go over the command desk (core/desk_run.py), only for the way "trail".
Any job of tasks/long_jobs.py: "only": ["shop:trail", "data:plain"], or "only": ["shop"] for both ways, or "use": {"job": "shop"}. Without a job it is the office one, as before.
Result: logs/compose/<time>/summary.md; <way>.md the whole run word for word; <way>.json the plan and all events."""
from __future__ import annotations

import json
import time
from pathlib import Path

from core import context_budget, desk_run, desk_say, summarize, today, trail, trail_find
from core import roles
from core.lang import app as lang_app
from core.lang import tools as lang_tools
from tasks import lang_bare, lang_try, long_jobs, long_look

JOBS, OFFICE = long_jobs.JOBS, long_jobs.JOBS["office"]
SAY, BEFORE, BETWEEN, WISHES = OFFICE["say"], OFFICE["before"], OFFICE["between"][0], OFFICE["wishes"]
AGAIN = {"type": "function", "function": {"name": "look_again", "description": "Shows the whole answer of an earlier call that was put away to save space.", "parameters": {"type": "object", "required": ["call"], "properties": {"call": {"type": "integer"}}}}}


def names(text: str, desk: bool) -> str:
    """With the desk the tools have other names, the instructions must say so too."""
    return text.replace("search_files", "find").replace("find_files", "find").replace("run_command", "run") if desk else text


def truth(w, job: dict = OFFICE, says: str = "") -> dict:
    return long_look.truth(w.root, job, says)


def which(way: str, use: dict) -> tuple[str, str]:
    """"shop:trail" -> ("shop", "trail"); "trail" alone means the job in use, or the office."""
    job, _, own = str(way).rpartition(":")
    job = job or str(use.get("job") or "office")
    if job not in JOBS or own not in ("trail", "plain"):
        raise ValueError(f"there is no {way}; jobs: {', '.join(JOBS)}; ways: trail, plain")
    return job, own


def play(app, ask, way: str, out: Path, stop, use: dict) -> dict:
    name, way = which(way, use)
    job, tag = JOBS[name], way if name == "office" else f"{name}-{way}"
    if (out / f"{tag}.md").exists():                  # the same once more (times): the first one stays
        tag += f"-{sum(1 for _ in out.glob(f'{tag}*.md')) + 1}"
    window, minutes, most, port = int(use.get("window") or 20000), float(use.get("minutes") or job.get("minutes") or 60), int(use.get("calls") or job.get("calls") or 250), app.server.status()["port"]
    w = lang_try.world(app, job["files"], programs=())
    lang_bare.shut(w)
    box, page = lang_app.box(app.base, w.desk, kept={}, stopped=stop), out / f"{tag}.md"
    page.write_text(f"# {tag}, window {window}\n", encoding="utf-8")

    def log(text: str) -> None:
        with page.open("a", encoding="utf-8") as f:
            f.write(text + "\n")
    t = trail.Trail(lang_app.asker(port, stop, 1), log, window) if way == "trail" else None
    hands = {"run", "run_command"} if t and use.get("desk") else set()
    tools = [*([x for x in lang_bare.TOOLS if x["function"]["name"] not in ("run_command", "search_files", "find_files")] + [desk_run.SPEC, trail_find.SPEC] if hands else lang_bare.TOOLS), *([AGAIN] if t else [])]
    if t and use.get("want"):
        tools = json.loads(json.dumps(tools))
        for x in tools:
            if x["function"]["name"] == "read_file":
                x["function"]["parameters"]["properties"]["want"] = trail.WANT
                x["function"]["parameters"]["required"] = ["path", "want"]
    extra = len(json.dumps(tools)) // 3
    messages = [{"role": "system", "content": names("\n".join([lang_bare.SYSTEM.format(root=w.root), lang_bare.ASK, today.say(), *lang_tools.house()]), bool(hands))}]
    for a, b in job["before"]:
        messages += [{"role": "user", "content": a}, {"role": "assistant", "content": b}]
    messages.append({"role": "user", "content": job["say"]})
    log(f"## The job\n{job['say']}\n")
    r = {"way": way, "how": "", "calls": 0, "turns": 0, "clips": 0, "nudges": 0, "asked": [], "says": "", "thrown_in": False, "job": name}
    coming, all_said = list(job["between"]), []
    t0, end, reply = time.time(), time.time() + minutes * 60, False
    desk = desk_run.of(box, w.root, lang_app.asker(port, stop, 1), lambda q: r["asked"].append(str(q.get("summary"))[:200]) or True, left=lambda: end - time.time(), log=log) if hands else None
    if t:
        t.heard(job["say"])
    plain_sum = summarize.make(port, roles.read(app.base, "Compressor"), window)
    try:
        while True:
            if t:
                messages = t.fits(messages, extra)
                send = t.sent(messages)
            else:
                before = context_budget.estimate(messages, tools)
                messages = context_budget.fit(messages, tools, window, 0.70, keep_first=True, summarize=plain_sum, keep=0.15)
                if context_budget.estimate(messages, tools) < before:
                    r["clips"] += 1
                    log(f"\n>>> APP: compressed {before} -> {context_budget.estimate(messages, tools)} tokens. The chat now begins:\n" + "\n".join(f"[{m['role']}] {trail.cut(m.get('content'), 1800)}" for m in messages[1:4]) + "\n")
                send = messages
            said = lang_bare.answer(port, send, tools, end, stop)
            r["turns"] += 1
            log(f"## Turn {r['turns']} ({context_budget.estimate(send, tools)} tokens)\n" + (f"THINKS: {said['think'].strip()}\n\n" if said["think"].strip() else "") + (f"SAYS: {said['text'].strip()}\n" if said["text"].strip() else ""))
            if t:
                t.words(said["text"])
            if not said["calls"]:
                messages.append({"role": "assistant", "content": said["text"]})
                r["says"] = said["text"].strip()
                all_said.append(r["says"])
                more = t.finished() if t and not reply else (f"{trail.NOTE} The question is answered. Go on with the work." if t and t.open() else "") if t else ""
                if not t and reply and r["nudges"] < len(job["between"]) - len(coming):
                    r["nudges"], more = r["nudges"] + 1, "ok, thanks. go on"      # what he would have to type
                reply = False
                if not more and coming and job.get("late", True):     # faster than he is: then he says it now
                    r["thrown_in"], reply, more = True, True, coming.pop(0)[1]
                    messages.append({"role": "user", "content": more})
                    log(f"[the user] {more}\n")
                    if t:
                        t.heard(more)
                    continue
                if not more:
                    r["how"] = "finished"
                    break
                messages.append({"role": "user", "content": more})
                log(f"[to the worker] {more}\n")
                continue
            if said["text"].strip() and reply:            # it answered him and went on working in the same breath
                all_said.append(said["text"].strip())
                reply = False
            for n, c in enumerate(said["calls"]):
                c["id"] = c["id"] or f"c{r['turns']}_{n}"
            numbers = range(r["calls"] + 1, r["calls"] + 1 + len(said["calls"]))
            messages.append({"role": "assistant", "content": said["text"], "tool_calls": [{"id": c["id"], "type": "function", "function": {"name": c["name"], "arguments": c["arguments"] or "{}"}} for c in said["calls"]], **({"_calls": tuple(numbers)} if t else {})})
            start, wants, whole = len(messages) - 1, False, {}
            for c in said["calls"]:
                r["calls"], ran = r["calls"] + 1, None
                if t and c["name"] in ("read_file", "look_again", "search_files") and t.full(messages, extra):
                    got = "not read: your chat is full. Work on ONE item now with what you have; read this when you need it for that item."
                elif t and c["name"] == "look_again":
                    try:
                        got = t.kept.get(int(json.loads(c["arguments"])["call"])) or "error: there is no such call"
                        got = desk_say.cut(got, max(8000, window * 3 // 4)) if desk_run.WHOLE in got else got
                    except (ValueError, KeyError, TypeError):
                        got = "error: say which call, as a number"
                elif c["name"] == "find" and hands:
                    try:
                        a = json.loads(c["arguments"] or "{}")
                        got = trail_find.find(w.root, str(a.get("what") or ""), str(a.get("where") or ""), t.put)
                    except (ValueError, AttributeError) as exc:
                        got = f"error: {exc}"
                elif c["name"] in hands:
                    try:
                        ran = desk.call(c["name"], json.loads(c["arguments"] or "{}"))
                        got = ran.got + (f"\n[shortened: look_again with call {r['calls']} shows all of it]" if ran.shortened else "")
                    except ValueError as exc:
                        got = f"error: the arguments are no JSON: {exc}"
                else:
                    got = lang_bare.do(box, c, end, r["asked"])
                    if t and use.get("want") and c["name"] == "read_file" and not got.startswith("error:"):
                        a = json.loads(c["arguments"])
                        got = t.focus(got, str(a.get("want") or ""), str(a.get("path") or "").replace(str(w.root), "").strip("\\/"))
                log(f"CALL {r['calls']}: {c['name']} {c['arguments']}\n\n```\n{got[:4000]}\n```\n")
                messages.append({"role": "tool", "tool_call_id": c["id"], "content": got, **({"_call": r["calls"]} if t else {})})
                if t:
                    failed = t.note(ran.call, ran.for_note(got), str(w.root)) if ran is not None else t.note(c, got, str(w.root))
                    wants = failed and not (ran is not None and ran.whole.startswith("NOT RUN")) or wants
                    if ran is not None:
                        whole[r["calls"]] = ran.all(got)
            if t:
                last = next((x for x in reversed(t.rows) if x["run"]), None) if hands else {"bad": True}
                messages = t.after(messages, wants and bool(last and last["bad"]), start)
                t.kept.update(whole)                  # only now: after() knows a failure by the short answer
            if r["calls"] >= most:
                r["how"] = "too many calls"
                break
            if coming and r["calls"] >= coming[0][0]:
                r["thrown_in"], reply, text = True, True, coming.pop(0)[1]
                messages.append({"role": "user", "content": text})
                log(f"[the user] {text}\n")
                if t:
                    t.heard(text)
    except (lang_bare.OutOfTime, TimeoutError):
        r["how"] = "out of time"
    except lang_app.Stopped:
        r["how"] = "stopped"
    except Exception as exc:
        import traceback
        log(traceback.format_exc())
        r["how"] = f"BROKE: {type(exc).__name__}: {exc}"
    r["seconds"], r["truth"], r["folder"] = round(time.time() - t0), truth(w, job, "\n".join(all_said)), str(w.root)
    if t:
        r["clips"] = sum(e["what"].startswith("CLIPPED") for e in t.events)
        r["side_questions_s"], r["items"], r["events"] = round(t.asked_s), t.items, t.events
        (out / f"{tag}.json").write_text(json.dumps({"items": t.items, "events": t.events, "rows": t.rows}, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    return r


def run(app, ask, out: Path, only=(), stop=lambda: False, use=None, times: int = 1) -> None:
    pages, use = [], use or {}
    ways = [y for x in (only or ("trail", "plain")) for y in ((f"{x}:trail", f"{x}:plain") if x in JOBS else (x,))]
    for way in ways:                                  # a wrong name is told before anything has run
        which(way, use)
    for way in [x for _ in range(times) for x in ways]:
        if stop():
            break
        r = play(app, ask, way, out, stop, use)
        wishes, name = [n for n in r["truth"] if n[0] != "("], r["job"]
        kept = [n for n in r["truth"] if n[0] == "(" and n != "(old tests)"]
        pages.append(f"## {r['way'] if name == 'office' else f'{name}, ' + r['way']}: {sum(r['truth'][n] for n in wishes)} of {len(wishes)} wishes right, " + (f"old tests {'pass' if r['truth']['(old tests)'] else 'FAIL'}" if "(old tests)" in r["truth"] else ", ".join(f"{n[1:-1]}: {'yes' if r['truth'][n] else 'NO'}" for n in kept)) + f"; {r['how']}, {r['seconds']} s, {r['turns']} turns, {r['calls']} calls, clipped {r['clips']} times, he had to say go on {r['nudges']} times"
                     + (f", side questions {r['side_questions_s']} s" if "items" in r else "") + f"\nnot right: {', '.join(n for n, v in r['truth'].items() if not v) or 'nothing'}\n" + "\n".join(f"- {'right' if v else 'WRONG'}: {n}" for n, v in r["truth"].items()) + f"\nfolder: {r['folder']}\n" + (("\n".join(f"- after call {e['after_call']}: {e['what']}" for e in r["events"]) + "\n") if "events" in r else "") + f"=> {r['says'][:1800]}\n")
        (out / "summary.md").write_text("# A long job in a small window\n\n" + "\n".join(pages), encoding="utf-8")
