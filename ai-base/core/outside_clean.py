"""Before a text leaves this PC: likely keys and passwords, e-mail addresses, his user name and lines of his files are taken out. It catches what looks like one, not every secret there can be; that is why he sees the text first."""
from __future__ import annotations

import os
import re
from pathlib import Path

from . import outside_keys, store

GONE, ME = "[removed]", "USER"
_NAME = r"(?:pass(?:word|wd|phrase|code)?|pwd|secret|token|api[-_ ]?key|access[-_ ]?key|private[-_ ]?key|credentials?|auth(?:orization)?|cookie|kennwort|passwort)"
SHAPES = [(re.compile(p, f), to) for p, f, to in (
    (r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)", re.S, GONE),
    (r"\b(?:sk|pk|rk)[-_](?:[A-Za-z0-9]+[-_])*[A-Za-z0-9*_-]{8,}|\bAIza[\w-]{20,}|\bAQ\.[\w-]{20,}|\bgh[opusr]_\w{16,}|\bgithub_pat_\w{16,}|\bglpat-[\w-]{16,}|\bhf_\w{16,}|\btvly-[\w-]{8,}|\bxox[a-z]-[\w-]{8,}|\b(?:AKIA|ASIA)[A-Z0-9]{12,}|\bya29\.[\w-]+", 0, GONE),
    (r"\beyJ[\w-]{8,}\.[\w-]{8,}(?:\.[\w-]*)?", 0, GONE),
    (r"\b(bearer|basic)\s+[\w.~+/=-]{8,}", re.I, rf"\1 {GONE}"),
    (r"(://)[^\s/@\"']+:[^\s/@\"']+@", 0, rf"\1{GONE}@"),
    (rf"((?:\b|_|[a-z](?=[A-Z])){_NAME}[\"']?\s*(?::|=>?|\bis\b|\bwas\b)\s*)(?:\"[^\"\n]+\"|'[^'\n]+'|(?!\[removed)[^\s\"',;]+)", re.I, rf"\1{GONE}"),
    (rf"(--?{_NAME}[ =])(?:\"[^\"\n]+\"|'[^'\n]+'|(?!\[removed)[^\s\"']+)", re.I, rf"\1{GONE}"),
    (r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b", 0, "[e-mail]"),
    (r"\b(?:\d{4}[ -]){3}\d{1,7}\b", 0, GONE),
    (r"\b[0-9a-fA-F]{32,}\b|(?<![\w-])(?=[\w-]*[a-z])(?=[\w-]*[A-Z])(?=[\w-]*\d)[A-Za-z0-9_-]{28,}(?![\w-])", 0, "[long code]"))]
_ENV = re.compile(rf"{_NAME}|key", re.I)
PLAIN = {"user", "users", "admin", "administrator", "root", "home", "public", "default", "claude", "test"}      # names that are ordinary words
READS = re.compile(r"\b(?:type|cat|gc|get-content|more|findstr|select-string|sls|head|tail|grep)\b", re.I)


def _known(base) -> list[str]:
    """Every key the app itself holds."""
    out = []
    for service in outside_keys.last4(base):
        try:
            out.append(outside_keys.key(base, service))
        except ValueError:
            pass
    agent = store.JsonStore(Path(base) / "config" / "settings.json").load().get("agent")
    agent = agent if isinstance(agent, dict) else {}
    out += [str(agent.get(k) or "") for k in ("web.tavily", "web.brave")]
    out += [v for n, _, v in (ln.partition("=") for ln in str(agent.get("run.env") or "").splitlines()) if _ENV.search(n)]
    from .mcp import config
    for row in config.load(Path(base)).values():
        out += [str(v) for part in ("env", "headers") if isinstance(row.get(part), dict) for k, v in row[part].items() if _ENV.search(str(k))]
    return sorted({x.strip() for x in out if len(x.strip()) >= 6}, key=len, reverse=True)


def me() -> str:
    return Path.home().name


def secrets(base, text: str) -> str:
    for known in _known(base):
        text = text.replace(known, GONE)
    for shape, to in SHAPES:
        text = shape.sub(to, text)
    for name in sorted({me(), os.environ.get("USERNAME") or "", os.environ.get("USER") or ""}, key=len, reverse=True):
        if len(name) > 2 and name.lower() not in PLAIN:
            text = re.sub(rf"(?<![A-Za-z0-9]){re.escape(name)}(?![A-Za-z0-9])", ME, text, flags=re.I)
    text = re.sub(r"(?i)([a-z]:[\\/]+users[\\/]+)(?!USER\b|public\b|default\b)[^\\/\s\"'<>|:*?]+", rf"\1{ME}", text)
    return re.sub(rf"(/(?:home|Users)/)(?!{ME}\b)[^/\s\"'<>|:*?]+", rf"\1{ME}", text)


def back(text: str) -> str:
    """In an answer: the way to his folder as it really is."""
    return re.sub(rf"((?:users|home)[\\/]+){ME}\b", lambda m: m[1] + me(), text, flags=re.I)


# ---------- lines of his files ----------
def _flat(line: str) -> str:
    return " ".join(re.sub(r"^\s*\d+\|", "", line).split())


def read(messages: list) -> set[str]:
    """The lines of files the model has seen in this chat."""
    out = set()
    for m in messages:
        text = str(m.get("content") or "")
        if m.get("role") != "tool" or not text:
            continue
        first, _, rest = text.partition("\n")
        name = re.match(r"\[(\w+), call \d+: WORKED", first)
        if name and (name[1] in ("read_file", "find", "search_files", "query_database", "code") or name[1] == "run_command" and READS.search(rest[:400])):
            out |= {f for f in map(_flat, rest.splitlines()) if len(f) >= 20}
    return out


def without_files(text: str, seen: set) -> str:
    out = []
    for line in text.splitlines():
        flat = _flat(line)
        hit = len(flat) >= 20 and (flat in seen or any(s in flat for s in seen))
        if not hit:
            out.append(line)
        elif not out or out[-1] != "[lines of a file left out]":
            out.append("[lines of a file left out]")
    return "\n".join(out)
