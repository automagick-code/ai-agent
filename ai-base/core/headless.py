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
    roots = [os.environ.get(k, "") for k in ("LOCALAPPDATA", "PROGRAMFILES", "PROGRAMFILES(X86)")]
    for place in _PLACES:
        for root in roots:
            if root and (Path(root) / place).is_file():
                return str(Path(root) / place)
    return ""


def name() -> str:
    exe = find().lower()
    return "Brave" if "brave" in exe else "Edge" if "edge" in exe else "Chrome" if exe else ""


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
