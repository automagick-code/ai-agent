"""Which settings to try, in which order. Pure logic: it calls run() and probe() and never starts anything itself.

run(config, label, kind="run")  -> {"ok", "kind", "why", "turn", "noise", "quality_ok", ...}   a measured trial
probe(config, label)            -> {"ok", "kind", "used", "total"}                             only: does it load and answer?
Both remember what they already measured, so after a cancel the same plan simply runs again and skips to the open trial.

The rule (user): plain default auto is measured first, and a setting stays only when it CLEARLY beats what is best so far."""
from __future__ import annotations

import math

from core.speed import breakeven

HEADROOM_MIB = 512          # video memory that must stay free: the desktop and the browser need some, and Windows swaps silently
MORE_RAM = 2.0              # GB of main memory a setting may take more than the memory-saving start (his word 12-29: saving first, then speed)
A_BIT, WORTH = 0.7, 0.15     # GB more that have to be paid for with at least 15% (his word 12-29: memory is worth a lot more than 10%)
CLEARLY = 0.05              # a gain below 5% is not a gain
MAX_PROBES = 8


def strip(config: dict, *starts: str) -> dict:
    return {k: v for k, v in config.items() if not k.startswith(starts)}


def gain(new: dict, old: dict) -> float:
    """0.25 = the typical turn takes 25% less waiting... as speed: 1.25 times as fast."""
    return old["turn"] / new["turn"] - 1 if new.get("turn") and old.get("turn") else 0.0


def needed(new: dict, old: dict) -> float:
    return max(CLEARLY, min(0.15, (new.get("noise") or 0) + (old.get("noise") or 0)))


def better(new: dict, old: dict | None) -> bool:
    if not new.get("ok") or new.get("overfull") or not new.get("quality_ok", True):
        return False
    return old is None or not old.get("ok") or gain(new, old) >= needed(new, old)


def effect(new: dict, old: dict) -> dict | None:
    """What one change did, next to what was best before it: {"does", "turn", "write", "read"} as shares, 0.25 = 25% faster."""
    if not new.get("ok") or not old.get("ok"):
        return None
    turn, line = gain(new, old), needed(new, old)
    return {"does": "helps" if turn >= line else "hurts" if turn <= -line else "nothing", "turn": round(turn, 3),
            **{k: round(new[k] / old[k] - 1, 3) if new.get(k) and old.get(k) else 0.0 for k in ("write", "read")}}


def fits(got: dict) -> bool:
    """Loaded, answered, and left the headroom free. Without a readable card, loading is all that can be known."""
    if not got.get("ok"):
        return False
    return got.get("used") is None or not got.get("total") or got["total"] - got["used"] >= HEADROOM_MIB


def lowest_fit(flag: str, layers: int, probe, rest: dict, start: int, per_layer: float) -> tuple[int | None, dict]:
    """The lowest N (layers kept out of video memory) that fits. (N or None, what that probe saw)
    Each probe tells how much memory was used, so the next guess is usually right: 2-4 loads instead of trying them all."""
    bad, good, seen, best = -1, layers + 1, {}, {}
    n = max(0, min(layers, start))
    for _ in range(MAX_PROBES):
        got = probe({**rest, flag: str(n)}, f"does it fit with {flag} {n}")
        if fits(got):
            good, best = n, got
        else:
            bad = n
            if got.get("kind") == "refused":
                return None, got
        if got.get("ok") and got.get("used"):
            seen[n] = got["used"]
        if good - bad <= 1:
            break
        if len(seen) >= 2:
            a, b = sorted(seen)[0], sorted(seen)[-1]
            slope = (seen[a] - seen[b]) / (b - a)
            per_layer = slope if slope > 1 else per_layer
        if n in seen and got.get("total") and per_layer > 0:
            step = math.ceil((got["used"] - (got["total"] - HEADROOM_MIB)) / per_layer)
            if step == 0 and n == good and len(seen) >= 2:
                break                                # by measured size the next one down cannot fit
            n = n + step if step else n - 1
        else:
            n = (max(bad, 0) + min(good, layers)) // 2 if good <= layers else min(layers, max(n + 2, (n + layers + 1) // 2))
        n = max(bad + 1, min(good - 1, n))
    return (good if good <= layers else None), best


