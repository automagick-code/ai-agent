"""Asks a llama-server which flags IT knows (its own --help), then checks a flag + value against that list.

Every build differs: a flag that one build renamed or dropped makes the next one refuse to start. So nothing here is a
fixed list, except RENAMED: words for flags older builds had, used only when the running build does not list the flag."""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from .command import split_custom

_NAME = re.compile(r"(-{1,2}[A-Za-z][\w.-]*)(,\s*|\s+|$)")
_FLAG = re.compile(r"-{1,2}[A-Za-z]")
REMOVED = "the argument has been removed."
# checked against llama.cpp b12774 (common/arg.cpp): these are gone there; --load-mode took over the memory-map family
RENAMED = {"--mlock": ("--load-mode", "mlock"), "--no-mmap": ("--load-mode", "none"), "--mmap": ("--load-mode", "mmap"),
           "--direct-io": ("--load-mode", "dio"), "-dio": ("--load-mode", "dio"),
           "--draft-max": ("--spec-draft-n-max", None), "--draft": ("--spec-draft-n-max", None),
           "--draft-n": ("--spec-draft-n-max", None), "--draft-min": ("--spec-draft-n-min", None),
           "--draft-n-min": ("--spec-draft-n-min", None)}


def _split_head(line: str) -> tuple[str, str]:
    """Flags on the left, text from column 41 on. A long left side pushes the text to the next line."""
    if len(line) > 40 and line[39] == " " and line[40] != " ":
        return line[:40].rstrip(), line[40:].strip()
    return line.rstrip(), ""


def parse(text: str) -> dict[str, dict]:
    """{any spelling: {names, hint, takes, choices, multi, words, whole, removed}}. takes = how many values follow."""
    raw, now = [], None
    for line in text.replace("\r", "").splitlines():
        if _FLAG.match(line):
            head, about = _split_head(line)
            names = []
            while (m := _NAME.match(head)):
                names.append(m[1])
                head = head[m.end():]
                if not m[2].startswith(","):
                    break
            now = {"names": names, "hint": head.strip(), "about": [about] if about else []}
            raw.append(now)
        elif now is not None and line.startswith(" " * 40):
            now["about"].append(line.strip())
        elif line.strip():
            now = None
    out: dict[str, dict] = {}
    for item in raw:
        spec = _spec(item)
        for name in item["names"]:
            out[name] = spec
    return out


def _spec(item: dict) -> dict:
    hint, about = item["hint"], " ".join(item["about"])
    choices: list[str] = []
    inner = re.fullmatch(r"[\[{<]([^\]}>]+)[\]}>]", hint)
    if inner and re.search(r"[|,]", inner[1]) and "..." not in inner[1] and ".." not in inner[1]:
        choices = re.split(r"[|,]", inner[1])
    elif re.fullmatch(r"[a-z][\w-]*(,[a-z][\w-]*){2,}", hint):          # --spec-type none,draft-simple,...
        choices = hint.split(",")
    elif "allowed values:" in about:
        choices = re.split(r",\s*", about.split("allowed values:", 1)[1].split("(", 1)[0].strip())
    elif re.fullmatch(r"(MODE|TYPE)", hint):
        choices = [m[1] for line in item["about"] if (m := re.match(r"- ([\w+]+)(?: \(default\))?:", line))]
    words = re.findall(r"'(\w+)'", about.split("either an exact number", 1)[1].split("(", 1)[0]) if "either an exact number" in about else []
    default = re.search(r"\(default: '?(-?\d+(?:\.\d+)?)", about)
    numeric = hint in ("N", "INDEX", "F", "P") or bool(re.fullmatch(r"<\d+\.\.\.\d+>", hint))
    whole = numeric and hint not in ("F", "P") and (bool(words) or bool(default) and "." not in default[1])
    return {"names": item["names"], "hint": hint, "takes": 0 if not hint else 2 if hint == "START END" else 1,
            "choices": choices, "multi": "comma-separated list of types" in about, "words": words, "numeric": numeric, "whole": whole,
            "removed": about.split(REMOVED, 1)[1].split("(env", 1)[0].strip() if REMOVED in about else ""}


