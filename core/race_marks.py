"""BENCHMARK NUMBERS a maker gives on a model's page: from the facts Hugging Face keeps (model-index) and from the tables of the description. Text of strangers: only names and numbers are taken out, by plain code.
A number counts only for the model itself: in a table with several models its own column or row must be named after it. Nothing is guessed, and a number that is not there is not there."""
from __future__ import annotations

import html
import json
import re
import time
from pathlib import Path

from . import hf, race_pick
from .store import JsonStore

WEEK, MOST = 7 * 86400, 60
# benchmark -> kind of work the app tests. The first that fits counts.
KINDS = (("tools and long jobs", r"terminal.?bench|\btau|τ|bfcl|function.?call|tool.?(?:bench|use|athlon|decathlon)|\bmcp|\bgaia\b|browse.?comp|os.?world|agent|web.?arena|vending"),
         ("coding", r"swe.?bench|swe.?rebench|live.?code|human.?eval|\bmbpp|codeforces|\baider|sci.?code|big.?code|\bcode|coding|\boj.?bench"),
         ("writing and following instructions", r"\bif.?(?:eval|bench)|multi.?challenge|writing|creative|eq.?bench|\bmt.?bench|arena.?hard|alpaca"),
         ("thinking", r"gpqa|mmlu|aime|\bhle\b|humanity|\bhmmt|\bmath|gsm|arc.?(?:agi|c)|\bbbh|big.?bench|simple.?qa|imo|live.?bench|super.?gpqa"))
_NUMBER = re.compile(r"^[*_~\s]*(\d{1,3}(?:\.\d+)?)\s*(%?)[*_\s]*(?:\(?±[^)]*\)?)?$")
_ROW = re.compile(r"<tr\b.*?</tr>", re.I | re.S)
_CELL = re.compile(r"<t[hd]\b([^>]*)>(.*?)(?=<t[hd]\b|</tr>)", re.I | re.S)


def kind(name: str) -> str:
    return next((k for k, rx in KINDS if re.search(rx, name, re.I)), "")


def key(name: str, setting: str = "") -> str:
    """The same only when the whole name and the setting are the same: "SWE-bench Verified" is not "SWE-bench Pro", "no tools" is not "with tools"."""
    words = lambda t: sorted(re.findall(r"[a-zτ]+|\d+(?:\.\d+)?", re.sub(r"[’']", "", t.lower())))      # noqa: E731
    return " ".join(words(name)) + (" | " + " ".join(words(setting)) if words(setting) else "")


def plain(cell: str) -> str:
    cell = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", re.sub(r"<br\s*/?>", " ", cell, flags=re.I))
    return " ".join(html.unescape(re.sub(r"<[^>]+>", "", cell)).replace("**", "").replace("`", "").split())


def tables(text: str) -> list[list[list[str]]]:
    out, now = [], None
    for line in text.split("\n"):
        if line.strip().startswith("|"):
            cells = [plain(c) for c in line.strip().strip("|").split("|")]
            if now is None:
                now = []
                out.append(now)
            if not all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
                now.append(cells)
        else:
            now = None
    for body in re.findall(r"<table\b.*?</table>", text, re.I | re.S):
        rows = []
        for tr in _ROW.findall(body):
            cells = []
            for more, c in _CELL.findall(tr):
                wide = re.search(r"colspan\s*=\s*[\"']?(\d+)", more, re.I)
                cells += [plain(c)] + [""] * (min(int(wide[1]), 30) - 1 if wide else 0)
            rows.append(cells)
        out.append(rows)
    return [t for t in out if len(t) > 1]


def _own(cell: str, model: str) -> str | None:
    """The setting beside the name when this cell names the model ("" = nothing beside it), None when it names something else."""
    low, name = re.sub(r"[\s_]+", "-", re.sub(r"[\w.-]+/", "", cell.lower())), race_pick.family(model)
    at = low.find(name)
    if not name or at < 0 or low[:at].strip("-([") and low[at - 1:at].isalnum():
        return None
    rest = low[:at] + " " + low[at + len(name):]
    if re.match(r"[a-z0-9.]", low[at + len(name):] or " ") or re.search(r"(?:^|[-\s])(?:base|flash|pro|max|plus|mini|coder|\d+(?:\.\d+)?b)\b", rest):      # a brother of it
        return None
    return " ".join(re.findall(r"[a-z0-9.]+", re.sub(r"\b(?:it|instruct|chat|gguf|ours|this|model)\b", " ", rest)))


