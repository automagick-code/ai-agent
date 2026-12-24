"""DECIDE: a step with logic. The app looks at every planned step, and at his settings under it, and sorts: "go on" (low risk, can be undone), "ask him" (money, sending, installing ..., or whatever his settings do not simply allow), "never" (locked by him,
the app itself). No model is asked. He is asked once, together with the plan; his yes counts for exactly these steps and these kinds of act, and lies in job.d["granted"] only while such a step runs:
{"acts": [...], "what": the step, "until": its number}. USE A TOOL looks there before it asks (covered). A purchase is asked for when it is made, and one yes buys once."""
from __future__ import annotations

import json
import re
from pathlib import Path

from .. import kinds, options, places
from . import planning as p
from . import tools

GO, ASK, NEVER = "go on", "ask him", "never"
SAY = {"spend": "it costs money", "send": "something leaves this PC", "forever": "it can not be undone", "install": "it installs or removes a program", "admin": "it needs the rights of the administrator", "registry": "it changes the Windows registry",
       "stop": "it stops a program", "power": "it shuts down or formats something", "packages": "it adds or removes a code library", "discard": "it throws away work in Git", "delete": "it deletes files", "download": "it downloads something",
       "commands": "it runs a command", "commit": "it saves in Git", "scripts": "it runs a script", "live": "it opens a program", "change": "it changes files"}
ALWAYS = ("spend", "send", "forever", "power")        # whatever the settings say
SERIOUS = (*ALWAYS, "install", "admin", "registry", "stop")      # his settings ask for these unless he opened them himself
STRANGE = (*SERIOUS, "packages", "discard", "delete")            # a step he allowed for one thing does none of these besides
_TEXT = re.compile(r"\b(?:texts?|lists?|letters?|notes?|invitations?|instructions?|files?|tables?|summar\w+|e?mails?|guides?|plan)\b", re.I)
WORDS = {
    "packages": r"\b(?:pip|npm|cargo)\b.{0,20}\binstall\w*|\b(?:un)?install\w*\b.{0,40}\b(?:packages?|librar\w+|modules?)\b|\b(?:packages?|librar\w+|modules?)\b.{0,40}\binstall\w*",
    "install": r"\b(?:un)?install(?:s|ed|ing|iere?n?)?\b|\bdeinstallier\w*|\b(?:get|fetch|set up|add|remove)\b.{0,40}\b(?:program|app|software|driver)\b|\b(?:winget|choco|scoop)\b",
    "send": r"\b(?:sends?|e-?mail (?:it|them|to)|upload\w*|publish\w*|deploy\w*|git push|push (?:it|to)|tweet|post (?:it|them|to|on)|schick\w*|sende\w*|hochlad\w*|veröffentlich\w*)\b",
    "stop": r"\b(?:kill|stop|end|terminate|quit|close|beende\w*)\b.{0,40}\b(?:process\w*|programs?|servers?|services?|apps?|tasks?|programm\w*)\b|\btaskkill\b|\bStop-Process\b",
    "admin": r"\badministrator\b|\bas admin\b|\b(?:scheduled tasks?|firewall|windows services?|user accounts?)\b",
    "registry": r"\bregistry\b|\bregedit\b|\bregistrierung\b",
    "power": r"\b(?:shut ?down|restart|reboot|turn off)\b.{0,20}\b(?:pc|computer|windows)\b|\bformat (?:the )?(?:disk|drive|[a-z]:)|\bpartition\w*",
    "discard": r"\bgit (?:reset|clean)\b|\bdiscard\w* (?:the |all |his )?(?:changes|commits)\b",
    "download": r"\b(?:download\w*|herunterlad\w*)\b",
    "delete": r"\b(?:delet\w*|remove|erase|take out|lösch\w*)\b",
}


# ---------- a planned step ----------
def of_step(job, s: dict, rec: dict) -> list[str]:
    """The kinds of act in a step that is only words so far. A thing it is told not to do does not count, nor a text about it."""
    what, out = s["what"], []
    risk = p.risk(s, rec)
    out += ["spend"] if risk == "costs money" else ["forever"] if risk == "can not be undone" else []
    if s["how"] in ("find out", "ask", "output", "plan", "code"):
        return out                                    # these ask by themselves when it comes to that; a plan of its own is sorted when it is made
    about_text = p.WRITES.search(what) and _TEXT.search(what)
    for act, pattern in WORDS.items():
        m = re.search(pattern, what, re.I)
        if not m or re.search(p.NOT + r"\W+(?:\w+\W+){0,3}$", what[:m.start()], re.I) or act == "install" and "packages" in out or act == "delete" and "install" in out:
            continue
        if about_text and act in ("install", "send", "stop", "download", "packages", "delete"):
            continue
        out.append(act)
    ready = ((s.get("ready") or {}).get("args") or {}).get("inputs") or {}
    out += [a for a in _command(job, str(ready["command"]))[0] if a not in ("scripts",)] if ready.get("command") else []
    return list(dict.fromkeys(out))


