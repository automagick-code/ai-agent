"""The microphone in the chat (core/voice.py, static/js/voice.js): is it here, get it (only by his click), sound in, text out."""
from __future__ import annotations

import base64
import binascii
import contextlib
import os
import threading
import time

from core import dictate, dictate_pin, doubts, ear_model, live_text, manner, my_voice, options, said_aloud, said_help, said_orders, shared_model, talking, teach, voice, voice_joins, voice_stay
from . import voice_again

_state = {"running": False, "text": "", "error": "", "stop": False}
_lock, _one = threading.Lock(), threading.Lock()


def status(app, req):
    if (req.get("query") or {}).get("soon"):                      # he switches the headphones or the microphone on
        opt = options.Options(app.settings.load())
        voice.warm(app.base, str(opt("voice.file") or "") or str(opt("voice.model")))
    if options.Options(app.settings.load())("mine.who") != "all":
        ear_model.warm(app.base)
    return {**voice.status(app.base), **{k: _state[k] for k in ("running", "text", "error")}, "send": float(options.Options(app.settings.load())("voice.turn")) > 0, "model": str(options.Options(app.settings.load())("voice.model")), "wake": str(options.Options(app.settings.load())("voice.wake") or ""),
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
    """{sound, box, last, asleep, spoken, mic, all, talk, still, asis}. asis: the box as he said it, word for word. still: seconds of silence at the end of it. mic: from the microphone button. talk: the number of this conversation (core/voice_stay.py). all: he clicked on "take it in", whoever it was. spoken: what it is reading aloud right now. box: what stands in the message box, last: what the last dictation put there. asleep: only the wake words count.
    -> {text, raw, box, do, said, last}: the box as it is now, what the page still has to do (core/said_orders.py), what he is told. asis: the whole box as he said it, ums and all; again: the page asks /api/voice/again when nothing waits. left: what was left out because it was another voice, [[from, to]] in seconds (core/my_voice.py)."""
    b, came = req["body"], time.monotonic()
    try:
        sound = base64.b64decode(str(b.get("sound") or ""), validate=True)
    except (binascii.Error, ValueError):
        raise ValueError("The sound could not be read.") from None
    opt = options.Options(app.settings.load())
    names, box = str(opt("voice.names") or ""), str(b.get("box") or "")
    asleep, spoken = b.get("asleep") is True, str(b.get("spoken") or "")
    if not asleep:                                    # while it only waits for its name, any noise in the room comes here
        shared_model.touched()
    left, unsure, more, talk = [], False, {}, str(b.get("talk") or "")[:40]
    who, strict = str(opt("mine.who")), float(opt("mine.strict"))
    if b.get("all") is not True and who != "all" and ear_model.ready(app.base) and not (who == "start" and asleep):
        try:
            got = my_voice.sift(app.base, sound, strict, str(opt("mine.short")), opt("mine.learn") is True, {"talk": f"mic-{came}" if b.get("mic") is True else talk, "again": float(opt("mine.again")) * 60} if who == "start" else None)
            sound, left, unsure = got["sound"], got["left"], got["unsure"]
        except ValueError as exc:                     # it breaks: everything is written down as before, and he is told
            more = {"said": str(exc)}
        if sound is None:                             # nobody he wants to hear: not even written down
            taken_back(app, opt, b)
            return {"text": "", "raw": "", "box": box, "do": "asleep" if asleep else "", "said": "", "last": str(b.get("last") or ""), "left": [] if asleep else left}
    place, mic = "cursor" if b.get("cursor") is True else "agent", b.get("mic") is True or b.get("all") is True
    still = float(b["still"]) if isinstance(b.get("still"), (int, float)) and not left else 0.0
    with _one:
        raw = voice.hear(app.base, sound, str(opt("voice.file") or "") or str(opt("voice.model")), names, "" if mic or asleep or spoken else voice_joins.prompt(place, talk))
    if unsure and not spoken and raw and said_orders.woke(raw, str(opt("voice.wake") or "")) is None:
        taken_back(app, opt, b)
        return {"text": "", "raw": "", "box": box, "do": "asleep" if asleep else "", "said": "", "last": str(b.get("last") or ""), "left": [] if asleep else [[0, 0]], "short": raw[:60]}
    if asleep and who == "start" and said_orders.woke(raw, str(opt("voice.wake") or "")) is not None:      # whoever wakes it is the one it stays with
        voice_stay.begin(talk)
        with contextlib.suppress(ValueError):
            my_voice.sift(app.base, sound, strict, "all", stay={"talk": talk, "again": 1e9})
    if b.get("cursor") is True:
        if asleep or spoken or said_orders.woke(raw, str(opt("voice.wake") or "")) is None:
            return {"left": left, **at_cursor(app, opt, raw, names, box, (b.get("ago") if isinstance(b.get("ago"), (int, float)) else 0) + time.monotonic() - came, asleep or bool(spoken), str(b.get("live") or ""), sound, talk, still)}
        got = told(app, opt, raw, names, box, "", False)
        got.pop("heard", None)
        return {**got, "place": got["do"] if got["do"] in ("cursor", "pin", "unpin", "mic") else "agent"}      # "hey agent" while he dictates elsewhere: back to the agent
    into = bool(spoken) and not asleep and not unsure and opt("voice.barge") is True and not talking.echo(raw, spoken)      # he talks into its answer
    quiet = asleep or bool(spoken) and not into
    got = lesson(told(app, opt, raw, names, box, str(b.get("last") or ""), quiet, goes=not mic and bool(voice_joins.going("agent", talk, box))), box)
    if got["do"] == "asis":
        got = voice_again.as_said("agent", box, got)
    if got["do"] != "asleep" and not (got["do"] and got["do"] in said_orders.PAGE):
        if got["do"] == "send" and not got["text"] and voice_joins.record("agent", box) and (better := voice_again.final(app, opt, "agent", names)):
            got = {**got, **better}
        else:
            got = {**got, **voice_again.keep(opt, "agent", talk, box, sound, got, names, still, not mic, str(b.get("asis") or ""))}
            if got["do"] == "send" and got.get("again") and (better := voice_again.final(app, opt, "agent", names)):
                got = {**got, **better}
    got.pop("heard", None)
    got = {**got, **({} if got["said"] else more), "left": left}
    return {**got, "raw": raw, "into": into} if spoken and not asleep else got


def taken_back(app, opt, b: dict) -> None:
    """The piece was somebody else's after all: the words that stand there already go again."""
    if b.get("cursor") is True and b.get("live"):
        was, _last = dictate.before()
        there = live_text.end(str(b["live"]), was)
        if there and not there["skip"]:
            dictate.put(dictate.desk(), was, there["base"], "", "", 0, manner.put_way(app.base, dictate.desk(), opt), manner.new_line(app.base, dictate.desk()))


def lesson(got: dict, box: str) -> dict:
    """While he teaches a job (core/teach.py), words that are no order are his remark to what he does and do not go into the message box."""
    if got["text"] and teach.say(got["text"]):
        return {**got, "text": "", "box": box, "last": "", "do": "", "said": "Noted for the lesson"}
    return got


def at_cursor(app, opt, raw: str, names: str, box: str, ago: float, asleep: bool, live: str = "", sound: bytes = b"", talk: str = "", still: float = 0.0) -> dict:
    """Dictate anywhere (core/dictate.py): typed into the window in front. The message box of the chat stays as it is. ago: seconds since he ended the sentence."""
    dictate.watch()
    was, last = dictate.before()
    base = was
    if there := live_text.end(live, was):             # part of it stands there already, written while he talked
        base, last, raw = there["base"], there["last"], doubts.Heard(live_text.rest(raw, there["skip"]), getattr(raw, "words", ()))
    whole = not (there and there["skip"])
    got = told(app, opt, raw, names, base, last, asleep, True, whole and bool(voice_joins.going("cursor", talk, base)))
    if was[:1] == " " and base == "" and got["box"] and got["box"][0] not in " \n":      # the blank after a click, dictate.py put
        got = {**got, "box": " " + got["box"]}
    if got["do"] == "asis":
        got = voice_again.as_said("cursor", base, got)
    if not asleep and got["do"] not in said_orders.PAGE:
        got = {**got, **voice_again.keep(opt, "cursor", talk, base, sound, got, names, still, whole)}
    else:
        got.pop("heard", None)
    if got["do"] == "send" or got.get("again") and voice_again.one_go(app, opt):
        waits = voice_joins.record("cursor", got["box"])
        if waits and (better := voice_again.final(app, opt, "cursor", names)):
            got = {**got, **better}
    out = {**got, "box": box, "last": "", "asis": "", "doubts": []}
    if was != base and got["do"] in ("cursor", "agent", "pin", "unpin", "mic", "sleep", "quiet", "taught", "help", "nohelp"):
        dictate.put(dictate.desk(), was, base, "", "", 0, manner.put_way(app.base, dictate.desk(), opt), manner.new_line(app.base, dictate.desk()))
    if got["do"] in ("asleep", "sleep", "quiet", "taught", "nohelp"):
        return {**out, "raw": raw}
    if got["do"] == "help":
        _front()
        return {**out, "raw": raw}
    if got["do"] in ("cursor", "agent", "pin", "unpin", "mic"):
        return {**out, "do": "", "place": got["do"]}
    key = "enter" if got["do"] == "send" else got.get("key", "")
    if got["box"] == was and not key:
        return {**out, "do": "", **({"said": "Typed"} if there else {})}
    wrong = dictate.put(dictate.desk(), was, got["box"], got["last"], key, ago, manner.put_way(app.base, dictate.desk(), opt), manner.new_line(app.base, dictate.desk()))
    voice_again.stands(wrong or key)
    return {**out, "do": "", "said": wrong or got["said"] or voice_again.named(got.get("doubts") or []) or "Typed", "missed": bool(wrong), "pin": dictate_pin.name(), "slow": voice.last["way"]}


def _front() -> None:
    """He asked for the list while another program is in front: Symphony's window comes forward, else he would not see it."""
    try:
        d = dictate.desk()
        if (mine := next((w["id"] for w in d.windows() if w["title"].startswith("Symphony")), 0)):
            d.focus(mine)
    except (ValueError, OSError, AttributeError):
        pass


def commands(app, req):
    """All spoken orders, or those about one word (core/said_help.py)."""
    return {**said_help.listing(str((req.get("query") or {}).get("of") or "")), "wake": str(options.Options(app.settings.load())("voice.wake") or "hey agent")}


def pinned(app, req):
    """{on, mine}: his words keep going to one window, or follow his cursor again. mine: the page itself is in front (he clicked the button), so the window behind it is meant."""
    b = req["body"]
    if b.get("on") is True:
        dictate.watch()
        name = dictate_pin.back(dictate.desk()) if b.get("same") is True else dictate_pin.pin(dictate.desk(), b.get("mine") is True, str(b.get("name") or "")[:60])
        app.settings.update(pinned=dictate_pin.like())
        return {"pin": name}
    dictate_pin.drop()
    app.settings.update(pinned={})
    return {"pin": "", "before": dictate_pin.last()}


def pin_again(app, req):
    """The page begins to listen: the window he kept last time, when it can be found (his wish 12-27 21:12)."""
    like = app.settings.load().get("pinned")
    return {"pin": dictate_pin.again(dictate.desk(), like) if like and os.name == "nt" else dictate_pin.name(), "before": dictate_pin.last()}


def hears(app, req):
    """The small model that hears whether somebody speaks, for static/js/vad.js. Empty when it is not here."""
    file = voice.vad(app.base)
    return {"data": base64.b64encode(file.read_bytes()).decode() if file else ""}


def watching(app, req):
    """The page listens for the cursor, or no longer."""
    dictate.watch(req["body"].get("on") is True)
    return {"ok": True}


def told(app, opt, raw: str, names: str, box: str, last: str, asleep: bool, cursor: bool = False, goes: bool = False) -> dict:
    """goes: the pieces before may go on in this one (core/voice_joins.py). "heard" in the answer: the words that became text, for the second listening."""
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
    write, raw = voice_again.writer(opt, names, cursor), raw if send is None else send
    if opt("voice.orders") is True and (did := said_orders.mixed(raw, box, last, write, opt("voice.signs") is True)):
        return {**out, **did, "said": "Taken back", "do": "send" if send is not None else ""}
    text = write(raw)
    if text and text in "?!" and box.rstrip().endswith(text):      # the listener had put it there already
        text = ""
    return {**out, "heard": raw, "text": text.replace(said_aloud.CLOSES, '"'), "box": voice_again.put_behind(opt, names, box, text, goes and voice_again.way(opt, cursor) != "off") if text else box, "last": text.replace(said_aloud.CLOSES, '"'), "do": "send" if send is not None else ""}


def drop(app, req):
    """Takes a listening model off the disk."""
    voice.remove(app.base, str(req["body"].get("model") or ""))
    return status(app, req)


ROUTES = {("GET", "/api/voice/commands"): commands, ("POST", "/api/voice/drop"): drop, ("GET", "/api/voice"): status, ("POST", "/api/voice/get"): get, ("POST", "/api/voice"): hear, ("POST", "/api/voice/cursor"): watching, ("POST", "/api/voice/pin"): pinned, ("GET", "/api/voice/pin"): pin_again, ("GET", "/api/voice/vad"): hears}
