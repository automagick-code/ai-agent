"""Moves (layer 1 of claude/DESIGN-JOBS.md): small fixed steps the app runs; the model gives only the variables.

look = LOCATE + GATHER in one call. The model names what it is after (words, names, files); the app searches the project, ranks the
hits, and returns the places with their text and line numbers. No choosing between list / find / search / read, no paths to guess,
no shell. Nothing found is an answer ("not found", with where the app looked), after one automatic widening."""
from __future__ import annotations

import re
from pathlib import Path

SKIP_DIRS = {"__pycache__", ".git", "node_modules", ".venv", "venv", ".mypy_cache", ".pytest_cache", "dist", "build"}
TEXT = {".py", ".md", ".txt", ".json", ".js", ".ts", ".toml", ".cfg", ".ini", ".csv", ".html", ".htm", ".yaml", ".yml", ".rst", ".css",
        ".sh", ".bat", ".ps1", ".xml", ".sql", ".c", ".h", ".cpp", ".java", ".go", ".rs", ".log", ".jsonl", ".tsv", ".conf",
        ".jinja", ""}   # 12-21 task logtimes: sample.log was "NOT THERE" for look
MAX_FILE = 2_000_000        # bytes; bigger files are listed, not searched (12-21: a 490 KB log was skipped)
MAX_FILES = 3000
HITS = 40                   # matching lines listed
SHOW_FILES = 4              # files shown with text around their hits
AROUND = 3                  # lines around a hit


def files(root: Path) -> list[Path]:
    out = []
    for p in sorted(root.rglob("*")):
        if len(out) >= MAX_FILES:
            break
        if any(part in SKIP_DIRS or part.startswith(".") and part not in (".",) for part in p.relative_to(root).parts[:-1]):
            continue
        if p.is_file() and p.suffix.lower() in TEXT and not p.name.startswith("."):
            out.append(p)
    return out


def _read(p: Path) -> list[str]:
    try:
        if p.stat().st_size > MAX_FILE:
            return []
        return p.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []


def _parts(word: str) -> list[str]:
    """The widening: snake_case and CamelCase split into parts of 3+ letters."""
    bits = re.split(r"[_\W]+|(?<=[a-z])(?=[A-Z])", word)
    return [b for b in bits if len(b) >= 3 and b.lower() != word.lower()]


def _map(root: Path, found: list[Path]) -> str:
    rows = []
    for p in found[:200]:
        n = len(_read(p))
        rows.append(f"{p.relative_to(root).as_posix()} ({n} lines)")
    more = f"\n... and {len(found) - 200} more files" if len(found) > 200 else ""
    return f"Files in {root}:\n" + "\n".join(rows) + more


def _show(root: Path, p: Path, lines: list[str], spans: list[tuple[int, int]]) -> str:
    merged: list[list[int]] = []
    for lo, hi in sorted(spans):
        if merged and lo <= merged[-1][1] + 1:
            merged[-1][1] = max(merged[-1][1], hi)
        else:
            merged.append([lo, hi])
    body = "\n...\n".join("\n".join(f"{i}| {lines[i - 1]}" for i in range(lo, hi + 1)) for lo, hi in merged)
    return f"--- {p.relative_to(root).as_posix()} ({len(lines)} lines)\n{body}"


def look(root: str, words: list[str] = (), names: list[str] = (), whole: int = 120) -> str:
    """words: text to find in the files (any case). names: files to show (whole if small, else the parts that match the words).
    Returns places as file:line with text: what the model names in done."""
    base = Path(root)
    if not root or not base.is_dir():
        return "NOT RUN: the project folder is not known."
    found = files(base)
    words = [w.strip() for w in (words or []) if str(w).strip()][:8]
    names = [n.strip().replace("\\", "/") for n in (names or []) if str(n).strip()][:6]
    out: list[str] = []
    if not words and not names:
        return _map(base, found)
    # the named files
    shown = set()
    for name in names:
        rel = name.lower().strip("/").lstrip("./")
        if any(c in name for c in "*?"):          # a pattern: say which files match (12-20 rename: names ["*.json"])
            import fnmatch
            hit = [p.relative_to(base).as_posix() for p in found if fnmatch.fnmatch(p.relative_to(base).as_posix().lower(), "*" + rel.lstrip("*"))
                   or fnmatch.fnmatch(p.name.lower(), rel)]
            out.append(f"{name}: " + (", ".join(hit[:40]) if hit else f"NO such files under {root}."))
            continue
        folder = Path(name) if Path(name).is_absolute() else base / name
        if folder.is_dir():                         # a folder: its files
            inner = [p.relative_to(base).as_posix() for p in found if folder.resolve() == p.parent.resolve() or folder.resolve() in p.resolve().parents]
            out.append(f"{name}/ holds: " + (", ".join(inner[:60]) or "no text files"))
            continue
        hits = [p for p in found if p.relative_to(base).as_posix().lower().endswith(rel)] or \
               [p for p in found if p.name.lower() == Path(name).name.lower()]
        if not hits:
            out.append(f"{name}: NOT THERE (no such file under {root}).")
            continue
        p = hits[0]
        lines = _read(p)
        shown.add(p)
        if len(lines) <= whole:
            out.append(_show(base, p, lines, [(1, len(lines))]) if lines else f"--- {p.relative_to(base).as_posix()} (empty)")
        else:
            spans = [(max(1, i - AROUND), min(len(lines), i + AROUND)) for i, l in enumerate(lines, 1)
                     if any(w.lower() in l.lower() for w in words)][:12] or [(1, min(len(lines), 60))]
            out.append(_show(base, p, lines, spans) + (f"\n(file has {len(lines)} lines; shown: the parts that match)" if words else
                                                       f"\n(first 60 of {len(lines)} lines; name words to see other parts)"))
    if not words:
        return "\n\n".join(out)
    # the words: search, widen once if nothing
    def search(terms):
        hits = []
        for p in found:
            if p.name.startswith("test_zz_bench"):
                continue
            lines = _read(p)
            for i, l in enumerate(lines, 1):
                low = l.lower()
                got = [t for t in terms if t.lower() in low]
                if got:
                    hits.append((p, i, l.strip(), len(got)))
            for t in terms:
                if t.lower() in p.name.lower() and not any(h[0] == p and h[1] == 0 for h in hits):
                    hits.append((p, 0, "(the file name matches)", 1))
        return hits
    hits, widened = search(words), ""
    if not hits:
        more = [b for w in words for b in _parts(w)]
        if more:
            hits, widened = search(more), f"Nothing for {', '.join(words)}; looked for the parts instead: {', '.join(more)}.\n"
    if not hits:
        out.append(f"NOT FOUND: {', '.join(words)} is in none of the {len(found)} files under {root} (any case"
                   + (", parts too" if any(_parts(w) for w in words) else "") + "). That is an answer: say so, do not search again.")
        return "\n\n".join(out)
    by_file: dict[Path, list] = {}
    for h in hits:
        by_file.setdefault(h[0], []).append(h)
    ranked = sorted(by_file, key=lambda p: (-len({w for w in words if any(w.lower() in x[2].lower() for x in by_file[p])}),
                                           "test" in p.name.lower(), -len(by_file[p])))
    listing = [f"{p.relative_to(base).as_posix()}:{i}: {text[:160]}" for p in ranked for (_, i, text, _) in by_file[p] if i][:HITS]
    out.append(widened + f"FOUND {sum(len(v) for v in by_file.values())} places in {len(by_file)} files (best first):\n" + "\n".join(listing)
               + (f"\n... more in: {', '.join(p.relative_to(base).as_posix() for p in ranked[HITS:][:10])}" if len(listing) >= HITS else ""))
    for p in [p for p in ranked if p not in shown][:SHOW_FILES]:
        lines = _read(p)
        spans = [(max(1, i - AROUND), min(len(lines), i + AROUND)) for (_, i, _, _) in by_file[p] if i][:8]
        if spans:
            out.append(_show(base, p, lines, spans))
    return "\n\n".join(out)


