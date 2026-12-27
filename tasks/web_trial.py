"""Asks every web search source once and prints which ones work from this PC.  Run from the app's folder:  python3152\\python.exe tasks\\web_trial.py
It spaces the questions out like the app does, so it takes about a minute. The raw result pages are saved in logs/web_trial/ to look at."""
from __future__ import annotations

import sys
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))
from core import agent_web, headless, search_sources as src  # noqa: E402

QUERY = sys.argv[1] if len(sys.argv) > 1 else "bge-small-en-v1.5 gguf size"


OUT = BASE / "logs" / "web_trial"


def keep(name: str, text: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / (name.replace(" ", "_") + ".html")).write_text(text, encoding="utf-8")


def saving(name: str, fetch):
    """The same reader, but the page is kept first."""
    def read(url):
        try:
            text = fetch(url)
        except ValueError as exc:
            keep(name, str(exc))
            raise
        keep(name, text)
        return text
    return read


def main() -> None:
    agent_web.setup(BASE)
    real_browse, real_page = agent_web.browse, headless.page
    tries = [("Exa", src.exa), ("Parallel", src.parallel), ("Keenable", src.keenable), ("Tavily", src.tavily), ("Firecrawl", src.firecrawl)]
    for name in src.ENGINES:
        def look(query, key="", _n=name):
            agent_web.browse = saving(_n, real_browse)
            try:
                return src.engine(_n)(query, key)
            finally:
                agent_web.browse = real_browse
        tries.append((name, look))
    if headless.find():
        started = time.monotonic()
        try:
            text = real_page("https://example.com", BASE)
            print(f"Hidden {headless.name()} on example.com: WORKS ({len(text)} characters, {time.monotonic() - started:.1f} s)")
        except ValueError as exc:
            print(f"Hidden {headless.name()} on example.com: FAILED: {exc}")

        def hidden(query, key=""):
            headless.page = lambda url, base, seconds=40: saving("hidden_browser", lambda u: real_page(u, base, seconds))(url)
            try:
                return src.hidden_browser(BASE)(query, key)
            finally:
                headless.page = real_page
        tries.append((f"Brave Search in a hidden {headless.name()}", hidden))
    else:
        print("(no Brave, Edge or Chrome found for the hidden browser)")
    print(f"Searching for: {QUERY}\n")
    for name, look in tries:
        started = time.monotonic()
        try:
            items = look(QUERY, "")
            said = f"WORKS, {len(items)} results" + (f": {items[0]['url']}" if items else "")
        except src.Blocked as exc:
            said = f"BLOCKED: {str(exc)[:120]}"
        except Exception as exc:          # a trial: show every kind of failure
            said = f"FAILED: {str(exc)[:160]}"
        print(f"{name:32} {said}  ({time.monotonic() - started:.1f} s)")
        time.sleep(3)


if __name__ == "__main__":
    main()
