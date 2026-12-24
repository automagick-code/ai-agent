"""saved@v1, doing a step: exactly the call that worked before, once and never twice; and the look whether it did its work."""
from __future__ import annotations

import copy
import re
from pathlib import Path

from ... import blanks, engine, reruns, saving, tools, workflows
from ...engine import Stopped, Waiting
from ..fix_it.v1 import plain
from .notes import Aside, here, state, step, write, ask_him, waiting, remark, fill, args_of, FIX


def before_it(s, x: dict, args: dict, files: dict) -> tuple[dict, str]:
    """What the app sees before the step runs: a file that was moved, a change that stands there already."""
    if x["piece"].startswith("use_tool"):
        for old in x.get("uses") or []:
            same = [n for n in files if n.rpartition("/")[2].lower() == old.rpartition("/")[2].lower()]
            if old not in files and len(same) == 1 and old != (x.get("check") or {}).get("file"):
                new = blanks.put(args, old, "x")
                if new != args:
                    args = blanks.fill(new, {"x": same[0]}, tools.WINDOWS)
        i = args["inputs"] if isinstance(args.get("inputs"), dict) else {}
        if args.get("tool") == "delete" and i.get("path") and s.job.root and not (Path(s.job.root) / str(i["path"])).exists():
            return args, "it is gone already"
        if args.get("tool") == "edit_file" and i.get("old_text") and i.get("new_text") and str(i.get("path")).replace("\\", "/") in files:
            from ... import peek
            text = peek.text(files[i["path"].replace("\\", "/")])
            if i["new_text"] in text and i["old_text"] not in text:
                return args, "it stands there like that already"
    return args, ""


def going(s, n: str, more: dict) -> dict | None:
    """The call of this step that has begun and is not at its end. It is noted in the call itself: when a run is stopped, the engine puts all other notes of the step back to its start, and nobody would know that it ran."""
    return next((x for x in s.d["subs"].values() if x.get("of") == [n, more.get("file") or ""]), None)


