"""A piece that runs a tool: its ways are tried in order until one works; the app checks each result itself. A way is
{"tool": name, "args": {arg: "text with {slot} blanks"}, "ok": {"has": pattern, "not": pattern, "file": "{slot}"}, "fixes": [{"when": pattern, "set": {arg: value}, "say": why}]}.
A fix that helped is remembered (config/pieces/learned.json) and used from the start next time: the same timeout never comes back."""
from __future__ import annotations

import json
import re
from pathlib import Path

BLANK = re.compile(r"\{(\w+)\}")
MAX_TRIES = 8


def problems(ways, slots: dict) -> list[str]:
    bad = []
    if not isinstance(ways, list) or not ways:
        return ["do.tool: at least one way"]
    for i, way in enumerate(ways, 1):
        if not isinstance(way, dict) or not str(way.get("tool") or "").strip() or not isinstance(way.get("args", {}), dict):
            bad.append(f"way {i}: needs tool (a tool's name) and args")
            continue
        for blank in set(BLANK.findall(json.dumps([way.get("args"), way.get("ok")]))) - set(slots):
            bad.append(f"way {i} uses {{{blank}}}, which is not an input of this piece")
        ok = way.get("ok") or {}
        if not ok:
            bad.append(f"way {i}: ok is missing: how can the app see that it worked? (has: words in the answer, not: words that mean it failed, file: a file that must be there)")
        for pattern in [ok.get("has"), ok.get("not"), *((f or {}).get("when") for f in way.get("fixes") or [])]:
            try:
                re.compile(str(pattern or ""))
            except re.error as exc:
                bad.append(f"way {i}: {pattern!r} is not a valid pattern: {exc}")
        for fix in way.get("fixes") or []:
            if not isinstance(fix, dict) or not fix.get("when") or not isinstance(fix.get("set"), dict):
                bad.append(f"way {i}: a fix needs when (words of the error) and set (which args change)")
    return bad


def fill(value, values: dict):
    if isinstance(value, str):
        whole = BLANK.fullmatch(value)
        if whole:
            return values.get(whole[1], "")
        return BLANK.sub(lambda m: str(values.get(m[1], "")), value)
    if isinstance(value, dict):
        return {k: fill(v, values) for k, v in value.items()}
    return [fill(v, values) for v in value] if isinstance(value, list) else value


def safe(tool: str, args: dict, values: dict) -> None:
    """A value that goes into a command line may not bring its own command along."""
    if tool != "run_command":
        return
    for name in set(BLANK.findall(str(args.get("command") or ""))):
        value = str(values.get(name) or "")
        if re.search(r"[;&|<>`\r\n\"]|\$\(", value):
            raise ValueError(f"{name} may not hold ; & | < > \" ` or a line break: it goes into a command. It is: {value[:80]!r}")


def typed(args: dict, types: dict) -> dict:
    """Words become numbers, yes/no and lists where the tool wants them. An empty value that is not needed is left out."""
    out = {}
    for name, value in args.items():
        kind = types.get(name)
        if isinstance(value, str) and kind in ("integer", "number", "boolean", "array", "object"):
            text = value.strip()
            if not text:
                continue
            try:
                value = text.lower() in ("true", "yes", "1", "on") if kind == "boolean" else json.loads(text) if kind in ("array", "object") else float(text) if kind == "number" else int(float(text))
            except ValueError:
                raise ValueError(f"{name} must be a {kind}, not \"{text[:60]}\"") from None
        if value != "":
            out[name] = value
    return out


def worked(way: dict, out: str, values: dict, root: str = "") -> str:
    """"" when the result is right, else what is wrong with it."""
    ok = way.get("ok") or {}
    if ok.get("not") and re.search(ok["not"], out, re.I):
        return f"its answer contains \"{re.search(ok['not'], out, re.I)[0][:80]}\", which means it failed"
    if ok.get("has") and not re.search(ok["has"], out, re.I):
        wanted = re.findall(r"\(\?=\.\*(.*?)\)(?=\(|$)", ok["has"]) or [ok["has"]]
        lost = [re.sub(r"\\(.)", r"\1", w) for w in wanted if not re.search(w, out, re.I)]
        return "it ran, but its answer does not contain " + " and ".join(f'"{w[:80]}"' for w in lost) + " word for word, so the app cannot tell that it worked"
    if ok.get("file"):
        name = str(fill(ok["file"], values))
        path = Path(name) if Path(name).is_absolute() else Path(root or ".") / name
        if not path.exists():
            return f"{name} was not made"
    return ""


def _learned(base) -> Path:
    return Path(base) / "config" / "pieces" / "learned.json"


def learned(base) -> dict:
    try:
        return json.loads(_learned(base).read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return {}


def remember(base, piece: str, way: int, tool: str, change: dict, why: str) -> None:
    data = learned(base)
    data[f"{piece}:{way}:{tool}"] = {"set": change, "why": why}
    _learned(base).parent.mkdir(parents=True, exist_ok=True)
    _learned(base).write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")


def run(piece: str, ways: list, values: dict, call, base=None, root: str = "") -> tuple[bool, str, list[str]]:
    """call(tool, args) -> its answer, or raises. (worked, the answer or the last error, what was tried in plain words)."""
    tried, last, known = [], "", learned(base) if base else {}
    for i, way in enumerate(ways):
        try:
            safe(way["tool"], way.get("args") or {}, values)
        except ValueError as exc:
            last = str(exc)
            tried.append(f"{way['tool']}: not run: {exc}")
            continue
        args = fill(way.get("args") or {}, values)
        change = dict((known.get(f"{piece}:{i}:{way['tool']}") or {}).get("set") or {})
        args.update(fill(change, values))
        fixes = list(way.get("fixes") or [])
        for _ in range(MAX_TRIES):
            try:
                last = str(call(way["tool"], typed(args, way.get("types") or {})))
                wrong = worked(way, last, values, root)
            except Exception as exc:
                if type(exc).__name__ == "NeedsYes":
                    raise
                last = str(exc)
                wrong = "it failed: " + " ".join(last.split())[:300]
            if not wrong:
                tried.append(f"{way['tool']}: worked" + (f" (with {json.dumps(change, ensure_ascii=False)})" if change else ""))
                if change and base:
                    remember(base, piece, i, way["tool"], change, "; ".join(t for t in tried[:-1])[-300:])
                return True, last, tried
            tried.append(f"{way['tool']}: {wrong}")
            fix = next((f for f in fixes if re.search(f["when"], last + "\n" + wrong, re.I)), None)
            if not fix:
                break
            fixes.remove(fix)
            change.update(fix["set"])
            args.update(fill(fix["set"], values))
            tried.append("fix: " + (fix.get("say") or json.dumps(fix["set"], ensure_ascii=False)))
    return False, last, tried