def _norm(flag: str) -> str:
    return flag.replace("_", "-") if flag.startswith("--") else flag       # the server does the same


def renamed(specs: dict, flag: str) -> tuple[str, str | None] | None:
    """(this build's flag, its fixed value or None) for a word only older builds had."""
    flag = _norm(flag)
    spec, new = specs.get(flag), RENAMED.get(flag)
    return new if new and new[0] in specs and (spec is None or spec["removed"]) else None


def check(specs: dict, flag: str, value=None) -> str:
    """'' when this build takes flag + value, else the reason in plain words. value None = no value given."""
    flag = _norm(flag)
    spec = specs.get(flag)
    if spec is None:
        new = RENAMED.get(flag)
        if new and new[0] in specs:
            return f"this llama-server no longer has {flag}; it is now {new[0]} {new[1] or ''}".rstrip()
        return f"this llama-server does not have {flag}"
    if spec["removed"]:
        return f"{flag} was removed from this llama-server: {spec['removed']}"
    text = "" if value is None else str(value)
    if not spec["takes"]:
        return f"{flag} takes no value" if text else ""
    if text == "":
        return f"{flag} needs a value"
    if spec["choices"]:
        parts = text.split(",") if spec["multi"] else [text]
        bad = [p for p in parts if p not in spec["choices"]]
        return f"{flag} cannot be '{bad[0]}' here; it can be: {', '.join(spec['choices'])}" if bad else ""
    if spec["numeric"] and text not in spec["words"]:
        try:
            int(text) if spec["whole"] else float(text)
        except ValueError:
            also = f" (or {', '.join(spec['words'])})" if spec["words"] else ""
            return f"{flag} needs a {'whole ' if spec['whole'] else ''}number{also}, not '{text}'"
    return ""


def pairs(specs: dict, args: list[str]) -> list[tuple[str, str | None]]:
    """Splits a list of arguments into (flag, value), using what the build says about each flag."""
    out, i = [], 0
    while i < len(args):
        flag, i = args[i], i + 1
        spec = specs.get(_norm(flag))
        takes = spec["takes"] if spec else int(i < len(args) and not _FLAG.match(args[i]))
        value = " ".join(args[i:i + takes]) if takes and i < len(args) else None
        i += takes
        out.append((flag, value))
    return out


def check_args(specs: dict, args: list[str]) -> list[str]:
    return [why for flag, value in pairs(specs, args) if (why := check(specs, flag, value))]


# --- asking the build ---

def build_id(exe) -> str:
    st = Path(exe).stat()
    return f"{Path(exe).resolve()}|{st.st_size}|{st.st_mtime_ns}"


def ask(prefix: list[str], cwd=None) -> str:
    try:
        done = subprocess.run([*prefix, "--help"], cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True, timeout=60,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError(f"llama-server did not show its help: {exc}") from exc
    text = (done.stdout or b"").decode("utf-8", "replace")
    if "--ctx-size" not in text:                       # some builds print it on the other stream
        text += (done.stderr or b"").decode("utf-8", "replace")
    if "--ctx-size" not in text:
        raise ValueError("llama-server did not show its list of settings.")
    return text


def known(prefix: list[str], cwd, cache_dir) -> tuple[dict, str]:
    """(flags of this build, its id). The help text is kept per exe + date, so the exe is asked once per update."""
    exe = prefix[-1]
    bid = build_id(exe)
    path = Path(cache_dir) / "flag_help.json"
    try:
        kept = json.loads(path.read_text(encoding="utf-8"))
        kept = kept if isinstance(kept, dict) else {}
    except (OSError, ValueError):
        kept = {}
    text = kept.get(bid)
    if not isinstance(text, str):
        text = ask(prefix, cwd)
        kept = dict(list(kept.items())[-11:])          # every version on this PC, and the ones before them
        kept[bid] = text
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(kept), encoding="utf-8")
    return parse(text), bid


