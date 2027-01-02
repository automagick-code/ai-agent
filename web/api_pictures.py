"""Pictures in the chat (core/pictures.py): keeping one, giving it back to the page, taking it away, and whether the loaded model can see at all."""
from __future__ import annotations

import base64
import binascii

from core import options, pagepics, picture_send, picture_whole, pictures
from . import api


def get(app, req):
    """{on, side, sees: true, false or null (no model is ready), others: models on this PC that can see}"""
    opt, status = options.Options(app.settings.load()), app.server.status()
    sees = picture_send.sees(status["port"]) if status["state"] == "ready" else None
    others = [m["name"] for m in pagepics.readers(app.get_scan().get("models", []))] if sees is False else []
    return {"on": opt("app.pictures") is True, "side": opt("app.picture_side"), "sees": sees, "others": list(dict.fromkeys(others))[:3]}


def post(app, req):
    """{chat, data: base64}: keep it. {chat, drop: name}: taken out again before it was sent. {chat, all: true}: the chat is deleted. {chat, of, part, data} and {chat, of, grid}: the whole of a large one and its pieces (core/picture_whole.py)."""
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
    if isinstance(b.get("grid"), dict):               # {of: name, grid: {w, h, cols, rows}}: all its pieces are kept
        picture_whole.ready(app.base, chat, str(b.get("of") or ""), *(b["grid"].get(k) for k in ("w", "h", "cols", "rows")))
        return {"ok": True}
    try:
        data = base64.b64decode(str(b.get("data") or ""), validate=True)
    except (binascii.Error, ValueError):
        raise ValueError("The picture did not arrive whole. Please try again.") from None
    if b.get("of"):                                   # {of: name, part: "whole" or the number of a piece}
        picture_whole.keep(app.base, chat, str(b["of"]), str(b.get("part") or ""), data)
        return {"ok": True}
    return pictures.keep(app.base, chat, data)


def one(app, req):
    """Only from the folder of this chat, only a name the app made, and as what its bytes say it is."""
    """whole=1: in full size, when it was made smaller."""
    chat, name = req["query"].get("chat", ""), req["query"].get("name", "")
    file = picture_whole.part(app.base, chat, name, "whole") if req["query"].get("whole") == "1" and picture_whole.grid(app.base, chat, name) else pictures.path(app.base, chat, name)
    data = file.read_bytes()
    return api.File(data, pictures.KINDS[pictures.look(data)[0]])


ROUTES = {("GET", "/api/pictures"): get, ("POST", "/api/pictures"): post, ("GET", "/api/picture"): one}
