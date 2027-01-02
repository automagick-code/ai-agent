"""Entry point: starts the local server, opens the app window, stops everything when it closes."""
from __future__ import annotations

import logging
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

BASE = Path(__file__).resolve().parent
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

from core.app import SETTINGS_DEFAULTS, App  # noqa: E402
from core.store import JsonStore  # noqa: E402
from core import autostart, home, know, lessons, llama_same, mcp, natural_names, new_here, notes, options_fixed, projects, reach, restore_start, say, self_update, shared_model, site_update, stay_awake, tab_keeper, timers, tray, typist, ways, which_copy  # noqa: E402
from web.server import make_server  # noqa: E402
from web import api_backup, api_updates  # noqa: E402


def find_browser() -> str | None:
    pf = os.environ.get("ProgramFiles", r"C:\Program Files")
    pf86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
    local = os.environ.get("LOCALAPPDATA", "")
    candidates = [Path(pf86) / "Microsoft/Edge/Application/msedge.exe", Path(pf) / "Microsoft/Edge/Application/msedge.exe",
                  Path(pf) / "Google/Chrome/Application/chrome.exe", Path(pf86) / "Google/Chrome/Application/chrome.exe",
                  Path(local) / "Google/Chrome/Application/chrome.exe"]
    candidates += [Path(p) for p in (shutil.which("msedge"), shutil.which("chrome")) if p]
    return next((str(c) for c in candidates if c.is_file()), None)


