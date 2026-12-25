"""Proves the long jobs without a model: what each check says of the world as it is, of every part of the good solution, and of all of it. python -m tasks.long_prove shop [every]"""
from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path

from tasks import lang_world
from tasks.long_kit import put_on, world_size
from tasks.long_look import truth


SMALLEST = 25000                                      # tokens, reckoned low; the window of the tests holds 20,000


def looked(job: dict, parts: list, says: str = "") -> dict:
    """{wish: is it so} after these parts of the good solution."""
    top = Path(tempfile.mkdtemp(prefix="prove_"))
    try:
        lang_world.build(top / "w", job["files"], ())
        for part in parts:
            put_on(top / "w", job["good"][part])
        return truth(top / "w", job, says)
    finally:
        shutil.rmtree(top, ignore_errors=True)


def prove(job: dict, every: bool = False) -> list[str]:
    """What is wrong with the job. Nothing: it can be done, and its checks tell right from wrong."""
    bad, names, free = [], list(job["wishes"]), set(job.get("from_start") or ())
    comes = job.get("comes_with") or {}                 # a wish that is there with the part of another one
    done, talk = list(job["good"]), job.get("good_says", "")
    if world_size(job["files"]) < SMALLEST and job.get("late", True):          # the office, the first job, is smaller
        bad.append(f"too small: {world_size(job['files'])}")
    for n in ([*range(len(done) + 1)] if every else [0, len(done) // 2, len(done)]):
        now = looked(job, done[:n], talk if n == len(done) else "")
        want = {x: x in free or comes.get(x, x) in done[:n] for x in names}
        for x in (job.get("breaks") or {}).get(done[n - 1] if n else "", ()):      # the trap: this part alone breaks that, the next one mends it
            want[x] = False
        bad += [f"after {n} parts ({done[n - 1] if n else 'untouched'}): {x} is {now[x]}, not {want[x]}" for x in names if now[x] != want[x]]
    return bad


if __name__ == "__main__":
    from tasks.long_jobs import JOBS
    for name in sys.argv[1].split(","):
        print(name, len(JOBS[name]["wishes"]), "checks,", len(JOBS[name]["files"]), "files,", world_size(JOBS[name]["files"]), "tokens:", "\n   ".join(["", *prove(JOBS[name], "every" in sys.argv)]) or "good")