def one_call(s, x: dict, r: dict, more: dict, tries: int):
    """One call of this step, from its start or from where it stood when the app went off. -> (done | failed | lost | said no, note)"""
    files, sub = here(s), going(s, x["n"], more)
    if sub is not None:
        r["given"], r["marks"] = sub["given"], sub["marks"]
        s.d["run"]["steps"][x["n"]] = {"is": "started", "once": bool(x.get("once")), "args": sub["given"], "marks": sub["marks"]}
        if sub.get("at") == "run" and x.get("once"):
            sub.pop("of")
            return "lost", "the app went off while it ran"
    else:
        try:
            args, there = before_it(s, x, fill(s, x["args"], more), files)
        except blanks.Bad as exc:
            r["said"], r["only_he"] = str(exc), True
            return "failed", str(exc)
        lost_ = sorted(blanks.used(args))
        if lost_:
            r["said"], r["ran"] = r["said"] or f"it is not known what {', '.join(lost_).replace('_', ' ')} is this time", True
            return "failed", r["said"]
        if there:
            r["result"], r["given"] = there, args
            return "done", there
        was = s.d["did"].pop(x["n"], None) if x.get("once") and not more else None
        if was and was.get("args") == args:           # the run before did it, or was cut off in it
            r["given"] = args
            if was.get("is") == "done":
                r["result"] = was.get("result") or ""
                return "done", "done in the run before"
            r["marks"] = was.get("marks") or {}
            return "lost", "the run before was cut off in it"
        key = ""
        if x["piece"].startswith("use_tool") and args.get("tool"):
            w = workflows.get(s.job.base, s.d["name"]) or {}
            key = reruns.permission(s, x, args.get("inputs") or {}, {"is": w.get("always") or [], "add": lambda sign: workflows.always(s.job.base, s.d["name"], sign)}, lambda q, c, e: ask_him(s, q, c, e))
        look = [m for m in blanks.in_calls(files, [args])] + ([fill(s, x["check"]["file"], more)] if (x.get("check") or {}).get("file") else [])
        if x.get("once"):                             # was it done, when the app goes off just now? The files its script speaks of will tell
            look += [n for n in blanks.in_calls(files, [{"text": saving.whole_text({"args": args}, s.job.root)}]) if n not in look]
        r["given"], r["marks"] = args, {n: reruns.mark(files, n) for n in look[:40]}
        s.d["run"]["steps"][x["n"]] = {"is": "started", "once": bool(x.get("once")), "args": args, "marks": r["marks"]}
        write(s)
        what = fill(s, x["what"], more)
        sub = s.d["subs"][f"do.{len(s.d['subs']) + 1}"] = {"of": [x["n"], more.get("file") or ""], "given": args, "marks": r["marks"], "yes": key,
                                                         "args": {**args, "why": what, "tries": tries, "ask": False} if x["piece"].startswith("use_tool") else {**args, "why": what} if x["piece"].startswith("find_out") else args}
        s.job.save()
    try:
        out = engine.walk(s.job, x["piece"], sub["args"], sub, s.path)
    except Waiting as w:
        if not s.args.get("there", True) and not s.d.get("second"):
            raise Aside() from None
        raise waiting(s, w) from None
    except Stopped:
        workflows.rest(s.d["run"]["id"])
        raise
    sub.pop("of", None)
    if sub.get("yes"):                                # a yes that was not used counts for nothing later
        s.job.d["answers"].pop(sub["yes"], None)
    r["need"] = out.get("what") if out["is"] == "need" and out.get("kind") == "user" else ""
    if out["is"] == "done" or out["is"] == "partly" and x["piece"].startswith(("output", "code", "plan")):
        r["result"] = tools.bare(out.get("result") or "") if x["piece"].startswith("use_tool") else str(out.get("text") or out.get("result") or "")
        if not x["piece"].startswith("use_tool"):
            return "done", r["result"][:200]
        new, given = {"tool": out.get("tool") or args_of(r).get("tool"), "inputs": out.get("inputs") or {}}, args_of(r)
        r["first"] = reruns.remedies(sub)
        other = given.get("tool") and plain(new["tool"], new["inputs"]) != plain(given["tool"], s.job.box.typed(s.job.box.card(given["tool"]) or {"inputs": {}}, given.get("inputs") or {})[0]) or x.get("trial") and not x["args"].get("tool")
        why = saving.no_repair({"args": given}, {"args": new}) if other else ""
        if why:
            r["said"] = f"{reruns.said(sub, out)}\nA repair was tried ({str(new['inputs'].get('command'))[:200]}), but {why}"
            return "failed", why
        if other or given != fill(s, x["args"], more):       # mended, or the app itself saw that a file was moved
            r["new"] = blanks.again(new, [y["args"] for y in s.d["steps"]], {**s.d["values"], **more})
        return "done", r["result"][:200]
    if out.get("said_no"):
        return "said no", out.get("why") or ""
    r["said"] = reruns.said(sub, out)
    if x.get("once") and reruns.unknown(sub):
        return "lost", "nobody knows whether it did it"
    return "failed", r["said"][:250]


def do(s):
    x, r = step(s), state(s)
    here(s)
    tries = r.get("tries", 0 if x.get("was") or x.get("before") or x.get("once") or x.get("helper") else FIX)
    if "tries" not in r:
        r["tries"] = tries
        r["tried"].append("fix" if tries else "plain")
    try:
        if x.get("each"):
            return each(s, x, r, tries)
        out, note = one_call(s, x, r, {}, tries)
    except Aside:
        r["is"], r["at"] = "aside", "do"
        return "put aside", "it needs him"
    return settle(s, x, r, out), note


def settle(s, x: dict, r: dict, out: str) -> str:
    if out == "said no":
        r["is"], s.d["his_no"] = "failed", True
        r["said"] = "you said no"
    return out


