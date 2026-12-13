"""Entry point: starts the local server, opens the app window, stops everything when it closes."""
from __future__ import annotations

import logging
import os
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

BASE = Path(__file__).resolve().parent
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

from core.app import App  # noqa: E402
from web.server import make_server  # noqa: E402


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


def main() -> None:
    (BASE / "logs").mkdir(exist_ok=True)
    logging.basicConfig(filename=BASE / "logs" / "app.log", level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    app = App(BASE)
    try:
        srv = make_server(app, port=8765)
    except OSError:
        srv = make_server(app)
    app.shutdown = lambda: srv.shutdown()
    url = f"http://127.0.0.1:{srv.server_address[1]}/"
    logging.info("serving %s (models: %s, server: %s)", url, app.models_dir(), app.server_path() or "not found")
    threading.Timer(0.4, open_window, [url]).start()

    def watch() -> None:
        while True:
            time.sleep(1)
            if app.presence.expired():
                logging.info("window closed; shutting down")
                srv.shutdown()
                return

    threading.Thread(target=watch, daemon=True).start()
    try:
        srv.serve_forever(poll_interval=0.5)
    finally:
        app.server.stop()
        srv.server_close()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        logging.exception("fatal error")
        raise
