"""Speculative decoding: how many drafted tokens the model accepted (12-20, user: show the pass rate all the time).

llama-server writes a running total per request into its log ("common_specu: statistics <type>: ... #gen tokens = N,
#acc tokens = M, #mean acc len = L"). The totals count from the server's start, so the last line of each type is the answer."""
from __future__ import annotations

import re
from pathlib import Path

_ADD = re.compile(r"adding speculative implementation '([\w-]+)'")
_STAT = re.compile(r"common_specu: statistics\s+([\w-]+):.*?#gen drafts\s*=\s*(\d+),\s*#acc drafts\s*=\s*(\d+),\s*"
                   r"#gen tokens\s*=\s*(\d+),\s*#acc tokens\s*=\s*(\d+)(?:,\s*#mean acc len\s*=\s*([\d.]+))?")


def read(log_path, tail: int = 400_000) -> dict:
    """{"on": bool, "types": [...], "drafted": N, "accepted": M, "rate": 0..1 or None, "mean_len": L or None, "drafts": n}."""
    try:
        path = Path(log_path)
        with path.open("rb") as f:
            size = path.stat().st_size
            f.seek(max(0, size - tail))
            text = f.read().decode("utf-8", "replace")
            if size > tail:                           # the start of the log says which types are on
                f.seek(0)
                text = f.read(60_000).decode("utf-8", "replace") + "\n" + text
    except OSError:
        return {"on": False, "types": []}
    types = list(dict.fromkeys(_ADD.findall(text)))
    last: dict[str, tuple] = {}
    for m in _STAT.finditer(text):
        last[m[1]] = m.groups()[1:]
    drafted = sum(int(v[2]) for v in last.values())
    accepted = sum(int(v[3]) for v in last.values())
    lens = [float(v[4]) for v in last.values() if v[4]]
    return {"on": bool(types or last), "types": types or list(last), "drafted": drafted, "accepted": accepted,
            "rate": (accepted / drafted) if drafted else None, "mean_len": (sum(lens) / len(lens)) if lens else None,
            "drafts": sum(int(v[0]) for v in last.values())}
