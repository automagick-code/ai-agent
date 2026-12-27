"""Starts Symphony. Is a new version of it waiting, it is put in place first; does that one not start, the old one comes back (core/self_update.py).
start.py [--restart --port=N]: after a restart it waits until the old one is gone, and the open window loads itself anew."""
from __future__ import annotations

import logging
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
HIDDEN = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def answers(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=2) as r:
            return r.status == 200
    except OSError:
        return False


def run(args: list[str]) -> subprocess.Popen:
    return subprocess.Popen([sys.executable, str(BASE / "main.py"), *args], cwd=BASE, creationflags=HIDDEN)


def stay(app, args: list[str], every: float = 20, tries: int = 2000) -> None:
    """The workshop only: a mistake in the newest code ends it at once, and nobody is there to start it again (12-27 01:19). It waits for the next change of the code and tries again."""
    stamp = lambda: max(p.stat().st_mtime for d in ("core", "web") for p in [BASE / "main.py", *(BASE / d).rglob("*.py")])      # noqa: E731
    for _ in range(tries):
        before = stamp()
        try:
            if app.wait(every) == 0:
                return
        except subprocess.TimeoutExpired:
            return                                    # it runs
        logging.error("the workshop ended at once (code %s); waiting for a change of the code", app.returncode)
        while stamp() == before:
            time.sleep(every)
        time.sleep(every / 2)                         # the other files of the change come too
        app = run(args)


def main(args: list[str]) -> None:
    from core import self_update, which_copy
    port, new = which_copy.port(BASE), ""
    waits = self_update.store(BASE).load()["ready"]
    began = time.monotonic()
    if waits and "--restart" in args:
        end = time.monotonic() + 40
        while answers(port) and time.monotonic() < end:
            time.sleep(.3)
        time.sleep(1)
    if waits and not answers(port):
        logging.info("the old one was gone after %.1f s", time.monotonic() - began)
        try:
            new = self_update.at_start(BASE)
        except Exception as exc:
            logging.exception("the new version was not put in place")
            self_update.store(BASE).update(ready=None, said=f"The new version could not be put in place: {exc}")
    app = run(args)
    if not new:
        if "--restart" in args and which_copy.workshop(BASE):
            stay(app, args)
        return
    end, why = time.monotonic() + 60, "it gave no answer for a minute"
    while time.monotonic() < end:
        if app.poll() is not None:
            why = f"it ended at once (code {app.returncode})"
            break
        if answers(port):
            logging.info("version %s runs, %.1f s in all", new, time.monotonic() - began)
            return
        time.sleep(.5)
    if app.poll() is None:
        app.kill()
        app.wait(10)
    logging.error("version %s did not start: %s", new, why)
    self_update.undo(BASE, new, why)
    run(args)


if __name__ == "__main__":
    (BASE / "logs").mkdir(exist_ok=True)
    logging.basicConfig(filename=BASE / "logs" / "start.log", level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        main(sys.argv[1:])
    except Exception:
        logging.exception("start")
        run(sys.argv[1:])
