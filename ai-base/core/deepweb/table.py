"""The claim table of one deep research: questions, pages, claims with quote and address. One JSON file per job, saved after every page."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

from . import pages


class Table:
    def __init__(self, path: Path, wish: str = ""):
        self.path = Path(path)
        self.d = {"wish": wish, "made": time.strftime("%Y-%m-%d"), "subject": "", "names": [], "official": [], "questions": [], "claims": [], "pages": {}, "own": {}, "terms": {}, "texts": {},
                  "dropped": 0, "seconds": 0, "rounds": 0, "stage": "start", "cut": "", "searches": 0}
        try:
            self.d.update(json.loads(self.path.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            pass

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.d, indent=1, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.path)

    # ---------- questions ----------
    def ask(self, text: str, searches: list[str], angle: str = "", why: str = "") -> dict | None:
        text = " ".join(str(text).split())[:300]
        have = pages.words(text)
        if len(text) < 8 or any(len(have & pages.words(q["text"])) >= 0.85 * max(len(have | pages.words(q["text"])), 1) for q in self.d["questions"]):
            return None
        row = {"id": len(self.d["questions"]) + 1, "text": text, "angle": angle, "why": why, "searches": [s for s in dict.fromkeys(" ".join(str(s).split()) for s in searches) if s][:3], "done": False,
               "round": self.d["rounds"]}
        self.d["questions"].append(row)
        return row

    # ---------- claims ----------
    def add(self, question: int, text: str, quote: str, page: dict) -> dict | None:
        text = " ".join(str(text).split())[:500]
        for old in self.d["claims"]:
            if old["url"] == page["url"] and pages.bare(old["text"]) == pages.bare(text):
                return None
        row = {"id": max((c["id"] for c in self.d["claims"]), default=0) + 1, "question": question, "text": text, "quote": quote, "url": page["url"], "title": page["title"], "host": pages.host(page["url"]),
               "kind": page["kind"], "date": page.get("date", ""), "same": [], "against": []}
        self.d["claims"].append(row)
        return row

    def of(self, question: int) -> list[dict]:
        return [c for c in self.d["claims"] if c["question"] == question]

    def claim(self, number) -> dict | None:
        return next((c for c in self.d["claims"] if c["id"] == number), None)

    def link(self, a, b, why: str | None = None) -> None:
        """Two claims say the same (why None) or contradict each other."""
        one, two = self.claim(a), self.claim(b)
        if not one or not two or a == b:
            return
        for x, y in ((one, two), (two, one)):
            if why is None and y["id"] not in x["same"]:
                x["same"].append(y["id"])
            elif why is not None and y["id"] not in [r["id"] for r in x["against"]]:
                x["against"].append({"id": y["id"], "why": " ".join(why.split())[:200]})

    def places(self, claim: dict) -> int:
        """How many separate places say it (two pages of one site are one place)."""
        return len({pages.home_of(c["url"]) for c in [claim, *filter(None, map(self.claim, claim["same"]))]})

    def fights(self) -> list[tuple[dict, dict, str]]:
        out = []
        for c in self.d["claims"]:
            out += [(c, self.claim(r["id"]), r["why"]) for r in c["against"] if r["id"] > c["id"] and self.claim(r["id"])]
        return out

    # ---------- pages ----------
    def opened(self) -> set[str]:
        return {pages.key(u) for u in self.d["pages"]}

    def count_read(self) -> int:
        return sum(1 for p in self.d["pages"].values() if p["ok"])

    def note_links(self, links: list[dict]) -> None:
        """Pages of the subject's own site: the map from which later questions pick."""
        for x in links:
            if pages.kind(x["url"], self.d["official"]) == "official" and len(self.d["own"]) < 400:
                self.d["own"].setdefault(pages.key(x["url"]), {"url": x["url"], "title": x["title"]})

    def unread(self, about: str = "", most: int = 60) -> list[dict]:
        done = self.opened()
        left = [p for k, p in self.d["own"].items() if k not in done]
        if about:                                     # sort() keeps the site's own order among equals
            left.sort(key=lambda p: -pages.fit(about, p))
        return left[:most]

    def line(self, c: dict) -> str:
        more = [c["kind"] if c["kind"] != "community" else "by others", c["date"], f"{self.places(c)} places say it" if self.places(c) > 1 else "",
                ("AGAINST " + ", ".join(str(r["id"]) for r in c["against"])) if c["against"] else ""]
        return f"{c['id']}. {c['text']} ({', '.join(m for m in more if m)})"
