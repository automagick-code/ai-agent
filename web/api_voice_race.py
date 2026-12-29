"""Page Voice, "Which one is best for my voice?" (core/voice_race.py, static/js/voice_race.js)."""
from __future__ import annotations

import base64
import binascii

from core import options, voice_race


def _names(app) -> str:
    return str(options.Options(app.settings.load())("voice.names") or "")


def get(app, req):
    return voice_race.view(app.base, _names(app))


def post(app, req):
    """{sounds: [{text, sound}], keep} | {again: true} with the kept ones | {stop: true} | {forget: true}: the recordings go."""
    b = req["body"]
    if b.get("stop"):
        voice_race._state["stop"] = True
    elif b.get("forget"):
        voice_race.forget(app.base)
    else:
        try:
            rows = voice_race.kept(app.base) if b.get("again") else [{"text": voice_race.spoken(str(r["text"]))[:300], "sound": base64.b64decode(str(r["sound"]), validate=True)} for r in b.get("sounds") or []][:12]
        except (binascii.Error, ValueError, KeyError, TypeError):
            raise ValueError("The sound could not be read.") from None
        voice_race.begin(app.base, rows, _names(app), b.get("keep") is True)
    return get(app, req)


ROUTES = {("GET", "/api/voice/race"): get, ("POST", "/api/voice/race"): post}
