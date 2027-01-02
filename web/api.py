"""API routes. Each route is f(app, req) -> dict (or Stream). req = {'query': {...}, 'body': {...}}.

Raise ApiError(status, message) for expected failures; ValueError becomes a 400 automatically.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
from pathlib import Path
from typing import Any, Iterator

from core import catalog, chat as chat_mod, engine, fitreport, other_backend, prompts
from core.command import build_args, preview
from core import lean, options, shared_model, talking
from core.launch import plan, same_again
from core.resolve import resolve, clean


class ApiError(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


class Stream:
    def __init__(self, events: Iterator[dict[str, Any]]) -> None:
        self.events = events


class File:
    """What a route gives back when it is no JSON: a picture of a chat (api_pictures.py)."""

    def __init__(self, body: bytes, kind: str) -> None:
        self.body, self.kind = body, kind


def _int(body: dict, key: str, lo: int, hi: int, default: int) -> int:
    value = body.get(key, default)
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ValueError(f"{key} must be a whole number between {lo} and {hi}.") from None
    if not lo <= number <= hi:
        raise ValueError(f"{key} must be between {lo} and {hi}.")
    return number


def state(app, req):
    exe = app.server_path()
    server = dict(app.server.status())
    if server.get("state") == "ready":
        fit = fitreport.report(app.server.log_path)
        if fit:
            server["message"] = f"{server.get('message', '')} · {fit}"
    return {"server": server, "models_dir": str(app.models_dir()),
            "server_path": exe, "server_found": bool(exe) and Path(exe).is_file()}


def models(app, req):
    scan = app.get_scan(refresh=req["query"].get("refresh") == "1")
    return dict(scan, last_loads=app.last_loads(), starred=app.settings.load().get("starred", ""))


def star(app, req):
    """Star one quant as the default (it opens first). Starring the starred one clears it."""
    key = str(req["body"].get("quant", ""))
    if key and not app.find_quant(key):
        raise ApiError(404, "That model is not in the scanned list.")
    now = app.settings.load().get("starred", "")
    app.settings.update(starred="" if key == now else key)
    return {"starred": app.settings.load().get("starred", "")}


def load(app, req):
    api_speed.refuse_while_busy(app)
    api_modelpics.refuse_while_busy(app)
    if other_backend.on(app.base):
        raise ApiError(409, "Symphony uses the model server of another program now. Switch that off first: Security, Connections.")
    b = req["body"]
    # model_key can be full quant key (with ::) or just model id.
    mk = str(b.get("model_key", ""))
    qk = str(b.get("quant", ""))
    found = app.find_quant(qk if "::" in qk else mk)
    if not found:
        raise ApiError(404, "That model is not in the scanned list. Rescan and try again.")
    model, quant = found
    quant_key = quant["key"]

    # Custom text: request overrides saved; otherwise use saved.
    req_custom = str(b.get("custom_args", "")).strip()
    if req_custom:
        app.model_config.set_value("custom", quant_key, req_custom)
    else:
        req_custom = app.model_config.get_value("custom", quant_key) or ""

    # The same plan the Terminal box shows: model, mmproj, host, port, settings, custom arguments.
    p = plan(app, ALL_CATALOG, model, quant, custom=req_custom, use_mmproj=b.get("use_mmproj", True) is not False,
             reserve_port=True)

    try:
        shared_model.make_room(app)
    except ValueError as exc:
        raise ApiError(409, str(exc)) from exc
    if app.server.status()["state"] != "idle":
        app.server.stop()
    port = b.get("port") if type(b.get("port")) is int and same_again(b["port"]) else p["port"]      # a change in the middle of a reply (switcher.py)
    app.server.start(p["model"], port=port, args=p["args"], key=quant_key, exe=p["exe"],
                     label=f"{model['name']} · {quant['quant']}" + ("" if p["exe"] == app.server_path() else f" · {engine.view(app, quant_key, p['args'])['now']}"))
    app.remember_load(quant_key, {"last_model": model["id"], "time": time.time()})
    if lean.CACHE in p["args"] and lean.CACHE not in req_custom:
        threading.Thread(target=_without_cache, args=(app, quant_key), daemon=True).start()
    return {"status": "starting"}


def _without_cache(app, key: str) -> None:
    """The memory-saving start is the app's own idea: does the model not come up with the MoE cache, it is loaded once more without, and from then on always."""
    while (st := app.server.status())["state"] == "starting" and st.get("key") == key:
        time.sleep(1)
    chosen = (app.model_config._data().get("quants", {}).get(key) or {}).get("moe_cache_fit") or app.model_config.get_value("app", "moe_cache_fit")
    if st["state"] == "error" and st.get("key") == key and not chosen:
        lean.give_up(app, key)
        load(app, {"body": {"quant": key, "port": st.get("port")}})


