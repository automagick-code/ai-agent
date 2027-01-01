"""The short tests at one glance: which cases count today, who has answered what, what is still to be asked, who is better. Reckoned anew only when a new answer is there."""
from __future__ import annotations

from collections import defaultdict

from . import bank, calib, score, store


class Table:
    def __init__(self, rows: list[dict], back=(), off=(), kinds_off=()) -> None:
        self.kinds_off = set(kinds_off)
        self.rows, self.cases = rows, calib.cases(rows)
        self.aside = {c: why for c in bank.all_() if (why := "off" if c in off else "" if c in back else calib.why_aside(self.cases.get(c)))}
        self.points: dict = defaultdict(dict)         # model -> {(case, seed): points}, the first answer to each question
        self.tries: dict = defaultdict(set)
        self.by: dict = defaultdict(list)
        self.label: dict[str, str] = {}
        for r in rows:
            self.tries[r["model"]].add((r["case"], r["seed"], r.get("try", 1)))
            self.label[r["model"]] = r["label"]
            if r.get("try", 1) == 1:
                self.points[r["model"]][(r["case"], r["seed"])] = r["points"]
                self.by[(r["model"], r["case"].split(".")[0])].append(r)

    def active(self, kind: str) -> set[str]:
        return set() if kind in self.kinds_off else {c for c in bank.of(kind) if c not in self.aside}

    def models(self) -> list[str]:
        return list(self.points)

    def done(self, model: str, kind: str) -> int:
        """So many of the questions everybody gets has it answered."""
        return sum((c, s) in self.points[model] for c in self.active(kind) for s in range(1, score.BASE + 1)) if model in self.points else 0

    def whole(self, model: str, kind: str) -> bool:
        n = len(self.active(kind)) * score.BASE
        return bool(n) and self.done(model, kind) >= score.THERE * n

    def versus(self, a: str, b: str, kinds, among: int = 1) -> dict:
        return score.compare(self.points.get(a, {}), self.points.get(b, {}), {c for k in kinds for c in self.active(k)}, among)

    def line(self, model: str, kind: str) -> dict | None:
        """For the page: the score with its range, over all answers to cases that count."""
        rows = [r for r in self.by.get((model, kind), []) if r["case"] not in self.aside]
        if not rows:
            return None
        n, points = len(rows), sum(r["points"] for r in rows)
        low, high = score.wilson(points, n)
        return {"key": model, "label": self.label[model], "right": max(0, points / n), "low": low, "high": high, "runs": n, "seeds": max(r["seed"] for r in rows), "seconds": sum(r["seconds"] for r in rows) / n, "made_up": sum(r["points"] < 0 for r in rows), "done": self.done(model, kind), "of": len(self.active(kind)) * score.BASE, "whole": self.whole(model, kind)}

    def order(self, kind: str) -> list[dict]:
        """The models that have done enough, the most right first; then those that have not."""
        return sorted((x for m in self.models() if (x := self.line(m, kind))), key=lambda x: (not x["whole"], -x["right"], x["seconds"]))

    def seeds(self, model: str, kind: str) -> int:
        """3 for everybody. 8 when it is close between this model and the best one: for both."""
        if not self.whole(model, kind):
            return score.BASE
        full = [x["key"] for x in self.order(kind) if x["whole"]]
        rivals = full[1:] if model == full[0] else full[:1]
        return score.MOST if any(self.versus(model, r, [kind])["more"] for r in rivals) else score.BASE

    def left(self, model: str, kind: str, seeds: int = 0, again: int = 1) -> list[tuple[str, int, int]]:
        """(case, seed, try) that this model still has to answer: one seed of all cases first, so that a broken-off run is worth something too. seeds, again: as many as were asked for, else what is needed."""
        if kind in self.kinds_off:
            return []
        did, upto, asked = self.tries.get(model, set()), seeds or self.seeds(model, kind), self.active(kind)
        rows = [(c, s, t) for t in range(1, again + 1) for s in range(1, upto + 1) for c in bank.of(kind) if c in asked or self.aside[c] != "off" and (seeds or s == t == 1)]
        return [x for x in rows if x not in did]


_now: dict = {"stamp": None, "table": None}


def now() -> Table:
    stamp = store.stamp()
    if _now["stamp"] != stamp:
        his = store.cases_file().load()
        _now.update(table=Table(store.rows(), his["back"], his["off"], his["kinds_off"]), stamp=stamp)
    return _now["table"]
