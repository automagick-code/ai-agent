"""JOB FLOWS (page Jobs, Job flows; his word 12-26 22:53: "I need to be able to give long instructions, do this, do that, run this special tool"). A flow is a text file with a name: one thing, step after step, in his words.
They are the workflows the planner makes and uses too (planner.shared), so there is one place for both. He starts one from the page, by its name in a chat, on a timer, or lets a contact be asked by one.
adds: his own additions to the kinds of steps the planner knows (coding, writing ...), put behind the app's own steps."""
from __future__ import annotations

import json
import re
from pathlib import Path

from . import appdb, plan_cards, planner, role_cards, trash

LONGEST = 20_000
HIDE = {"later", "timer", "other"}


def folder(base) -> Path:
    return planner.shared(base, False) or Path(base) / "config" / "flows"      # the second only where there is no folder for projects


def _every(base) -> list[dict]:
    rows, own = planner.every_flow(base), folder(base)
    known = {f["path"] for f in rows}
    return [*({"path": str(p), "name": p.stem, "project": "all projects", "folder": ""} for p in sorted(own.glob("*.md")) if str(p) not in known), *rows]


def _file(base, name: str) -> Path:
    name = re.sub(r"[^\w .,()+-]", "", str(name or "")).strip(" .")[:60]
    if not name:
        raise ValueError("Give it a name.")
    return folder(base) / f"{name}.md"


def listing(base) -> list[dict]:
    """[{name, text, path, project}]: his and those that belong to one project."""
    out = []
    for f in _every(base):
        try:
            out.append({**f, "text": Path(f["path"]).read_text(encoding="utf-8", errors="replace"), "own": not f["folder"]})
        except OSError:
            continue
    return out


def elsewhere(base) -> set[str]:
    """Names of flows that something outside of their project uses: a tool, a role, a contact, a website, a connection (they know them by name), or a timed job of another folder."""
    from .store import JsonStore
    found: set = set()

    def walk(x) -> None:
        for v in x.values() if isinstance(x, dict) else x if isinstance(x, list) else ():
            if isinstance(v, str):
                found.add(v)
            else:
                walk(v)
    for name in ("flow_use", "outside", "role_cards", "site_own", "reach"):
        walk(JsonStore(Path(base) / "config" / f"{name}.json").load())
    from . import timers
    for e in timers.rows(base):
        f = Path(str(e.get("workflow") or ""))
        if f.name and not (e.get("folder") and str(f).lower().startswith(str(e["folder"]).lower())):
            found.add(f.stem)
    return found


def general(base) -> list[dict]:
    """For the page Job flows: those for every project, and those of one project that are used outside of it."""
    used = elsewhere(base)
    return [f for f in listing(base) if f["own"] or f["name"] in used]


def of_project(base, folder) -> list[dict]:
    return [f for f in listing(base) if folder and f["folder"] and Path(f["folder"]) == Path(folder)]


def write(base, path: str, text: str) -> None:
    """He changes a flow of a project, in the project."""
    f, text = next((f for f in listing(base) if f["path"] == str(path) and not f["own"]), None), str(text or "").replace("\r\n", "\n").strip()
    if not f:
        raise ValueError("That flow is not there any more.")
    if not text:
        raise ValueError("Write down what is to be done.")
    if len(text) > LONGEST:
        raise ValueError(f"At most {LONGEST:,} characters.")
    temp = Path(f["path"]).with_suffix(".tmp")
    temp.write_text(text + "\n", encoding="utf-8")
    temp.replace(f["path"])


def away(base, path: str) -> None:
    """A flow of a project goes into the trash."""
    f = next((f for f in listing(base) if f["path"] == str(path) and not f["own"]), None)
    if f:
        trash.put(base, Path(f["path"]))


def save(base, name: str, text: str, was: str = "") -> None:
    text = str(text or "").replace("\r\n", "\n").strip()
    if not text:
        raise ValueError("Write down what is to be done.")
    if len(text) > LONGEST:
        raise ValueError(f"At most {LONGEST:,} characters.")
    file = _file(base, name)
    if file.stem != was and file.exists():
        raise ValueError("There is a flow with this name already.")
    file.parent.mkdir(parents=True, exist_ok=True)
    temp = file.with_suffix(".tmp")
    temp.write_text(text + "\n", encoding="utf-8")
    temp.replace(file)
    if was and was != file.stem:
        _file(base, was).unlink(missing_ok=True)
        _renamed(base, was, file.stem)


def copy(base, path: str) -> str:
    """A copy of his own of a flow that belongs to a project, for every project. Its name is always another one: with the same name the model would be told to read both."""
    f = next((f for f in listing(base) if f["path"] == str(path)), None)
    if not f:
        raise ValueError("That flow is not there any more.")
    there, n = {x["name"].lower() for x in listing(base)}, 1
    while (name := f"{f['name'][:45].strip()} (my copy{f' {n}' if n > 1 else ''})").lower() in there:
        n += 1
    save(base, name, f["text"])
    return name


def remove(base, name: str) -> None:
    file = _file(base, name)
    if file.is_file():
        trash.put(base, file)
        _renamed(base, file.stem, "")


