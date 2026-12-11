"""Reads (never changes) Unsloth Studio's saved settings and logs, and writes a text report."""
import os
import re
import sqlite3
from pathlib import Path

HOME = Path(os.environ.get("UNSLOTH_STUDIO_HOME") or Path.home() / ".unsloth" / "studio")
OUT = Path.home() / "unsloth-peek.txt"          # outside the project, so it cannot be committed
PRIVATE = re.compile(r"chat|message|thread|user|auth|account|session|document|chunk|embed|memor", re.I)
SECRET = re.compile(r"(?i)((?:api[_-]?key|token|secret|password|authorization)[\w-]*[\"']?\s*[:= ]\s*[\"']?)[^\"',\s}]+"
                    r"|\b(?:hf_|sk-|tvly-|ghp_|github_pat_)[\w-]{8,}")


def clean(text):
    text = SECRET.sub(lambda m: (m[1] or "") + "[hidden]", str(text))
    return text.replace(str(Path.home()), "~")


def database(lines):
    path = HOME / "studio.db"
    if not path.is_file():
        lines.append(f"No database at {clean(path)}")
        return
    con = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
    try:
        for (table,) in con.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name").fetchall():
            columns = [c[1] for c in con.execute(f'PRAGMA table_info("{table}")')]
            lines.append(f"\n== table {table}: {', '.join(columns)}")
            if PRIVATE.search(table) or not re.search(r"setting|preset|model|config|profile", table, re.I):
                lines.append("(contents not copied)")
                continue
            for row in con.execute(f'SELECT * FROM "{table}" LIMIT 60'):
                pairs = [f"{c}={v}" for c, v in zip(columns, row) if not isinstance(v, bytes)]
                text = " | ".join(pairs)
                if re.search(r"(?i)api[_-]?key|token|secret|password", str(row[0])):
                    text = f"{row[0]} | [hidden]"
                lines.append(clean(text)[:1500])
    finally:
        con.close()


def logs(lines):
    found = []
    files = sorted((p for p in HOME.parent.rglob("*.log") if p.is_file()), key=lambda p: p.stat().st_mtime)
    for path in files[-8:]:
        with path.open("rb") as handle:
            handle.seek(max(path.stat().st_size - 3_000_000, 0))
            text = handle.read().decode("utf-8", "replace")
        for line in text.splitlines():
            if re.search(r"llama-server|--ctx-size|--n-gpu-layers|--gpu-layers", line):
                found.append(f"{path.name}: {clean(line.strip())[:2000]}")
    lines.append("\n== log lines that look like a launch command (newest last)")
    lines.extend(found[-30:] or ["(none found)"])


def main():
    lines = [f"Unsloth folder: {clean(HOME)}"]
    for step in (database, logs):
        try:
            step(lines)
        except Exception as exc:                 # report it, keep going
            lines.append(f"{step.__name__} failed: {exc}")
    OUT.write_text("\n".join(lines), encoding="utf-8")
    print("Saved", OUT)
    if hasattr(os, "startfile"):
        os.startfile(OUT)


if __name__ == "__main__":
    main()
