"""OUTPUT: where a result goes. The chat window; a file (written by USE A TOOL, so the settings and undo hold); a question to him; or a help prompt that he gives to another model, whose answer he brings back.
Only what is allowed and possible right now is offered: one place left = nobody is asked. A file that is there already is never overwritten without his word.
args: text, to "chat" | "file" | "question" | "helper" | "" (= choose), allowed [..], file, question, choices, by "model" | "user"
out: done(to, text, said, saved) | impossible(why, text, said_no): text is always there, so nothing that was worked out is lost"""
from __future__ import annotations

import re
import time
from pathlib import Path

from ... import finders, tools
from ...engine import END, Loop, app, call
from ..use_tool.v1 import yes

NAME, WHAT = "output", "Brings a result to its place: the chat, a file, a question to you, or a help prompt for another model"
WHY = "His own words: call it output, limit the choices, or let the user choose"
TO = {"chat": "he reads it here in the chat", "file": "it is kept as a file on this PC", "question": "it is a question that only he can answer", "helper": "nobody here can solve it: a help prompt for another, bigger model, which he passes on"}
LONGEST = 4000                                        # characters of a text shown together with a question
STOP = re.compile(r"^\W*(?:no|nope|stop|cancel|forget (?:it|that)|never ?mind|leave it|nein|abbrechen|lass (?:es|das))\W*$", re.I)
OTHER = re.compile(r"\b(?:other|another|new|different|ander\w+|neue\w*)\b", re.I)
RESERVED = {"con", "prn", "aux", "nul", *(f"{a}{n}" for a in ("com", "lpt") for n in range(1, 10))}      # no file can be called that on Windows


def helper(s) -> bool:
    """The help prompt is built by the app's own tool from docs/HELP.md: without either there is none."""
    from .... import help_request
    if s.job.box is None or not s.job.box.card("ask_for_help") or not (help_request.ROOT / "docs" / "HELP.md").is_file():
        return False
    access = getattr(s.job.box.desk, "access", None)
    return not (access and access.opt("tool.ask_for_help") in ("off", "no"))


def can(s, to: str) -> str:
    """"" or why this place is no choice now."""
    a = s.args
    if to == "chat":
        return "" if str(a.get("text") or "").strip() else "there is no text"
    if to == "file":
        if not str(a.get("text") or "").strip():
            return "there is no text"
        if s.job.box is None:
            return "no tools"
        return "" if s.job.root or a.get("file") and Path(str(a["file"])).is_absolute() else "no folder is known"
    if to == "question":
        return "" if str(a.get("question") or a.get("text") or "").strip() else "there is no question"
    if to == "helper":
        return "" if str(a.get("question") or a.get("text") or "").strip() and helper(s) else "no helper is set up"
    return f"there is no place called {to}"


def begin(s):
    a = s.args
    finders.ready(s.job)
    want = [a["to"]] if a.get("to") else []
    allowed = [t for t in dict.fromkeys(a.get("allowed") or TO) if t in TO]
    s.d["shut"] = {t: why for t in dict.fromkeys([*want, *allowed]) if (why := can(s, t))}
    if want and (want[0] in allowed or not a.get("allowed")):      # named by the caller: another place is not what was asked for
        if want[0] in s.d["shut"]:
            s.d["why"] = f"{want[0]}: {s.d['shut'][want[0]]}"
            return "nothing", s.d["why"]
        s.d["to"] = want[0]
        return want[0], "named"
    s.d["open"] = [t for t in allowed if t not in s.d["shut"]]
    if a.get("file") and "file" in s.d["open"] and a.get("by") != "user":      # who names a file wants a file
        s.d["to"] = "file"
        return "file", "a file is named"
    if len(s.d["open"]) == 1:
        s.d["to"] = s.d["open"][0]
        return s.d["to"], "the only one"
    if not s.d["open"]:
        s.d["why"] = "; ".join(f"{t}: {w}" for t, w in s.d["shut"].items()) or "no place is allowed"
        return "nothing", s.d["why"]
    return "which one", ", ".join(s.d["open"])


