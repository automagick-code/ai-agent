"""The tool "setting": he says in the chat how it should be ("never push without asking me", "wait longer for my answer", "read faster") and the model finds the switch and asks him with a box, old and new side by side.
Nothing is ever changed without his click in that box: no "my words are enough", no security bot. Keys and passwords are not among them. Every change stands on its page with an arrow that takes it back."""
from __future__ import annotations

import re

from . import options
from .policy import NotRun

SPEC = {"type": "function", "function": {"name": "setting", "description": "The app's own switches and numbers (permissions, waiting, voice, browser, plans, copies). Only when the user says how the app should behave from now on. op: find (words: what it is about) lists those that fit, "
        "each with its id, how it stands and what it can be; set (id, value) asks the user with a box and changes it after his yes. For a rule about what may not be sent to outside models: id send.rules, value: the old lines and the new one, one below the other.",
        "parameters": {"type": "object", "required": ["op"], "properties": {"op": {"type": "string"}, "words": {"type": "string"}, "id": {"type": "string"}, "value": {"type": "string"}}}}}
HIDDEN = {"web.tavily", "web.brave", "keep.trial"}
SAY = {True: "on", False: "off"}


def rows(settings: dict) -> dict[str, dict]:
    """id -> {label, help, now, can}: everything he can also switch on the pages."""
    opt, out = options.Options(settings), {}
    answers = "yes, think (think twice), ask (ask him), later (put on his list), no"
    for id_, label, help_, _usual in options.ACTS:
        out[f"do.{id_}"] = {"label": f"May it: {label}", "help": help_, "now": opt(f"do.{id_}"), "can": answers}
    for id_, label, help_, _usual in options.PLACES:
        for way in options.WAYS:
            out[f"file.{id_}.{way}"] = {"label": f"Files, {way}: {label}", "help": help_, "now": opt(f"file.{id_}.{way}"), "can": answers}
    for id_, s in options.SETTINGS.items():
        if s.get("old"):                              # taken over by something else (core/site_groups.py)
            continue
        if id_ in HIDDEN or s.get("secret"):
            continue
        can = "on, off" if s["type"] == "switch" else ", ".join(f"{a} ({b})" for a, b in s["choices"]) if s["type"] == "choice" else f"{s['min']} to {s['max']} {s.get('unit', '')}".strip() if s["type"] == "number" else "text" + (", one line each" if s["type"] == "lines" else "")
        out[id_] = {"label": s["label"], "help": s["help"], "now": opt(id_), "can": can}
    return out


def _find(all_: dict, words: str) -> str:
    want = [w for w in re.findall(r"\w+", words.lower()) if len(w) > 2]
    if not want:
        raise ValueError("words: what the setting is about, such as \"push git\" or \"wait answer\".")
    score = {i: sum((3 if w in r["label"].lower() or w in i else 1 if w[:6] in r["help"].lower() else 0) for w in want) for i, r in all_.items()}
    best = [i for i in sorted(score, key=lambda i: -score[i]) if score[i]][:8]
    if not best:
        return "No setting has these words. Try others, or say that there is none for this."
    return "\n".join(f"- {i}: {all_[i]['label']}. Now: {_say(all_[i]['now'])}. Can be: {all_[i]['can']}. {all_[i]['help'][:160]}" for i in best)


def _say(value) -> str:
    return SAY.get(value, "") if isinstance(value, bool) else repr(str(value)) if isinstance(value, str) and ("\n" in value or not value) else str(value)


def _value(id_: str, text: str):
    s = options.SETTINGS.get(id_)
    if s and s["type"] == "switch":
        word = str(text).strip().lower()
        if word not in ("on", "off", "yes", "no", "true", "false"):
            raise ValueError(f"{id_} can only be on or off.")
        return word in ("on", "yes", "true")
    if s and s["type"] == "number":
        return float(text) if "." in str(text) else int(re.sub(r"[^\d-]", "", str(text)) or "x")
    return str(text)


def card(access, args: dict) -> dict | None:
    """The box for him; None for op find."""
    if str(args.get("op") or "").strip().lower() != "set":
        return None
    row, new = _change(access, args)
    return {"summary": f"Change a setting: {row['label']}", "detail": f"Now: {_say(row['now'])}\nNew: {_say(new)}\n\n{row['help']}", "wait": access.opt("answers.wait")}


def _change(access, args: dict) -> tuple[dict, object]:
    id_ = str(args.get("id") or "").strip()
    row = rows({"agent": access.opt.saved}).get(id_)
    if not row:
        raise ValueError(f"There is no setting {id_!r}. Use op find first and take the id from there.")
    try:
        new = _value(id_, args.get("value", ""))
        kept = options.change({"agent": access.opt.saved}, {id_: new})
        new = options.Options({"agent": kept})(id_)
    except (ValueError, KeyError) as exc:
        raise ValueError(f"{id_} can not be {args.get('value')!r}. It can be: {row['can']}. {exc}") from None
    if new == row["now"]:
        raise NotRun(f"It stands like that already: {row['label']}: {_say(new)}.")
    return row, new


def run(access, args: dict) -> str:
    op = str(args.get("op") or "").strip().lower()
    if op == "find":
        return _find(rows({"agent": access.opt.saved}), f"{args.get('words') or ''} {args.get('id') or ''}")
    if op != "set":
        raise ValueError("op is find or set.")
    row, new = _change(access, args)
    access.settings.change(lambda now: {"agent": options.change(now, {str(args["id"]).strip(): new})})
    return f"Changed: {row['label']} is now {_say(new)} (it was {_say(row['now'])}). It counts from the next message on. He can take it back on its page in the settings."
