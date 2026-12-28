"""Page Voice, "Other voices" (core/my_voice.py): getting the model, teaching it his voice, trying it, taking samples away."""
from __future__ import annotations

import base64
import binascii

from core import ear_model, my_voice, options
from . import api_voice


def view(app, req):
    return {**my_voice.view(app.base), **{k: api_voice._state[k] for k in ("running", "text", "error")}}


def _sound(text) -> bytes:
    try:
        return base64.b64decode(str(text or ""), validate=True)
    except (binascii.Error, ValueError):
        raise ValueError("The sound could not be read.") from None


def post(app, req):
    """{get: true} the download, {stop: true}, {drop: true} takes the model away, {learn: sound, way}, {me: sound, learn}: what was left out was he, {forget: way or "all"}, {try: sound} -> whose voice it is."""
    b = req["body"]
    if b.get("get") is True:
        api_voice._begin(lambda: ear_model.install(app.base, lambda t: api_voice._state.update(text=t), lambda: api_voice._state["stop"]))
    elif b.get("stop") is True:
        api_voice._state["stop"] = True
    elif b.get("drop") is True:
        ear_model.remove(app.base)
    elif b.get("learn"):
        got = my_voice.learn(app.base, _sound(b["learn"]), str(b.get("way") or "more"))
        return {**view(app, req), **got}
    elif b.get("me"):
        my_voice.me(app.base, _sound(b["me"]), b.get("learn") is True)
    elif b.get("forget"):
        my_voice.forget(app.base, str(b["forget"]))
    elif b.get("try"):
        return my_voice.look(app.base, _sound(b["try"]), float(options.Options(app.settings.load())("mine.strict")))
    return view(app, req)


ROUTES = {("GET", "/api/myvoice"): view, ("POST", "/api/myvoice"): post}
