"""SAVED: a workflow that is kept (core/lang/workflows.py) runs again. The app fills in what is new this time, does each step exactly as it worked before without asking the model, and looks whether it did its work.
A step that fails: the way from before (when it was repaired once), what helped the last time, FIX IT, the question what has changed, and only then he. What helped is on trial in this run; it becomes a new version of the
workflow only when the whole of it went right. What can not be done twice (send, buy, add a line) is written down before it starts and never done again when a run is begun anew.
args: name, blanks {..}, there (False = the clock started it and nobody is there: what needs him waits, the rest that does not stand on it goes on), said (what he wrote behind the name)"""
from __future__ import annotations

import copy
import time
from pathlib import Path

from ... import blanks, reruns, saving, workflows
from ...engine import END, Loop, app, model
from .notes import here, state, step, write, remark, fill_plain, MANY, FILES
from .given import reckon, ask_blanks, ask_values, missing, write_text, look_for
from .doing import do, lost, look
from .mending import way, heal, ask_step

NAME, WHAT = "saved", "Runs a saved workflow, and repairs it when something has changed"
WHY = "His words: a workflow that can be called later, with healing loops so that it can update itself"


def begin(s):
    s.d.update({"name": str(s.args.get("name") or ""), "steps": [], "states": {}, "values": {}, "remarks": [], "changed": [], "results": {}})
    w = workflows.get(s.job.base, s.d["name"])
    if not w:
        names = ", ".join(x["name"] for x in workflows.all(s.job.base))
        s.end("impossible", why=f"There is no workflow called \"{s.d['name']}\"." + (f" There are: {names}." if names else " There are none yet."))
        return "not there", s.d["name"]
    v, s.d["name"], s.d["folder"] = workflows.current(w), w["name"], w.get("folder") or ""
    if s.d["folder"] and not Path(s.d["folder"]).is_dir():
        if not s.job.root or not Path(s.job.root).is_dir():
            s.end("impossible", why=f"Its folder {s.d['folder']} is not there")
            return "not there", s.d["folder"]
        remark(s, f"its folder {s.d['folder']} is not there any more, I worked in {s.job.root}")
        s.d["folder"] = str(s.job.root)
    before = workflows.running(s.job.base, w["name"])
    s.d["run"] = {"id": f"{time.time_ns()}", "job": str(s.job.path or ""), "chat": s.job.d.get("chat") or "", "at": time.time(), "steps": {}}
    if not workflows.begin(s.job.base, w["name"], s.d["run"]):
        s.end("impossible", why=f"I did not start \"{w['name']}\" a second time: {workflows.busy(s.job.base, w['name']) or 'it is still running'}.")
        return "it is running", ""
    if before.get("is") == "broken off" and before["hours"] < workflows.OLD and s.args.get("there", True):
        s.d["before"] = {"values": before.get("values"), "steps": before["steps"]}
    s.d.update({"v": v["v"], "trusted": v.get("state") == "trusted", "steps": copy.deepcopy(v["steps"]), "blanks": copy.deepcopy(v["blanks"]), "was_there": w.get("there"), "about": w.get("about") or ""})
    return "ok", f"version {v['v']}, {len(v['steps'])} steps"


def ready(s):
    """A run that broke off with the same values: what it did and can not be done twice is taken over."""
    here(s)
    old = s.d.get("before") or {}
    s.d["run"]["values"] = dict(s.d["values"])
    s.d["did"] = {n: r for n, r in (old.get("steps") or {}).items() if r.get("once")} if old.get("values") == s.d["values"] else {}
    if [1 for r in s.d["did"].values() if r.get("is") == "done"]:
        remark(s, "the run before did not get to its end; what must not be done twice was not done again")
    write(s)
    return "ok", ""


