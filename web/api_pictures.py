"""Pictures in the chat (core/pictures.py): keeping one, giving it back to the page, taking it away, and whether the loaded model can see at all."""
from __future__ import annotations

import base64
import binascii

from core import options, pagepics, picture_send, pictures
from . import api


def get(app, req):
    """{on, side, sees: true, false or null (no model is ready), others: models on this PC that can see}"""
    opt, status = options.Options(app.settings.load()), app.server.status()
    sees = picture_send.sees(status["port"]) if status["state"] == "ready" else None
    others = [m["name"] for m in pagepics.readers(app.get_scan().get("models", []))] if sees is False else []
    return {"on": opt("app.pictures") is True, "side": opt("app.picture_side"), "sees": sees, "others": list(dict.fromkeys(others))[:3]}


def post(app, req):
    """{chat, data: base64}: keep it. {chat, drop: name}: taken out again before it was sent. {chat, all: true}: the chat is deleted."""
    b = req["body"]
    chat = str(b.get("chat") or "")
    if b.get("all") is True:
        pictures.drop(app.base, chat)
        return {"ok": True}
    if b.get("drop"):
        pictures.drop(app.base, chat, str(b["drop"]))
        return {"ok": True}
    if options.Options(app.settings.load())("app.pictures") is not True:
        raise ValueError("Pictures in the chat are switched off (General, Running and notifications).")
    try:
        data = base64.b64decode(str(b.get("data") or ""), validate=True)
    except (binascii.Error, ValueError):
        raise ValueError("The picture did not arrive whole. Please try again.") from None
    return pictures.keep(app.base, chat, data)


def one(app, req):
    """Only from the folder of this chat, only a name the app made, and as what its bytes say it is."""
    data = pictures.path(app.base, req["query"].get("chat", ""), req["query"].get("name", "")).read_bytes()
    return api.File(data, pictures.KINDS[pictures.look(data)[0]])


ROUTES = {("GET", "/api/pictures"): get, ("POST", "/api/pictures"): post, ("GET", "/api/picture"): one}
