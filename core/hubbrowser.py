"""One hidden browser for the Model hub: started when a page is first shown or read, ended when nobody needs it.

Its own profile in the app's folder (never the user's), every connection through webguard, no downloads, no permission questions, no
native windows. There is never more than one: a second start() hands back the first."""
from __future__ import annotations

import atexit
import os
import shutil
import subprocess
import threading
import time
from pathlib import Path

from . import devtools, headless, jobkill, webguard

NONE = "No Brave, Edge or Chrome was found on this PC, so the page can only be shown as text."
IDLE = 180            # seconds without a viewer after which the browser is ended


class HubBrowser:
    def __init__(self, base, exe: str | None = None, guard: webguard.Guard | None = None) -> None:
        self.base, self._exe, self.guard = Path(base), exe, guard
        self.profile = self.base / "cache" / "hub-browser"
        self.process: subprocess.Popen | None = None
        self.cdp: devtools.Browser | None = None
        self._lock = threading.RLock()
        self.touched = 0.0                           # last time somebody looked at it
        self.readers = 0                             # pages being read right now
        self.pages: set[str] = set()                 # the tabs we opened ourselves; every other one is a pop-up
        atexit.register(self.stop)

    def _reap(self, process) -> None:
        """Ends the browser when nobody has looked at it for a while."""
        while self.process is process and process.poll() is None:
            time.sleep(min(2.0, IDLE / 4))
            if not self.readers and time.monotonic() - self.touched > IDLE and self.process is process:
                self.stop()

    def exe(self) -> str:
        return self._exe if self._exe is not None else headless.find()

    def running(self) -> bool:
        return bool(self.cdp and self.cdp.alive and self.process and self.process.poll() is None)

    def args(self, exe: str) -> list[str]:
        return [exe, "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check", "--mute-audio", "--lang=en-US",
                f"--user-data-dir={self.profile}", "--remote-debugging-port=0", "--remote-debugging-address=127.0.0.1",
                f"--proxy-server=http://127.0.0.1:{self.guard.port}", "--proxy-bypass-list=<-loopback>", "--disable-quic",
                "--force-webrtc-ip-handling-policy=disable_non_proxied_udp", "--webrtc-ip-handling-policy=disable_non_proxied_udp",
                "--deny-permission-prompts", "--disable-extensions", "--disable-sync", "--disable-background-networking", "--disable-component-update",
                "--disable-domain-reliability", "--disable-breakpad", "--disable-notifications", "--password-store=basic", "--dns-prefetch-disable",
                "--window-size=1200,900", "about:blank"]

    def start(self) -> devtools.Browser:
        with self._lock:
            if self.running():
                return self.cdp
            try:
                return self._start()
            except ValueError:
                if not self.exe():
                    raise
                usual, self.profile = self.profile, self.profile.with_name(self.profile.name + "-2")     # the usual one may be locked
                try:
                    return self._start()
                except ValueError:
                    self.profile = usual
                    raise

    def _start(self) -> devtools.Browser:
        with self._lock:
            self.stop()
            exe = self.exe()
            if not exe:
                raise ValueError(NONE)
            self.guard = self.guard or webguard.Guard()
            self.profile.mkdir(parents=True, exist_ok=True)
            told = self.profile / "DevToolsActivePort"           # the browser writes its port here
            self._end_old(told)
            told.unlink(missing_ok=True)
            try:
                self.process = subprocess.Popen(self.args(exe), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            except OSError as exc:
                raise ValueError(f"could not start the browser: {exc}") from exc
            jobkill.attach(self.process)
            end, lines = time.monotonic() + 25, []
            while len(lines) < 2:
                if self.process.poll() is not None or time.monotonic() > end:
                    self.stop()
                    raise ValueError("The hidden browser did not start. If it says so again, restart the app.")
                time.sleep(0.05)
                try:
                    lines = told.read_text(encoding="utf-8").split("\n")
                except OSError:
                    lines = []
            try:
                self.cdp = cdp = devtools.Browser(f"ws://127.0.0.1:{int(lines[0])}{lines[1].strip()}")
                cdp.call("Browser.setDownloadBehavior", {"behavior": "deny", "eventsEnabled": True})
                cdp.on("Target.targetCreated", self._popup)
                cdp.call("Target.setDiscoverTargets", {"discover": True})
            except (OSError, ValueError) as exc:
                self.stop()
                raise ValueError(f"The hidden browser did not start: {exc}") from exc
            self.touched = time.monotonic()
            threading.Thread(target=self._reap, args=(self.process,), daemon=True).start()
            return cdp

    @staticmethod
    def _end_old(told: Path) -> None:
        """A browser left over from a run of the app that was cut off still holds the profile: it is asked to end."""
        try:
            port, path = told.read_text(encoding="utf-8").split("\n")[:2]
            old = devtools.Browser(f"ws://127.0.0.1:{int(port)}{path.strip()}")
        except (OSError, ValueError):
            return
        old.send("Browser.close")
        end = time.monotonic() + 5
        while old.alive and time.monotonic() < end:
            time.sleep(0.05)
        old.close()
        time.sleep(0.3)

    def _popup(self, params: dict, _session: str) -> None:
        info = params.get("targetInfo", {})
        if info.get("type") == "page" and info.get("openerId") and info["targetId"] not in self.pages:
            self.cdp.send("Target.closeTarget", {"targetId": info["targetId"]})

    def open(self) -> tuple[str, str]:
        """(target, session) of a new empty tab with the safety settings on."""
        cdp = self.start()
        with self._lock:
            target = cdp.call("Target.createTarget", {"url": "about:blank"})["targetId"]
            self.pages.add(target)
        session = cdp.call("Target.attachToTarget", {"targetId": target, "flatten": True})["sessionId"]
        cdp.on("Page.javascriptDialogOpening", lambda p, s: s == session and cdp.send(
            "Page.handleJavaScriptDialog", {"accept": p.get("type") == "beforeunload"}, s))
        for method, params in (("Page.enable", {}), ("Runtime.enable", {}), ("Page.setInterceptFileChooserDialog", {"enabled": True}),
                               ("WebAuthn.enable", {})):         # no file window and no Windows passkey window from a browser nobody sees
            try:
                cdp.call(method, params, session)
            except devtools.Gone:
                raise
            except ValueError:
                pass
        return target, session

    def close(self, target: str) -> None:
        self.pages.discard(target)
        if self.running():
            self.cdp.send("Target.closeTarget", {"targetId": target})

    def stop(self) -> None:
        with self._lock:
            process, cdp, self.process, self.cdp = self.process, self.cdp, None, None
            self.pages.clear()
            if cdp and cdp.alive:
                cdp.send("Browser.close")
            if process:
                try:
                    process.wait(timeout=4 if cdp else 0.1)
                except subprocess.TimeoutExpired:
                    if os.name == "nt":              # its helper processes too
                        subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
                    process.kill()
                    process.wait()
            if cdp:
                cdp.close()

    def forget(self) -> None:
        """Ends the browser and throws its profile away: cookies, logins, stored pages."""
        self.stop()
        shutil.rmtree(self.profile, ignore_errors=True)


def of(app) -> HubBrowser:
    """The app's one hidden browser."""
    got = getattr(app, "hub_browser", None)
    if got is None:
        got = app.hub_browser = HubBrowser(app.base)
    return got
