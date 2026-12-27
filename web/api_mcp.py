"""Tools page, tab MCP: the servers, their tools, and everything the user can set about them."""
from __future__ import annotations

import json
import threading

from core import cards, mcp, options
from core.mcp import config, deck, servers


def _opt(app) -> options.Options:
    return options.Options(app.settings.load())


def _tool(app, row: dict, opt, conf: dict) -> dict:
    name, card = row["name"], row["card"]
    count, share = cards.rate(name)
    state = deck.state(app.base, row)
    now = deck.seen(app.base).get(card["server"], {}).get(name) or {}
    limit, whose = deck.limit_of(name, conf, opt)
    marks = now.get("annotations") or {}
    claims = [w for k, w in (("readOnlyHint", "it only reads"), ("destructiveHint", "it can destroy things")) if marks.get(k) is True]
    return {"name": name, "tool": card.get("tool", ""), "about": card.get("about", ""), "text": (card.get("def") or {}).get("description", ""), "inputs": card.get("inputs") or {},
            "state": opt(f"tool.{name}"), "check": state, "difference": deck.difference(app.base, row) if state == "changed" else [],
            "claims": claims, "calls": count, "works": round(100 * (1 - share)), "seconds": (card.get("with") or {}).get("seconds", ""), "limit": limit, "whose": whose,
            "worked": [json.dumps(a, ensure_ascii=False)[:300] for a in cards.worked(name, 3)],
            "cards": [{"id": r["id"], "version": r["version"], "status": r["status"], "project": r["project_id"] is not None} for r in cards.every() if r["name"] == name]}


def page(app, req=None):
    cards.open_db(app.base)
    opt, out = _opt(app), []
    for name, conf in config.load(app.base).items():
        server = servers.get(app.base, name)
        rows = [_tool(app, r, opt, conf) for r in deck.rows(name)]
        session = server.session
        specs = mcp.pack_specs(app.base, [name], opt)
        out.append({"name": name, "on": not conf.get("disabled"), "shown": config.shown(conf), "web": bool(conf.get("url")), "state": server.state, "words": servers.WORDS[server.state],
                    "error": server.error, "about": session.about if session else "", "version": session.version if session else "",
                    "instructions": session.instructions[:3000] if session else "", "left_out": session.left_out if session else [],
                    "warnings": config.warnings(conf), "tokens": len(json.dumps(specs)) // 3 if specs else 0, "tools": rows,
                    "seconds": conf.get("seconds", ""), "start_seconds": conf.get("start_seconds", ""), "cwd": conf.get("cwd", ""), "path": "\n".join(conf.get("path") or []),
                    "env": _lines(conf.get("env")), "headers": _lines(conf.get("headers"), ": "), "url": conf.get("url", ""), "command": conf.get("command", ""),
                    "args": "\n".join(conf.get("args") or [])})
    return {"servers": out, "seconds": opt("mcp.seconds"), "start": opt("mcp.start"), "file": str(config.store(app.base).path)}


def _lines(rows: dict | None, sign: str = "=") -> str:
    return "\n".join(f"{k}{sign}{v}" for k, v in (rows or {}).items())


def _pairs(text: str, sign: str) -> dict:
    out = {}
    for line in str(text or "").splitlines():
        if line.strip():
            key, found, value = line.partition(sign)
            if not found or not key.strip():
                raise ValueError(f"One per line, like NAME{sign}value. This line is different: {line.strip()[:40]}")
            out[key.strip()] = value.strip()
    return out


def add(app, req):
    rows, new = config.load(app.base), config.read(req["body"].get("text"), str(req["body"].get("name") or "").strip())
    old = [n for n in new if n in rows]
    if old and req["body"].get("replace") is not True:
        return dict(page(app), ask=f"There is a server called {', '.join(old)} already. Replace its settings?")
    for name in old:
        servers.drop(app.base, name)
    config.save(app.base, rows | new)
    return dict(page(app), said=f"Added: {', '.join(new)}. Look at what it will run, then press Start.")