def open_window(url: str) -> None:
    browser = find_browser()
    if browser is None:
        webbrowser.open(url, new=1)
        return
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    subprocess.Popen([browser, f"--app={url}", "--window-size=1280,860"], creationflags=flags,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


USUAL_PORT = which_copy.port(BASE)


def old_port() -> int | None:
    """After a restart: the port the open window is using (passed as --port=N)."""
    for a in sys.argv:
        if a.startswith("--port="):
            return int(a.split("=", 1)[1])
    return None


def already_running(port: int) -> bool:
    """Is our app already answering on this port? Then just show its window, don't start a second copy."""
    import urllib.request
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/settings", timeout=2) as r:
            return r.status == 200
    except Exception:
        return False


def listens(port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", port)) == 0


def serve(app, again: bool):
    """After a restart, wait for the old port so the open window can simply reload."""
    port = old_port() or USUAL_PORT
    for _ in range(120 if again else 1):     # up to 30 s while the old copy lets go
        try:
            return make_server(app, port=port), True
        except OSError:
            time.sleep(0.25 if again else 0)
    return make_server(app), False


def main() -> None:
    (BASE / "logs").mkdir(exist_ok=True)
    logging.basicConfig(filename=BASE / "logs" / "app.log", level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    again = "--restart" in sys.argv
    if not again and already_running(USUAL_PORT):
        logging.info("already running: showing its window")
        open_window(f"http://127.0.0.1:{USUAL_PORT}/" + ("workshop" if which_copy.workshop(BASE) else ""))
        return
    if restore_start.waits(BASE):         # a backup is put back before anything of his is opened
        if again:
            time.sleep(1.5)               # the old one has let go of the port; its last files too
        if again and listens(old_port() or USUAL_PORT):
            logging.warning("the old one still runs: the backup waits for the next start")
        else:
            logging.info("backup: %s", restore_start.at_start(BASE))
    if new_here.settle(BASE, JsonStore(BASE / "config" / "settings.json", SETTINGS_DEFAULTS)):
        logging.info("a new installation: chats and projects stand in its own folder")
    settled = home.settle(BASE)           # once: his chats leave the agent's folder, before anything opens them
    if settled:
        logging.info("his things: %s", settled)
    self_update.sweep(BASE)
    llama_same.begin()                    # the workshop: the llama.cpp and the model settings of his own copy
    app = App(BASE)
    if old := natural_names.convert(app.base, app.settings):
        logging.info("%s files: the third way is called natural now, in there too", old)
    if left := ways.move(app.base):
        logging.info("the page Ways is gone; this found no new place: %s", " | ".join(left))
    if gone := options_fixed.clean(app):
        logging.info("settings that are gone or changed: %s", ", ".join(gone))
    threading.Thread(target=lambda: (lessons.adopt(BASE, projects.listing()), know.adopt(BASE, projects.listing())), daemon=True).start()      # old lessons about the files of one project go to it
    if helpless := lessons.tidy(BASE):
        logging.info("%s lessons that did not help are gone", helpless)
    notes.move_old(BASE)                  # once: what the old memory system still held
    srv, usual = serve(app, again)
    app.shutdown = lambda: srv.shutdown()
    restore_start.confirm(BASE)           # it came up with what was put back
    url = f"http://127.0.0.1:{srv.server_address[1]}/" + ("workshop" if which_copy.workshop(BASE) else "")      # the browser groups windows by address without the port: with a path of its own the workshop gets a button of its own in the taskbar (12-27)
    logging.info("serving %s (models: %s, server: %s)", url, app.models_dir(), app.server_path() or "not found")
    if not (again and usual) and "--quiet" not in sys.argv:             # after a restart the old window reloads itself
        threading.Timer(0.4, open_window, [url]).start()
    shared_model.start(app)
    tray.start(app, lambda: open_window(url))
    typist.follow(app)
    threading.Thread(target=autostart.icon, args=[BASE], daemon=True).start()
    threading.Thread(target=api_updates.loop, args=[app], daemon=True).start()
    threading.Thread(target=api_backup.loop, args=[app], daemon=True).start()
    threading.Thread(target=site_update.loop, args=[app], daemon=True).start()
    from web import api_control, api_phone, api_timers, api_waits, bench_inbox, idle_tests
    from core.video import jobs as video_jobs
    threading.Thread(target=idle_tests.loop, args=[app], daemon=True).start()
    api_timers.start(app)
    api_waits.start(app)
    tab_keeper.start(app)
    stay_awake.start(app)
    api_phone.start(app)
    threading.Thread(target=bench_inbox.loop, args=[app], daemon=True).start()
    if again or "--quiet" in sys.argv:    # 12-19 22:21: after a restart from the bench inbox no window came back and the app quit
        app.presence.first_wait = float("inf")   # mid-bench; a window that does come back and is closed still ends the app

    def watch() -> None:
        last = time.monotonic()
        while True:
            time.sleep(1)
            gap, last = time.monotonic() - last, time.monotonic()
            if gap > 30:                  # the PC was asleep: give the window time to check in
                logging.info("woke after %.0f seconds", gap)
                app.presence.ping()
            gone = app.presence.expired() and not tray.on() and not bench_inbox.busy(app) and not video_jobs.busy() and not getattr(app, "ringing", False) and not reach.busy()
            if timers.waiting(app.base) or reach.on():  # something is to come, or he may write from his phone: without a window only the model goes
                if gone and not getattr(app, "resting", False):
                    api_control.rest(app)
                elif not app.presence.expired() and getattr(app, "resting", False):
                    api_control.wake(app)
                continue
            if gone:                      # never in the middle of a bench / probe or with requests waiting
                how = "window said goodbye" if app.presence.closed_at else "nothing heard from the window"
                logging.info("shutting down: %s", how)
                srv.shutdown()
                return

    threading.Thread(target=watch, daemon=True).start()
    try:
        srv.serve_forever(poll_interval=0.5)
    finally:
        port = srv.server_address[1]
        tray.leave()
        say.stop()
        srv.server_close()                # free the port, so a restarted copy can take it
        mcp.stop_all()
        if getattr(app, "hub_browser", None):
            app.hub_browser.stop()
        app.server.stop()                 # unload the model before a new copy loads one
        if app.restart:
            logging.info("restarting on port %s", port)
            subprocess.Popen([sys.executable, str(BASE / "start.py"), "--restart", f"--port={port}"], cwd=BASE)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        logging.exception("fatal error")
        if restore_start.failed(BASE):    # it does not start with what was put back: once more, with everything as before
            subprocess.Popen([sys.executable, str(BASE / "start.py"), "--restart", *[a for a in sys.argv[1:] if a.startswith("--port=")]], cwd=BASE)
            sys.exit(0)                   # start.py must not wait for this one
        raise
