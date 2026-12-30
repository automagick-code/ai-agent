"""One trial: start llama-server with the trial's settings, measure, watch the video memory, stop it again."""
from __future__ import annotations

import threading
import time
from pathlib import Path

from core import hardware, usage, vram
from core.server import ModelServer
from . import measure, verdict


class Cancelled(Exception):
    pass


ENGINE = "@engine"          # in a config: the llama-server program to use instead of the one in use. Not a flag.


def flat(config: dict) -> list[str]:
    out = []
    for flag, value in config.items():
        if flag == ENGINE:
            continue
        out += [flag] if value is None else [flag, str(value)]
    return out


class Runner:
    """base = arguments every trial shares (context, chat-memory type, vision file, chat template)."""

    def __init__(self, launcher, model_path: str, base: list[str], log_path, stop: threading.Event, quick: bool = False,
                 card=vram.read, load_minutes: float = 8) -> None:
        self._engine = ""
        self.server = ModelServer(lambda: ([self._engine], str(Path(self._engine).parent)) if self._engine else launcher(), log_path, ready_timeout=load_minutes * 60)
        self.path, self.base, self.stop, self.quick, self.card = model_path, list(base), stop, quick, card
        self.patience: dict | None = None            # seconds per part with plain auto
        self.sizes: dict | None = None
        self.idle: int | None = None                 # video memory other programs use

    def _used(self) -> int | None:
        cards = [c for c in self.card() if c["used"] is not None]
        return sum(c["used"] for c in cards) if cards else None

    def _check(self) -> None:
        if self.stop.is_set():
            raise Cancelled()

    def _load(self, config: dict) -> int:
        self._engine = config.get(ENGINE) or ""
        self.server.start(self.path, args=self.base + flat(config), label="speed trial")
        while True:
            self._check()
            s = self.server.status()
            if s["state"] == "ready":
                return s["port"]
            if s["state"] != "starting":
                raise measure.ServerGone(s.get("message") or "stopped")
            time.sleep(0.2)

    def _unload(self) -> None:
        """Stops the server and waits until its video memory is really free, or the next trial would seem not to fit."""
        self.server.stop()
        end = time.monotonic() + 20
        while self.idle is not None and time.monotonic() < end:
            used = self._used()
            if used is None or used <= self.idle + 300:
                return
            time.sleep(0.5)

    def run(self, config: dict, probe: bool = False) -> dict:
        """Never raises for a trial that fails; only Cancelled gets out."""
        self._check()
        if self.idle is None:
            self.idle = self._used()
        out: dict = {"ok": False}
        said, before = "", hardware._ram()
        with vram.Monitor(source=self.card) as watch:
            killer = threading.Thread(target=self._watch_cancel, args=(done := threading.Event(),), daemon=True)
            killer.start()
            try:
                port = self._load(config)
                client = measure.Client(port)
                out["ctx"] = usage.context_size(port) or 0
                if probe:                              # reading 1500 tokens makes the card reserve its work areas
                    client.read_speed(measure.filler(8), 600)
                    client.reply("Say hello.", 8, 600)
                else:
                    out.update(measure.everything(client, out["ctx"] or 4096, self.quick, self.patience, self.sizes))
                watch.look()
                if self.server.status()["state"] != "ready":
                    raise measure.ServerGone("stopped at the end")
                out["ok"], now = True, hardware._ram()
                if before and now:                    # what Windows can not give to other programs; a file that is only mapped does not count
                    out["ram"] = round(max(0.0, now[0] - before[0]), 1)
            except (measure.ServerGone, ValueError) as exc:
                said = str(exc)
            finally:
                done.set()
                log = self.server.tail_log(6000)
                self._unload()
        self._check()
        if not out["ok"]:
            out["kind"], out["why"] = verdict.why_failed(log, said)
        out["place"] = verdict.placement(log)
        if not out["ok"] and out["place"].get("layers") and not out["place"].get("gpu_mib"):
            out["why"] += "; it did not use the graphics card at all"
        out["all_on_gpu"] = out["place"].get("all_on_gpu", False)
        seen = watch.report()
        out["vram"] = seen["text"]
        cards = [c for c in seen["cards"] if c["free_at_peak"] is not None]
        if cards:
            tight = min(cards, key=lambda c: c["free_at_peak"])
            out.update(used=tight["peak"], total=tight["total"], free=tight["free_at_peak"], cards=seen["cards"],
                       overfull=tight["free_at_peak"] < verdict.OVERFULL_MIB)
        return out

    def _watch_cancel(self, done: threading.Event) -> None:
        """Cancel must work in the middle of a long answer: ending the server ends the request."""
        while not done.wait(0.2):
            if self.stop.is_set():
                self.server.stop()
                return

    def close(self) -> None:
        self.server.stop()
