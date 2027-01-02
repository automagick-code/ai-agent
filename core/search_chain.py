"""Web search from many sources, one at a time and spaced out, the way a person searches.

- Your own keys first (Tools page), then the free services taking turns, then the result pages of search engines (Brave Search first),
  before them his own browser (opened when it is closed, core/wake.py), then a hidden one of the app's own.
- A source that fails rests, longer each time it fails again (10 minutes, 20, 40 ... up to 6 hours), so the app goes straight to
  the ones that work instead of walking the same list. Remembered in config/web_search.json, also after a restart.
- The same search within a day is answered from config/web_cache.json and sends nothing.
- The model is told it waited, so it does not think a slow search failed."""
from __future__ import annotations

import json
import random
import threading
import time
from pathlib import Path

from . import agent_web, bridge, flows, search_sources as src, site_check

FREE = ("Exa", "Parallel", "Keenable", "Tavily", "Firecrawl")
PAGES = ("Bing", "DuckDuckGo", "Mojeek", "Brave Search")      # plain result pages; Brave Search itself comes first, in the hidden Brave
BROWSER = "Browser search"                           # Brave Search in a browser of the app's own, hidden or in a window; before 12-27 "Brave Search in a hidden Brave"
HIS = "Your browser"                                  # Brave Search in the browser he uses every day
HANDED = 600                                          # a place that is only a flow is not handed out again for so long: the model is at it
REST_BLOCKED, REST_BROKEN, REST_MOST = 600, 120, 6 * 3600
WAIT_MOST = 25                         # longer than this for one source: try the next one instead
DAY = 86400
_lock = threading.Lock()
_turn = random.randrange(len(FREE))    # which free service starts; moves on with every search
_memory: dict = {"rest": {}, "last": {}, "cache": {}, "pace": {}}


def _file(name: str) -> Path | None:
    return agent_web.home / "config" / name if agent_web.home else None


def _load() -> dict:
    state = {"rest": {}, "last": {}, "cache": {}, "pace": {}}
    for key, name in (("rest", "web_search.json"), ("cache", "web_cache.json"), ("pace", "web_pace.json")):
        path = _file(name)
        if path is None:
            state[key] = _memory[key]
            continue
        try:
            state[key] = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
    state["last"] = _memory["last"]
    return state


def _save(state: dict) -> None:
    now = time.time()
    state["cache"] = dict(sorted(((q, v) for q, v in state["cache"].items() if now - v["at"] < DAY), key=lambda x: x[1]["at"])[-300:])
    _memory.update(state)
    for key, name in (("rest", "web_search.json"), ("cache", "web_cache.json"), ("pace", "web_pace.json")):
        path = _file(name)
        if path is not None:
            try:
                path.write_text(json.dumps(state[key], indent=1), encoding="utf-8")
            except OSError:
                pass


def _sources(opt, access=None) -> list[tuple[str, object, str, float]]:
    """(name, search, key, seconds between two searches there) in the order they are tried."""
    global _turn
    get = opt or (lambda key: None)
    gap = float(get("web.gap") or 8)
    out = []
    if str(get("web.tavily") or "").strip():
        out.append(("Tavily (your key)", src.tavily, str(get("web.tavily")).strip(), 1))
    if str(get("web.brave") or "").strip():
        out.append(("Brave Search (your key)", src.brave_api, str(get("web.brave")).strip(), 1.2))
    free = {"Exa": src.exa, "Parallel": src.parallel, "Keenable": src.keenable, "Tavily": src.tavily, "Firecrawl": src.firecrawl}
    _turn = (_turn + 1) % len(FREE)
    out += [(n, free[n], "", 3) for n in FREE[_turn:] + FREE[:_turn]]
    if get("browser.on") is True and get("tool.browser") != "off" and bridge.state(agent_web.home or ".") != "new":      # his own one first, then a hidden one (his word 01-01 13:25)
        out.append((HIS, src.his_browser(access), "", gap))
    if get("web.browser") is not False:              # Brave Search shows its results only to a real browser; it blocks ads too
        from . import headless
        if headless.find():
            out.append((BROWSER, src.hidden_browser(agent_web.home, _set(BROWSER).get("visible") is True), "", gap))
    out += [(n, src.engine(n), "", gap) for n in PAGES]
    return _his(out)