def options(s) -> dict:
    a = s.args
    text = str(a.get("text") or "")
    shown = f"The result ({len(text)} characters):\n{text[:1500]}" + ("\n[...]" if len(text) > 1500 else "")
    return {"question": "Where shall this go?" if a.get("by") == "user" else "Where does this belong?", "options": [[t, TO[t]] for t in s.d["open"]], "by": a.get("by") or "model",
            "context": [shown] if text else [], "think": False}


def took(s, out) -> None:
    if out["is"] == "done" and out.get("pick") in s.d["open"]:
        s.d["to"] = out["pick"]
    elif out.get("said_no"):
        s.d["why"], s.d["said_no"] = "you did not want it anywhere", True
    elif "chat" in s.d["open"]:                       # no usable answer: the place where nothing is changed and he sees it
        s.d["to"] = "chat"
    else:
        s.d["why"] = out.get("why") or "no place was chosen"


def where(s):
    return (s.d["to"], "chosen") if s.d.get("to") else ("nowhere", s.d.get("why") or "")


def chat(s):
    s.end("done", to="chat", text=str(s.args["text"]), said="", saved="", result="shown in the chat")
    return "ok", "shown"


# ---------- a file ----------
def called(s) -> str:
    """A name for it, from the first words of what it is about. No model needed."""
    head = next((x for x in [re.sub(r"^#+\s*", "", str(s.args.get("text") or "").strip().splitlines()[0]) if str(s.args.get("text") or "").strip().startswith("#") else "", s.job.d["wish"], "result"] if x), "result")
    words = re.findall(r"[^\W_]+", head)[:6]
    name = "-".join(words)[:60].lower() or "result"
    return f"{'the-' if name in RESERVED else ''}{name}.md"


def full(s) -> Path:
    named = str(s.args.get("file") or "").strip().strip("\"'")
    p = Path(named) if named else Path(called(s))
    p = p if p.is_absolute() else Path(s.job.root) / p
    return p / called(s) if p.is_dir() or named.endswith(("/", "\\")) else p


def free(p: Path) -> Path:
    """The next name that nobody has: "list 2.md"."""
    for n in range(2, 1000):
        q = p.with_name(f"{p.stem} {n}{p.suffix}")
        if not q.exists():
            return q
    return p.with_name(f"{p.stem} {time.strftime('%Y%m%d-%H%M%S')}{p.suffix}")


def holds(p: Path, text: str) -> bool:
    try:
        return p.read_bytes().decode("utf-8", "replace").replace("\r\n", "\n") == text.replace("\r\n", "\n")
    except OSError:
        return False


def name_it(s):
    """Is the place free? He named a file that is there: he is asked. The app made the name up: another one."""
    p = full(s)
    s.d["path"] = str(p)
    if not p.exists():
        return "free", str(p)
    if holds(p, str(s.args["text"])):
        return "it holds that already", str(p)
    if not s.args.get("file") or not p.is_file():
        s.d["path"] = str(free(p))
        return "free", s.d["path"]
    return "taken", str(p)


def taken(s):
    p = Path(s.d["path"])
    other = free(p)
    again = s.d.get("heard")
    said = s.ask_user((f"I did not understand \"{again[:100]}\". " if again else "") + f"The file {p} is there already. Shall I overwrite it, or write to {other.name}?", ["other name", "overwrite", "stop"], "choice")
    if STOP.search(said):
        s.d["why"], s.d["said_no"] = "you said no", True
        return "stop", said
    if re.search(r"\b(?:over ?write|replace|überschreib\w*|ersetz\w*)\b", said, re.I) and not re.search(r"\b(?:not|don'?t|never|no|nicht)\b", said, re.I):
        s.d["over"] = True
        return "go on", f"over {p.name}"
    if OTHER.search(said) or yes(said) or other.name.lower() in said.lower():      # a bare yes to "this or that": the way that loses nothing
        s.d["path"] = str(other)
        return "go on", other.name
    if again is not None:                             # twice not understood: nothing of his is touched
        s.d["path"] = str(other)
        return "go on", other.name
    s.d["heard"] = said
    return "again", said


