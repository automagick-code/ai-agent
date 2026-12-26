"""Updates: a new llama.cpp names some settings differently or has lost them. Its own --help is compared with the old one's; what he saved is renamed, or taken out and named to him. What the old one refused too is left alone."""
from __future__ import annotations

import copy
import re
from pathlib import Path

from . import command, flagcheck, server

OWN = [*server.FLAGS.values(), "--no-ui", "--log-verbosity"]      # what the app itself starts it with


def specs(app, exe: str) -> dict:
    return flagcheck.known([exe], str(Path(exe).parent), Path(app.base) / "config")[0]


def needed(new: dict) -> str:
    """"" or why the app itself can not start this version."""
    return next((f"the app itself needs {f}, and this version does not have it" for f in OWN if f not in new or new[f]["removed"]), "")


def renamed(old: dict, new: dict, flag: str) -> tuple[str, str | None] | None:
    """(the new name, its fixed value or None), only from what the programs themselves say: another name of the same setting, or "use --x" in the help."""
    flag = flagcheck._norm(flag)
    known = flagcheck.renamed(new, flag)
    if known:
        return known
    was = old[flag]
    others = [n for n in was["names"] if n != flag] + re.findall(r"\buse (--[\w-]+)", new.get(flag, {}).get("removed", ""))
    return next(((n, None) for n in others if n in new and not new[n]["removed"] and new[n]["takes"] == was["takes"]), None)


def adapt(old: dict, new: dict, args: list[str]) -> tuple[list[str], list[str], list[str]]:
    """(the arguments for the new one, what was renamed, what was taken out)."""
    out, other, gone = [], [], []
    for flag, value in flagcheck.pairs(old, args):
        words = [] if value is None else value.split(" ") if old.get(flagcheck._norm(flag), {}).get("takes") == 2 else [value]
        if flagcheck.check(old, flag, value) or not flagcheck.check(new, flag, value):
            out += [flag, *words]
            continue
        name = renamed(old, new, flag)
        now = name and (name[1] if name[1] is not None else value)
        if name and not flagcheck.check(new, name[0], now):
            out += [name[0], *(words if name[1] is None else [name[1]])]
            other.append(f"{flag} is now {' '.join([name[0], *([name[1]] if name[1] else [])])}")
        else:
            gone.append(" ".join([flag, *words]))
    return out, other, gone


def change(old: dict, new: dict, entries: list[dict], data: dict, mine, others=()) -> tuple[dict, list[str], list[str]]:
    """His saved settings for the new version: (all of model_settings.json, renamed, taken out). mine(model) = does this model run with it?
    A setting of the page whose flag has a new name moves into the box for extra arguments, because the page only knows the old name. others: what the other llama.cpp in use knows; a setting for all models must stay good for it."""
    now, other, gone = copy.deepcopy(data), [], []
    custom = now.setdefault("custom", {})

    def shared(was: list[str], args: list[str]) -> None:
        if any(set(flagcheck.check_args(s, args)) - set(flagcheck.check_args(s, was)) for s in others):
            raise ValueError("a setting for all models has another name in it, which the other llama.cpp you use does not know")

    def note(a: list[str], b: list[str]) -> None:
        other.extend(a)
        gone.extend(b)
    for key, text in list(custom.items()):
        if isinstance(text, str) and (key == "_all" or mine(key)):
            try:
                was = command.split_custom(text)
            except ValueError:                        # it could not be read before either
                continue
            args, a, b = adapt(old, new, was)
            if a or b:
                if key == "_all":
                    shared(was, args)
                note(a, b)
                custom[key] = " ".join(map(command.quoted, args))
    by = {e["id"]: e for e in entries}
    scopes = [("_all", now.get("app") or {}), *((k, v) for k, v in (now.get("quants") or {}).items() if isinstance(v, dict) and mine(k))]
    for key, scope in scopes:
        for id_ in [i for i in scope if i in by]:
            args = command.build_args([by[id_]], [("", {id_: scope[id_]})])[0]
            moved, a, b = adapt(old, new, args)
            if not a and not b:
                continue
            if key == "_all":
                shared(args, moved)
            note(a, b)
            scope.pop(id_)
            if moved:
                custom[key] = " ".join([str(custom.get(key) or ""), *map(command.quoted, moved)]).strip()
    for key in [k for k, v in custom.items() if v == "" and data.get("custom", {}).get(k)]:
        del custom[key]
    return now, list(dict.fromkeys(other)), list(dict.fromkeys(gone))
