"""THE APP'S OWN TEXTS, open for him (his word 12-27: no page shows the text of the app's own roles). One entry for each role of the app: its text, whether it can be changed, and his changed one.
Main, Plain chat and Compressor are files (core/roles.py). The others stand in config/role_cards.json, texts, and only when he changed them. A text whose form the app reads back (the planner) can not be changed, only added to.
move(): his roles of the time before 12-27, files in config/roles, become roles of his own, once."""
from __future__ import annotations

import re
from pathlib import Path

from . import appdb, flows, plan_cards, plan_text, role_cards, roles, talking

FILES = {"main": "Do it all", "plain": "Plain chat", "compressor": "Compressor"}
HEAD = "How this kind of step is done here:\n"


def _steps(kind: str) -> str:
    cards = role_cards.KINDS[kind]
    lists = {c: "\n".join(f"{n}. {x}" for n, x in enumerate(plan_cards.CARDS[c]["steps"], 1)) for c in cards}
    return next(iter(lists.values())) if len(lists) == 1 else "\n\n".join(f"{'Doing something with files or programs' if c == 'run' else 'Looking into something'}:\n{t}" for c, t in lists.items())


def usual(id_: str) -> str:
    """The text as the app brings it."""
    if id_ in FILES:
        return roles.SEED[FILES[id_]]
    return _steps(id_) if id_ in role_cards.KINDS else plan_text.ROLE.strip() if id_ == "planning" else talking.SPOKEN if id_ == "talking" else ""


def text(base, id_: str) -> str:
    """The text as it counts now."""
    return roles.read(base, FILES[id_]) if id_ in FILES else role_cards.load(base)["texts"].get(id_) or usual(id_)


def put(base, id_: str, new: str) -> None:
    """"" or the app's own words = back to the original."""
    new = str(new or "").replace("\r\n", "\n")
    if len(new) > role_cards.LONG:
        raise ValueError("That text is too long.")
    if id_ in FILES:
        return roles.save(base, FILES[id_], new) if new.strip() else roles.reset_or_delete(base, FILES[id_])
    if id_ not in role_cards.CHANGES:
        raise ValueError("This text can not be changed, only added to.")
    role_cards.keep_text(base, id_, "" if new.strip() == usual(id_).strip() else new.strip())


def names(base) -> list[dict]:
    """The roles a note or a line for a tool can be meant for."""
    return [{"id": i, "name": n} for i, n in (("main", "Main"), ("planning", "Planning"), ("coding", "Coding"), ("writing", "Writing and lists"), ("data", "Data"), ("talking", "Talking"))] + [{"id": r["id"], "name": r["name"]} for r in role_cards.load(base)["own"]]


def listing(base) -> dict:
    return {i: {"text": text(base, i), "changed": text(base, i).strip() != usual(i).strip(), "fixed": i == "planning"} for i in (*FILES, *role_cards.TOLD)}


def step(base, card: str, said: str) -> str:
    """What the app says about a step (plan_cards.how), with his text for this kind of work in place of the app's own list."""
    kind = next((k for k, cards in role_cards.KINDS.items() if card in cards), "")
    his = role_cards.load(base)["texts"].get(kind) if kind and said.startswith(HEAD) else ""
    return HEAD + his if his else said


FLOW = {"step": ("When a step does not work", "What to do when a step does not work after everything the app tried.", "2. Name the real cause in one sentence. Not sure: run the one command that shows it.\n3. Try one other way, a small one. Not the same call again.\n4. It works: go on with the step. It does not: say in two sentences what stands in the way, and go on with the rest."),
        "tool": ("When a tool keeps failing", "What to do when the same tool fails again and again.", "2. Is it the tool or what it was given? Try the smallest call that must work.\n3. That fails too: use another tool that does the same, and say so.\n4. That works: change only what was wrong in the first call."),
        "asks": ("When you are stuck", "What to do when you do not know how to go on.", "2. Write down what you know, what you do not know, and what would show it.\n3. Look it up: the program's own help first, then the web.\n4. Try the best way on something small. Then go on with the step.")}


def flow_for(base, case) -> str:
    """"Make a job flow for this": a text to start from, kept and chosen at the case. case: one of CASES, or the number of a line of his own."""
    now = role_cards.load(base)
    own = type(case) is int and 0 <= case < len(now["help_own"])
    if not own and case not in role_cards.CASES:
        raise ValueError("There is no such case.")
    row = now["help_own"][case] if own else now["help"][case]
    name, about, steps = (f"When this happens {re.sub(r'[^\w -]+', ' ', row['when'])[:30].strip()}", f"What to do when this stands in it: {row['when']}", FLOW["tool"][2]) if own else FLOW[case]
    appdb.open_db(base)
    there = {f["name"] for f in flows.listing(base)}
    name = next(x for x in (name, *(f"{name} {n}" for n in range(2, 999))) if x not in there)
    flows.save(base, name, f"{about}\n\n1. Read the error or the last answer once more, word for word.\n{steps}")
    put_ = {"also": name} if row["do"] == "outside" else {"do": "flow", "flow": name}
    role_cards.change(base, {"op": "help_own", "rows": [{**r, **(put_ if n == case else {})} for n, r in enumerate(now["help_own"])]} if own else {"op": "help", "case": case, "put": put_})
    return name


def talk(base, chat: str, project=None) -> str:
    """Below his message while he talks and listens."""
    if not talking.under(chat):
        return ""
    return " ".join(["", text(base, "talking"), *filter(None, [role_cards.told(base, "talking", project)])])


def move(app) -> None:
    """Once. The files stay where they are, only an unchanged Builder goes. What he had in use stays in use."""
    store = role_cards.store(app.base)
    if store.load().get("moved") is True:
        return
    used, folder, drop = str(app.settings.load().get("role") or "Do it all"), Path(app.base) / "config" / "roles", []
    try:
        files = {p.stem: p.read_text(encoding="utf-8", errors="replace") for p in sorted(folder.glob("*.txt"))} if folder.is_dir() else {}
    except OSError:                                   # locked for a moment: the next time
        return
    if used == "Builder":
        files.setdefault("Builder", roles.BUILDER)

    def work(d: dict) -> dict:
        if d.get("moved") is True:
            return {}
        own, instead = list(d["own"]) if isinstance(d.get("own"), list) else [], next((i for i, n in FILES.items() if n == used and i != "main"), "")
        ids, taken = {r.get("id") for r in own if isinstance(r, dict)}, {str(r.get("name")).lower() for r in own if isinstance(r, dict)}
        for name, words in files.items():
            if name in roles.SEED or words == roles.GONE.get(name) or name == "Builder" and words == roles.BUILDER and used != "Builder":
                drop.append(name) if name == "Builder" else None
                continue
            called = next(x for x in (name[:40], *(f"{name[:36]} {n}" for n in range(2, 999))) if x.lower() not in taken)
            id_ = next(f"own-{n}" for n in range(1, 9999) if f"own-{n}" not in ids)
            ids.add(id_), taken.add(called.lower())
            own.append({"id": id_, "name": called, "prompt": words, "on": True, "named": True})
            instead = id_ if name == used else instead
        return {"own": own, "instead": d.get("instead") or instead, "moved": True}
    store.change(work)
    for name in drop:
        (folder / f"{name}.txt").unlink(missing_ok=True)