def write(s) -> dict:
    """FIX IT may look for another folder, but never for a file of that name that is there already."""
    p = Path(s.d["path"])
    twin = not s.d.get("over") and any(n.rsplit("/", 1)[-1].lower() == p.name.lower() for n in finders.everything(s.job))
    return {"tool": "write_file", "inputs": {"path": str(p), "content": str(s.args["text"])}, "why": f"keep the result as {p.name}", **({"tries": 0} if twin else {})}


def wrote(s, out) -> None:
    if out["is"] == "done":
        path = Path(str((out.get("inputs") or {}).get("path") or s.d["path"]))
        path = path if path.is_absolute() or not s.job.root else Path(s.job.root) / path
        s.d["saved"] = str(path) if out.get("tool") == "write_file" and path.is_file() else s.d["path"] if Path(s.d["path"]).is_file() else ""
    s.d["why"] = "" if s.d.get("saved") else f"the file could not be written: {tools.bare(out.get('why') or out.get('what') or 'it is not there')}"
    s.d["said_no"] = bool(out.get("said_no"))


def is_there(s):
    """Not what the tool says counts, but what is on the disk."""
    if s.d.get("saved") and holds(Path(s.d["saved"]), str(s.args["text"])):
        s.end("done", to="file", text=str(s.args["text"]), said="", saved=s.d["saved"], result=f"saved as {s.d['saved']}")
        return "ok", s.d["saved"]
    s.d["why"] = s.d.get("why") or f"{s.d.get('saved')} does not hold the text"
    return "no", s.d["why"]


def same(s):
    s.d["saved"] = s.d["path"]
    return is_there(s)


# ---------- a question to him ----------
def question(s):
    a = s.args
    text, ask = str(a.get("text") or "").strip(), str(a.get("question") or "").strip()
    whole = "\n\n".join(x for x in (text[:LONGEST] + ("\n[...]" if len(text) > LONGEST else "") if text != ask else "", ask) if x)
    choices = [str(c) for c in a.get("choices") or []]
    if s.d.get("empty"):
        whole = f"I need an answer to this (question {s.d['empty'] + 1}):\n{whole}"
    said = s.ask_user(whole, choices, "user")
    if not said.strip():
        s.d["empty"] = s.d.get("empty", 0) + 1
        s.d["why"] = "no answer came"
        return "nothing said", ""
    if choices:
        from ..choose.v2 import read
        got = read(said, [[c, ""] for c in choices], 1)
        said = choices[got[0]] if got else said       # "2" is his answer number 2; his own words stay his own words
    s.end("done", to="question", text=text or ask, said=said, saved="", result=f"you said: {said}")
    return "ok", said


# ---------- another model ----------
def for_helper(s) -> dict:
    """The app knows what the helper must hear: what is wanted, what was tried and how that ended."""
    a, text = s.args, str(s.args.get("text") or "").strip()
    ask = str(a.get("question") or "").strip()
    did = [f"{t.get('tool')}: {' '.join(str(t.get('how')).split())[:200]}" for t in s.tray["tried"][-5:]]
    short = lambda x, room, lines=6: "\n".join(str(x).replace("```", "'''").splitlines()[:lines])[:room]   # noqa: E731  (the tool cuts at 60 lines, and its answer rules stand at the end)
    return {"tool": "ask_for_help", "tries": 0, "ask": False, "why": "a help prompt for another model",
            "inputs": {"step": short(ask or text, 600), "done": short(s.job.d["wish"] or "the question is answered", 600), "happened": short(text if ask else "see above", 2200, 25) or "nothing yet", "tried": short("; ".join(did), 900) or "nothing yet", "code": "none"}}