def each(s, x: dict, r: dict, tries: int):
    """The same call for every file that is there now. Files that are done already are left alone."""
    files = here(s)
    if "todo" not in r:
        done = set(((workflows.get(s.job.base, s.d["name"]) or {}).get("handled") or {}).get(x["n"], [])) if x.get("once") else set()
        r["todo"] = [f for f in sorted(blanks.all_of(files, x["each"])) if not (reruns.mark(files, f) in done if x.get("once") else made_from(s, x, f, files))]
        r["good"], r["bad"], r["texts"] = 0, [], []
        r["of"] = len(r["todo"])
    if r["todo"]:                                     # one file at a time, each a step of its own: stopped here or there, no file is done twice or left out
        f = r["todo"][0]
        sign = reruns.mark(files, f)
        out, note = one_call(s, x, r, blanks.of_file(f), 0 if r["good"] else tries)
        if out == "lost":
            if [n for n, m in (r.get("marks") or {}).items() if n != f and m != reruns.mark(here(s), n)]:
                out = "done"
            else:
                return "lost", f"{f}: {note}"
        if out == "said no":
            return settle(s, x, r, out), note
        r["todo"].pop(0)
        if out == "done":
            r["good"] += 1
            r["texts"].append(r.get("result") or "")
            if r.get("new"):
                x.setdefault("was", {k: copy.deepcopy(x.get(k)) for k in ("piece", "args", "check")})
                x["args"] = r.pop("new")
                r["mended"] = True
            if x.get("once"):
                workflows.handled(s.job.base, s.d["name"], x["n"], [sign])
        else:
            r["bad"].append(f"{f}: {' '.join(str(r.get('said') or note).split())[-160:]}")
        if r["todo"]:
            return "next file", f"{f}: {out}"
    if r["bad"] and not r["good"]:
        r.pop("todo")
        return "failed", r["bad"][0]
    r["result"] = "\n".join(t for t in r["texts"] if t)
    if r["bad"]:
        s.d["part"] = True
        remark(s, f"{len(r['bad'])} of {r['of']} files did not work: {'; '.join(r['bad'][:5])}")
    if not r["of"]:
        remark(s, f"there was nothing new to do in {x['each']['folder'] or 'the folder'} (.{x['each']['end']} files)")
    return "done", f"{r['good']} of {r['of']} files"


def made_from(s, x: dict, f: str, files: dict) -> bool:
    """Is there already what this step makes of the file, and is it newer?"""
    try:
        stem = blanks.of_file(f)["name"]
        return any(n != f and stem in n and files[n].stat().st_mtime >= files[f].stat().st_mtime for n in blanks.in_calls(files, [fill(s, x["args"], blanks.of_file(f))]))
    except (OSError, blanks.Bad):
        return False


def lost(s):
    """It was started, and nobody knows whether it did its work. The app looks at the files first; only when it can not see it, he is asked."""
    x, r, files = step(s), state(s), here(s)
    marks, text = dict(r.get("marks") or {}), saving.whole_text({"args": args_of(r)}, s.job.root)
    marks |= {n: "" for n in blanks.in_calls(files, [{"text": text}]) if n not in marks}
    target = {fill(s, x["check"]["file"])} if (x.get("check") or {}).get("file") and not x.get("each") else set()
    touched = [n for n, m in marks.items() if m != reruns.mark(files, n)]
    if touched:
        said = "yes"
    elif target & set(marks) or saving.ADDS.search(text) and not saving.SENDS.search(text) and marks:
        said = "no"                                   # the file it adds to is as it was
    else:
        try:
            said = ask_him(s, f"I started this and lost the answer: {x['what'][:200]}\n{str(saving.inputs_of({'args': args_of(r)}).get('command') or '')[:300]}\nI can not see whether it happened. Did it?", ["yes, it happened", "no, do it again"])
        except Aside:
            r["is"], r["at"] = "aside", "lost"
            return "put aside", ""
    if not re.match(r"^\W*(?:yes|it did|it happened|ja|no\W+do it|do it|again)\b", said, re.I) and said != "no":
        r["is"], r["said"], s.d["stop"], s.d["his_no"] = "failed", "it was cut off, and it is not known whether it happened", True, True
        return "stop", said
    if x.get("each") and r.get("todo"):               # one file of many: noted, and on with the others
        if re.match(r"^\W*(?:yes|it did|it happened|ja)\b", said, re.I):
            f = r["todo"].pop(0)
            r["good"] += 1
            workflows.handled(s.job.base, s.d["name"], x["n"], [reruns.mark(files, f)])
        return "it did not", "on with the files"
    if re.match(r"^\W*(?:yes|it did|it happened|ja)\b", said, re.I):
        r["result"] = r.get("result") or ""
        return "it happened", ", ".join(touched)
    return "it did not", ""


