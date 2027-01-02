"""Opens a page in a hidden browser (Brave first, else Edge or Chrome) and hands back the finished page, JavaScript and all.

It uses its own profile in the app's folder, never the user's: their logins stay out of it. That profile keeps its own cookies,
so sites see a returning visitor. Slow (a few seconds), so it is the last resort."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

from . import jobkill

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36"
_PLACES = (r"BraveSoftware\Brave-Browser\Application\brave.exe", r"Microsoft\Edge\Application\msedge.exe", r"Google\Chrome\Application\chrome.exe")


def find() -> str:
    """The first browser found, or ""."""
    if os.name != "nt":
        return os.environ.get("LOCAL_AGENT_BROWSER", "")          # the app is for Windows; this is for trying it elsewhere
    return next(iter(places()), "")


def places() -> list[str]:
    """Every one of the three that is on this PC."""
    roots = [os.environ.get(k, "") for k in ("LOCALAPPDATA", "PROGRAMFILES", "PROGRAMFILES(X86)")]
    return [str(Path(root) / place) for place in _PLACES for root in roots if root and (Path(root) / place).is_file()]


def name() -> str:
    exe = find().lower()
    return "Brave" if "brave" in exe else "Edge" if "edge" in exe else "Chrome" if exe else ""


def seen(url: str, base: Path | None, seconds: int = 30, wait: float = 3) -> str:
    """The same in a window he can see (his wish 12-27): a browser of the app's own, beside his. It closes when the page was read."""
    import json
    import time
    import urllib.request
    from . import devtools
    exe = find()
    if not exe:
        raise ValueError("no Brave, Edge or Chrome found on this PC")
    profile = (Path(base) if base else Path.home()) / "cache" / "visible-browser"
    profile.mkdir(parents=True, exist_ok=True)
    port_file = profile / "DevToolsActivePort"
    port_file.unlink(missing_ok=True)
    extra = ["--headless=new", "--no-sandbox"] if os.environ.get("LOCAL_AGENT_BROWSER_HIDE") else []      # for trying it on a PC without a screen
    try:
        process = subprocess.Popen([exe, *extra, "--remote-debugging-port=0", "--no-first-run", "--no-default-browser-check", "--mute-audio", f"--user-data-dir={profile}", "--window-size=1000,800", url],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
    except OSError as exc:
        raise ValueError(f"could not start the browser: {exc}") from exc
    jobkill.attach(process)
    end, link = time.monotonic() + seconds, None
    try:
        while time.monotonic() < end and not port_file.is_file():
            time.sleep(.2)
        port = int(port_file.read_text().splitlines()[0])
        html, stands = "", 0.0
        while time.monotonic() < end:
            time.sleep(.5)
            if link is None:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/json", timeout=5) as r:
                    tab = next((t for t in json.loads(r.read()) if t.get("type") == "page" and str(t.get("url", "")).startswith("http")), None)
                if not tab:
                    continue
                link = devtools.Browser(tab["webSocketDebuggerUrl"])
            now = str(link.call("Runtime.evaluate", {"expression": "document.readyState === 'loading' ? '' : document.documentElement.outerHTML", "returnByValue": True}).get("result", {}).get("value") or "")
            if len(now) > 500 and len(now) == len(html):
                stands += .5
                if stands >= wait:
                    return now
            else:
                html, stands = now, 0.0
        if len(html) > 500:
            return html
        raise ValueError("the browser window brought back an empty page")
    except (OSError, IndexError) as exc:
        raise ValueError(f"the browser window did not answer: {exc}") from exc
    finally:
        if link:
            try:
                link.call("Browser.close", timeout=3)
            except ValueError:
                pass
            link.close()
        try:
            process.wait(5)
        except subprocess.TimeoutExpired:
            process.kill()


def page(url: str, base: Path | None, seconds: int = 40) -> str:
    """The page's HTML after its scripts ran. Raises ValueError when there is no browser or it fails."""
    exe = find()
    if not exe:
        raise ValueError("no Brave, Edge or Chrome found on this PC")
    profile = (Path(base) if base else Path.home()) / "cache" / "hidden-browser"
    profile.mkdir(parents=True, exist_ok=True)
    args = [exe, "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check", "--mute-audio",
            f"--user-data-dir={profile}", f"--user-agent={UA}", "--lang=en-US", "--virtual-time-budget=8000", "--dump-dom", url]
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    logs = (Path(base) if base else Path.home()) / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    try:
        with open(logs / "hidden-browser.log", "ab") as said:          # what the browser says about itself, to find out why it hangs
            said.write(f"\n--- {url}\n".encode())
            process = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=said, stdin=subprocess.DEVNULL, creationflags=flags)
    except OSError as exc:
        raise ValueError(f"could not start the browser: {exc}") from exc
    jobkill.attach(process)
    try:
        out, _err = process.communicate(timeout=seconds)
    except subprocess.TimeoutExpired as exc:
        if os.name == "nt":                      # the browser's helper processes too, not only the main one
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True, creationflags=flags)
        process.kill()
        out, _err = process.communicate()
        if len(out) > 500:                       # the page was there; something on it kept the browser busy
            return out.decode("utf-8", "replace")
        raise ValueError(f"the hidden browser took longer than {seconds} seconds") from exc
    html = out.decode("utf-8", "replace")
    if process.returncode and len(html) < 200:
        raise ValueError(f"the hidden browser stopped with code {process.returncode}")
    if len(html) < 200:
        raise ValueError("the hidden browser brought back an empty page")
    return html