def _changed(conf: dict, set_: dict) -> dict:
    made = dict(conf)
    for word in ("url", "command", "cwd"):
        if word in set_:
            made[word] = str(set_[word]).strip()
    if "args" in set_:
        made["args"] = [a for a in str(set_["args"]).splitlines() if a.strip()]
    if "path" in set_:
        made["path"] = [p.strip() for p in str(set_["path"]).splitlines() if p.strip()]
    if "env" in set_:
        made["env"] = _pairs(set_["env"], "=")
    if "headers" in set_:
        made["headers"] = _pairs(set_["headers"], ":")
    for word in ("seconds", "start_seconds"):
        if word in set_:
            made[word] = str(set_[word]).strip()
    return config.one(made)


def server_post(app, req):
    """op: start, stop, restart, on, off, remove, set, log."""
    body = req["body"]
    name, op, rows = str(body.get("name") or ""), body.get("op"), config.load(app.base)
    if name not in rows:
        raise ValueError(f"There is no MCP server called {name}.")
    server, said = servers.get(app.base, name), ""
    if op in ("start", "restart"):
        cards.open_db(app.base)
        if op == "restart":
            server.stop()
        server.crashes, server.old_only = [], False

        def go() -> None:
            try:
                server.start(_opt(app))
            except (ValueError, OSError):
                pass                              # the page shows server.error
        if server.state != "starting" and not server.session:
            server.state, server.error = "starting", ""
            threading.Thread(target=go, daemon=True).start()
    elif op == "stop":
        server.stop()
    elif op in ("on", "off"):
        conf = {k: v for k, v in rows[name].items() if k != "disabled"}
        rows[name] = conf if op == "on" else dict(conf, disabled=True)
        config.save(app.base, rows)
        if op == "off":
            server.stop()
    elif op == "remove":
        servers.drop(app.base, name)
        rows.pop(name)
        config.save(app.base, rows)
        cards.open_db(app.base)
        gone = deck.forget(app.base, name)       # and its switches: another server of this name starts at "ask" again
        app.settings.change(lambda now: {"agent": options.change(now, {f"tool.{n}": None for n in gone})})
        said = f"{name} was removed."
    elif op == "set":
        made = _changed(rows[name], body.get("set") or {})
        if made != rows[name]:
            rows[name] = made
            config.save(app.base, rows)
            running = server.state in ("running", "starting")
            other = {k: v for k, v in made.items() if k != "seconds"} != {k: v for k, v in _conf_of(server).items() if k != "seconds"}
            said = "Saved." + (" Press Restart, so the server gets it." if running and other else "")
    elif op == "log":
        try:
            text = server.log.read_bytes()[-20_000:].decode("utf-8", "replace")
        except OSError:
            text = ""
        return {"log": text or "(nothing yet)"}
    else:
        raise ValueError("Unknown request.")
    return dict(page(app), said=said)


def _conf_of(server) -> dict:
    return getattr(server, "began_with", None) or {}


def tool_post(app, req):
    """op: accept, seconds, all (every tool of a server on, ask or off)."""
    cards.open_db(app.base)
    body, said = req["body"], ""
    name = str(body.get("name") or "")
    if body.get("op") == "accept":
        said = deck.accept(app.base, name)
    elif body.get("op") == "seconds":
        deck.set_limit(name, body.get("value"))
    elif body.get("op") == "all":
        app.settings.change(lambda now: {"agent": options.change(now, {f"tool.{r['name']}": body.get("value") for r in deck.rows(name)})})
    else:
        raise ValueError("Unknown request.")
    return dict(page(app), said=said)


ROUTES = {("GET", "/api/mcp"): page, ("POST", "/api/mcp/add"): add, ("POST", "/api/mcp/server"): server_post, ("POST", "/api/mcp/tool"): tool_post}
