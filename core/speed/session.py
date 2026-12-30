"""Runs a speed test in a thread: start, cancel (keeps what was measured), resume, status, and the report.

The model that was loaded is stopped first and loaded again afterwards; nothing in the settings changes by itself."""
from __future__ import annotations

import logging
import os
import threading
import time
from pathlib import Path

from core import engine as versions, flagcheck, gguf, gpu, launch, lean, llama_builds, vram
from core.options import Options
from . import apply, measure, planner, spec, trial, verdict
from .table import Table, tag

log = logging.getLogger(__name__)
KV = ("f16", "q8_0")
MAX_TRIES = 2
RULES = 2                                             # 2 (12-29): starts from the memory-saving settings; results of other rules no longer count


class Tuner:
    """One per app. reload(quant key) loads a model the way the app does (given by web/api_speed.py)."""

    def __init__(self, app, entries: list[dict], reload=lambda key: None, card=vram.read) -> None:
        self.app, self.entries, self.reload, self.card = app, entries, reload, card
        self.table = Table(Path(app.base) / "config" / "speed.sqlite")
        self.table.unfinished()
        self.table.outdated(RULES)
        self._lock, self._stop, self._thread = threading.Lock(), threading.Event(), None
        self.now = {"running": False, "sid": None, "text": "", "since": 0.0, "error": ""}

    # --- what the page asks ---
    def running(self) -> bool:
        return bool(self.now["running"])

    def flags(self) -> tuple[dict, str]:
        prefix, cwd = self.app.server.launcher()
        return flagcheck.known(prefix, cwd, Path(self.app.base) / "config")

    def engines(self) -> list[dict]:
        """The llama.cpp programs next to the one in use."""
        try:
            return [{"exe": b["exe"], "name": f"{'Unsloth' if b['source'] == 'unsloth' else 'official'} {b['tag']}"}
                    for b in llama_builds.installed(self.app.base, self.app.server_path()) if not b["used"] and not versions.usable(self.app, b["exe"])]
        except OSError:
            return []

    def _flags_of(self, config: dict) -> dict:
        exe = config.get(trial.ENGINE)
        return flagcheck.known([exe], str(Path(exe).parent), Path(self.app.base) / "config")[0] if exe else self.flags()[0]

    def _refused(self, config: dict, base=()) -> str:
        try:
            return next(iter(flagcheck.check_args(self._flags_of(config), [*(base if trial.ENGINE in config else ()), *trial.flat(config)])), "")
        except (OSError, ValueError) as exc:
            return f"that program does not start: {exc}"

    def start(self, quant: str, ctx="", kv: str = "", quick: bool = False) -> int:
        """ctx/kv empty = what this model uses now (llama.cpp's own choice when nothing is set)."""
        found = self.app.find_quant(quant)
        if not found or found[1]["key"] != quant:
            raise ValueError("Pick a model first.")
        if self.running():
            raise ValueError("A speed test is already running.")
        ctx = str(ctx or "").strip()
        if ctx and (not ctx.isdigit() or not 2048 <= int(ctx) <= 4_000_000):
            raise ValueError("The context must be a whole number of at least 2048.")
        specs, build = self.flags()
        if kv and flagcheck.check(specs, "--cache-type-k", kv):
            raise ValueError(f"This llama-server does not know the chat memory type {kv}.")
        facts = self._facts(*found, specs, ctx, kv, quick)
        sid = self.table.new(quant, facts["ctx"], facts["kv"], "quick" if quick else "full", build, facts)
        self._launch(sid)
        return sid

    def resume(self, sid: int) -> int:
        s = self.table.session(int(sid))
        if not s:
            raise ValueError("That speed test is not in the list.")
        if self.running():
            raise ValueError("A speed test is already running.")
        if s["state"] == "done":
            raise ValueError("That speed test is finished.")
        if s["state"] == "old":
            raise ValueError("That speed test was made by the old rules, for speed alone. Start a new one.")
        if s["build"] != self.flags()[1]:
            raise ValueError("llama-server was changed since then, so the old measurements do not count. Start a new speed test.")
        self._launch(s["id"])
        return s["id"]

    def cancel(self) -> None:
        self._stop.set()

    def wait(self, timeout: float = 60) -> None:
        if self._thread:
            self._thread.join(timeout)

    def _facts(self, model: dict, quant: dict, specs: dict, ctx: str, kv: str, quick: bool) -> dict:
        """Everything a trial needs, frozen: a resumed test must not mix with settings changed in between."""
        key, info = quant["key"], model.get("info") or {}
        args = launch.plan(self.app, self.entries, model, quant)["args"]
        base, current = apply.split(specs, args)
        if kv:
            base = apply.without(base, "--cache-type-k", "--cache-type-v") + ["--cache-type-k", kv, "--cache-type-v", kv]
        if ctx:
            base = apply.without(base, "--ctx-size") + ["--ctx-size", ctx]
        if "--ctx-size" in base and base[base.index("--ctx-size") + 1] == "0":
            base = apply.without(base, "--ctx-size")
        known = [a for a in flagcheck.pairs(specs, base) if not flagcheck.check(specs, *a)]
        base = [x for flag, value in known for x in ([flag] if value is None else [flag, value])]
        saving = lean.on(self.app)
        extra = lean.flags(self.app, model, quant, specs, args)
        base += lean.flat({f: v for f, v in extra.items() if f != lean.CACHE})
        start = {lean.CACHE: None} if saving and (lean.CACHE in extra or lean.CACHE in args) else {}
        if lean.CACHE in extra:
            current = {lean.CACHE: None, **current}
        if saving and not start and info.get("moe"):       # he placed it by hand: the test begins from the usual start all the same
            start = {f: v for f, v in lean.flags(self.app, model, quant, specs, []).items() if f == lean.CACHE}
        said = dict(known)
        moe, helpers = bool(info.get("moe")), quant.get("helpers") or []
        return {"rules": RULES, "lean": saving, "start": start, "floor": int(Options(self.app.settings.load())("models.floor")), "floor_plan": int(Options(self.app.settings.load())("models.floor_plan")), "engines": self.engines(), "quant": key, "path": quant["path"], "moe": moe, "layers": int(info.get("block_count") or 0) or 1, "size_mib": round((quant.get("size_gb") or 0) * 1024),
                "vram_total": gpu.total_mib(), "logical": os.cpu_count() or 0, "base": base, "current": current, "quick": quick,
                "ctx": said.get("--ctx-size") or "", "kv": said.get("--cache-type-k") or "f16", "kv_asked": bool(kv),
                "max_ctx": int(info.get("context_length") or 0),
                "spec_choices": spec.choices(gguf.has_mtp(quant["path"]), helpers, moe, quick)}

    # --- the run ---
    def _launch(self, sid: int) -> None:
        with self._lock:
            if self.now["running"]:
                raise ValueError("A speed test is already running.")
            self._stop.clear()
            self.now = {"running": True, "sid": sid, "text": "starting", "since": time.time(), "error": ""}
        self.table.save(sid, state="running")
        self._thread = threading.Thread(target=self._go, args=(sid,), daemon=True)
        self._thread.start()

    def _go(self, sid: int) -> None:
        was = self.app.server.status()
        was = was.get("key") if was["state"] in ("ready", "starting") else None
        state, runner = "paused", None
        try:
            facts = self.table.session(sid)["facts"]
            self.app.server.stop()
            runner = trial.Runner(self.app.server.launcher, facts["path"], facts["base"], Path(self.app.base) / "logs" / "speed" / "trial.log",
                                  self._stop, facts["quick"], self.card)
            plan = planner.Plan(facts, lambda c, label, kind="run": self._trial(sid, runner, facts, c, label, kind),
                                lambda c, label: self._trial(sid, runner, facts, c, label, "probe"), self._say,
                                lambda c: self._refused(c, facts["base"]), facts["quick"])
            outcome = plan.go()
            if facts.get("ctx_by_auto") and facts["ctx_by_auto"] < 16000:
                outcome["notes"].append(f"No context size is set for this model, and auto chose only {facts['ctx_by_auto']}. Everything here is for that size; "
                                        "enter the context you want and test again.")
            outcome["advice"] = verdict.advice(facts, outcome)
            self.table.save(sid, report=outcome)
            state = "done"
        except trial.Cancelled:
            log.info("speed test %s cancelled", sid)
        except Exception as exc:
            log.exception("speed test")
            self.now["error"] = str(exc)
        finally:
            if runner:
                runner.close()
            self.table.save(sid, state=state)
            self._write(sid)
            self.now.update(running=False, text="")
            if was:
                try:
                    self.reload(was)
                except Exception:
                    log.exception("speed test: could not load the model again")

    def _say(self, text: str) -> None:
        self.now["text"] = text

    def _trial(self, sid: int, runner, facts: dict, config: dict, label: str, kind: str) -> dict:
        """A trial already in the table is not run again; that is all that resuming needs."""
        key = tag(config, kind)
        old = self.table.trial(sid, key)
        if old and old["state"] != "running":
            got = old["result"]
        elif old and old["tries"] >= MAX_TRIES:
            got = {"ok": False, "kind": "crash", "why": "the app or the PC stopped during this trial, more than once"}
            self.table.end(sid, key, "failed", got, 0)
        else:
            self._say(label)
            self.table.begin(sid, key, config, label)
            t0 = time.monotonic()
            try:
                got = runner.run(config, probe=kind == "probe")
                if got.get("kind") == "crash":          # once can be chance
                    got = runner.run(config, probe=kind == "probe")
            except trial.Cancelled:
                self.table.drop(sid, key)
                raise
            wrong = got.get("wrong") or {}
            got["quality_ok"] = not [p for p in wrong if p not in facts.get("base_wrong", {})] if kind != "probe" else True
            if got["ok"] and not got["quality_ok"]:
                got["why"] = "the answers got worse: " + "; ".join(f"{p}: {w}" for p, w in wrong.items())
            elif got["ok"] and got.get("overfull") and kind != "probe":
                got["why"] = f"only {got['free'] / 1024:.1f} GB of video memory stayed free, which is too little to be safe"
            self.table.end(sid, key, "done" if got["ok"] else "failed", got, time.monotonic() - t0)
        first = facts.get("start") or {}
        if config == first and kind == "run":
            self._lock_in(sid, runner, facts, got)
            if first and not got["ok"]:               # it does not load like that: also not in everyday use
                lean.give_up(self.app, facts["quant"])
        return got

    def _lock_in(self, sid: int, runner, facts: dict, got: dict) -> None:
        """What plain auto showed holds for every later trial: the context it chose, the prompt sizes, how long each part may take."""
        if got.get("ok"):
            runner.patience, runner.sizes = got["seconds"], got["sizes"]
            facts["base_wrong"] = got.get("wrong") or {}
        if "--ctx-size" not in runner.base and (got.get("ok") or not facts.get("start")):
            ctx = got["ctx"] if got.get("ok") and got.get("ctx") else min(facts["max_ctx"] or 32768, 32768)
            facts["ctx"], facts["ctx_by_auto"] = str(ctx), ctx
            runner.base = runner.base + ["--ctx-size", str(ctx)]
        self.table.save(sid, facts=facts)

    # --- results ---
    def view(self, sid: int) -> dict:
        s = self.table.session(int(sid))
        if not s:
            raise ValueError("That speed test is not in the list.")
        rows = []
        for t in self.table.trials(s["id"]):
            r = t["result"]
            rows.append({"label": t["label"], "kind": t["tag"].split(" ", 1)[0], "state": t["state"], "flags": trial.flat(t["config"]), "why": r.get("why", ""),
                         "write": r.get("write"), "read": r.get("read"), "turn": r.get("turn"), "pass_rate": r.get("pass_rate"),
                         "vram": r.get("vram", ""), "seconds": t["seconds"]})
        applied = self.table.before(s["quant"])
        return {"id": s["id"], "quant": s["quant"], "ctx": s["facts"].get("ctx") or s["report"].get("best_result", {}).get("ctx") or "", "kv": s["kv"], "mode": s["mode"],
                "state": s["state"], "created": s["created"], "trials": rows, "report": s["report"] or None, "applied": applied["session"] if applied else None}

    def use(self, sid: int) -> dict:
        s = self.table.session(int(sid))
        if not s or s["state"] != "done":
            raise ValueError("Only a finished speed test can be used.")
        if self.running():
            raise ValueError("Wait for the running speed test, or cancel it first.")
        if not s["report"].get("works"):
            raise ValueError("No setting worked in that test, so there is nothing to use.")
        mc, best = self.app.model_config, s["report"]["best"]
        engine = best.get(trial.ENGINE)
        if engine and not Path(engine).is_file():
            raise ValueError("The llama.cpp program that won is not there any more. Start a new speed test.")
        specs, build = self._flags_of(best), self.flags()[1]
        if build != s["build"]:
            bad = flagcheck.check_args(specs, trial.flat(best))
            if bad:
                raise ValueError("llama-server was changed since then: " + bad[0] + ". Start a new speed test.")
        self.table.remember(s["quant"], {**apply.snapshot(mc, s["quant"]), "own_engine": mc.get_value(versions.SCOPE, s["quant"]) or ""}, s["id"])
        versions.keep(self.app, s["quant"], engine or "")      # for this model only; the others keep theirs
        best = {k: v for k, v in best.items() if k != trial.ENGINE}
        ctx = s["facts"].get("ctx") or (s["report"]["best_result"].get("ctx") if best else None)     # with --fit off an unset context means the model's largest
        warn = apply.use(mc, self.entries, specs, s["quant"], best, ctx, s["facts"]["kv"] if s["facts"].get("kv_asked") else None)
        if engine:
            warn.append("This model now runs with the llama.cpp version that won the test. Other models keep theirs. Back to before switches it back.")
        return {"ok": True, "warnings": warn}

    def fresh(self, quant: str = "") -> dict:
        """The memory-saving start for one model, "" = for all of them. Back to before undoes it."""
        if self.running():
            raise ValueError("Wait for the running speed test, or cancel it first.")
        mc, warn = self.app.model_config, []
        data = mc._data()
        for key in [quant] if quant else dict.fromkeys(k for b in ("quants", "custom") for k in data.get(b) or {} if k != "_all"):
            self.table.remember(key, {**apply.snapshot(mc, key), "own_engine": mc.get_value(versions.SCOPE, key) or ""}, -1)
            warn += apply.fresh(mc, self.entries, self.flags()[0], key)
            lean.again(self.app, key)
        return {"ok": True, "warnings": list(dict.fromkeys(warn))}

    def back(self, quant: str) -> dict:
        kept = self.table.before(quant)
        if not kept:
            raise ValueError("Nothing to go back to: no speed test result is in use for this model.")
        before = dict(kept["before"])
        engine, own = before.pop("engine", None), before.pop("own_engine", None)
        used = ((self.table.session(kept["session"]) or {}).get("report") or {}).get("best") or {}
        if engine is not None and used.get(trial.ENGINE) and Path(used[trial.ENGINE]) == Path(self.app.server_path()):      # only what this test switched
            self.app.settings.update(server_path=engine)
        apply.restore(self.app.model_config, quant, before)
        if own is not None:
            try:
                versions.keep(self.app, quant, own)
            except ValueError:                        # that version was removed meanwhile
                versions.keep(self.app, quant, "")
        self.table.forget(quant)
        return {"ok": True}

    def _write(self, sid: int) -> None:
        try:
            from . import report
            out = Path(self.app.base) / "logs" / "speed" / f"speed_{sid}.md"
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(report.text(self.view(sid)), encoding="utf-8")
        except Exception:
            log.exception("speed test: could not write the report")