def look(s):
    x, r = step(s), state(s)
    here(s)
    result = str(r.get("result") or "")
    try:
        wrong = reruns.check(fill(s, x.get("check") or {}), s.job.root, result) if not x.get("each") else ""
    except (OSError, blanks.Bad) as exc:
        wrong = str(exc)
    if wrong:
        r["said"], r["ran"] = wrong, True
        r.pop("new", None)
        return ("ask him" if x.get("once") else "not right"), wrong
    r["is"] = "done"
    s.d["results"][x["n"]] = result[:20000]
    s.d["run"]["steps"][x["n"]] = {"is": "done", "once": bool(x.get("once")), "args": args_of(r), "result": result[:3000]}
    write(s)
    file = (x.get("check") or {}).get("file")
    if file and saving.tool_of(x) not in ("edit_file", "write_file") and (r.get("marks") or {}).get(fill(s, file)) and r["marks"][fill(s, file)] == reruns.mark(here(s), fill(s, file)):
        remark(s, f"{fill(s, file)} was there before and was not written anew")
    if not x.get("helper"):
        s.tray["did"].append({"what": fill(s, x["what"]), "ok": True})
    for b in s.d["blanks"]:                           # what other steps take from it
        if b["kind"] == "step" and b["step"] == x["n"]:
            value = result.strip() if b.get("whole") and "before" not in b else blanks.take(result, b)
            if value:
                s.d["values"][b["name"]] = value
    mended(s, x, r)
    return "right", result[:200]


def mended(s, x: dict, r: dict) -> None:
    """What helped takes the place of the old call: for this run now, for the workflow only when all of it went right."""
    form = {k: copy.deepcopy(x.get(k)) for k in ("piece", "args", "check", "before")}
    if x.get("trial"):
        old = r.get("old")
        x["args"] = r.get("new") or x["args"]
        if old:                                       # the step itself works: only now what was put before it for that stays too
            for y in [*(y for y in s.d["steps"] if y.get("trial") and y["n"] in (x.get("after") or [])), x]:
                y.pop("trial", None)
                s.d["changed"].append(f"{'before ' if y is not x else ''}step {x['n']}: {fill(s, y['what'])[:200]}")
            x["was"] = old
    elif r.get("new") and not x.get("helper"):
        x["was"], x["args"] = form, r["new"]
        what = saving.inputs_of(x).get("command") or saving.inputs_of(x).get("path") or saving.tool_of(x)
        s.d["changed"].append(f"step {x['n']} is now: {fill(s, str(what))[:200] if what else x['what'][:200]}")
    elif r.get("mended"):
        s.d["changed"].append(f"step {x['n']} is called another way now")
    elif r.get("older"):
        s.d["changed"].append(f"step {x['n']} works again the way it did before")
    for first in r.pop("first", None) or []:
        first["args"] = blanks.again(first["args"], [y["args"] for y in s.d["steps"]], s.d["values"])
        if any(b["args"] == first["args"] for b in x.get("before") or []) or saving.only_once(first, s.job.root, s.job.box):
            continue
        if reruns.brings(first, x):
            n = put_in(s, x, first)
            state(s, n)["is"] = "done"
            s.d["changed"].append(f"before step {x['n']}: {first['what'][:200]}")
        else:
            x.setdefault("before", []).append(first)
            s.d["quiet"] = True                       # kept with the workflow, not worth a word
    r.pop("new", None)


def put_in(s, x: dict, new: dict, **more) -> str:
    """A step before this one."""
    k = 1
    while f"{x['n']}-{k}" in s.d["states"] or any(y["n"] == f"{x['n']}-{k}" for y in s.d["steps"]):
        k += 1
    new = {"seen_by": "", "gave": "", "check": {}, "uses": [], "once": False, **copy.deepcopy(new), "n": f"{x['n']}-{k}", **more}
    new["once"] = saving.only_once(new, s.job.root, s.job.box)
    s.d["steps"].insert(s.d["steps"].index(x), new)
    x["after"] = [*(x.get("after") or []), new["n"]]
    return new["n"]
