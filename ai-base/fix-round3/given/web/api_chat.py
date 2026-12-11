"""Chat-related API routes: chat-options, prompts, and llama.cpp chat wrapper."""
from __future__ import annotations

import os
from pathlib import Path

from core import chat_options, webwrap
from .api import ApiError


def _chat_options_result(app) -> dict:
    """Build the GET /api/chat-options response."""
    settings = app.settings.load()
    tools_list = []
    known_ids = [t[0] for t in chat_options.TOOLS]
    active_tools = settings.get("tools") or []
    for tid, label, risky in chat_options.TOOLS:
        tools_list.append({
            "id": tid,
            "label": label,
            "risky": risky,
            "on": tid in active_tools,
        })
    return {
        "chat_mode": settings.get("chat_mode", "agent"),
        "mcp_config": settings.get("mcp_config", ""),
        "tools": tools_list,
    }


def chat_options_get(app, req):
    return _chat_options_result(app)


def chat_options_post(app, req):
    b = req["body"]
    # Validate chat_mode
    chat_mode = b.get("chat_mode")
    if chat_mode is not None:
        chat_mode = str(chat_mode)
        if chat_mode not in ("agent", "llama"):
            raise ApiError(400, "chat_mode must be 'agent' or 'llama'")
    # Validate tools
    tools = b.get("tools")
    if tools is not None:
        known_ids = [t[0] for t in chat_options.TOOLS]
        tools = [t for t in tools if t in known_ids]
    # mcp_config
    mcp_config = b.get("mcp_config")
    if mcp_config is not None:
        mcp_config = str(mcp_config)
    update_kwargs = {}
    if chat_mode is not None:
        update_kwargs["chat_mode"] = chat_mode
    if tools is not None:
        update_kwargs["tools"] = tools
    if mcp_config is not None:
        update_kwargs["mcp_config"] = mcp_config
    app.settings.update(**update_kwargs)
    return _chat_options_result(app)


def prompt_get(app, req):
    quant = str(req["query"].get("quant", ""))
    return chat_options.read_prompt(app.base, quant)


def prompt_post(app, req):
    b = req["body"]
    quant = str(b.get("quant", ""))
    use_default = b.get("use_default")
    text = b.get("text")
    if use_default:
        chat_options.use_default(app.base, quant)
    elif text is not None:
        text = str(text)
        if len(text) > 100000:
            raise ApiError(400, "Prompt text exceeds 100000 characters")
        chat_options.save_prompt(app.base, quant, text)
        chat_options.sync_ui_config(app)
    return chat_options.read_prompt(app.base, quant)


def _target(app):
    st = app.server.status()
    if st["state"] != "ready":
        return None, {}
    text = chat_options.read_prompt(app.base, "llama")["text"]
    return st["port"], {"systemMessage": text, "customCss": chat_options.theme_css(), "theme": "dark"}


def ensure_wrapper(app):
    """Start the llama-chat wrapper if not already running. Returns its port."""
    if app.wrapper is None:
        try:
            app.wrapper = webwrap.start(lambda: _target(app), port=webwrap.PORT)
        except OSError as exc:
            raise ApiError(409, f"Port {webwrap.PORT} is already in use. Close the other copy of the app.") from exc
    return app.wrapper.server_address[1]


def llamachat(app, req):
    port = ensure_wrapper(app)
    return {"url": f"http://127.0.0.1:{port}/"}


def requests_get(app, req):
    port = ensure_wrapper(app)
    from core import reqlog
    return {"url": f"http://127.0.0.1:{port}/", "items": reqlog.log.items()}


ROUTES = {
    ("GET", "/api/chat-options"): chat_options_get,
    ("POST", "/api/chat-options"): chat_options_post,
    ("GET", "/api/prompt"): prompt_get,
    ("POST", "/api/prompt"): prompt_post,
    ("GET", "/api/llamachat"): llamachat,
    ("GET", "/api/requests"): requests_get,
}
