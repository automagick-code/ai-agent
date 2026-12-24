"""TELL: the only piece that makes something a person reads. From the tray, nothing else: every sentence rests on facts there (the tested loop of core/loops/output.py), a pick comes from CHOOSE,
and "I did X" comes from what really ran, put together by the app, not by the model.
args: wish, kind (answer | list | write-up | report), file, facts (ids; none = all), open, decision"""
from __future__ import annotations

import re
from ....loops import engine as old
from ....loops import output
from ...ask import B, T, o
from ...engine import END, Loop, app, model

NAME, WHAT = "tell", "Writes what the user reads: only what is on the tray"
WHY = "The loop of 12-22 for facts, plain code for what was done"


def take(s):
    if s.args.get("kind") == "report":
        return "what was done", ""
    ids = s.args.get("facts")
    s.d["facts"] = [f for f in s.tray["facts"] if ids is None or f["id"] in ids]
    if not s.d["facts"]:
        return "nothing", "no fact on the tray"
    return "facts", f"{len(s.d['facts'])} facts"


def write(s):
    d, r = s.args, s.args.get("decision")
    wish, facts = d.get("wish") or s.job.d["wish"], s.d["facts"]
    if r:
        rests = {n for x in r.get("options") or [] for c in x["cells"] for n in c["facts"]}
        facts = [f for f in facts if f["id"] in rests] or facts
        wish += (f"\n\nThe app compared the options already. It picked {r['pick']}, because: {r['why']}." + (f" Against it: {r['against']}." if r.get("against") else "")
                 + (f" {'Just as good' if r.get('tie') else 'Second'}: {r['second']}" + (f" ({r.get('second_why') or r.get('change')})" if r.get("second_why") or r.get("change") else "") + "." if r.get("second") else "")
                 + (f" {r['no_fit']}." if r.get("no_fit") else "") + (f" Taken as usual, because he did not say it: {', '.join(r['usual'][:3])}." if r.get("usual") else "")
                 + "\nThe first point says this pick and the reason. Then what speaks against it, and when the second one is better. Name what was taken as usual, so he can say it is not so.")
    kind = d.get("kind") if d.get("kind") in ("answer", "list", "write-up") else "answer"
    s.d["tries"] = s.d.get("tries", 0) + 1
    out = s.d.setdefault("output", {}).setdefault(str(s.d["tries"]), {"wish": wish, "kind": kind, "rules": [*s.job.d["rules"], *([f"Last time this was wrong: {s.d['broken']}"] if s.d.get("broken") else [])], "file": d.get("file") or "", "facts": facts,
                                                                     "open": list(d.get("open") if d.get("open") is not None else s.tray["open"]), "pages": {}, "questions": []})
    ask = lambda q, shape, system="", think=False: s.job.asker(q, shape, system, think)   # noqa: E731
    write_ = (lambda path, text: s.job.box.execute("write_file", {"path": str(path), "content": text}) and full(s, path)) if s.job.box else None
    if d.get("file") and s.job.box and not out.get("chat"):
        asks = s.job.box.gate(s.job.box.card("write_file"), {"path": str(full(s, d["file"])), "content": "x"})
        if asks:
            from ..use_tool.v1 import yes
            if not yes(s.ask_user(f"May I write {full(s, d['file'])}?", ["yes", "no"], "yes")):
                out["file"] = ""
    old.run(output.LOOP, output.Out(out, write=lambda path, text: write_(full(s, path), text), spare=s.job.path.parent / "kept" if s.job.path else None, ask=ask, stopped=s.job.stopped, say=s.job.say), lambda _d: s.job.save())
    s.d["text"], s.d["saved"] = out["chat"], out.get("saved") or ""
    first = next((p["text"] for part in out["parts"] for p in part["points"][:2]), "") + " ".join(p["text"] for part in out["parts"] for p in part["points"][1:2])
    if r and r["pick"].lower().split()[0] not in first.lower() and not s.d["saved"]:      # it did not say the pick: the app does
        s.d["text"] = f"I would take **{r['pick']}**: {r['why']}\n\n{s.d['text']}"
    return "written", s.d["text"][:200]


def full(s, path):
    from pathlib import Path
    p = Path(path)
    return p if p.is_absolute() or not s.job.root else s.job.root / p


def rules(s):
    """Did it keep his rules (length, language, no foreign words)?"""
    if not s.job.d["rules"] or s.d["tries"] > 1:
        return "kept", ""
    got = s.ask([*(f"Rule: {r}" for r in s.job.d["rules"]), "The text for the user:", "<<<", s.d["text"][:5000], ">>>", "", "- broken: true only when the text clearly breaks one of these rules. - which: which rule, and where."], o(broken=B, which=T))
    if got.get("broken") and got.get("which"):
        s.d["broken"] = got["which"]
        return "broken", got["which"]
    return "kept", ""