# ---------- table: COMPOSE + RUN for data questions (the app computes; the model only names the columns) ----------
OPS = ("count", "sum", "avg", "min", "max", "list")


def _num(v):
    try:
        return float(str(v).replace(",", "").strip())
    except ValueError:
        return None


def table(root: str, file: str, where: dict | None = None, group_by: str = "", op: str = "count", col: str = "",
          sort: str = "desc", limit: int = 20) -> str:
    """One figure (or one figure per group) from a CSV file: rows filtered by where {column: value} (any case), grouped by a column,
    op = count / sum / avg / min / max / list over col. The numbers come from the file, never from the model."""
    import csv
    base = Path(root)
    path = Path(file) if Path(file).is_absolute() else base / file
    try:
        if base not in path.resolve().parents and path.resolve() != base:
            return f"NOT RUN: {file} is outside the project."
        with open(path, newline="", encoding="utf-8", errors="replace") as fh:
            rows = list(csv.DictReader(fh))
    except OSError:
        return f"NOT RUN: {file} is not there (use look to find the data file)."
    if not rows:
        return f"{file} has no rows."
    cols = list(rows[0].keys())
    lower = {c.lower(): c for c in cols}
    def column(name):
        return lower.get(str(name or "").strip().lower())
    op = str(op or "count").lower()
    if op not in OPS:
        return f"NOT RUN: op must be one of {', '.join(OPS)}."
    for name in [*(where or {}).keys(), group_by, col if op != "count" else ""]:
        if name and not column(name):
            return f"NOT RUN: no column called {name}. Columns: {', '.join(cols)}."
    if op != "count" and not col:
        return f"NOT RUN: op {op} needs col (one of: {', '.join(cols)})."
    picked = [r for r in rows if all(str(r[column(k)]).strip().lower() == str(v).strip().lower() for k, v in (where or {}).items())]
    groups: dict[str, list] = {}
    for r in picked:
        groups.setdefault(r[column(group_by)] if group_by else "(all rows)", []).append(r)
    out = []
    for key, rs in groups.items():
        if op == "count":
            val = len(rs)
        elif op == "list":
            val = ", ".join(dict.fromkeys(r[column(col)] for r in rs))
        else:
            nums = [n for n in (_num(r[column(col)]) for r in rs) if n is not None]
            if not nums:
                val = "no numbers"
            else:
                val = {"sum": sum(nums), "avg": sum(nums) / len(nums), "min": min(nums), "max": max(nums)}[op]
                val = round(val, 2) if isinstance(val, float) and not val.is_integer() else int(val)
        out.append((key, val, len(rs)))
    if op != "list":
        out.sort(key=lambda x: (isinstance(x[1], str), x[1] if not isinstance(x[1], str) else 0), reverse=(sort != "asc"))
    what = f"{op}" + (f" of {column(col)}" if op != "count" else " of rows") + (f" by {column(group_by)}" if group_by else "") \
           + (f", where " + ", ".join(f"{column(k)} = {v}" for k, v in where.items()) if where else "")
    lines = [f"{k}: {v}" + (f" ({n} rows)" if op not in ("count",) else "") for k, v, n in out[:max(1, min(int(limit or 20), 100))]]
    return (f"COMPUTED by the app from {path.name} ({len(rows)} rows, {len(picked)} picked): {what}\n" + "\n".join(lines)
            + (f"\n... {len(out) - len(lines)} more groups" if len(out) > len(lines) else ""))
