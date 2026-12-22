"""Reads a page the way it looks when finished (its scripts have run, folded parts are open): text, tables, commands, the links worth
following and the pictures that may hold settings or numbers, cropped sharp to files. Uses a tab of its own in the hidden browser."""
from __future__ import annotations

import base64
import hashlib
import re
import shutil
import time
import urllib.parse
from pathlib import Path

from . import pageread_js, webguard

WIDTH, HEIGHT = 1180, 900
MOST = 8                      # pictures kept per page
TELLING = re.compile(r"mtp|specul|draft|setting|param|config|sampl|temperature|top.?[pk]\b|context|vram|\bgpu|memory|offload|\bmoe\b|quant|tok(?:en)?s?/s|"
                     r"speed|throughput|recommend|table|n.?max|kv", re.I)
DULL = re.compile(r"mmlu|swe.?bench|aime|leaderboard|architecture|humanity|elo\b|win.?rate|cover|hero|screenshot of", re.I)


def family(repo: str) -> str:
    """unsloth/Qwen3.5-35B-A3B-GGUF -> qwen35: the name before the size, letters and digits only."""
    name = repo.split("/")[-1]
    name = re.split(r"[-_](?:\d+(?:\.\d+)?[bB]\b|E\d+B|GGUF|A\d+B)", name, maxsplit=1)[0]
    return re.sub(r"[^a-z0-9]", "", name.lower())


def guides(links: list[dict], repo: str, page: str) -> list[str]:
    """Documentation pages about this very model, the best one first (at most 2)."""
    want, found = family(repo), {}
    word = re.match(r"[a-z]+", want)
    for link in links:
        url = link["url"].rstrip("/")
        parts = urllib.parse.urlsplit(url)
        host = (parts.hostname or "").lower()
        if url == page.rstrip("/") or not (host.endswith("unsloth.ai") or host.startswith("docs.") or "/docs/" in parts.path):
            continue
        near = re.sub(r"[^a-z0-9]", "", (parts.path + " " + link["text"]).lower())
        score = 3 if want and want in near else 1 if word and len(word[0]) > 3 and word[0] in near else 0
        if score:
            score += 1 if re.search(r"run|guide|how|mtp|specul", parts.path + link["text"], re.I) else 0
            found[url] = max(found.get(url, 0), score)
    best = max(found.values(), default=0)
    return [u for u in sorted(found, key=lambda u: -found[u]) if found[u] >= min(3, best)][:2]


def worth(p: dict) -> int:
    said = " ".join((p["alt"], p["heading"], p["lead"], p["src"].rsplit("/", 1)[-1]))
    return 2 * len(set(m.lower() for m in TELLING.findall(said))) - 2 * len(DULL.findall(said))


def folder(base, url: str) -> Path:
    return Path(base) / "cache" / "page-pictures" / hashlib.sha1(url.encode()).hexdigest()[:12]


def _wait(cdp, session: str, seconds: float) -> None:
    end, last, since = time.monotonic() + seconds, None, time.monotonic()
    while time.monotonic() < end:
        now = cdp.call("Runtime.evaluate", {"expression": pageread_js.SETTLED, "returnByValue": True}, session).get("result", {}).get("value")
        if now != last or now in (-1, 0, None):
            last, since = now, time.monotonic()
        elif time.monotonic() - since > 0.8:
            return
        time.sleep(0.15)


def _crop(cdp, session: str, p: dict, path: Path) -> bool:
    """One picture as large as it really is, up to 1800 pixels wide, so small print stays readable."""
    wide = max(min(p["natural"] or p["w"] * 2, 1800), min(p["w"] * 2, 1400))
    scale = max(1.0, min(wide / p["w"], 2400 / p["h"]))
    try:
        got = cdp.call("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": True,
                                                  "clip": {"x": max(0, p["x"]), "y": max(0, p["y"]), "width": p["w"], "height": min(p["h"], 3000), "scale": scale}}, session, 30)
    except ValueError:
        return False
    path.write_bytes(base64.b64decode(got["data"]))
    return True


def read(browser, url: str, repo: str = "", pictures: bool = True, seconds: float = 20) -> dict:
    """{url, title, text, base (the model it was made from), pictures: [{file, name, alt, heading, lead, worth}], guides: [urls]}. ValueError when the page cannot be read."""
    url = webguard.clean_url(url)
    browser.readers += 1
    target = ""
    try:
        target, session = browser.open()
        cdp = browser.cdp
        cdp.call("Emulation.setDeviceMetricsOverride", {"width": WIDTH, "height": HEIGHT, "deviceScaleFactor": 1, "mobile": False}, session)
        failed = cdp.call("Page.navigate", {"url": url}, session, 40).get("errorText")
        if failed:
            why = browser.guard.blocked.get(urllib.parse.urlsplit(url).hostname or "", "")
            raise ValueError(why or f"The page could not be opened ({failed}).")
        _wait(cdp, session, seconds)
        cdp.call("Runtime.evaluate", {"expression": pageread_js.UNFOLD, "awaitPromise": True}, session, 30)
        _wait(cdp, session, 4)
        got = cdp.call("Runtime.evaluate", {"expression": pageread_js.COLLECT, "returnByValue": True}, session, 30).get("result", {}).get("value")
        if not got or len(got["text"]) < 40:
            raise ValueError("The page has no text that can be read.")
        seen, kept = set(), []
        for i, p in enumerate(got["pictures"]):
            p["number"], p["worth"] = i + 1, worth(p)
            if pictures and p["worth"] >= 0 and (p["src"] or i) not in seen:
                seen.add(p["src"] or i)
                kept.append(p)
        kept = sorted(sorted(kept, key=lambda p: -p["worth"])[:MOST], key=lambda p: p["number"])
        where = folder(browser.base, url)
        shutil.rmtree(where, ignore_errors=True)
        out = []
        if kept:
            where.mkdir(parents=True, exist_ok=True)
        for p in kept:
            path = where / f"{p['number']}.png"
            if _crop(cdp, session, p, path):
                out.append({"file": str(path), "name": f"{where.name}/{path.name}", "page": got["url"], **{k: p[k] for k in ("number", "alt", "heading", "lead", "worth")}})
        return {"url": got["url"], "title": got["title"], "text": got["text"], "base": got.get("base", ""), "pictures": out, "guides": guides(got["links"], repo, got["url"]) if repo else []}
    finally:
        browser.readers -= 1
        browser.touched = time.monotonic()
        if target:
            browser.close(target)
