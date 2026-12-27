"""Watches the video memory of every NVIDIA card while something runs, and remembers the highest value per card.

nvidia-smi prints one line per card, e.g. "0, NVIDIA GeForce RTX 3060, 1523, 12288, 7" (MiB and percent, no units).
A field a card cannot report reads "[N/A]" or "[Not Supported]". No card or no driver: says so, never raises."""
from __future__ import annotations

import subprocess
import threading

QUERY = ["nvidia-smi", "--query-gpu=index,name,memory.used,memory.total,utilization.gpu", "--format=csv,noheader,nounits"]


def parse(text: str) -> list[dict]:
    """[{index, name, used, total, load}]; a value the card does not report is None, a line that is no card is skipped."""
    cards = []
    for line in text.splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 5 or not parts[0].isdigit():
            continue
        name = ", ".join(parts[1:-3])
        used, total, load = (int(p) if p.isdigit() else None for p in parts[-3:])
        cards.append({"index": int(parts[0]), "name": name, "used": used, "total": total, "load": load})
    return cards


def read(run=subprocess.run) -> list[dict]:
    try:
        done = run(QUERY, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=10,
                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return parse(done.stdout or "") if done.returncode == 0 else []
    except (OSError, ValueError, subprocess.SubprocessError):
        return []


class Monitor:
    """with Monitor() as m: ...   m.report() -> {"gpu": True, "cards": [{..., "peak", "free_at_peak"}], "text": "..."}"""

    def __init__(self, every: float = 1.0, source=read) -> None:
        self.every, self.source = every, source
        self._cards: dict[int, dict] = {}
        self._lock, self._stop, self._thread = threading.Lock(), threading.Event(), None

    def look(self) -> None:
        try:
            cards = self.source()
        except Exception:                          # a monitor must never break what it watches
            cards = []
        with self._lock:
            for c in cards:
                old = self._cards.get(c["index"], {})
                peaks = [v for v in (old.get("peak"), c["used"]) if v is not None]
                loads = [v for v in (old.get("top_load"), c["load"]) if v is not None]
                self._cards[c["index"]] = dict(c, peak=max(peaks, default=None), top_load=max(loads, default=None))

    def _loop(self) -> None:
        misses = 0
        while not self._stop.wait(self.every):
            self.look()
            misses = 0 if self._cards else misses + 1
            if misses >= 3:                        # no NVIDIA card here: stop asking
                return

    def __enter__(self) -> "Monitor":
        self.look()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        return self

    def __exit__(self, *_exc) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(15)

    def reset(self) -> None:
        """Forget the peak so far (used between two measurements)."""
        with self._lock:
            self._cards.clear()

    def report(self) -> dict:
        with self._lock:
            cards = [dict(self._cards[i]) for i in sorted(self._cards)]
        for c in cards:
            c["free_at_peak"] = c["total"] - c["peak"] if c["total"] is not None and c["peak"] is not None else None
        if not cards:
            return {"gpu": False, "cards": [], "text": "No NVIDIA graphics card could be read, so video memory was not watched."}
        said = [f"{c['name']}: at most {c['peak'] / 1024:.1f} of {c['total'] / 1024:.1f} GB used" if c["free_at_peak"] is not None
                else f"{c['name']}: does not report its memory" for c in cards]
        return {"gpu": True, "cards": cards, "text": "; ".join(said)}
