"""The microphone in the chat (core/voice.py, static/js/voice.js): is it here, get it (only by his click), sound in, text out."""
from __future__ import annotations

import base64
import binascii
import threading

from core import options, said_aloud, voice

_state = {"running": False, "text": "", "error": "", "stop": False}
_lock, _one = threading.Lock(), threading.Lock()


def status(app, req):
    return {**voice.status(app.base), **{k: _state[k] for k in ("running", "text", "error")}, "send": bool(options.Options(app.settings.load())("voice.send"))}


def get(app, req):
    model = str(req["body"].get("model") or "small")
    if req["body"].get("stop"):
        _state["stop"] = True
        return status(app, req)
    if model not in voice.MODELS:
        raise ValueError("There is no such voice model.")
    with _lock:
        if _state["running"]:
            raise ValueError("A download is running already.")
        _state.update(running=True, text="Starting", error="", stop=False)

    def work():
        try:
            voice.install(app.base, model, lambda t: _state.update(text=t), lambda: _state["stop"])
            app.settings.change(lambda now: {"agent": options.change(now, {"voice.model": model})})
        except Exception as exc:
            _state.update(error=str(exc))
        finally:
            _state.update(running=False, text="")
    threading.Thread(target=work, daemon=True).start()
    return status(app, req)


def hear(app, req):
    try:
        sound = base64.b64decode(str(req["body"].get("sound") or ""), validate=True)
    except (binascii.Error, ValueError):
        raise ValueError("The sound could not be read.") from None
    with _one:
        opt = options.Options(app.settings.load())
        names = str(opt("voice.names") or "")
        raw = voice.hear(app.base, sound, str(opt("voice.model")), names)
        return {"text": said_aloud.write(raw, names, opt("voice.write") is True), "raw": raw}


ROUTES = {("GET", "/api/voice"): status, ("POST", "/api/voice/get"): get, ("POST", "/api/voice"): hear}