def _value(cell: str) -> float | None:
    """Out of a hundred. 0.65 may be a share or a percent, 1400 is another scale: neither can be compared."""
    m = _NUMBER.match(cell)
    return float(m[1]) if m and 1 < float(m[1]) <= 100 else None


def from_table(rows: list[list[str]], model: str) -> list[dict]:
    head, body, out = rows[0], rows[1:], []

    def add(name: str, setting: str, cell: str) -> None:
        value = _value(cell)
        if value is not None and kind(name):
            out.append({"name": name[:80], "setting": setting, "value": value, "key": key(name, setting), "kind": kind(name)})
    cols = [(i, s) for i, c in enumerate(head) if i and (s := _own(c, model)) is not None]
    if not cols and len(head) == 2 and re.fullmatch(r"(?i)(?:score|value|result|accuracy|performance)s?(?: \(?%\)?)?", head[1]) :
        cols = [(1, "")]
    if cols:
        between = [i for i, c in enumerate(head[1:], 1) if re.fullmatch(r"(?i)(?:setting|mode|shots?|metric|version|split|variant|subset)s?", c)]
        for row in body:
            for i, setting in cols:
                if i < len(row):
                    add(row[0], " ".join([setting, *(row[j] for j in between if j < len(row))]).strip(), row[i])
        return out
    for row in body:                                  # the other way round: a line for each model
        setting = _own(row[0], model) if row else None
        if setting is not None:
            for name, cell in zip(head[1:], row[1:]):
                add(name, setting, cell)
    return out


def from_index(data: dict) -> list[dict]:
    """model-index, as Hugging Face hands it out."""
    out, card = [], data.get("cardData") if isinstance(data.get("cardData"), dict) else {}
    for one in (data.get("model-index") or card.get("model-index") or []) if isinstance(data, dict) else []:
        for res in (one.get("results") or []) if isinstance(one, dict) else []:
            try:
                name = str((res.get("dataset") or {}).get("name") or (res.get("dataset") or {}).get("type") or "")
                setting = " ".join(str((res.get("dataset") or {}).get(k) or "") for k in ("config", "split") if (res.get("dataset") or {}).get(k) not in (None, "default", "test"))
                for m in res.get("metrics") or []:
                    said = _value(str(m.get("value")))
                    if said is not None and kind(name) and re.search(r"(?i)acc|pass|score|resolv|exact|win", f"{m.get('type')} {m.get('name')}"):
                        out.append({"name": name[:80], "setting": setting.strip(), "value": said, "key": key(name, setting), "kind": kind(name)})
            except (AttributeError, TypeError):
                continue
    return out


def of_page(text: str, model: str, data: dict | None = None) -> list[dict]:
    """[{name, setting, value, key, kind}], each benchmark once. Two different numbers for one name: neither counts."""
    by: dict[str, list[dict]] = {}
    for m in [*from_index(data or {}), *(x for t in tables(text) for x in from_table(t, model))]:
        by.setdefault(m["key"], []).append(m)
    return [v[0] for v in by.values() if len({x["value"] for x in v}) == 1][:MOST]


def _store(base) -> JsonStore:
    return JsonStore(Path(base) / "cache" / "model_marks.json", {})


def of(base, repo: str, made_of: str = "") -> dict:
    """{"marks", "from", "made"} of a model: its maker's page first, then the page of who packed it. Kept for a week; no answer is kept for nothing."""
    kept = _store(base).load().get(repo)
    if kept and time.time() - kept["at"] < WEEK:
        return kept
    got = {"at": time.time(), "marks": [], "from": "", "made": ""}
    if not made_of:
        try:
            made_of = next(iter(hf.bases(repo)["base"]), "")
        except (ValueError, OSError):
            made_of = ""
    missed = False
    for page in dict.fromkeys(filter(hf.REPO_RE.match, (made_of, repo))):
        try:
            with hf._open(f"{hf.BASE}/api/models/{page}") as r:
                data = json.load(r)
            data = data if isinstance(data, dict) else {}
            got["made"] = got["made"] or str(data.get("createdAt") or "")[:10]
            if marks := of_page(hf.readme(page), made_of or repo, data):
                got.update(marks=marks, **{"from": page})
                break
        except (ValueError, OSError) as exc:
            missed = missed or "did not answer" in str(exc)
    if got["marks"] or not missed:
        _store(base).change(lambda d: {repo: got})
    return got