def stop(app, req):
    threading.Thread(target=app.server.stop, daemon=True).start()
    return {"status": "stopping"}


def chat(app, req):
    api_speed.refuse_while_busy(app)
    api_modelpics.refuse_while_busy(app)
    st = app.server.status()
    if st["state"] != "ready":
        raise ApiError(409, "No model is ready. Load one on the Models page.")
    messages = chat_mod.validate_messages(req["body"].get("messages"))
    messages = [m for m in messages if m["role"] != "system"]
    max_tokens = None
    talking.heard(str(req["body"].get("chat", ""))[:40], req["body"].get("spoken") is True and options.Options(app.settings.load())("voice.short") is True)
    try:
        port = api_chat.ensure_proxy(app)
    except ApiError:
        port = st["port"]
    return Stream(api_agent.run(app, port, messages, max_tokens, str(req["body"].get("chat", ""))[:40]))


def log(app, req):
    return {"log": app.server.tail_log(80)}


def get_settings(app, req):
    return {"settings": app.settings.load(),
            "effective": {"models_dir": str(app.models_dir()), "server_path": app.server_path()}}


def save_settings(app, req):
    b = req["body"]
    models_dir = str(b.get("models_dir", "")).strip().strip('"')
    server_path = str(b.get("server_path", "")).strip().strip('"')
    if models_dir and not Path(models_dir).is_dir():
        raise ValueError("That models folder does not exist.")
    if server_path and not Path(server_path).is_file():
        raise ValueError("That llama-server file does not exist.")
    app.settings.update(models_dir=models_dir, server_path=server_path)
    app.invalidate_scan()
    return get_settings(app, req)


