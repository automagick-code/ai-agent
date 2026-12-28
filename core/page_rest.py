"""What stands on a model's page and is not recommended by the app: he may tick it all the same (12-27 21:12), with the reason beside it.
Only what can not work has no box: a flag this llama-server does not have, a file that is not here, and what the app itself sets."""
from __future__ import annotations

from . import configurator, flagcheck, modelpage
from .resolve import clean

OWN = {"-m", "--model", "--host", "--port", "--api-key", "--api-key-file", "--path", "--api-prefix", "--ssl-key-file", "--ssl-cert-file", "--alias", "-a", "--log-file", "--slot-save-path", "-h", "--help", "--version", "--license"}
_OWN_START = ("-hf", "--hf-", "--model-url", "-mu", "--docker-repo", "-dr", "--models-", "--media-path", "--mmproj")


def own(specs: dict, flag: str) -> bool:
    names = {flag, *((specs.get(flagcheck._norm(flag)) or {}).get("names") or [])}
    return bool(names & OWN) or any(n.startswith(_OWN_START) for n in names)


def row(s: dict, why: str, specs: dict, by: dict, saved: dict, source: str) -> dict | None:
    """One line to tick, or None. s: a setting from the page; why: the reason it is not recommended; by: flag -> entry of the catalog."""
    flag, value = s["flag"], "" if s["value"] is None else str(s["value"])
    if flagcheck.check(specs, flag, s["value"]) or own(specs, flag) or flag in configurator.FILE_FLAGS or any(c in value for c in "\"'\n") or len(value) > 200:
        return None
    item = {"why": f"\u201c{s['line'][:200]}\u201d", "source": source, "tick": False, "reason": why, "group": modelpage.group(flag)}
    entry = by.get(flag)
    if not entry:
        return {**item, "key": flag, "label": flag, "value": value, "shown": value or "on", "kind": "custom"}
    try:
        if entry["type"] in ("switch", "bool"):
            value = flag != entry.get("off_flag") and value.lower() not in ("off", "false", "0")
        value = clean(entry, value)
    except ValueError:
        return None
    if saved.get(entry["id"]) == value:
        item["reason"] = "set like this already"
    return {**item, "key": entry["id"], "label": entry["label"], "value": value, "shown": ("on" if value else "off") if isinstance(value, bool) else str(value), "kind": "setting"}


def rows(config: dict, shown: set, specs: dict, entries: list[dict], saved: dict, reason) -> tuple[list[dict], set]:
    """(lines to tick besides the recommended ones, the flags that have one). reason(setting) -> why it is not recommended."""
    by = {f: e for e in entries for f in [e["flag"], e.get("off_flag"), *e.get("aliases", []), *e.get("also", [])] if f}
    out, seen, have = [], set(), set()
    for s in config["settings"]:
        if s["flag"] in shown:
            continue
        r = row(s, reason(s), specs, by, saved, f"{config['page']} ({config['label']})")
        if r:
            have.add(s["flag"])
            if (r["key"], str(r["value"])) not in seen:
                seen.add((r["key"], str(r["value"])))
                out.append(r)
    return out, have