def _access(job):
    return getattr(getattr(job.box, "desk", None), "access", None)


def _opt(job, id_: str) -> str:
    access = _access(job)
    try:
        return str((access.opt if access else job.opt)(id_)) if access or job.opt else str(options.default(id_))
    except (KeyError, ValueError):
        return "yes"


def _spots(job, s: dict, acts: list[str]) -> tuple[list[str], str]:
    """Places outside of his folder that the step names in full: (what his settings ask for there, why it is never allowed)."""
    access, out = _access(job), []
    if access is None:
        return [], ""
    way = "delete" if "delete" in acts else "change" if re.search(r"\b(?:write|add|create|change|edit|make|save|rename|copy|move|put|set|replace|convert)\b", s["what"], re.I) else "read"
    named = [*kinds.paths(s["what"]), *(str(Path(job.root) / n) for n in p.names(s["what"]) if job.root and not Path(n).is_absolute())]
    for name in named:
        path = Path(name).expanduser()
        if way != "read" and access.own(path):
            return [], "these are the settings of this app"
        if way != "read" and access.locked(path):
            return [], f"{path} is locked by you"
        kind = places.kind(access, path)
        if _opt(job, f"file.{kind}.{way}") != "yes" and not (kind == "outside" and access.any):
            out.append(f"file.{kind}.{way}")
    return list(dict.fromkeys(out)), ""


PLACE = {k: label for k, label, *_ in options.PLACES}


def say(act: str) -> str:
    if act.startswith("file."):
        _f, kind, way = act.split(".")
        return f"it {'deletes' if way == 'delete' else 'changes' if way == 'change' else 'reads'} something that belongs to: {PLACE.get(kind, kind)}"
    return SAY.get(act, act)


def judge(job, s: dict, rec: dict) -> dict:
    """{"is": go on | ask him | never, "acts": all of them, "ask": those that need his yes, "why": plain words}"""
    if s["what"] in rec["no"]:
        return {"is": NEVER, "acts": [], "ask": [], "why": "you said no to it"}
    acts = of_step(job, s, rec)
    spots, never = _spots(job, s, acts) if s["how"] == "do" else ([], "")
    if never:
        return {"is": NEVER, "acts": acts, "ask": [], "why": never}
    groups = getattr(_access(job), "modes", {}) or {}
    asks = [a for a in acts if a in ALWAYS or a in {x[0] for x in options.ACTS} and _opt(job, f"do.{a}") != "yes" or a == "delete" and (_opt(job, "tool.delete") not in ("yes", "on", "allow") or groups.get("delete", "allow") != "allow")]
    asks = list(dict.fromkeys([*asks, *spots]))
    return {"is": ASK if asks else GO, "acts": [*acts, *spots], "ask": asks, "why": " and ".join(say(a) for a in asks)}


def sort(job, rec: dict) -> dict:
    """All open steps. {"never": [(step, why)], "ask": [(step, why)]}; a step that was looked at is only looked at again when it was changed."""
    out: dict = {"never": [], "ask": []}
    for s in rec["steps"]:
        if s["state"] != "open":
            continue
        sign = f"{s['how']} {s['what']}"
        if (s.get("judged") or {}).get("sign") != sign:
            s["judged"] = {"sign": sign, **judge(job, s, rec)}
            s.pop("yes", None)
        j = s["judged"]
        if j["is"] == NEVER:
            out["never"].append((s, j["why"]))
        elif need := [a for a in j["ask"] if a != "spend" and a not in (s.get("yes") or [])]:       # buying is asked for when it is bought
            out["ask"].append((s, " and ".join(say(a) for a in need)))
    return out


def lines(sorted_: dict) -> list[str]:
    """For the plan he sees."""
    return [*(["", "I need your yes for:", *(f"- step {s['n']}: {why}" for s, why in sorted_["ask"])] if sorted_["ask"] else []), *(["", "I can not do:", *(f"- step {s['n']}: {why}" for s, why in sorted_["never"])] if sorted_["never"] else [])]


def grant(sorted_: dict) -> None:
    """He said yes to what he saw."""
    for s, _why in sorted_["ask"]:
        s["yes"] = [a for a in s["judged"]["ask"] if a != "spend"]


# ---------- while the step runs ----------
def open_(job, rec: dict, s: dict) -> None:
    """His yes is there for this step, and for nothing after it."""
    close(job, rec)
    acts = [*(s.get("yes") or []), *(["spend"] if s.get("bought") else [])]
    if acts:
        job.d.setdefault("granted", []).append({"acts": acts, "what": " ".join([s["what"], str(s.get("bought") or "")]).strip(), "until": s["n"], "depth": rec["depth"]})