def report(s):
    """What was done, from the book of what really ran."""
    t, lines = s.tray, []
    side = [x for x in t["did"] if s.args.get("part") and x.get("part") != s.args["part"]]       # what detours did
    mine = [x for x in t["did"] if x not in side]
    done, left = [x for x in mine if x.get("ok")], [x for x in mine if not x.get("ok")]
    head = s.args.get("head") or ("Done." if done and not left and not s.args.get("open") else "Partly done." if done else "Not done.")
    lines += [head, *(s.args.get("tells") or [])]
    if s.args.get("tells"):
        lines.append("")
    for x in done:
        if len(mine) == 1 and not side:      # his own words back to him say nothing
            lines += [reason(how) for how in (x.get("how") or [])[:5] if not s.args.get("plain")]         # what it was, and where: he believed something else (12-23: the commas; it was a missing folder)
            lines += [f"Checked: {first_line(x['proof'])}"] if x.get("proof") and x["proof"] != "it was looked at" else []
            continue
        lines.append(f"- {first_line(x['what'])}" + (f"\n  Checked: {first_line(x['proof'])}" if x.get("proof") else ""))
        lines += [f"  - {how}" for how in x.get("how") or [] if not s.args.get("plain")]      # how a program was mended is nothing for him
    lines += [f"- On the way: {first_line(x['what'])} - dealt with" + "".join(f"\n  - {how}" for how in x.get("how") or []) for x in side if x.get("ok")]
    if left:
        lines += ["", "**Not done:**", *(f"- {x['what']}: {x.get('why') or 'it did not work'}" for x in left)]
    if s.args.get("open"):
        lines += ["", "**Still open:**", *(f"- {x}" for x in dict.fromkeys(s.args["open"]))]
    if t["notes"]:
        lines += ["", *(f"{n}" for n in dict.fromkeys(t["notes"][-6:]))]
    if s.args.get("files"):
        lines += ["", "Files changed: " + ", ".join(s.args["files"][:15]) + ". Say **undo that** to put them back."]
    s.d["text"] = "\n".join(lines)
    return "ok", head


def reason(how: str) -> str:
    """The file and the why of a change, without what kind of change it was."""
    m = re.match(r"(?:change a part of a file|write a file|delete a file) (\S+)[^(]*\((.{12,})\)\s*$", str(how), re.S)
    return f"- {re.split(r'[\\/]', m[1])[-1]}: {' '.join(m[2].split())[:300]}" if m else f"- {first_line(how)}"


def first_line(text: str) -> str:
    """For people: without the inner remarks, and not a whole program."""
    line = str(text).split("\n(That is:")[0].split(" (it is in the way of:")[0].split("\n(It belongs to")[0].strip()
    return line if len(line) < 260 else line[:240].rsplit(" ", 1)[0] + " ..."


def nothing(s):
    open_ = s.args.get("open") or s.tray["open"]
    looked, searched = s.args.get("looked") or [], s.args.get("searched") or []
    s.d["text"] = ("I could not find this out." + (f" Why: {'; '.join(open_[:4])}." if open_ else "") + (f" I searched for: {'; '.join(searched[:6])}." if searched else "") + (f" I read: {', '.join(looked[:6])}." if looked else "")
                   + "\nTell me where else to look, or say it in other words.")
    s.d["empty"] = True
    return "ok", ""


def close(s):
    text = s.d.get("text") or ""
    if not text:                                      # never silence: the facts as they are
        text = "\n".join(f"- {f['text']}" for f in s.d.get("facts") or []) or "It ended without a result" + (f": {s.d['cut']}" if s.d.get("cut") else ".")
    if s.d.get("empty"):
        s.end("impossible", why="nothing was found", text=text)
    else:
        s.end("done", result=text[:200], text=text, saved=s.d.get("saved") or "")
    return "ok", ""


def table() -> Loop:
    return Loop(NAME, "Tell", WHAT, "take", "close", 1, {
        "take": app("What is on the tray for this?", take, {"facts": "write", "what was done": "report", "nothing": "nothing"}, 1, "close"),
        "write": model("Writes it; every sentence names the facts it rests on, and the app checks that", write, {"written": "rules"}, 2, "close"),
        "rules": model("Did it keep the user's own rules?", rules, {"kept": "close", "broken": "write"}, 2, "close"),
        "report": app("Puts together what really ran, with the proof", report, {"ok": "close"}, 1, "close"),
        "nothing": app("Says that nothing was found, where it looked and why", nothing, {"ok": "close"}, 1, "close"),
        "close": app("Hands it to you", close, {"ok": END}, 1, END),
    })