class Plan:
    def __init__(self, facts: dict, run, probe, say=lambda text: None, allowed=lambda config: "", quick: bool = False) -> None:
        self.f, self._run, self._probe, self.say, self.allowed, self.quick = facts, run, probe, say, allowed, quick
        self.best: dict = {}
        self.best_result: dict = {}
        self.base: dict = {}
        self.kept: list[dict] = []
        self.notes: list[str] = []
        self.fit: dict = {}
        self.effects: list[dict] = []
        self.guessing: list[dict] = []
        self.last: dict = {}

    def try_(self, config: dict, label: str, change: str, retry_room: bool = False) -> bool:
        """Measures one config against the best so far; keeps it when clearly better."""
        if config == self.best and self.best_result:
            return False
        self.last = {}
        why = self.allowed(config)
        if why:
            self.notes.append(f"Not tried: {label} ({why}).")
            return False
        self.say(label)
        got = self._run(config, label)
        for more in (2, 4) if retry_room and "--n-cpu-moe" in config else ():
            if got.get("kind") != "oom" and not got.get("overfull"):
                break
            room = str(min(self.f["layers"], int(config["--n-cpu-moe"]) + more))
            config, label = {**config, "--n-cpu-moe": room}, label.split(" (with ")[0] + f" (with {room} expert layers in main memory)"
            got = self._run(config, label)
        self.last = got
        more = (got.get("ram") or 0) - (self.base.get("ram") or 0)
        if self.f.get("lean") and got.get("ok") and (more > MORE_RAM or more > A_BIT and gain(got, self.best_result) < WORTH):
            self.notes.append(f"Not kept: {label}. It takes {more:.1f} GB more main memory" + ("." if more > MORE_RAM else f" and is only {max(0, gain(got, self.best_result)):.0%} faster."))
            return False
        did = effect(got, self.best_result)
        if did:
            self.effects.append({"label": label, **did})
        if not better(got, self.best_result):
            return False
        self.kept.append({"change": change, "label": label, "gain": gain(got, self.best_result) if self.best_result.get("ok") else None,
                          "config": config})
        self.best, self.best_result = config, got
        return True

    # --- the steps ---
    def go(self) -> dict:
        name, start = "the memory-saving start" if self.f.get("lean") else "plain default auto", self.f.get("start") or {}
        self.say(f"{name} (the one everything is compared with)")
        self.base = self.best_result = self._run(start, name)
        if start and not self.base.get("ok"):
            self.notes.append("The experts could not be fetched as needed here (" + (self.base.get("why") or "it did not load") + "), so llama.cpp's own auto fit is the start.")
            self.f["start"] = start = {}
            self.base = self.best_result = self._run({}, name + ", without the cache")
        self.best = dict(start)
        if self.f.get("current") and not self.quick:
            self.try_(self.f["current"], "your settings of today", "your own settings")
        (self.moe if self.f.get("moe") else self.dense)()
        self.engines()
        if not self.quick and self.kept:
            self.confirm()
        return self.outcome()

    def _start(self, spare: int = 2500) -> tuple[int, float]:
        per = max(1.0, self.f["size_mib"] * 0.92 / max(1, self.f["layers"]))
        return math.ceil(max(0, self.f["size_mib"] + spare - (self.f.get("vram_total") or 0)) / per), per

    def saving(self) -> None:
        """MoE, from the memory-saving start: the experts stay in main memory, only how they get onto the card is tuned. Placing them by hand brought 4% at most in five tests on his PC, all of them in memory with a cache 24% more writing."""
        if self.f.get("start"):
            self.try_({**self.best, "--moe-cache-cpu-share": "0.8"}, "the processor computes 80% of the experts that are not on the card", "the processor helps with the experts")
            self.try_({"--moe-cache-mib": "0"}, "llama.cpp's auto fit, without the cache", "auto fit without the cache")
        elif not self.allowed({"--moe-cache-mib": "512"}):
            rest = {"--fit": "off", "--gpu-layers": "all"}
            seen = self._probe({**rest, "--n-cpu-moe": str(self.f["layers"])}, "does it fit with all experts in main memory")
            if fits(seen):
                self.cache(rest, self.f["layers"], seen, self._start()[1])
        self.batches()
        self.speculate()
        if not self.quick:
            self.threads()

    def moe(self) -> None:
        if self.f.get("lean"):
            return self.saving()
        rest = {"--fit": "off", "--gpu-layers": "all"}
        start, per = self._start()
        n, seen = lowest_fit("--n-cpu-moe", self.f["layers"], self._probe, rest, start, per)
        self.fit = {"flag": "--n-cpu-moe", "n": n, "of": self.f["layers"], **{k: seen.get(k) for k in ("used", "total")}}
        if n is None:
            self.notes.append("No split of the experts fitted in video memory with everything else on the card; auto stays in charge.")
        else:
            self.try_({**rest, "--n-cpu-moe": str(n)}, f"experts of the first {n} layers in main memory, the rest on the card",
                      "as many experts on the card as fit")
            if not self.quick and 0 < n < self.f["layers"]:
                m = min(self.f["layers"], n + 2)
                self.try_({**rest, "--n-cpu-moe": str(m)}, f"experts of the first {m} layers in main memory (more air)",
                          "a little more free video memory")
        if n:
            self.cache(rest, n, seen, per)
        self.batches()
        if not self.quick:
            self.pinned()
        self.speculate()
        if not self.quick:
            self.threads()

    def cache(self, rest: dict, n: int, seen: dict, per: float) -> None:
        """The MoE cache: video memory that holds the busiest of the experts that live in main memory."""
        if self.allowed({"--moe-cache-mib": "512", "--moe-cache-cpu-share": "0.8"}):
            self.notes.append("Not tried: the MoE cache (this llama-server does not have it).")
            return
        layers, used, total = self.f["layers"], seen.get("used"), seen.get("total")
        if used is None or not total:
            return
        for m in dict.fromkeys([min(layers, n + 3)] + ([] if self.quick else [layers])):
            room = total - HEADROOM_MIB - 400 - (used - (m - n) * per)       # 400: the cache needs a work area of its own
            size = int(room // 128) * 128
            for share in ("0.8",) if self.quick else ("0.8", "0"):
                for _again in range(2):
                    if size < 512:
                        break
                    cfg = {**rest, "--n-cpu-moe": str(m), "--moe-cache-mib": str(size), "--moe-cache-cpu-share": share}
                    what = f"a {size} MiB cache for the busiest experts ({m} layers in main memory, CPU share {share})"
                    self.try_(cfg, what, "a cache on the card for the busiest experts")
                    last = self._run(cfg, what)                              # remembered: not a second measurement
                    if last.get("kind") != "oom" and not last.get("overfull"):
                        break
                    size = int(size * 0.7 // 128) * 128

    def dense(self) -> None:
        if self.base.get("ok") and self.base.get("all_on_gpu"):
            self.notes.append("The whole model fits in video memory, so nothing has to be moved out.")
            self.fit = {"flag": "", "n": 0, "of": self.f["layers"]}
        else:
            rest = {"--fit": "off", "--gpu-layers": "all"}
            if self.allowed({"--n-cpu-ffn": "1"}):
                self.notes.append("Not tried: keeping only the heavy half of some layers in main memory (this llama-server cannot).")
            else:
                start, per = self._start()
                n, seen = lowest_fit("--n-cpu-ffn", self.f["layers"], self._probe, rest, start, per * 0.7)
                self.fit = {"flag": "--n-cpu-ffn", "n": n, "of": self.f["layers"], **{k: seen.get(k) for k in ("used", "total")}}
                if n is None:
                    self.notes.append("Even with the heavy half of every layer in main memory it does not fit; auto stays in charge.")
                else:
                    self.try_({**rest, "--n-cpu-ffn": str(n)}, f"the heavy half of the first {n} layers in main memory",
                              "only the heavy half of some layers in main memory")
        self.batches()
        self.speculate()
        if not self.quick and not self.best_result.get("all_on_gpu"):
            self.pinned()
            self.threads()

    def batches(self) -> None:
        """Bigger work portions: faster reading of long prompts, more video memory."""
        for size in (2048,) if self.quick else (1024, 2048, 4096):
            cfg = {**self.best, "--ubatch-size": str(size), "--batch-size": str(max(2048, size))}
            if not self.try_(cfg, f"reading {size} tokens at a time", "bigger reading portions", retry_room=True) and size == 2048:
                return

    def pinned(self) -> None:
        if self.f.get("lean"):
            return                                    # the whole model in main memory for a few percent
        self.try_({**self.best, "--load-mode": "none"}, "model copied into main memory instead of mapped from disk", "model held in main memory")

    def speculate(self) -> None:
        """Every type against the same settings without guessing; what that tells about the break-even goes into the result."""
        bare = strip(self.best, "--spec-")
        plain = self.best_result if bare == self.best else self._run(bare, "the best so far without guessing tokens ahead")
        for name, cfg in self.f.get("spec_choices") or []:
            self.last = {}
            self.try_({**bare, **cfg}, name, "guessing tokens ahead: " + name, retry_room=True)
            if self.last.get("ok") and plain.get("ok"):
                kinds = breakeven.compare(plain, self.last)
                if kinds:
                    self.guessing.append({"label": name, "kinds": kinds, "turn": round(gain(self.last, plain), 3), "says": breakeven.words(kinds)})

    def engines(self) -> None:
        """12-22: the other llama.cpp programs that are here (official, Unsloth's), each with the best settings found, and when one does not take those, with plain auto."""
        for e in self.f.get("engines") or []:
            if not self.try_({**self.best, "@engine": e["exe"]}, f"{e['name']} with the best settings", f"another llama.cpp program: {e['name']}") and self.last.get("ok") is not True:
                self.try_({"@engine": e["exe"]}, f"{e['name']} with plain auto", f"another llama.cpp program: {e['name']}")

    def threads(self) -> None:
        cores = self.f.get("logical") or 0
        for n in dict.fromkeys(x for x in (cores // 2, cores * 3 // 4, cores // 2 - 1) if x >= 2):
            self.try_({**self.best, "--threads": str(n)}, f"{n} processor threads", f"{n} processor threads")

    def confirm(self) -> None:
        """Measured hours ago is not measured now: the winner and plain auto once more, one after the other."""
        self.say("measuring the winner and the start once more")
        best = self._run(self.best, "the winner once more", kind="confirm")
        base = self._run(self.f.get("start") or {}, "the start once more", kind="confirm")
        if self.base.get("ok") and best.get("ok") and base.get("ok"):
            self.best_result = dict(best, turn=(best["turn"] + self.best_result["turn"]) / 2)
            self.base = dict(base, turn=(base["turn"] + self.base["turn"]) / 2)
        elif not best.get("ok"):
            self.notes.append("The winner failed when it was measured a second time, so it is not recommended.")
            self.best, self.best_result, self.kept = dict(self.f.get("start") or {}), self.base, []

    def outcome(self) -> dict:
        ok = bool(self.kept) and better(self.best_result, self.base)
        if self.kept and not ok:
            self.notes.append("Nothing clearly beat the start in the end.")
        return {"lean": bool(self.f.get("lean")), "best": self.best if ok else {}, "gain": gain(self.best_result, self.base) if ok and self.base.get("ok") else 0.0,
                "base_result": self.base, "best_result": self.best_result if ok else self.base, "kept": self.kept if ok else [],
                "notes": self.notes, "fit": self.fit, "effects": self.effects, "guessing": self.guessing, "works": bool(self.best_result.get("ok"))}
