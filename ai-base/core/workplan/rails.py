"""The rails: what every tool answer must become before the work goes on.

Looking (read, search, list, web) -> the model reports found yes / partly / no, the lines that show it and the exact fact; the app checks
that against the answer and keeps only that. Commands and changes are kept by the app itself. The full answer is seen once."""
from __future__ import annotations

import re

from . import figures, proof

REPORT = {"list_folder", "read_file", "search_files", "find_files", "query_database", "code", "read_clipboard", "web_search", "web_fetch"}
FOUND = ("yes", "partly", "no")
LABEL = {"whole": "kept whole by the app", "yes": "found, kept", "partly": "partly found, kept", "no": "nothing valid found", "run": "kept by the app", "edit": "kept by the app",
         "fail": "failed", "step": "kept in the step result"}
_RUN = re.compile(r"^(?:FAIL|ERROR):|\b\w*(?:Error|Exception)\b|^Ran \d+ tests?|^OK\b|^FAILED\b|^\s*not ok \d|^# (?:pass|fail|tests) \d|^\s*--- FAIL|^test result|^\s*[✕✖×] |exit code|\b\d+ (?:passed|failed)\b|^Traceback", re.I)
_EMPTY = re.compile(r"\bno matches\b|\bnot found\b|\bno such\b|\bdoes not exist\b|\(empty\)", re.I)


def run_note(what: str, ok: bool, raw: str) -> str:
    """What stays of a command: what ran, whether it worked, the lines that say how it went."""
    lines = [l.rstrip() for l in proof.body(raw).splitlines() if l.strip()]
    picked = [l[:220] for l in lines if _RUN.search(l.strip())]
    if not picked:
        picked = [l[:220] for l in (lines if len(lines) <= 12 else lines[:6] + ["..."] + lines[-6:])]
    return f"ran {what}: {'worked' if ok else 'FAILED'}\n" + "\n".join(dict.fromkeys(picked[:24]))


def edit_note(name: str, args: dict, ok: bool, raw: str) -> str:
    """What a change was and what it is now."""
    path = str(args.get("path") or "")
    if not ok:
        return f"{name} {path}: FAILED: {proof.body(raw).strip().splitlines()[0][:300] if proof.body(raw).strip() else ''}"
    if name == "edit_file":
        return f"changed {path}\n  was: {str(args.get('old_text') or '')[:500]}\n  now: {str(args.get('new_text') or '')[:500]}"
    if name == "write_file":
        text = str(args.get("content") or "")
        return f"wrote {path} ({len(text)} characters, {text.count(chr(10)) + 1} lines); starts: {' '.join(text.split())[:200]}"
    return f"{name} {path}: done"


def short(raw: str) -> str:
    """The answer itself when it is short enough to keep whole (a listing, a small file): the app keeps it, no report needed.
    What the app added under it (a code map, a lesson) does not count, and is not kept."""
    body = re.split(r"\n\s*\[app note\]", proof.body(raw), 1)[0].strip()
    return body if len(body) <= 1500 and body.count("\n") <= 40 else ""


def empty(body: str) -> bool:
    """A short answer that only says nothing was found."""
    rest = re.sub(r"\[[^\]]*\]", "", str(body or "")).strip()
    return bool(rest) and len(rest) <= 300 and bool(re.match(r"(?:no matches|nothing found|not found|\(empty\)|no such|no files?|0 found)", rest, re.I))


def testlike(kept: str) -> bool:
    """A run that tests something (and not a listing such as dir)."""
    first = str(kept or "").splitlines()[0] if kept else ""
    return bool(re.search(r"\b(?:test|tests|pytest|unittest|check|verify|spec|npm (?:run )?test|cargo test|go test)\b", first, re.I))


def fail_note(name: str, what: str, raw: str) -> str:
    first = next((l for l in proof.body(raw).splitlines() if l.strip()), "")
    return f"ran {name} {what}: FAILED: {first[:300]}"


def names(goal: str) -> set[str]:
    """What the call was meant to find, where plain code can recognise it: file names, and the name of a folder or project."""
    goal = str(goal or "")
    out = {m.lower() for m in re.findall(r"\b[\w-]+\.(?:py|md|txt|json|js|ts|csv|toml|ya?ml|ini|cfg|html|css|db|log|bat|ps1|sh)\b", goal, re.I)}
    out |= {m.lower() for m in re.findall(r"\b(?:folder|directory|dir|project)\s+(?:named\s+|called\s+)?[\"'`]?([\w.-]{3,})", goal, re.I)}
    out |= {m.lower() for m in re.findall(r"\b(?:the\s+)?[\"'`]?([\w.-]{3,})[\"'`]?\s+(?:folder|directory|project)\b", goal, re.I)}
    return out - {"the", "this", "that", "project", "folder", "which", "where", "test", "tests", "code", "source", "top-level", "level", "main"}