def order_file(app, req):
    """His order of the pages and the menu as a file, for him to pass on (static/js/arrange.js, "Save my order")."""
    down = Path.home() / "Downloads"
    to = (down if down.is_dir() else Path(app.base)) / "my-order.json"
    to.write_text(json.dumps(app.settings.load().get("layout") or {}, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"path": str(to)}


def appearance(app, req):
    b = req["body"]
    if "ui_scale" in b:
        ui_scale = _int(b, "ui_scale", 90, 160, 120)
        app.settings.update(ui_scale=ui_scale)
    if isinstance(b.get("look"), dict):               # his colors, fonts and sizes (static/js/look.js): only plain values
        app.settings.update(look={k: v for k, v in b["look"].items() if k == "smooth" and v is True or re.fullmatch(r"--[a-z0-9-]{2,20}", str(k)) and isinstance(v, str) and re.fullmatch(r"#[0-9a-fA-F]{3,8}|[\d.]{1,5}px|[\w .\-]{1,60}", v)})
    if isinstance(b.get("layout"), dict) and len(json.dumps(b["layout"])) < 300_000:      # his order of rows, headings, pages and groups (static/js/arrange.js): only names
        app.settings.update(layout={"pages": b["layout"].get("pages") if isinstance(b["layout"].get("pages"), dict) else {}, "menu": b["layout"].get("menu") if isinstance(b["layout"].get("menu"), list) else []})
    if "list_collapsed" in b:
        val = bool(b.get("list_collapsed"))
        app.settings.update(list_collapsed=val)
    if "hub_collapsed" in b:
        app.settings.update(hub_collapsed=bool(b.get("hub_collapsed")))
    if isinstance(b.get("closed_groups"), list):
        app.settings.update(closed_groups=[str(g) for g in b["closed_groups"][:100]])
    return {"settings": app.settings.load()}


def ping(app, req):
    app.presence.ping()
    return {"ok": True}


def closed(app, req):
    app.presence.closed()
    return {"ok": True}


def quit_app(app, req):
    threading.Thread(target=app.shutdown, daemon=True).start()
    return {"status": "closing"}


# --- per-quant model config routes ---

ALL_CATALOG = catalog.settings(catalog.load())
ALL_IDS = {e["id"]: e for e in ALL_CATALOG}


def _resolve_value(entry_id: str, quant_key: str, model_config) -> dict[str, Any]:
    """Resolve one setting id through layers, returning {value, source}."""
    entry = ALL_IDS.get(entry_id)
    if entry is None:
        return {"value": None, "source": "unknown"}
    layers = model_config.layers(quant_key)
    return resolve(entry, layers, os.environ)


def api_get_catalog(app, req):
    """Return the full settings catalog."""
    groups = catalog.load()
    return {"catalog": groups}


def api_get_values(app, req):
    """Return resolved values for every setting id for a given quant."""
    quant_key = str(req["query"].get("quant", ""))
    if not quant_key:
        raise ApiError(400, "quant query param is required")
    mc = app.model_config
    result = []
    usual = lean.shown(app, ALL_CATALOG, quant_key)
    for entry_id in sorted(ALL_IDS):
        resolved = _resolve_value(entry_id, quant_key, mc)
        if resolved["value"] is None and entry_id in usual:
            resolved = {"value": usual[entry_id], "source": "memory-saving start"}
        raw = mc.get_value("app", entry_id)
        qraw = None
        raw_quants = mc._data().get("quants", {})
        if isinstance(raw_quants, dict):
            qscope = raw_quants.get(quant_key)
            if isinstance(qscope, dict):
                qraw = qscope.get(entry_id)
        result.append({
            "id": entry_id,
            "value": resolved["value"],
            "source": resolved["source"],
            "app_raw": raw,
            "quant_raw": qraw,
        })
    return {"values": result}


def api_set_value(app, req):
    """Set one setting value. body: {scope, id, value, quant?}."""
    b = req["body"]
    scope = str(b.get("scope", "app"))
    if scope not in ("app", "quants", "custom"):
        raise ValueError("scope must be 'app', 'quants', or 'custom'")

    mc = app.model_config
    value = b.get("value")

    if scope == "quants":
        quant_key = str(b.get("quant", ""))
        if not quant_key:
            raise ValueError("quant key is required for 'quants' scope")
        entry_id = str(b.get("id", ""))
        # Empty string deletes the value.
        if isinstance(value, str) and value.strip() == "":
            data = mc._data()
            qscope = data.get("quants", {}).get(quant_key)
            if isinstance(qscope, dict):
                qscope.pop(entry_id, None)
            mc._save(data)
            return {"ok": True}
        # Reject unknown ids.
        if entry_id not in ALL_IDS:
            raise ValueError(f"unknown setting id: {entry_id}")
        # Validate value against catalog entry.
        clean(ALL_IDS[entry_id], value)
        data = mc._data()
        qscope = data.setdefault("quants", {}).setdefault(quant_key, {})
        if isinstance(qscope, dict):
            qscope[entry_id] = value
        mc._save(data)
        return {"ok": True}

    if scope == "custom":
        quant_key = str(b.get("quant", ""))
        if not quant_key:
            raise ValueError("quant key is required for 'custom' scope")
        # custom[quant] is a plain string; empty value deletes it.
        if value is None or (isinstance(value, str) and value.strip() == ""):
            data = mc._data()
            custom = data.get("custom", {})
            if isinstance(custom, dict):
                custom.pop(quant_key, None)
            mc._save(data)
            return {"ok": True}
        catalog_entries = ALL_CATALOG
        mc.set_value(scope, quant_key, value, catalog_entries)
        return {"ok": True}

    catalog_entries = ALL_CATALOG if scope == "app" else None
    entry_id = str(b.get("id", ""))
    if not entry_id:
        raise ValueError("id is required")
    mc.set_value(scope, entry_id, value, catalog_entries)
    return {"ok": True}


def api_copy_values(app, req):
    """{from, to, sure}: what is set on one model is set on the other too, in place of what stood there. Files (a draft model) stay out: they belong to one model. Without sure it only says what would happen."""
    b, mc = req["body"], app.model_config
    one, two = str(b.get("from", "")), str(b.get("to", ""))
    if one == two or not app.find_quant(one) or not app.find_quant(two):
        raise ValueError("Choose two different models of the list.")
    data = mc._data()
    paths_ = {e["id"] for e in ALL_CATALOG if e["type"] == "path"}
    have, there = data.get("quants", {}).get(one) or {}, data.get("quants", {}).get(two) or {}
    new, custom = {k: v for k, v in have.items() if k not in paths_}, (data.get("custom") or {}).get(one) or ""
    if not new and not custom:
        raise ValueError("Nothing is set on that model itself, so there is nothing to copy.")
    label = {e["id"]: e["label"] for e in ALL_CATALOG}
    gone = [label.get(k, k) for k in there if k not in paths_ and k not in new]
    if b.get("sure") is not True:
        return {"set": [f"{label.get(k, k)}: {v}" for k, v in new.items()], "custom": custom, "gone": gone, "left_out": [label.get(k, k) for k in have if k in paths_]}
    data.setdefault("quants", {})[two] = {**{k: v for k, v in there.items() if k in paths_}, **new}
    if custom:
        data.setdefault("custom", {})[two] = custom
    else:
        (data.get("custom") or {}).pop(two, None)
    mc._save(data)
    return {"ok": True, "n": len(new)}


def api_clear_value(app, req):
    """Clear one setting value. body: {scope, id, quant?}."""
    b = req["body"]
    scope = str(b.get("scope", "app"))
    if scope not in ("app", "quants", "custom"):
        raise ValueError("scope must be 'app', 'quants', or 'custom'")

    mc = app.model_config

    if scope == "quants":
        quant_key = str(b.get("quant", ""))
        if not quant_key:
            raise ValueError("quant key is required for 'quants' scope")
        entry_id = str(b.get("id", ""))
        data = mc._data()
        qscope = data.get("quants", {}).get(quant_key)
        if isinstance(qscope, dict):
            qscope.pop(entry_id, None)
        mc._save(data)
        return {"ok": True}

    if scope == "custom":
        quant_key = str(b.get("quant", ""))
        if not quant_key:
            raise ValueError("quant key is required for 'custom' scope")
        entry_id = str(b.get("id", ""))
        data = mc._data()
        custom = data.get("custom", {})
        if isinstance(custom, dict):
            qscope = custom.get(quant_key)
            if isinstance(qscope, dict):
                qscope.pop(entry_id, None)
                if not qscope:
                    custom.pop(quant_key, None)
        mc._save(data)
        return {"ok": True}

    entry_id = str(b.get("id", ""))
    if not entry_id:
        raise ValueError("id is required")
    mc.clear_value(scope, entry_id)
    return {"ok": True}


def api_preview(app, req):
    """The full command for a quant, exactly as Load would run it."""
    quant_key = str(req["query"].get("quant", ""))
    if not quant_key or quant_key == "_all":
        # No specific quant: show a placeholder preview with the template args.
        model = {}
        quant = {"key": "_all", "path": "<model>"}
        p = plan(app, ALL_CATALOG, model, quant, reserve_port=False)
        custom = app.model_config.get_value("custom", "_all") or ""
        return {"command": p["command"], "parts": p["parts"], "port": "<port>",
                "warnings": p["warnings"], "custom": custom}
    found = app.find_quant(quant_key)
    if not found:
        raise ApiError(404, "That model is not in the scanned list. Rescan and try again.")
    model, quant = found
    p = plan(app, ALL_CATALOG, model, quant, use_mmproj=req["query"].get("mmproj") != "0")
    custom = app.model_config.get_value("custom", quant["key"]) or ""
    return {"command": p["command"], "parts": p["parts"], "port": p["port"],
            "warnings": p["warnings"], "custom": custom}


ROUTES = {
    ("GET", "/api/state"): state, ("GET", "/api/models"): models, ("POST", "/api/load"): load,
    ("POST", "/api/stop"): stop, ("POST", "/api/star"): star, ("POST", "/api/chat"): chat, ("GET", "/api/log"): log,
    ("GET", "/api/settings"): get_settings, ("POST", "/api/settings"): save_settings,
    ("POST", "/api/appearance"): appearance,
    ("POST", "/api/appearance/order"): order_file,
    ("GET", "/api/ping"): ping, ("POST", "/api/closed"): closed, ("POST", "/api/quit"): quit_app,
    # per-quant config routes
    ("GET", "/api/config/catalog"): api_get_catalog,
    ("POST", "/api/config/copy"): api_copy_values,
    ("GET", "/api/config/values"): api_get_values,
    ("POST", "/api/config/value"): api_set_value,
    ("POST", "/api/config/clear"): api_clear_value,
    ("GET", "/api/config/preview"): api_preview,
}

from . import api_chat  # noqa: E402
ROUTES.update(api_chat.ROUTES)
from . import api_hub  # noqa: E402
ROUTES.update(api_hub.ROUTES)
from . import api_agent  # noqa: E402
ROUTES.update(api_agent.ROUTES)
from . import api_tools  # noqa: E402
ROUTES.update(api_tools.ROUTES)
from . import api_notes  # noqa: E402
ROUTES.update(api_notes.ROUTES)
from . import api_timers  # noqa: E402
ROUTES.update(api_timers.ROUTES)
from . import api_control  # noqa: E402
ROUTES.update(api_control.ROUTES)
from . import api_configure  # noqa: E402
ROUTES.update(api_configure.ROUTES)
from . import api_roles  # noqa: E402
ROUTES.update(api_roles.ROUTES)
from . import api_bench  # noqa: E402
ROUTES.update(api_bench.ROUTES)
from . import api_mcp  # noqa: E402
ROUTES.update(api_mcp.ROUTES)
from . import api_speed  # noqa: E402
ROUTES.update(api_speed.ROUTES)
from . import api_modelpics, api_modelpage  # noqa: E402
ROUTES.update(api_modelpage.ROUTES)
from . import api_llama  # noqa: E402
ROUTES.update(api_llama.ROUTES)
from . import api_hubview  # noqa: E402
ROUTES.update(api_hubview.ROUTES)
from . import api_plan  # noqa: E402
ROUTES.update(api_plan.ROUTES)
from . import api_projects  # noqa: E402
ROUTES.update(api_projects.ROUTES)
from . import api_browser  # noqa: E402
ROUTES.update(api_browser.ROUTES)
from . import api_chat_folder, api_pictures  # noqa: E402
ROUTES.update({**api_chat_folder.ROUTES, **api_pictures.ROUTES})
from . import api_roadmap  # noqa: E402
ROUTES.update(api_roadmap.ROUTES)
from . import api_voice  # noqa: E402
ROUTES.update(api_voice.ROUTES)
from . import api_say, api_voice_race, voice_again, voice_live  # noqa: E402
ROUTES.update({**voice_live.ROUTES, **api_voice_race.ROUTES, **voice_again.ROUTES, **api_say.ROUTES})
from . import api_myvoice  # noqa: E402
ROUTES.update(api_myvoice.ROUTES)
from . import api_notice, api_pytest  # noqa: E402
ROUTES.update({**api_notice.ROUTES, **api_pytest.ROUTES})
from . import api_outside  # noqa: E402
ROUTES.update(api_outside.ROUTES)
from core import hardware  # noqa: E402
from . import api_waits  # noqa: E402
ROUTES.update(api_waits.ROUTES)
from . import api_updates  # noqa: E402
from . import api_general  # noqa: E402
ROUTES.update(api_general.ROUTES)
from . import api_backend, api_jobs, api_logins  # noqa: E402
ROUTES.update(api_backend.ROUTES)
ROUTES.update(api_jobs.ROUTES)
ROUTES.update(api_logins.ROUTES)
from . import api_phone  # noqa: E402
ROUTES.update(api_phone.ROUTES)
from . import api_video  # noqa: E402
ROUTES.update(api_video.ROUTES)
ROUTES.update(api_updates.ROUTES)
from . import api_manage  # noqa: E402
ROUTES.update(api_manage.ROUTES)
from . import api_model_news  # noqa: E402
ROUTES.update(api_model_news.ROUTES)
from . import api_teach  # noqa: E402
ROUTES.update(api_teach.ROUTES)
from . import api_activity  # noqa: E402
ROUTES.update(api_activity.ROUTES)
from . import api_diary  # noqa: E402
ROUTES.update(api_diary.ROUTES)
from . import api_backup, api_day  # noqa: E402
ROUTES.update(api_backup.ROUTES)
ROUTES.update(api_day.ROUTES)
ROUTES[("GET", "/api/hardware")] = lambda app, req: hardware.read()
from . import api_check, api_help  # noqa: E402
ROUTES.update({**api_check.ROUTES, **api_help.ROUTES})
from . import api_awake, api_files, api_jobruns, api_race, api_tests, api_working  # noqa: E402
ROUTES.update(api_tests.ROUTES)
ROUTES.update(api_files.ROUTES)
ROUTES.update(api_working.ROUTES)
ROUTES.update(api_jobruns.ROUTES)
ROUTES.update(api_awake.ROUTES)
ROUTES.update(api_race.ROUTES)

from . import api_site_lists  # noqa: E402
ROUTES.update(api_site_lists.ROUTES)
from . import api_open  # noqa: E402
ROUTES.update(api_open.ROUTES)