# --- our own saved settings ---

def check_catalog(specs: dict, entries: list[dict]) -> list[str]:
    """Settings this app offers that this build does not take."""
    out = []
    for e in entries:
        for flag in dict.fromkeys(f for f in [e["flag"], e.get("off_flag"), *e.get("also", [])] if f):
            spec = specs.get(flag)
            why = check(specs, flag) if spec is None or spec["removed"] else ""
            if why:
                out.append(f"{e['label']}: {why}.")
            elif flag == e["flag"] and e["type"] == "choice" and spec["choices"]:
                gone = [c for c in e["choices"] if c not in spec["choices"]]
                out += [f"{e['label']}: this llama-server does not know the choice {', '.join(gone)}."] if gone else []
            elif flag == e["flag"] and spec["numeric"]:
                gone = [w for w in e.get("words", []) if w not in spec["words"]]
                out += [f"{e['label']}: this llama-server only takes a number here, not {', '.join(gone)}."] if gone else []
    return out


def check_saved(specs: dict, entries: list[dict], data: dict) -> list[str]:
    """data = ModelConfig._data(). One sentence per saved setting that this build would refuse."""
    return [f"{x['where']}, {x['label']}: {x['why']}." for x in find_saved(specs, entries, data)]


def find_saved(specs: dict, entries: list[dict], data: dict) -> list[dict]:
    """The same, for a page that can act on it: {where, label, why, bucket, key, id}: where in data it stands. id in the box "custom" = [flag, value]."""
    by, out = {e["id"]: e for e in entries}, []

    def values(where: str, scope: dict, bucket: str, model: str) -> None:
        for key, value in scope.items():
            e = by.get(key)
            if not e:
                continue
            on_off = e["type"] in ("switch", "bool")
            if on_off and value is False and not e.get("off_flag"):
                continue
            flag = e["off_flag"] if on_off and value is False else e["flag"]
            for f in [flag, *([] if on_off else e.get("also", []))]:
                why = check(specs, f, None if on_off or e.get("transform") else value)
                if e.get("transform") and why.endswith("needs a value"):
                    why = ""
                if why:
                    out.append({"where": where, "label": e["label"], "why": why, "bucket": bucket, "key": model, "id": key})

    values("Settings for all models", data.get("app") or {}, "app", "")
    for key, scope in (data.get("quants") or {}).items():
        values(key, scope if isinstance(scope, dict) else {}, "quants", key)
    for bucket, name in (("custom", "extra arguments box"),):
        for key, text in (data.get(bucket) or {}).items():
            if not isinstance(text, str):
                continue
            try:
                found = [(why, [flag, value]) for flag, value in pairs(specs, split_custom(text)) if (why := check(specs, flag, value))]
            except ValueError as exc:
                found = [(str(exc), None)]
            out += [{"where": "All models" if key == "_all" else key, "label": name, "why": why, "bucket": bucket, "key": key, "id": at} for why, at in found]
    return out


def report(prefix: list[str], cwd, cache_dir, entries: list[dict], data: dict) -> dict:
    """{build, new, saved: [...], catalog: [...], text}. new = first look at this build since the last report."""
    specs, bid = known(prefix, cwd, cache_dir)
    seen = Path(cache_dir) / "flag_seen.txt"
    try:
        before = seen.read_text(encoding="utf-8").strip()
    except OSError:
        before = ""
    if before != bid:
        seen.write_text(bid, encoding="utf-8")
    saved, offered = check_saved(specs, entries, data), check_catalog(specs, entries)
    if saved:
        text = (f"{len(saved)} saved setting{' does' if len(saved) == 1 else 's do'} not work with this llama-server. The model may refuse to load "
                f"until {'it is' if len(saved) == 1 else 'they are'} changed.")
    else:
        text = "All your saved settings work with this llama-server."
    return {"build": bid, "new": bool(before) and before != bid, "flags": len({id(s) for s in specs.values()}), "saved": saved,
            "catalog": offered, "text": text}
