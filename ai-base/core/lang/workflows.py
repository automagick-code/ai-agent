"""SAVED WORKFLOWS: a job that worked, kept so it can be run again by its name, by him or by the clock. One plain JSON file each under config/lang/workflows/, all its versions in it: a repair makes a new version and never
overwrites the old one. How one is made from a plan: saving.py; how one runs and heals itself: pieces/saved."""
from __future__ import annotations

import difflib
import json
import os
import re
import threading
import time
from datetime import date, datetime
from pathlib import Path

from .. import procs
from . import blanks, reruns, saving

_lock = threading.RLock()
_mine: set[str] = set()                               # what runs in this very process
KEEP, RUNS, TRUST, FAILS = 12, 20, 2, 3               # versions and runs kept; right in a row until trusted; failed in a row until its timer stops
WAITS, OLD = 48, 12                                   # hours: a run that waits for him holds the place so long; a run that broke off is gone on with so long


# ---------- the files ----------
def home(base) -> Path:
    return Path(base) / "config" / "lang" / "workflows"


def _slug(name: str) -> str:
    slug = "-".join(re.findall(r"\w+", str(name).lower()))[:60] or "workflow"
    return f"{slug}-" if re.fullmatch(r"con|prn|aux|nul|com\d|lpt\d", slug) else slug


def _read(file: Path) -> dict | None:
    """The file; broken (the PC went off, he edited it by hand): the copy from before."""
    for f in (file, file.with_suffix(".bak")):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(d, dict) and str(d.get("name") or "") and _sound(d):
            return d
    return None


def _sound(d: dict) -> bool:
    """Can it be run? He may have changed it by hand."""
    vs = d.get("versions")
    good = isinstance(vs, list) and vs and not [v for v in vs if not (isinstance(v, dict) and isinstance(v.get("v"), int) and isinstance(v.get("steps"), list) and v["steps"] and isinstance(v.get("blanks"), list))]
    good = good and not [s for v in vs for s in v["steps"] if not (isinstance(s, dict) and s.get("n") and isinstance(s.get("piece"), str) and isinstance(s.get("args"), dict))]
    return bool(good and not [b for v in vs for b in v["blanks"] if not (isinstance(b, dict) and b.get("name") and b.get("kind") in ("date", "newest", "step", "word", "text"))])


