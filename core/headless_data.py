"""THE HIDDEN BROWSER, LISTENING (his word 12-31 20:28: "make the default web fetch use the cdp layer"): the finished page AND the data it fetched while it loaded. The app's own browser without a window, with a profile of its own: none of his logins, and his Brave is not touched.
For the tool web_fetch (agent_web.py). The same kind of data in HIS browser: extension/behind.js. Both are cleaned of keys by behind.py."""
from __future__ import annotations

import base64
import json
import os
import subprocess
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path

from . import devtools, headless, jobkill, webguard

MOST, ONE, KEPT = 3_000_000, 1_500_000, 60
# the page with what stands in shadow roots, which outerHTML leaves out; and is it still loading?
HTML = """(() => { const add = (r) => [...r.querySelectorAll('*')].filter((e) => e.shadowRoot).map((e) => '<div>' + e.shadowRoot.innerHTML + add(e.shadowRoot) + '</div>').join(''); return document.documentElement.outerHTML + add(document); })()"""
SIZE = """[document.readyState, document.body ? document.body.innerText.length : 0, [...document.querySelectorAll('[aria-busy=true],[role=progressbar],[class*=skeleton i],[class*=spinner i],[class~=loading i]')].slice(0, 40).some((e) => e.getBoundingClientRect().width > 8 && e.getBoundingClientRect().top < innerHeight)]"""
INSIDE = """[...document.querySelectorAll('script[type="application/json"],script[type="application/ld+json"]')].map((s) => [s.id || (s.type.includes('ld') ? 'about the page' : 'data'), s.textContent.trim()]).filter(([, t]) => t.length > 40 && t.length < 1500000).slice(0, 20)"""
OPEN = False                                          # only for the tests: also pages on this PC
_one = threading.Lock()                               # one at a time: they share a profile


def page(url: str, base: Path | None, seconds: float = 30) -> tuple[str, dict]:
    """(the HTML after its scripts ran, {rows, inside} for behind.rows). Raises ValueError when there is no browser or it fails."""
    exe = headless.find()
    if not exe:
        raise ValueError("no Brave, Edge or Chrome found on this PC")
    with _one:
        return _page(exe, url, base, seconds)


def _page(exe: str, url: str, base: Path | None, seconds: float) -> tuple[str, dict]:
    profile = (Path(base) if base else Path.home()) / "cache" / "hidden-browser"
    profile.mkdir(parents=True, exist_ok=True)
    port_file = profile / "DevToolsActivePort"
    port_file.unlink(missing_ok=True)
    extra = ["--no-sandbox"] if os.environ.get("LOCAL_AGENT_BROWSER_HIDE") else []      # for trying it on a test machine
    args = [exe, "--headless=new", *extra, "--disable-gpu", "--no-first-run", "--no-default-browser-check", "--mute-audio", "--remote-debugging-port=0", f"--user-data-dir={profile}", f"--user-agent={headless.UA}", "--lang=en-US", "--window-size=1280,1600", "about:blank"]
    try:
        process = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except OSError as exc:
        raise ValueError(f"could not start the browser: {exc}") from exc
    jobkill.attach(process)
    end, link = time.monotonic() + seconds, None
    try:
        while not port_file.is_file() or not port_file.read_text().strip():
            if time.monotonic() > end or process.poll() is not None:
                raise ValueError("the hidden browser did not start")
            time.sleep(.05)
        link = devtools.Browser(_tab(int(port_file.read_text().splitlines()[0]), end))
        return _listen(link, url, end)
    except (OSError, IndexError, KeyError) as exc:
        raise ValueError(f"the hidden browser did not answer: {exc}") from exc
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
            if os.name == "nt":                       # its helper processes too
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            process.kill()


def _tab(port: int, end: float) -> str:
    while time.monotonic() < end:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/json", timeout=5) as r:
            if tab := next((t for t in json.loads(r.read()) if t.get("type") == "page"), None):
                return tab["webSocketDebuggerUrl"]
        time.sleep(.05)
    raise ValueError("the hidden browser has no page")


def _listen(link, url: str, end: float) -> tuple[str, dict]:
    rows, total = {}, [0]

    def came(p, _s):
        if p.get("type") in ("XHR", "Fetch") and any(x in str(p["response"].get("mimeType")).lower() for x in ("json", "graphql")) and len(rows) < KEPT:
            rows[p["requestId"]] = {"url": p["response"]["url"], "text": ""}

    def done(p, _s):
        row = rows.get(p.get("requestId"))
        if row is None or total[0] >= MOST:
            return
        got = link.call("Network.getResponseBody", {"requestId": p["requestId"]}, timeout=8)
        text = base64.b64decode(got["body"]).decode("utf-8", "replace") if got.get("base64Encoded") else str(got.get("body") or "")
        row["cut"], row["text"] = len(text) > ONE, text[:ONE]
        total[0] += len(row["text"])
    link.on("Network.responseReceived", came)
    link.on("Network.loadingFinished", done)
    link.on("Page.javascriptDialogOpening", lambda p, _s: link.send("Page.handleJavaScriptDialog", {"accept": p.get("type") in ("alert", "beforeunload")}))
    link.call("Network.enable")
    link.call("Page.enable")
    value = lambda what: link.call("Runtime.evaluate", {"expression": what, "returnByValue": True}).get("result", {}).get("value")      # noqa: E731
    if said := link.call("Page.navigate", {"url": url}, timeout=max(5, end - time.monotonic())).get("errorText"):
        raise ValueError(f"the page could not be opened ({said})")
    began, before, still = time.monotonic(), None, 0
    while time.monotonic() < end:
        time.sleep(.3)
        now = value(SIZE)
        late = bool(now and (now[2] or now[1] < 200)) and time.monotonic() - began < (7 if now[2] else 3)      # a sign that it loads, or hardly any words yet
        still = still + 1 if now and now[0] == "complete" and now == before and not late else 0
        before = now
        if still >= 2:                                # the same for more than half a second
            break
    at = urllib.parse.urlsplit(str(value("location.href") or ""))
    if at.scheme in ("http", "https") and not OPEN:   # a page that sent the browser on to something on this PC or in his network
        webguard.look_up(at.hostname or "", at.port or (443 if at.scheme == "https" else 80))
    html = str(value(HTML) or "")
    if len(html) < 200:
        raise ValueError("the hidden browser brought back an empty page")
    return html, {"rows": [r for r in rows.values() if r["text"]], "inside": value(INSIDE) or []}