def next_(s):
    here(s)
    s.d["n"] = ""
    if s.d.get("stop"):
        return "all done", "he said stop"
    needs = saving.needs(s.d["steps"])
    good = {x["n"] for x in s.d["steps"] if state(s, x["n"])["is"] in ("done", "skipped")}
    for x in s.d["steps"]:
        n = x["n"]
        if state(s, n)["is"] == "open" and set([*needs[n], *(x.get("after") or [])]) <= good:
            s.d["n"] = n
            break
    else:
        waits = [x["n"] for x in s.d["steps"] if state(s, x["n"])["is"] == "aside"]
        if not waits:
            return "all done", ""
        s.d["n"], s.d["second"] = waits[0], True      # everything that goes without him is done: now he is needed
        r = state(s)
        r["is"] = "open"
        return r.pop("at", "do"), f"step {waits[0]} needs him"
    return missing(s) or "do", f"step {s.d['n']}: {step(s)['what'][:150]}"


def learn(s):
    """All right = the version counts one up, or what was repaired becomes a new version. Anything else changes nothing in the workflow."""
    s.d["n"] = ""
    how = {x["n"]: state(s, x["n"])["is"] for x in s.d["steps"]}
    bad = [x for x in s.d["steps"] if how[x["n"]] not in ("done", "skipped")]
    left = [x for x in s.d["steps"] if how[x["n"]] == "skipped" and not x.get("helper")]
    s.d["how"] = "right" if s.d["steps"] and not bad and not left else "cut" if s.d.get("his_no") or not bad else "wrong"
    new = None
    if s.d["how"] == "right" and (s.d["changed"] or s.d.get("quiet")):
        steps = []
        for x in s.d["steps"]:
            if x.get("helper"):
                continue
            x = {k: copy.deepcopy(v) for k, v in x.items() if k not in ("trial", "helper", "after") and v is not None}
            x["gave"] = str(s.d["results"].get(x["n"]) or x.get("gave") or "")[:600]
            x["once"] = saving.only_once(x, s.job.root, s.job.box)
            x["uses"] = [n for n in blanks.in_calls(here(s), [x["args"]])][:12] if not x.get("each") else []
            steps.append(x)
        new = {"steps": steps, "blanks": s.d["blanks"]}
    try:
        w = workflows.went(s.job.base, s.d["name"], s.d["v"], s.d["how"], "; ".join(s.d["changed"]) if s.d["how"] == "right" else "; ".join(f"step {x['n']}: {' '.join(str(state(s, x['n'])['said']).split())[:150]}" for x in bad[:2]),
                           reruns.picture(here(s), s.d["steps"], s.d["values"]) if s.d["how"] == "right" else None, new)
        s.d["now"] = w["now"]
    except (ValueError, OSError) as exc:              # he has forgotten it, or the disk is full: the work itself is done
        remark(s, f"I could not note this run with the workflow: {exc}")
    workflows.end(s.job.base, s.d["name"], s.d["run"], s.d["how"] == "right")
    s.d["ended"] = True
    return s.d["how"], ""


