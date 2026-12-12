"""Writes logs/speed_report.txt: how Unsloth and this app each started llama-server, and what happened."""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))
from core import unsloth  # noqa: E402

SIGNS = re.compile(r"llama-server|offloaded|buffer size|moe|fit|overrid|tokens per second|eval time| [WE] |n_ctx|draft|speculat", re.I)
SECRET = re.compile(r"(--api-key\S*\s+|hf_|sk-)\S+")


def pick(path: Path, limit: int) -> list[str]:
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return [f"(cannot read {path})"]
    return [SECRET.sub(r"\1***", x[:1500]) for x in lines if SIGNS.search(x)][-limit:]


def main() -> None:
    out = ["=== THIS APP (logs/llama-server.log) ==="] + pick(BASE / "logs" / "llama-server.log", 80)
    logs = sorted(unsloth.LOGS.rglob("*.log"), key=lambda p: p.stat().st_mtime, reverse=True) if unsloth.LOGS.exists() else []
    for log in logs[:3]:
        out += [f"\n=== UNSLOTH ({log.name}) ==="] + pick(log, 60)
    try:
        smi = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.used,memory.total", "--format=csv"],
                             capture_output=True, text=True, timeout=10,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
        out += ["\n=== GRAPHICS CARD NOW ===", smi]
    except (OSError, subprocess.SubprocessError):
        pass
    report = BASE / "logs" / "speed_report.txt"
    report.parent.mkdir(exist_ok=True)
    report.write_text("\n".join(out), encoding="utf-8")
    if os.name == "nt":
        os.startfile(report)          # opens in Notepad
    print(report)


if __name__ == "__main__":
    main()