def named(base, message: str) -> list[dict]:
    """The flows whose name stands in his message: "do the flow weekly report", "use weekly report on ...". A name of one word counts only beside the word flow or workflow.
    The longest names first, and what one took is gone for the others: "weekly (my copy)" does not mean the flow "weekly" too."""
    said, out, hits = " ".join(re.findall(r"\w+", str(message).lower())), [], set()
    for f in sorted(_every(base), key=lambda f: -len(f["name"])):
        name = " ".join(re.findall(r"\w+", f["name"].lower()))
        if name in hits:                              # two projects have one of this name
            out.append(f)
            continue
        if not name or not re.search(rf"(?<!\w){re.escape(name)}(?!\w)", said):
            continue
        if " " in name or re.search(rf"\b(?:work ?)?flow (?:called |named )?{re.escape(name)}\b|\b{re.escape(name)} (?:work ?)?flow\b", said):
            out.append(f)
            hits.add(name)
            said = re.sub(rf"(?<!\w){re.escape(name)}(?!\w)", "|", said)
    return out[:3]


def under(base, message: str) -> str:
    """What the model is told below his message."""
    try:
        appdb.open_db(base)
        hits = named(base, message)
    except OSError:
        return ""
    return "".join(f" He means the job flow \"{f['name']}\": read the file {f['path']} first and follow it, one step after the other, as it stands there." for f in hits)


# ---------- what a flow is used for (his word 12-27 00:58: in a tool, a search, a role, a contact) ----------
ROLE_KINDS = role_cards.KINDS                         # a role of the page Roles -> the planner's kinds of steps
SHORT = 1500                                          # up to here the flow itself stands in the prompt, longer ones are read from their file


def _uses(base) -> Path:
    return Path(base) / "config" / "flow_use.json"


def uses(base) -> dict:
    """{place: name of a flow}; place: tool:NAME, role:ID"""
    try:
        return {str(k): str(v) for k, v in json.loads(_uses(base).read_text(encoding="utf-8")).items() if v}
    except (OSError, ValueError, AttributeError):
        return {}


def use(base, place: str, name: str) -> None:
    """name "" = none."""
    if not re.fullmatch(r"tool:[\w.-]{1,80}|role:(?:" + "|".join(ROLE_KINDS) + ")", str(place)):
        raise ValueError("A flow can not be put there.")
    if name and name not in {f["name"] for f in _every(base)}:
        raise ValueError("There is no flow with this name.")
    now = {**uses(base), place: name}
    file = _uses(base)
    file.parent.mkdir(parents=True, exist_ok=True)
    temp = file.with_suffix(".tmp")
    temp.write_text(json.dumps({k: v for k, v in now.items() if v}, ensure_ascii=False, indent=1), encoding="utf-8")
    temp.replace(file)


def _renamed(base, was: str, name: str) -> None:
    for place, now in uses(base).items():
        if now == was:
            use(base, place, name)
    from . import switcher                            # the model he chose for it goes along
    if key := switcher.choices(base).get(f"flow:{was}"):
        switcher.choose(base, f"flow:{was}", "")
        if name:
            switcher.choose(base, f"flow:{name}", key)


def text(base, name: str) -> str:
    """The flow as the model gets it, "" = it is gone."""
    if not name:
        return ""
    appdb.open_db(base)
    f = next((f for f in _every(base) if f["name"] == name), None)
    try:
        body = Path(f["path"]).read_text(encoding="utf-8", errors="replace").strip() if f else ""
    except OSError:
        body = ""
    if not body:
        return ""
    return f"The user's job flow \"{name}\" for this, follow it: " + (body if len(body) <= SHORT else f"it stands in {f['path']}, read that file first.")


def way_for(base, place: str) -> str:
    name = uses(base).get(place)
    return text(base, name) if name else ""


def for_kind(base, card: str, project=None) -> str:
    return "\n".join(filter(None, [role_cards.for_step(base, card, project), *(way_for(base, f"role:{role}") for role, kinds in ROLE_KINDS.items() if card in kinds and role_cards.on(base, role))]))


# ---------- his additions to the kinds of steps ----------
def _adds(base) -> Path:
    return Path(base) / "config" / "flow_adds.json"


def adds(base) -> dict:
    try:
        return {k: str(v) for k, v in json.loads(_adds(base).read_text(encoding="utf-8")).items() if k in plan_cards.CARDS and str(v).strip()}
    except (OSError, ValueError, AttributeError):
        return {}


def add(base, kind: str, text: str) -> None:
    if kind not in plan_cards.CARDS:
        raise ValueError("There is no such kind of step.")
    now = {**adds(base), kind: str(text or "").strip()[:4000]}
    file = _adds(base)
    file.parent.mkdir(parents=True, exist_ok=True)
    temp = file.with_suffix(".tmp")
    temp.write_text(json.dumps({k: v for k, v in now.items() if v}, ensure_ascii=False, indent=1), encoding="utf-8")
    temp.replace(file)


DAILY = ("Daily summary", """What was done today, in a few sentences.

1. Call the tool search_chats with day: today. It lists the jobs, chats, files, what went wrong and what waits for me.
2. Is something there under "Worth a look": say that first, in plain words, and that it stands under Jobs, Activity, with a button to put files back.
3. Then write at most eight short sentences: what was done and what came out, what went wrong, what waits for me. No list of tools, nothing I would not miss.
4. Nothing was done: say only that.""")


def made(base, name: str, text: str) -> str:
    """The file of a job flow that comes with the app; written when it is not there. What he changed in it stays."""
    found = next((f["path"] for f in _every(base) if f["name"] == name), "")
    if not found:
        save(base, name, text)
        found = str(_file(base, name))
    return found


def ready_made(base) -> str:
    """The daily summary as a job flow he can change; it is written once, and not again when he deletes or changes it."""
    name, text = DAILY
    if name not in {f["name"] for f in _every(base)}:
        save(base, name, text)
    return name


def kinds(base) -> list[dict]:
    mine = adds(base)
    return [{"id": k, "when": c["when"], "steps": c.get("steps") or [], "adds": mine.get(k, "")} for k, c in plan_cards.CARDS.items() if k not in HIDE]
