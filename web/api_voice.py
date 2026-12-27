"""The microphone in the chat (core/voice.py, static/js/voice.js): is it here, get it (only by his click), sound in, text out."""
from __future__ import annotations

import base64
import binascii
import os
import threading

from core import options, said_aloud, said_orders, say, talking, voice

_state = {"running": False, "text": "", "error": "", "stop": False}
_lock, _one = threading.Lock(), threading.Lock()


def status(app, req):
    return {**voice.status(app.base), **{k: _state[k] for k in ("running", "text", "error")}, "send": bool(options.Options(app.settings.load())("voice.send")), "model": str(options.Options(app.settings.load())("voice.model")), "wake": str(options.Options(app.settings.load())("voice.wake") or ""),
            **{k: options.Options(app.settings.load())(f"voice.{k}") for k in ("turn", "far", "awake")}}


def get(app, req):
    model = str(req["body"].get("model") or "small")
    if req["body"].get("stop"):
        _state["stop"] = True
        return status(app, req)
    if model not in voice.MODELS:
        raise ValueError("There is no such voice model.")
    def fetch():
        voice.install(app.base, model, lambda t: _state.update(text=t), lambda: _state["stop"])
        app.settings.change(lambda now: {"agent": options.change(now, {"voice.model": model})})
    _begin(fetch)
    return status(app, req)


def _begin(fetch) -> None:
    """One download at a time, on the side."""
    with _lock:
        if _state["running"]:
            raise ValueError("A download is running already.")
        _state.update(running=True, text="Starting", error="", stop=False)

    def work():
        try:
            fetch()
        except Exception as exc:
            _state.update(error=str(exc))
        finally:
            _state.update(running=False, text="")
    threading.Thread(target=work, daemon=True).start()


def hear(app, req):
    """{sound, box, last, asleep, spoken}. spoken: what it is reading aloud right now. box: what stands in the message box, last: what the last dictation put there. asleep: only the wake words count.
    -> {text, raw, box, do, said, last}: the box as it is now, what the page still has to do (core/said_orders.py), what he is told."""
    b = req["body"]
    try:
        sound = base64.b64decode(str(b.get("sound") or ""), validate=True)
    except (binascii.Error, ValueError):
        raise ValueError("The sound could not be read.") from None
    opt = options.Options(app.settings.load())
    names, box = str(opt("voice.names") or ""), str(b.get("box") or "")
    with _one:
        raw = voice.hear(app.base, sound, str(opt("voice.file") or "") or str(opt("voice.model")), names)
    asleep, spoken = b.get("asleep") is True, str(b.get("spoken") or "")
    into = bool(spoken) and not asleep and opt("voice.barge") is True and not talking.echo(raw, spoken)      # he talks into its answer
    got = told(app, opt, raw, names, box, str(b.get("last") or ""), asleep or bool(spoken) and not into)
    return {**got, "raw": raw, "into": into} if spoken and not asleep else got


def told(app, opt, raw: str, names: str, box: str, last: str, asleep: bool) -> dict:
    out = {"text": "", "raw": raw, "box": box, "do": "", "said": "", "last": last}
    said = said_orders.woke(raw, str(opt("voice.wake") or ""))
    if asleep and said is None:
        return {**out, "raw": "", "do": "asleep"}         # not meant for it: not even shown
    if said is not None:                              # "hey agent, what time is it" also works when it is awake
        out["woke"] = True
        if not said:
            return out
        raw = said
    if opt("voice.orders") is True and (did := said_orders.order(raw, box, last)):
        if did.get("learn") and did["learn"] not in said_aloud.listed(names):
            app.settings.change(lambda now: {"agent": options.change(now, {"voice.names": f"{names.strip()}\n{did['learn']}".strip()})})
        return {**out, **{k: v for k, v in did.items() if k != "learn"}, "last": ""}
    send = said_orders.ends_with_send(raw) if opt("voice.orders") is True else None
    text = said_aloud.write(raw if send is None else send, names, opt("voice.write") is True, opt("voice.signs") is True)
    return {**out, "text": text, "box": said_orders.join(box, text, opt("voice.signs") is True) if text else box, "last": text, "do": "send" if send is not None else ""}


def say_get(app, req):
    return {**say.view(app.base), **{k: _state[k] for k in ("running", "text", "error")}}


def say_post(app, req):
    """{text, voice, speaker, speed} -> {wav}; {get: voice}, {remove: voice}, {stop: true} (the download), {windows: true}: Windows' own page for voices."""
    b = req["body"]
    if b.get("windows") is True:
        if os.name == "nt":
            os.startfile("ms-settings:speech")
        return say_get(app, req)
    if b.get("stop") is True:
        _state["stop"] = True
        return say_get(app, req)
    if b.get("remove"):
        say.remove(app.base, str(b["remove"]))
        return say_get(app, req)
    if b.get("get"):
        id_ = str(b["get"])
        _begin(lambda: say.install(app.base, id_, lambda t: _state.update(text=t), lambda: _state["stop"]))
        return say_get(app, req)
    return {"wav": say.speak(app.base, str(b.get("voice") or ""), int(b.get("speaker") or 0), str(b.get("text") or ""), float(b.get("speed") or 1))}


def drop(app, req):
    """Takes a listening model off the disk."""
    voice.remove(app.base, str(req["body"].get("model") or ""))
    return status(app, req)


ROUTES = {("GET", "/api/say"): say_get, ("POST", "/api/say"): say_post, ("POST", "/api/voice/drop"): drop, ("GET", "/api/voice"): status, ("POST", "/api/voice/get"): get, ("POST", "/api/voice"): hear}