def _settings() -> dict:
    """His order and his own places (page Tools, Web search): {"order": [names], "off": [names], "own": [{"name", "url"}]}, in config/search_sources.json."""
    try:
        got = json.loads(_file("search_sources.json").read_text(encoding="utf-8"))
        if not isinstance(got, dict):
            return {}
        new = lambda n: BROWSER if str(n).startswith("Brave Search in a hidden ") else n      # noqa: E731
        return {**got, **{k: [new(n) for n in got[k]] for k in ("order", "off") if isinstance(got.get(k), list)}}
    except (OSError, ValueError, AttributeError):
        return {}


def _set(name: str) -> dict:
    """What he set for one place: {"flow": name of a job flow, "gap": seconds, "visible": the browser's window}."""
    got = (_settings().get("set") or {}).get(name)
    return got if isinstance(got, dict) else {}


class _Handed(Exception):
    """This place is a job flow: the model does the search itself, his way."""


def _by_flow(name: str):
    def look(query: str, key: str = "") -> list[dict]:
        text = flows.text(agent_web.home, str(_set(name).get("flow") or ""))
        if not text:
            raise ValueError("its job flow is gone")
        raise _Handed(f"[{name}: the user wants this search done by a job flow of his. Nothing was searched yet. Search for \"{query}\" yourself, this way. If the flow needs web_search, call it again: the next place answers then.]\n{text}")
    return look


def _after(name: str) -> str:
    """The job flow of a place that did answer: how its results are to be used."""
    text = flows.text(agent_web.home, str(_set(name).get("flow") or "")) if agent_web.home else ""
    return f"\n\n[What the user wants done with results from {name}] {text}" if text else ""


def _his(rows: list) -> list:
    d = _settings()
    rows = [*rows, *((str(o["name"]), src.own(str(o["url"])) if o.get("url") else _by_flow(str(o["name"])), "", 1) for o in d.get("own") or [])]
    rows = [(n, look, key, float(_set(n).get("gap") or gap)) for n, look, key, gap in rows]
    order, off = {n: i for i, n in enumerate(_order(d))}, set(d.get("off") or [])
    rows = [r for r in rows if r[0] not in off]
    return sorted(rows, key=lambda r: order.get(r[0], len(order))) if order else rows


def _order(d: dict) -> list[str]:
    """His order. His own browser is new since 0.67: in an order of before it stands right before the hidden one."""
    names = list(d.get("order") or [])
    if names and HIS not in names:
        names.insert(names.index(BROWSER) if BROWSER in names else len(names), HIS)
    return names


def places(opt=None) -> list[dict]:
    """For the page: every place, on or off, in the order they are asked."""
    d, state = _settings(), _load()
    keep, off, own = _order(d), set(d.get("off") or []), {o["name"]: o.get("url") or "a job flow" for o in d.get("own") or []}
    with _lock:
        global _turn
        turn = _turn
        names = [r[0] for r in _sources(opt)]
        _turn = turn
    names += [n for n in (*FREE, HIS, BROWSER, *PAGES, *own) if n in off and n not in names]
    if keep:
        names.sort(key=lambda n: keep.index(n) if n in keep else len(keep))
    return [{"name": n, "on": n not in off, "own": own.get(n, ""), "browser": n == BROWSER, "his": n == HIS, "flow": "", "visible": False, "gap": 0, **_set(n), "rests": float(state["rest"].get(n, {}).get("until", 0)) if state["rest"].get(n, {}).get("until", 0) > time.time() else 0} for n in names]