def close(job, rec: dict) -> None:
    job.d["granted"] = [g for g in job.d.get("granted") or [] if g.get("depth", 0) < rec["depth"]]


# ---------- the real call: used by USE A TOOL, step "allowed" ----------
def _command(job, text: str) -> tuple[list[str], list[tuple[str, str]]]:
    try:
        acts, touched = kinds.look(text, Path(job.root or "."))
    except (OSError, ValueError):
        return [], []
    return [a for a in acts if a != "commands"], [(path, way) for path, way, _l in touched]


SPENDS = re.compile(r"(?:^|[\s\"'/_])(?:buy|order|purchase|pay|checkout|subscribe)(?=$|[\s\"'/_=])(?!\s+by\b)", re.I)


def of_call(job, card: dict, inputs: dict) -> list[str]:
    """The kinds of act in a call as it would really go out."""
    if callable(card.get("run")) and not card.get("leaves"):
        return []
    name, real = job.box.as_call(card, inputs)
    text, access, acts, touched = json.dumps(real, ensure_ascii=False), _access(job), [], []
    if name == "run_command":
        text = str(real.get("command") or "")
        acts, touched = _command(job, text)
    elif name in ("write_file", "edit_file", "delete"):
        acts, touched = (["delete"] if name == "delete" else []), [(str(real.get("path") or ""), "delete" if name == "delete" else "change")]
    if card.get("leaves"):
        acts.append("send")
    if name not in ("write_file", "edit_file", "delete", "read_file", "list_folder", "find_files", "search_files", "copy_to_clipboard") and SPENDS.search(text) or p.MONEY.search(str(card.get("leaves") or "")):
        acts.append("spend")
    for path, way in touched if access is not None else ():
        if not path or way == "read" and not places.secret(path):
            continue
        full = Path(path).expanduser()
        kind = places.kind(access, full if full.is_absolute() else Path(job.root or ".") / full)
        if _opt(job, f"file.{kind}.{way}") != "yes" and not (kind == "outside" and access.any):
            acts.append(f"file.{kind}.{way}")
    return list(dict.fromkeys(acts))


def _marks(text: str) -> set[str]:
    """What tells one thing from another: numbers and names with a number in them (T200, 17.50)."""
    return {w.lower() for w in re.findall(r"[\w.\-]*\d[\w.\-]*", text)}


def covered(job, card: dict, inputs: dict) -> tuple[str, str]:
    """("yes", why) = he said yes to this kind of act in this step; ("ask", what) = this call does something he did not say yes to ("ask anew" = and an earlier yes to the same call is used up); ("", "") = his settings decide, as always."""
    rows = [g for g in job.d.get("granted") or [] if isinstance(g, dict) and g.get("acts")]
    acts = of_call(job, card, inputs)
    if not rows and "spend" not in acts:
        return "", ""
    may = {a for g in rows for a in g["acts"]}
    strange = [a for a in acts if a not in may and (a in STRANGE or a.startswith("file.") or rows and a != "scripts" and _opt(job, f"do.{a}") != "yes")]
    if "spend" in strange:
        return "ask anew", "This costs money. May I do it?"
    if strange:
        return "ask", "You said yes to this step, but this call does more: " + " and ".join(say(a) for a in strange)
    if "spend" in acts:
        row = next(g for g in rows if "spend" in g["acts"])
        if other := _marks(str(inputs.get("command") or json.dumps(inputs))) - _marks(row["what"]):
            return "ask anew", f"You said yes to: {row['what'][:200]}. This call names something else ({', '.join(sorted(other)[:4])}). May I do it?"
    return ("yes", "you said yes to it with the plan") if any(a in may for a in acts) else ("", "")


def already(job, card: dict, inputs: dict) -> tuple[str, str]:
    """covered(), and what no yes opens stays shut: files he locked, the app itself = ("never", why)."""
    word, why = covered(job, card, inputs)
    if word != "yes":
        return word, why
    access = _access(job)
    if access is not None:
        real, access.opt = access.opt, tools.Once(access.opt)
        try:
            job.box.gate(card, inputs)
        except tools.NotRun as exc:
            return "never", str(exc)
        except ValueError:
            return "", ""                             # a broken call: USE A TOOL says what is wrong with it
        finally:
            access.opt = real
    if "spend" in of_call(job, card, inputs):         # one yes buys once
        row = next(g for g in job.d["granted"] if "spend" in g["acts"])
        row["acts"] = [a for a in row["acts"] if a != "spend"]
    return word, why