def close(s):
    if s.out.get("is"):
        return "ok", s.out["is"]
    if s.d.get("run") and not s.d.get("ended"):
        learn(s)
    done = [x for x in s.d.get("steps") or [] if state(s, x["n"])["is"] == "done" and not x.get("helper")]
    bad = [x for x in s.d.get("steps") or [] if state(s, x["n"])["is"] not in ("done", "skipped")]
    lines = [f"**{s.d['name']}**: " + ("done." if not bad and not s.d.get("part") else f"{len(done)} of {len(s.d['steps'])} steps are done." if done else "it did not work.")]
    lines += [f"- {fill_plain(s, x['what'])[:200]}" for x in done[:20]]
    last = s.d["results"].get(done[-1]["n"], "").strip() if done else ""
    if last and last != "(done, no output)":
        lines += ["", last if done[-1]["piece"].startswith(("find_out", "output")) else last[-1500:]]
    if bad:
        lines += ["", "Not done:", *(f"- {fill_plain(s, x['what'])[:200]}" + (f": {' '.join(str(state(s, x['n'])['said']).split())[-300:]}" if state(s, x["n"])["said"] else " (it stands on a step that did not work)" if not s.d.get("cut") else f" ({s.d['cut']})") for x in bad)]
        lines += [f"Say **run {s.d['name']}** to try again; what must not be done twice is not done twice."]
    if s.d["changed"]:
        lines += ["", ("Something had changed, and I repaired the workflow" + (f" (version {s.d.get('now')} now)" if s.d.get("how") == "right" else ", but only for this run: it did not get to its end") + ":"), *(f"- {c}" for c in s.d["changed"])]
    lines += ["", *(f"Note: {m}." for m in s.d["remarks"])] if s.d["remarks"] else []
    text = "\n".join(lines).strip()
    steps = [{"n": x["n"], "what": fill_plain(s, x["what"]), "is": state(s, x["n"])["is"], "said": str(state(s, x["n"])["said"])[:300]} for x in s.d.get("steps") or []]
    changes = [x["what"][:200] for x in done if not saving.looks_only(x)]
    if not bad and s.d.get("steps"):
        s.end("partly" if s.d.get("part") else "done", text=text, result=text[:300], steps=steps, changes=changes)
    elif done:
        s.end("partly", text=text, why=text[:300], steps=steps, changes=changes)
    else:
        why = "you said no" if s.d.get("his_no") else s.d.get("cut") or next((str(state(s, x["n"])["said"]) for x in bad if state(s, x["n"])["said"]), "") or "it did not start"
        s.end("impossible", why=why[:300], text=text, steps=steps, said_no=bool(s.d.get("his_no")))
    return "ok", s.out["is"]


def table() -> Loop:
    return Loop(NAME, "Saved workflow", WHAT, "begin", "close", 1, {
        "begin": app("Is there such a workflow, and is it free?", begin, {"ok": "reckon", "not there": "close", "it is running": "close"}, 1, "close", uses="config/lang/workflows"),
        "reckon": app("What is new this time? Dates, the newest file, his words", reckon, {"ok": "ready", "something is open": "blanks"}, 1, "learn"),
        "blanks": model("Which values does he want this time?", ask_blanks, {"ok": "values"}, 1, "values"),
        "values": app("You are asked for what only you know", ask_values, {"ok": "ready", "stop": "learn"}, 2, "learn", uses="A question to you"),
        "ready": app("Was a run broken off? What it did is not done twice", ready, {"ok": "next"}, 1, "learn"),
        "next": app("Which step can be done now?", next_, {"do": "do", "write": "write", "look for it": "find", "lost": "lost", "ask him": "ask_him", "all done": "learn"}, MANY, "learn"),
        "write": model("Write this text anew, with what was found now", write_text, {"ok": "next", "none": "next"}, MANY, "learn"),
        "find": model("Which value stands there now?", look_for, {"ok": "next", "none": "way"}, MANY, "learn"),
        "do": app("Does the step exactly as it worked before", do, {"done": "look", "next file": "do", "failed": "way", "lost": "lost", "said no": "next", "put aside": "next"}, FILES, "learn", uses="USE A TOOL, or the piece the step was made with"),
        "lost": app("It was started and cut off: did it happen?", lost, {"it happened": "look", "it did not": "do", "put aside": "next", "stop": "learn"}, MANY, "learn"),
        "look": app("Did it do its work?", look, {"right": "next", "not right": "way", "ask him": "ask_him"}, MANY, "learn"),
        "way": app("What is tried next?", way, {"again": "do", "next step": "next", "heal": "heal", "ask him": "ask_him"}, MANY, "learn"),
        "heal": model("What has changed, and what does this step need now?", heal, {"ok": "next", "left out": "next", "only he can": "ask_him", "no idea": "ask_him"}, MANY, "learn"),
        "ask_him": app("You are asked", ask_step, {"again": "do", "his idea": "next", "it is fine": "look", "skip": "next", "it failed": "next", "stop": "learn", "put aside": "next"}, MANY, "learn", uses="A question to you"),
        "learn": app("Did all of it go right? Then what helped is kept", learn, {"right": "close", "wrong": "close", "cut": "close"}, 1, "close", uses="config/lang/workflows"),
        "close": app("Tells you how it went", close, {"ok": END}, 1, END),
    })
