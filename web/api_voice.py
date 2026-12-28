"""The microphone in the chat (core/voice.py, static/js/voice.js): is it here, get it (only by his click), sound in, text out."""
from __future__ import annotations

import base64
import binascii
import contextlib
import os
import threading
import time

from core import dictate, dictate_pin, ear_model, my_voice, options, said_aloud, said_orders, say, talking, teach, voice, voice_stay

_state = {"running": False, "text": "", "error": "", "stop": False}
_lock, _one = threading.Lock(), threading.Lock()


def status(app, req):
    if (req.get("query") or {}).get("soon"):                      # he switches the headphones or the microphone on
        opt = options.Options(app.settings.load())
        voice.warm(app.base, str(opt("voice.file") or "") or str(opt("voice.model")))
    if options.Options(app.settings.load())("mine.who") != "all":
        ear_model.warm(app.base)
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
    """{sound, box, last, asleep, spoken, mic, all, talk}. mic: from the microphone button. talk: the number of this conversation (core/voice_stay.py). all: he clicked on "take it in", whoever it was. spoken: what it is reading aloud right now. box: what stands in the message box, last: what the last dictation put there. asleep: only the wake words count.
    -> {text, raw, box, do, said, last}: the box as it is now, what the page still has to do (core/said_orders.py), what he is told. left: what was left out because it was another voice, [[from, to]] in seconds (core/my_voice.py)."""
    b, came = req["body"], time.monotonic()
    try:
        sound = base64.b64decode(str(b.get("sound") or ""), validate=True)
    except (binascii.Error, ValueError):
        raise ValueError("The sound could not be read.") from None
    opt = options.Options(app.settings.load())
    names, box = str(opt("voice.names") or ""), str(b.get("box") or "")
    asleep, spoken = b.get("asleep") is True, str(b.get("spoken") or "")
    left, unsure, more, talk = [], False, {}, str(b.get("talk") or "")[:40]
    who, strict = str(opt("mine.who")), float(opt("mine.strict"))
    if b.get("all") is not True and who != "all" and ear_model.ready(app.base) and not (who == "start" and asleep):
        try:
            got = my_voice.sift(app.base, sound, strict, str(opt("mine.short")), opt("mine.learn") is True, {"talk": f"mic-{came}" if b.get("mic") is True else talk, "again": float(opt("mine.again")) * 60} if who == "start" else None)
            sound, left, unsure = got["sound"], got["left"], got["unsure"]
        except ValueError as exc:                     # it breaks: everything is written down as before, and he is told
            more = {"said": str(exc)}
        if sound is None:                             # nobody he wants to hear: not even written down
            return {"text": "", "raw": "", "box": box, "do": "asleep" if asleep else "", "said": "", "last": str(b.get("last") or ""), "left": [] if asleep else left}
    with _one:
        raw = voice.hear(app.base, sound, str(opt("voice.file") or "") or str(opt("voice.model")), names)
    if unsure and not spoken and raw and said_orders.woke(raw, str(opt("voice.wake") or "")) is None:
        return {"text": "", "raw": "", "box": box, "do": "asleep" if asleep else "", "said": "", "last": str(b.get("last") or ""), "left": [] if asleep else [[0, 0]], "short": raw[:60]}
    if asleep and who == "start" and said_orders.woke(raw, str(opt("voice.wake") or "")) is not None:      # whoever wakes it is the one it stays with
        voice_stay.begin(talk)
        with contextlib.suppress(ValueError):
            my_voice.sift(app.base, sound, strict, "all", stay={"talk": talk, "again": 1e9})
    if b.get("cursor") is True:
        if asleep or spoken or said_orders.woke(raw, str(opt("voice.wake") or "")) is None:
            return {"left": left, **at_cursor(app, opt, raw, names, box, (b.get("ago") if isinstance(b.get("ago"), (int, float)) else 0) + time.monotonic() - came, asleep or bool(spoken))}
        return {**told(app, opt, raw, names, box, "", False), "place": "agent"}      # "hey agent" while he dictates elsewhere: back to the agent
    into = bool(spoken) and not asleep and not unsure and opt("voice.barge") is True and not talking.echo(raw, spoken)      # he talks into its answer
    got = lesson(told(app, opt, raw, names, box, str(b.get("last") or ""), asleep or bool(spoken) and not into), box)
    got = {**got, **({} if got["said"] else more), "left": left}
    return {**got, "raw": raw, "into": into} if spoken and not asleep else got