def prompt(s, out) -> None:
    got = re.search(r"```text\n(.*?)\n```", str(out.get("result") or ""), re.S)
    if out["is"] != "done" or not got:
        s.d["why"], s.d["said_no"] = f"no help prompt could be made: {out.get('why') or out.get('what') or 'it came out empty'}", bool(out.get("said_no"))
        return
    text = got[1]
    from .... import help_request
    if not s.job.root or not Path(s.job.root).resolve().is_relative_to(help_request.ROOT.resolve()):      # the prompt tells of this app: for any other job those lines are wrong (help_request.py, 12-20)
        text = re.sub(r"PROJECT:.*?(?=CURRENT STEP:)", "", text, flags=re.S)
        text = re.sub(r"REPLY RULES:.*", "REPLY RULES: Answer in short, plain steps. Say in one line what result means success.", text, flags=re.S)
    s.d["prompt"] = text.strip()


def pass_on(s):
    if not s.d.get("prompt"):
        return "no", s.d.get("why") or ""
    n = s.d.get("empty", 0)
    said = s.ask_user((f"No answer came yet (question {n + 1}). " if n else "") + f"I need help from another model. Copy this to it, and paste its answer here (or say stop). Look first whether something in it is private.\n\n```text\n{s.d['prompt']}\n```", ["stop"], "user")
    if STOP.search(said):
        s.d["why"], s.d["said_no"] = "you did not want to ask another model", True
        return "no", said
    if len(said.strip()) < 3 or yes(said) and len(said.split()) < 4:      # "ok" is not the answer of the other model
        s.d["empty"], s.d["why"] = n + 1, "no answer of the other model came"
        return "nothing said", said
    s.end("done", to="helper", text=s.d["prompt"], said=said, saved="", result=f"the other model says: {said[:300]}")
    return "ok", said


def close(s):
    if not s.out:
        s.end("impossible", why=s.d.get("cut") or s.d.get("why") or "it reached no place", text=str(s.args.get("text") or s.args.get("question") or ""), said_no=bool(s.d.get("said_no")))
    return "ok", s.out["is"]


def table() -> Loop:
    to = {"chat": "chat", "file": "name_it", "question": "question", "helper": "helper"}
    every = lambda step: {k: step for k in ("done", "partly", "need", "other", "impossible")}   # noqa: E731
    return Loop(NAME, "Output", WHAT, "begin", "close", 1, {
        "begin": app("Which places are allowed and possible now?", begin, {**to, "which one": "choose", "nothing": "close"}, 1, "close"),
        "choose": call("Which one of them?", "choose@v2", options, every("where"), 1, "where", take=took),
        "where": app("Goes to the place that was chosen", where, {**to, "nowhere": "close"}, 1, "close"),
        "chat": app("Shows it in the chat", chat, {"ok": "close"}, 1, "close"),
        "name_it": app("Is a file of that name there already?", name_it, {"free": "write", "it holds that already": "same", "taken": "taken"}, 1, "close"),
        "taken": app("Overwrite it, or another name? You are asked", taken, {"go on": "write", "again": "taken", "stop": "close"}, 2, "close", uses="A question to you"),
        "write": call("Writes the file", "use_tool@v2", write, every("is_there"), 1, "close", take=wrote),
        "is_there": app("Is it really on the disk?", is_there, {"ok": "close", "no": "close"}, 1, "close"),
        "same": app("The file is there and holds exactly this", same, {"ok": "close", "no": "close"}, 1, "close"),
        "question": app("Asks you", question, {"ok": "close", "nothing said": "question"}, 2, "close", uses="A question to you"),
        "helper": call("Builds the help prompt", "use_tool@v2", for_helper, every("pass_on"), 1, "close", take=prompt),
        "pass_on": app("You pass it on and bring the answer back", pass_on, {"ok": "close", "no": "close", "nothing said": "pass_on"}, 3, "close", uses="A question to you"),
        "close": app("Notes where it went", close, {"ok": END}, 1, END),
    })