def _write(file: Path, d: dict, spare: bool = True) -> None:
    file.parent.mkdir(parents=True, exist_ok=True)
    tmp = file.with_suffix(f".{os.getpid()}-{threading.get_ident()}.tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    if spare and file.exists() and _whole(file):
        _swap(file, file.with_suffix(".bak"))
    _swap(tmp, file)


def _whole(file: Path) -> bool:
    try:
        d = json.loads(file.read_text(encoding="utf-8"))
        return isinstance(d, dict) and _sound(d)
    except (OSError, ValueError):
        return False


def _swap(a: Path, b: Path) -> None:
    for n in range(6):                                # Windows: somebody may be reading it just now
        try:
            os.replace(a, b)
            return
        except PermissionError:
            time.sleep(0.05 * (n + 1))


def all(base) -> list[dict]:                          # noqa: A001  (the name the contract gives it)
    names = {f.with_suffix("") for f in [*home(base).glob("*.json"), *home(base).glob("*.bak")]}
    return sorted((d for f in names if (d := _read(f.with_suffix(".json")))), key=lambda d: d["name"].lower())


def _plain(name: str) -> str:
    return " ".join(re.findall(r"\w+", str(name).lower()))


def get(base, name: str) -> dict | None:
    """By its name, or the one that is nearly called that."""
    want, rows = _plain(name), all(base)
    if not want:
        return None
    exact = [d for d in rows if _plain(d["name"]) == want]
    if exact:
        return exact[0]
    near = [d for d in rows if difflib.SequenceMatcher(None, _plain(d["name"]), want).ratio() >= .86]
    return near[0] if len(near) == 1 else None


def current(w: dict) -> dict:
    return next((v for v in w["versions"] if v["v"] == w.get("now")), w["versions"][-1])


def _change(base, name: str, do) -> dict:
    """do(workflow) under the lock, then saved."""
    with _lock:
        w = get(base, name)
        if not w:
            raise ValueError(f"there is no workflow called {name}")
        do(w)
        _write(home(base) / f"{_slug(w['name'])}.json", w)
        return w


# ---------- making one ----------
def keep(base, plan, name: str = "", *, s=None, message: str = "", root=None, now: date | None = None, box=None) -> str:
    """A finished plan becomes a workflow; its name comes back. s: the piece that may ask the model the one question (None = the app decides alone). The same name again: a new version of it.
    plan: one record, or all records of the job (job.d["plans"]): then the plan it began with, and in place of each step that was a plan of its own the steps of that plan."""
    from . import finders
    plan = saving.whole_plan(plan)
    if now is None and re.fullmatch(r"\d{4}-\d\d-\d\d", str(plan.get("day") or "")):
        now = date.fromisoformat(plan["day"])
    root = root or (s.job.root if s is not None else None)
    files = finders.everything(type("J", (), {"root": Path(root)})) if root else {}
    w = saving.build(plan, message, root, files, now or blanks.today(), box or (s.job.box if s is not None else None))
    name, about = saving.name_them(s, w, str(plan.get("goal") or message), " ".join(str(name).split())[:50])
    version = {"made": f"{datetime.now():%Y-%m-%d %H:%M}", "why": "saved from a job that worked", "state": "new", "right": 1, "steps": w["steps"], "blanks": w["blanks"]}
    for step in version["steps"]:
        step["gave"] = step["gave"][:600]
    with _lock:
        old = next((d for d in all(base) if _plain(d["name"]) == _plain(name)), None)
        d = old or {"name": name, "about": about, "folder": str(root or ""), "goal": str(plan.get("goal") or message)[:1000], "now": 0, "always": [], "bad": 0, "versions": [], "runs": []}
        for step in version["steps"]:                 # what the first run did with these files counts as done
            if step.get("each") and step["once"]:
                d.setdefault("handled", {})[step["n"]] = [reruns.mark(files, f) for f in blanks.all_of(files, step["each"]) if f in step.get("files", [])]
        d["there"] = reruns.picture(files, w["steps"], {b["name"]: b["was"] for b in w["blanks"]})
        d["about"], d["folder"] = about, str(root or d.get("folder") or "")
        _add(d, version)
        _write(home(base) / f"{_slug(name)}.json", d)
    return d["name"]


def _add(w: dict, version: dict) -> int:
    n = max((v["v"] for v in w["versions"]), default=0) + 1
    w["versions"] = [*w["versions"], {"v": n, **version}]
    w["now"] = n
    good = [v for v in w["versions"] if v.get("state") == "trusted"][-1:]      # the last one that is trusted is never thrown away
    w["versions"] = [v for v in w["versions"] if v in good or v in w["versions"][-KEEP:]]
    return n


def versions(base, name: str) -> list[dict]:
    w = get(base, name)
    return w["versions"] if w else []


def back(base, name: str, v: int = 0) -> int:
    """To an older version (v, or the one before). Nothing is deleted: he can go forward again."""
    done = []

    def do(w):
        there = sorted(x["v"] for x in w["versions"])
        to = v or max((x for x in there if x < current(w)["v"]), default=0)
        if to not in there:
            raise ValueError(f"there is no version {v} of {w['name']}, only {', '.join(map(str, there))}" if v else f"there is no older version of {w['name']}")
        w["now"], w["bad"] = to, 0
        done.append(to)
    _change(base, name, do)
    return done[0]


def rename(base, name: str, new: str) -> str:
    new = " ".join(re.sub(r"[\"\u27e6\u27e7]", "", str(new)).split())[:50]
    if not _plain(new):
        raise ValueError("a name needs at least one letter")
    with _lock:
        w = get(base, name)
        if not w:
            raise ValueError(f"there is no workflow called {name}")
        if any_other(base, w["name"], new):
            raise ValueError(f"there is a workflow called {new} already")
        old = home(base) / f"{_slug(w['name'])}.json"
        w["name"] = new
        file = home(base) / f"{_slug(new)}.json"
        _write(file, w)
        if file != old:
            old.unlink(missing_ok=True)
            old.with_suffix(".bak").unlink(missing_ok=True)
    return new


def any_other(base, old: str, new: str) -> bool:
    return bool([d for d in all(base) if _slug(d["name"]) == _slug(new) and _plain(d["name"]) != _plain(old)])


def forget(base, name: str) -> str:
    """Away from the list; the file itself goes to a folder beside it, for the day he wants it back."""
    with _lock:
        w = get(base, name)
        if not w:
            raise ValueError(f"there is no workflow called {name}")
        file = home(base) / f"{_slug(w['name'])}.json"
        _write(home(base) / "forgotten" / f"{file.stem}-{time.strftime('%Y%m%d%H%M%S')}.json", w, False)
        for f in (file, file.with_suffix(".bak")):
            f.unlink(missing_ok=True)
        _run_file(base, w["name"]).unlink(missing_ok=True)
    return w["name"]


# ---------- how it went ----------
def went(base, name: str, v: int, how: str, note: str = "", there: dict | None = None, new: dict | None = None) -> dict:
    """After a run. right: its version counts one up, twice right in a row = trusted; new = the repaired steps and blanks: now, and only now, they become a version of their own."""
    def do(w):
        used = next((x for x in w["versions"] if x["v"] == v), None)
        if how == "right" and new:
            v2 = _add(w, {"made": f"{datetime.now():%Y-%m-%d %H:%M}", "why": note or "repaired", "state": "new", "right": 1, "from": v, **new})
            w["runs"].append({"at": time.time(), "v": v2, "is": how, "note": note[:300]})
        else:
            if used:
                used["right"] = used.get("right", 0) + 1 if how == "right" else 0 if how == "wrong" else used.get("right", 0)
                if used["right"] >= TRUST:
                    used["state"] = "trusted"
            w["runs"].append({"at": time.time(), "v": v, "is": how, "note": note[:300]})
        w["runs"] = w["runs"][-RUNS:]
        w["bad"] = 0 if how == "right" else w.get("bad", 0) + (how == "wrong")
        if there and how == "right":
            w["there"] = there                        # how his folder looked when it last ran right: the next time something fails, the app sees what is different
    return _change(base, name, do)


def always(base, name: str, sign: str) -> None:
    """He said "always" to exactly this step."""
    _change(base, name, lambda w: w.setdefault("always", []).append(sign) if sign not in w.get("always", []) else None)


def handled(base, name: str, n: str, marks: list[str]) -> None:
    """Files a step has done that may not be done twice, also not in the next run."""
    def do(w):
        w.setdefault("handled", {})[n] = [*w.get("handled", {}).get(n, []), *marks][-3000:]
    _change(base, name, do)


def last(base, name: str) -> dict:
    return ((get(base, name) or {}).get("runs") or [{}])[-1]


# ---------- one run at a time, and what it has done ----------
def _run_file(base, name: str) -> Path:
    return home(base) / "running" / f"{_slug(name)}.json"


def running(base, name: str) -> dict:
    """The run that is not at its end: {"is": "running" | "waiting" | "broken off", ...} or {}."""
    try:
        r = json.loads(_run_file(base, name).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(r, dict) or not isinstance(r.get("steps"), dict) or not isinstance(r.get("at"), (int, float)) or [x for x in r["steps"].values() if not isinstance(x, dict)]:
        return {}
    hours = (time.time() - r["at"]) / 3600
    if r.get("over"):
        return {**r, "is": "broken off", "hours": hours}
    try:
        state = json.loads(Path(r["job"]).read_text(encoding="utf-8")).get("state") if r.get("job") else ""
    except (OSError, ValueError, AttributeError):
        state = ""
    if state == "waiting" and hours < WAITS:
        return {**r, "is": "waiting", "hours": hours}
    alive = r.get("id") in _mine if r.get("pid") == os.getpid() else r.get("pid") in procs._table() and hours < OLD
    return {**r, "is": "running" if alive and state in ("", "running") else "broken off", "hours": hours}


def busy(base, name: str) -> str:
    """Why it can not be started now, in his words; "" = it can."""
    r = running(base, name)
    return {"running": "it is still running", "waiting": "it still waits for your answer"}.get(r.get("is"), "")


def begin(base, name: str, run: dict) -> bool:
    """Takes the place. False = somebody else has it. run: {"id", "job", ...}, kept beside the workflow with what each step did."""
    with _lock:
        now = running(base, name)
        if now and now["is"] != "broken off" and now.get("id") != run["id"]:
            return False
        _mine.add(run["id"])
        _write(_run_file(base, name), {"at": time.time(), "pid": os.getpid(), "steps": {}, **run}, False)
        return True


def did(base, name: str, run: dict) -> None:
    """What the run has done so far, written down before anything else happens."""
    _mine.add(run["id"])
    _write(_run_file(base, name), {"pid": os.getpid(), **run}, False)


def end(base, name: str, run: dict, right: bool) -> None:
    """The place is free. A run that did not get to its end leaves what it did: begun again, nothing is sent or added twice."""
    _mine.discard(run["id"])
    if right:
        _run_file(base, name).unlink(missing_ok=True)
    else:
        _write(_run_file(base, name), {**run, "over": True}, False)


def cut_off(base) -> list[dict]:
    """Runs that were in the middle when the app went off. Each is told once."""
    out = []
    for w in all(base):
        r = running(base, w["name"])
        if r.get("is") == "broken off" and not r.get("over") and not r.get("told"):
            _write(_run_file(base, w["name"]), {**{k: v for k, v in r.items() if k not in ("is", "hours")}, "told": True}, False)
            out.append({**r, "name": w["name"]})
    return out


def rest(run_id: str) -> None:
    """The run is not going on just now: it waits for him, or was stopped."""
    _mine.discard(run_id)


def give_up(base, name: str) -> None:
    """He does not want to answer: the place is free again."""
    r = running(base, name)
    if r and r["is"] != "running":
        end(base, name, {k: v for k, v in r.items() if k not in ("is", "hours")}, False)


# ---------- in his words ----------
def says(w: dict) -> str:
    v, r = current(w), (w.get("runs") or [{}])[-1]
    ago = f", last run {datetime.fromtimestamp(r['at']):%a %d %b %H:%M}: {'right' if r['is'] == 'right' else 'not right'}" if r.get("at") else ""
    return f"**{w['name']}**: {w.get('about') or ''} ({len(v['steps'])} step{'s' if len(v['steps']) != 1 else ''}{ago})"


def show(w: dict) -> str:
    """The whole workflow in plain words."""
    v = current(w)
    names = {b["name"]: b for b in v["blanks"]}

    def words(text: str) -> str:
        return blanks.MARK.sub(lambda m: f"[{m[1].replace('_', ' ')}]", text)
    rows = [f"**{w['name']}** (version {v['v']} of {len(w['versions'])}, {'it has proved itself' if v.get('state') == 'trusted' else 'still on trial'})", w.get("about") or "", *([f"It works in {w['folder']}"] if w.get("folder") else []), "", "What it does:"]
    for s in v["steps"]:
        i = saving.inputs_of(s)
        call = str(i.get("command") or i.get("path") or s["args"].get("question") or "")
        rows.append(f"{s['n']}. {words(s['what'])}" + (f"\n   `{words(call)[:200]}`" if call else "") + ("  (never done twice in one run)" if s.get("once") else ""))
    if names:
        rows += ["", "What is new each time:", *(f"- {n.replace('_', ' ')}: {blanks.about(b)}" for n, b in names.items() if b["kind"] != "step")]
    if len(w["versions"]) > 1:
        rows += ["", "Versions:", *(f"- {x['v']}{' (this one)' if x is v else ''}: {x.get('made', '')}, {x.get('why', '')[:200]}" for x in w["versions"])]
    return "\n".join(rows).replace("- text ", "- the text of step ")


_NAME = r"[\"'\u201c\u201e]?(.+?)[\"'\u201d]?"
_DO = r"^\W*(?:please\s+|can you\s+|could you\s+)*"
_RUN = re.compile(_DO + r"(?:run|start|do|execute|launch|use|repeat)\s+(?:the\s+|my\s+)?(?:(?:saved\s+)?workflow\s+)?(.+)$", re.I | re.S)
_LIST = re.compile(_DO + r"(?:show|list|what|which)\b.{0,25}\bworkflows\b(?: do i have| are there| have i saved)?\W*$", re.I)
_SHOW = re.compile(_DO + r"(?:show|open|explain)(?: me)?\s+(?:the\s+|my\s+)?workflow\s+" + _NAME + r"\W*$", re.I)
_FORGET = re.compile(_DO + r"(?:forget|delete|drop|remove)\s+(?:the\s+|my\s+)?workflow\s+" + _NAME + r"\W*$", re.I)
_RENAME = re.compile(_DO + r"rename\s+(?:the\s+|my\s+)?workflow\s+" + _NAME + r"\s+(?:to|into|as)\s+" + _NAME + r"\W*$", re.I)
_BACK = re.compile(_DO + r"(?:go back to|use|take)\s+(?:the\s+)?(?:older|old|earlier|previous|last)?\s*version\s*(\d+)?\s+(?:of|for)\s+(?:the\s+|my\s+)?(?:workflow\s+)?" + _NAME + r"\W*$", re.I)
_KEEP = re.compile(r"\b(?:save|keep|remember)\s+(?:this|that|it)\s+(?:job\s+)?as\s+(?:a\s+|my\s+)?workflow(?:\s+(?:called|named|with the name))?\s*[\"']?([^\"'\n.]*)", re.I)
CLOCK = "(from the clock)"


def order(name: str, given: dict | None = None, clock: bool = True) -> str:
    """The message by which the clock starts one."""
    return f"Run the workflow \"{name}\"" + (f" {CLOCK}" if clock else "") + (" with " + "; ".join(f"{k} = {v}" for k, v in given.items()) if given else "")


def called(base, message: str) -> dict | None:
    """{"name", "blanks", "there", "said"} when this message starts a saved workflow, else None. Only a name that is there counts: "run the tests" is no workflow unless one is called that."""
    from . import top
    m = _RUN.match(str(message).strip())
    if not m:
        return None
    text = re.sub(r"[\"'\u201c\u201d\u201e]", "", m[1]).strip()
    there, text = CLOCK not in text, " ".join(text.replace(CLOCK, " ").split())
    for w in sorted(all(base), key=lambda d: -len(d["name"])):
        words = r"\W+".join(map(re.escape, re.findall(r"\w+", w["name"])))
        hit = re.match(rf"{words}(?!\w)(?:\s+workflow)?\s*(.*)$", text, re.I | re.S)
        if not hit or hit[1] and not re.match(r"(?:with|for|on|in|from|again|now|please|once|today|and|but|using|this|as)\b|[,.:;!?]+(?:\s|$)|\(|-\s", hit[1], re.I):
            continue
        if not re.match(r"(?:with|for|from|using)\b", hit[1], re.I) and top._CLOCK.search(re.sub(r"\b(?:once|again|now)\b", " ", hit[1], flags=re.I)):
            continue                                  # "run it on monday", "run it every day": that is for the clock, not for now
        given = {k.strip(): v.strip() for k, v in re.findall(r"(\w+) = ([^;]+)", hit[1])} if re.match(r"with \w+ = ", hit[1]) else {}
        return {"name": w["name"], "blanks": given, "there": there, "said": hit[1]}
    return None


def wants_keep(message: str) -> str | None:
    """The name he gives it ("" = he gave none) when he wants the job before to be kept; None = he does not say so."""
    m = _KEEP.search(str(message))
    return " ".join(m[1].split()) if m else None


def talk(base, message: str) -> str:
    """What the app itself says about workflows: the list, one of them, another name, away with it, an older version. "" = not about that."""
    text = str(message).strip()
    try:
        if _LIST.match(text):
            rows = all(base)
            return "Your workflows:\n" + "\n".join(f"- {says(w)}" for w in rows) + f"\n\nSay **run {rows[0]['name']}** to start one, **show workflow {rows[0]['name']}** to see what it does." if rows else "There are no saved workflows yet. When a job is done, say **save this as a workflow**."
        for pattern, do in ((_RENAME, lambda m: f"It is called **{rename(base, m[1], m[2])}** now."), (_FORGET, lambda m: f"**{forget(base, m[1])}** is forgotten. A copy lies in config/lang/workflows/forgotten."),
                            (_BACK, lambda m: f"**{get(base, m[2])['name']}** uses version {back(base, m[2], int(m[1] or 0))} again." if get(base, m[2]) else ""),
                            (_SHOW, lambda m: show(get(base, m[1])) if get(base, m[1]) else f"There is no workflow called {m[1]}.")):
            m = pattern.match(text)
            if m:
                return do(m)
    except ValueError as exc:
        return f"That did not work: {exc}."
    return ""


# ---------- the whole job, for the chat and the clock ----------
def run(job, want: dict) -> dict:
    """What top.run does for a message, for a saved workflow. want: what called() gave."""
    from . import engine
    if "roots" not in job.d:
        job.d["roots"] = [{}]
    job.d["root"] = job.d["roots"][0]
    out = engine.run(job, "saved@v1", {"name": want["name"], "blanks": want.get("blanks") or {}, "there": want.get("there", True), "said": want.get("said") or ""})
    rows = [{"piece": "saved", "thing": want["name"], "about": "files", "when": "now"}]
    if out["is"] == "waiting":
        return {**out, "rows": rows}
    text = out.get("text") or out.get("why") or out.get("what") or ""
    return {"is": out["is"], "text": text, "rows": rows, "done": [{"is": out["is"], "text": text, "row": f"Workflow {want['name']}", "changes": out.get("changes") or []}]}