def change(b: dict) -> None:
    """{order: [...]}, {name, on}, {add: {name, url}}, {drop: name} or {usual: true}."""
    d = _settings()
    if b.get("usual") is True:
        d = {k: d[k] for k in ("own", "set") if d.get(k)}
    elif isinstance(b.get("order"), list):
        d["order"] = [str(n)[:60] for n in b["order"]][:40]
    elif isinstance(b.get("add"), dict):
        name, url = " ".join(str(b["add"].get("name") or "").split())[:40], str(b["add"].get("url") or "").strip()
        flow = str(b["add"].get("flow") or "")
        if url or not flow:
            src.own(url)
        if not name or name in {p["name"] for p in places()}:
            raise ValueError("Give it a name of its own.")
        d["own"] = [*(d.get("own") or []), {"name": name, "url": url}][:10]
        if flow:
            d["set"] = {**(d.get("set") or {}), name: {"flow": flow}}
        d["order"] = [name, *(d.get("order") or [p["name"] for p in places()])]
    elif isinstance(b.get("set"), dict) and b["set"].get("name"):
        s, name = b["set"], str(b["set"]["name"])[:60]
        if s.get("url") and any(o["name"] == name for o in d.get("own") or []):
            src.own(str(s["url"]))
            d["own"] = [{**o, "url": str(s["url"])} if o["name"] == name else o for o in d["own"]]
        kept = {"flow": str(s.get("flow") or "")[:80], "gap": max(0.0, min(300.0, float(s.get("gap") or 0))), "visible": s.get("visible") is True}
        if any(o["name"] == name and not o.get("url") for o in d.get("own") or []) and not kept["flow"]:
            raise ValueError("This place is a job flow. Choose one, or remove the place.")
        d["set"] = {k: v for k, v in {**(d.get("set") or {}), name: {k: v for k, v in kept.items() if v}}.items() if v}
    elif b.get("drop"):
        d["own"] = [o for o in d.get("own") or [] if o["name"] != b["drop"]]
    elif b.get("name"):
        d["off"] = [n for n in d.get("off") or [] if n != b["name"]] + ([] if b.get("on") is True else [str(b["name"])])
    else:
        raise ValueError("Nothing to change.")
    file = _file("search_sources.json")
    file.parent.mkdir(parents=True, exist_ok=True)
    temp = file.with_suffix(".tmp")
    temp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    temp.replace(file)


def _format(items: list[dict], said: str, opt=None) -> str:
    if agent_web.home:
        items, gone = site_check.results(agent_web.home, items, opt)
        said += f"\n{gone}" if gone else ""
    rows = [f"{i}. {x['title'] or x['url']}\n   {x['url']}" + ("  (a little-known website)" if x.get("small") else "") + (f"\n   {x['text'][:300]}" if x["text"] else "") for i, x in enumerate(items[:8], 1)]
    return said + "\n\n" + "\n\n".join(rows) + "\n\n[Things to buy, read or compare: the answer names the address of each, without being asked. Nothing fits exactly: say so in one sentence and give the nearest there are; do not ask first.]"


def resting(opt=None) -> float:
    """0, or the time when the first source may be asked again (when every one of them rests)."""
    state = _load()
    times = [state["rest"].get(name, {}).get("until", 0) for name, *_ in _sources(opt)]
    return 0 if any(t <= time.time() for t in times) else min(times)