def seen(name: str, raw: str) -> str:
    """The line of the answer where that name stands as a file or folder, or ""."""
    pattern = re.compile(rf"(?:^|[\\/\s|:]){re.escape(name)}(?:[\\/]|$|\s|:)", re.I)
    for line in proof.body(raw).splitlines():
        if not _EMPTY.search(line) and pattern.search(line.strip()):
            return line.strip()[:200]
    return ""


def check(number: int, entry: dict, raw: str, goal: str, what: str, others: list[str]) -> tuple[str, str, str]:
    """(found, what is kept, problem). problem "" = the report holds."""
    found = str(entry.get("found") or "").lower().strip()
    found = {"y": "yes", "true": "yes", "n": "no", "false": "no", "some": "partly", "part": "partly"}.get(found, found)
    note = " ".join(str(entry.get("note") or entry.get("fact") or "").split())[:1200]
    if found not in FOUND:
        return found, "", f"call {number}: found must be yes, partly or no."
    if found == "no":
        for name in names(goal):
            line = seen(name, raw)
            if line:
                return found, "", f"call {number}: you said nothing was found, but its answer has \"{line}\", which looks like the {name} you were looking for. Look at it again."
        return found, f"looked for: {goal or what}. Ran {what}: nothing valid found." + (f" {note}" if note else ""), ""
    rows, spec = proof.table(raw), str(entry.get("lines") or "").strip()
    if spec and not re.fullmatch(r"[\d\s,;\-–and]*", spec) and re.search(r"\blines?\s*\d", spec, re.I) and not re.search(r"[`\"']", spec):
        spec = ", ".join(re.findall(r"\d+\s*[-–]\s*\d+|\d+", spec.split("line", 1)[1]))      # "test_books.py lines 1-19" -> "1-19"
    wanted = [x for _c, lines, _q in proof.refs("lines " + spec, set()) for x in lines] if re.fullmatch(r"[\d\s,;\-–and]*", spec) else []
    body = proof.body(raw).strip()
    short = len(body) <= 1500 and body.count("\n") <= 40           # a listing or a short answer: kept whole, no pointing needed
    if spec and not wanted and not re.fullmatch(r"[\d\s,;\-–and]*", spec):          # pieces of the text: the lines that hold them
        pieces = [p.strip("\"'`“” ").lower() for p in re.split(r"\n|\s\|\s|,\s*", spec) if len(p.strip("\"'`“” ")) >= 3]
        pieces = [p for p in pieces if not re.fullmatch(r"\[\d+ found\.?\]", p)]
        wanted = sorted({n for p in pieces for n, line in rows.items() if p in line.lower()})[:40]
        if not wanted and not short:
            return found, "", f"call {number}: \"{spec[:80]}\" is not in its answer. Give line numbers (such as 12-14) or a piece copied exactly."
    if short and found in ("yes", "partly"):
        wanted = sorted(rows)[:40]
    copied = [f"  {x}| {rows[x].split('| ', 1)[-1] if re.match(r'\s*\d+\|', rows[x]) else rows[x]}".rstrip() for x in wanted if x in rows][:40]
    if wanted and not copied:
        have = sorted(rows)
        return found, "", f"call {number}: lines {entry.get('lines')} are not in its answer (it has lines {have[0]}-{have[-1]})." if have else f"call {number}: its answer has no lines to point at; put the fact in note."
    if not copied:
        tokens = re.findall(r"[\"“]([^\"”]{3,})[\"”]|((?:[A-Za-z]:)?[\w.-]*[\\/][\w.\\/ -]+|\b[\w-]+\.\w{1,5}\b)", note)
        tokens = [a or b for a, b in tokens]
        if not note:
            return found, "", f"call {number}: give lines (such as 12-14) or the exact fact in note."
        missing = [t for t in tokens if t.lower().strip(" .\\/") not in proof.body(raw).lower()]
        if tokens and len(missing) == len(tokens):
            return found, "", f"call {number}: \"{missing[0]}\" is not in its answer. Copy names and paths exactly, or give the lines."
    wrong = figures.unbacked(note, [raw, *others])
    if wrong:
        return found, "", f"call {number}: " + figures.say(wrong, "note").split("\n", 1)[0] + " " + ", ".join(n["text"] for n, _ in wrong)
    kept = (note + ("\n" if note and copied else "") + "\n".join(copied)).strip()
    return found, kept, ""
