"""The running piece, before he makes a pause (core/live_text.py). For the message box it only gives the text; for another program it types it."""
from __future__ import annotations

import base64
import binascii

from core import dictate, dictate_pin, ear_model, live_text, manner, my_voice, options, shared_model, voice, voice_joins
from . import voice_again


def part(app, req):
    """{sound, id, box, cursor, talk}: all he has said since the last pause. -> {"box"}: the message box with it, or {} = nothing sure yet."""
    b, opt = req["body"], options.Options(app.settings.load())
    try:
        sound = base64.b64decode(str(b.get("sound") or ""), validate=True)
    except (binascii.Error, ValueError):
        raise ValueError("The sound could not be read.") from None
    id_, cursor, who = str(b.get("id") or "")[:40], b.get("cursor") is True, str(opt("mine.who"))
    if opt("voice.live") is not True or not id_ or cursor and (dictate_pin.away(dictate.desk()) or manner.put_way(app.base, dictate.desk(), opt) == "paste"):
        return {"off": True}                          # a kept window that lies behind would come to the front each second; is he in it himself, the words come at once
    if who != "all" and ear_model.ready(app.base):
        got = my_voice.sift(app.base, sound, float(opt("mine.strict")), str(opt("mine.short")), False, {"talk": str(b.get("talk") or "")[:40], "again": float(opt("mine.again")) * 60} if who == "start" else None)
        sound = None if got["unsure"] else got["sound"]
    if not sound:
        return {}
    shared_model.touched()
    names = str(opt("voice.names") or "")
    raw = voice.hear(app.base, sound, str(opt("voice.file") or "") or str(opt("voice.model")), names, voice_joins.prompt("cursor" if cursor else "agent", str(b.get("talk") or "")[:40]))
    if cursor:
        dictate.watch()
        was, last = dictate.before()
    else:
        was, last = str(b.get("box") or ""), ""
    fresh = live_text._now["id"] != id_
    live_text.begin(id_, was, last)
    if not live_text.on(id_) or cursor and not fresh and was != live_text._now["typed"]:      # he clicked or pressed a key: the rest comes at the pause
        live_text._now["off"] = True
        return {"off": True}
    text = live_text.sure(raw)
    if not text:
        return {}
    base = live_text._now["base"]
    box = voice_again.put_behind(opt, names, base, voice_again.writer(opt, names, cursor)(text), voice_again.way(opt, cursor) != "off" and bool(voice_joins.going("cursor" if cursor else "agent", str(b.get("talk") or "")[:40], base)))
    if not cursor:
        return {"box": box}
    wrong = dictate.put(dictate.desk(), was, box, last, "", 0, manner.put_way(app.base, dictate.desk(), opt), manner.new_line(app.base, dictate.desk()), copy=lambda t: None)
    live_text._now.update(typed=dictate._s["box"])
    if wrong:
        live_text._now.update(off=True, words=live_text._now["words"] if wrong.startswith("Stopped") else 0)
    return {"off": True} if wrong else {"typed": True}


ROUTES = {("POST", "/api/voice/part"): part}