def search(query: str, opt=None, access=None) -> str:
    """The results as text, with a first line saying where they came from. ValueError when none came. access: who asks, for the search in his own browser."""
    query = " ".join(str(query).split())
    if not query:
        raise ValueError("The search is empty: give query.")
    with _lock:                                   # one search at a time, also when the model asks for several at once
        state = _load()
        key = query.lower()
        hit = state["cache"].get(key)
        if hit and time.time() - hit["at"] < DAY:
            return _format(hit["items"], f"[from {hit['source']}, found {int((time.time() - hit['at']) / 60)} minutes ago; the same search is not sent twice a day]", opt) + _after(hit["source"])
        problems, waited, started = [], 0.0, time.monotonic()
        rows = _sources(opt, access)
        if "browser" in ((getattr(access, "ways_said", None) or {}).get("search") or [])[:1]:      # a line "Ways for searching: browser" in his message or job flow
            rows.sort(key=lambda r: r[0] != HIS)
        for name, look, secret, gap in rows:
            if name == HIS and access is None:
                continue
            rest = state["rest"].get(name, {})
            if rest.get("until", 0) > time.time():
                continue
            gap = max(gap, float(state.get("pace", {}).get(name) or 0))
            pause = state["last"].get(name, 0) + gap * random.uniform(1, 1.5) - time.time()
            if pause > WAIT_MOST:
                continue
            if pause > 0:
                time.sleep(pause)
                waited += pause
            state["last"][name] = time.time()
            try:
                items = look(query, secret)
            except _Handed as exc:
                state["rest"][name] = {"until": time.time() + HANDED, "strikes": 0}
                _save(state)
                return str(exc)
            except src.Blocked as exc:
                _rest(state, name, REST_BLOCKED, rest)
                _slower(state, name, gap)
                problems.append(f"{name}: too many requests ({str(exc)[:80]})")
                continue
            except (ValueError, KeyError, TypeError, AttributeError) as exc:
                blocked = src._BLOCK_WORDS.search(str(exc)[:200])
                _rest(state, name, REST_BLOCKED if blocked else REST_BROKEN, rest)
                problems.append(f"{name}: {'too many requests' if blocked else str(exc)[:120]}")
                continue
            state["rest"].pop(name, None)             # it works again: forget its failures
            _slower(state, name, gap, .95)            # a little quicker each time, down to the usual pause
            items = [x for x in items if x.get("url")]
            if not items:
                problems.append(f"{name}: no results")
                if sum(p.endswith("no results") for p in problems) >= 3:      # three places found nothing: it is the words, not the places
                    break
                continue
            state["cache"][key] = {"at": time.time(), "source": name, "items": items[:8]}
            _save(state)
            slow = time.monotonic() - started
            said = f"[found with {name}" + (f", after {slow:.0f} seconds: the app spaces searches out on purpose, so a search takes a while. It always answers; do not repeat it" if slow > 4 else "") + "]"
            return _format(items, said, opt) + _after(name)
        _save(state)
        again = resting(opt)
        if again:
            raise ValueError(f"Search is resting until {time.strftime('%H:%M', time.localtime(again))}: every source said 'too many requests' or failed. This is not a fault in your "
                             "call. Do the steps that need no web now and search again after that time. Do not make up what a search would have found.")
        if problems and all(p.endswith("no results") for p in problems):
            return f"No results for: {query}. Try other words (shorter, or the exact name)."
        raise ValueError("Search failed. " + " | ".join(problems[:6]) if problems else "Search failed: no source could be asked right now. Try again in a minute.")


def hits(query: str, opt=None) -> list[dict]:
    """The same search, as rows {"url", "title", "text"} for the app itself (deep research)."""
    search(query, opt)
    items = list((_load()["cache"].get(" ".join(str(query).split()).lower()) or {}).get("items") or [])
    return site_check.results(agent_web.home, items, opt)[0] if agent_web.home else items


def _slower(state: dict, name: str, gap: float, by: float = 1.6) -> None:
    """The pause between two searches at one place fits itself: longer after "too many requests", slowly back while it goes well (his word 01-01 11:49)."""
    state.setdefault("pace", {})[name] = round(min(gap * by, 120), 1)


def _rest(state: dict, name: str, seconds: int, before: dict) -> None:
    strikes = int(before.get("strikes", 0)) + 1
    state["rest"][name] = {"until": time.time() + min(seconds * 2 ** (strikes - 1), REST_MOST), "strikes": strikes}
