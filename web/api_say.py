"""Reading aloud: the voices, getting and removing them, and the sound of a text (core/say.py). Downloads go one at a time together with those of web/api_voice.py."""
from __future__ import annotations

import os

from core import say

from . import api_voice as voice_page


def say_get(app, req):
    return {**say.view(app.base), **{k: voice_page._state[k] for k in ("running", "text", "error")}}


def say_post(app, req):
    """{text, voice, speaker, speed} -> {wav}; {get: voice}, {remove: voice}, {stop: true} (the download), {windows: true}: Windows' own page for voices."""
    b = req["body"]
    if b.get("windows") is True:
        if os.name == "nt":
            os.startfile("ms-settings:speech")
        return say_get(app, req)
    if b.get("stop") is True:
        voice_page._state["stop"] = True
        return say_get(app, req)
    if b.get("remove"):
        say.remove(app.base, str(b["remove"]))
        return say_get(app, req)
    if b.get("get"):
        id_ = str(b["get"])
        voice_page._begin(lambda: say.install(app.base, id_, lambda t: voice_page._state.update(text=t), lambda: voice_page._state["stop"]))
        return say_get(app, req)
    return {"wav": say.speak(app.base, str(b.get("voice") or ""), int(b.get("speaker") or 0), str(b.get("text") or ""), float(b.get("speed") or 1))}


ROUTES = {("GET", "/api/say"): say_get, ("POST", "/api/say"): say_post}