def lesson(got: dict, box: str) -> dict:
    """While he teaches a job (core/teach.py), words that are no order are his remark to what he does and do not go into the message box."""
    if got["text"] and teach.say(got["text"]):
        return {**got, "text": "", "box": box, "last": "", "do": "", "said": "Noted for the lesson"}
    return got


def at_cursor(app, opt, raw: str, names: str, box: str, ago: float, asleep: bool) -> dict:
    """Dictate anywhere (core/dictate.py): typed into the window in front. The message box of the chat stays as it is. ago: seconds since he ended the sentence."""
    dictate.watch()
    was, last = dictate.before()
    got = told(app, opt, raw, names, was, last, asleep, True)
    out = {**got, "box": box, "last": ""}
    if got["do"] in ("asleep", "sleep", "quiet", "taught"):
        return {**out, "raw": raw}
    if got["do"] in ("cursor", "agent", "pin", "unpin"):
        return {**out, "do": "", "place": got["do"]}
    key = "enter" if got["do"] == "send" else got.get("key", "")
    if got["box"] == was and not key:
        return {**out, "do": ""}
    wrong = dictate.put(dictate.desk(), was, got["box"], got["last"], key, ago, str(opt("voice.put")), str(opt("voice.line")))
    return {**out, "do": "", "said": wrong or got["said"] or "Typed", "missed": bool(wrong), "pin": dictate_pin.name(), "slow": voice.last["way"]}


def pinned(app, req):
    """{on, mine}: his words keep going to one window, or follow his cursor again. mine: the page itself is in front (he clicked the button), so the window behind it is meant."""
    b = req["body"]
    if b.get("on") is True:
        dictate.watch()
        return {"pin": dictate_pin.pin(dictate.desk(), b.get("mine") is True)}
    dictate_pin.drop()
    return {"pin": ""}


def hears(app, req):
    """The small model that hears whether somebody speaks, for static/js/vad.js. Empty when it is not here."""
    file = voice.vad(app.base)
    return {"data": base64.b64encode(file.read_bytes()).decode() if file else ""}


def watching(app, req):
    """The page listens for the cursor, or no longer."""
    dictate.watch(req["body"].get("on") is True)
    return {"ok": True}


def told(app, opt, raw: str, names: str, box: str, last: str, asleep: bool, cursor: bool = False) -> dict:
    out = {"text": "", "raw": raw, "box": box, "do": "", "said": "", "last": last}
    said = said_orders.woke(raw, str(opt("voice.wake") or ""))
    if asleep and said is None:
        return {**out, "raw": "", "do": "asleep"}         # not meant for it: not even shown
    if said is not None:                              # "hey agent, what time is it" also works when it is awake
        out["woke"] = True
        if not said:
            return out
        raw = said
    if opt("voice.orders") is True and (did := said_orders.order(raw, box, last, cursor)):
        if did.get("learn") and did["learn"] not in said_aloud.listed(names):
            app.settings.change(lambda now: {"agent": options.change(now, {"voice.names": f"{names.strip()}\n{did['learn']}".strip()})})
        return {**out, **{k: v for k, v in did.items() if k != "learn"}, "last": ""}
    send = said_orders.ends_with_send(raw) if opt("voice.orders") is True else None
    write, raw = lambda t: said_aloud.write(t, names, opt("voice.write") is True, opt("voice.signs") is True), raw if send is None else send
    if opt("voice.orders") is True and (did := said_orders.mixed(raw, box, last, write, opt("voice.signs") is True)):
        return {**out, **did, "said": "Taken back", "do": "send" if send is not None else ""}
    text = write(raw)
    if text and text in "?!" and box.rstrip().endswith(text):      # the listener had put it there already
        text = ""
    return {**out, "text": text.replace(said_aloud.CLOSES, '"'), "box": said_orders.join(box, text, opt("voice.signs") is True) if text else box, "last": text.replace(said_aloud.CLOSES, '"'), "do": "send" if send is not None else ""}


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


ROUTES = {("GET", "/api/say"): say_get, ("POST", "/api/say"): say_post, ("POST", "/api/voice/drop"): drop, ("GET", "/api/voice"): status, ("POST", "/api/voice/get"): get, ("POST", "/api/voice"): hear, ("POST", "/api/voice/cursor"): watching, ("POST", "/api/voice/pin"): pinned, ("GET", "/api/voice/vad"): hears}
