"""The pieces of a sentence once more as one, after a pause to think (core/voice_joins.py), and "as I said it". The page asks for it as soon as no new piece waits; before "send it" it is done at once."""
from __future__ import annotations

import contextlib

from core import dictate, dictate_pin, doubts, manner, options, said_aloud, said_orders, tidy, tidy_model, turns, voice, voice_joins


def way(opt, cursor: bool) -> str:
    """How it is cleaned up: "off", "light", "model"."""
    return str(opt("voice.tidy_there" if cursor else "voice.tidy"))


def writer(opt, names: str, cursor: bool):
    """write(raw) makes writing of it; write(raw, False) leaves every um and stutter in."""
    on = way(opt, cursor) != "off"
    return lambda t, tidied=True: said_aloud.write(t, names, opt("voice.write") is True, opt("voice.signs") is True, on and tidied)


def put_behind(opt, names: str, box: str, text: str, goes: bool) -> str:
    """The new text behind the box; the full stop of the pause goes when the sentence goes on."""
    signs = opt("voice.signs") is True
    if goes and (cut := tidy.between(box, text, said_aloud.listed(names))) is not None:
        box, text = cut, said_aloud.low(text.split()[0]) + text[len(text.split()[0]):]
    return said_orders.join(box, text, signs)


def keep(opt, place: str, talk: str, box: str, sound, got: dict, names: str, still: float = 0.0, open_: bool = True, own: str = "") -> dict:
    """After each piece. own: the box as he said it, from the page, for when he changed something by hand meanwhile. Gives what the page needs of it: asis = the whole text as he said it, when that is another one; again = ask for the second listening."""
    cursor, heard = place == "cursor", got.pop("heard", None)
    if heard is None:                                 # an order, or nothing
        old = voice_joins.record(place, box) or (voice_joins.close(place, box, own) if own.strip() and box.strip() else None)
        if got["box"] != box or got["do"]:
            did = said_orders.order(got.get("raw") or "", old["asis"], "", cursor) if old and old["asis"] != box and got["box"] != box else None
            voice_joins.close(place, got["box"], did["box"] if did else old["asis"] if old and got["box"] == box else "")
        w = voice_joins.record(place, got["box"])
        return {**told(opt, w), "again": False} if w else {"asis": "", "doubts": []}
    if not got["text"]:
        return {}
    write, signs = writer(opt, names, cursor), opt("voice.signs") is True
    w = voice_joins.add(place, talk, box, sound, heard, got["box"], lambda before: said_orders.join(before, write(heard, False), signs), got["last"], still, open_ and opt("voice.join") is True, getattr(got.get("raw"), "words", ()), own)
    w.update(sends=got["do"] == "send", model=cursor and way(opt, True) == "model")
    return told(opt, w)


def named(rows: list[dict]) -> str:
    """In another program nothing can be underlined: the line below the message box names them."""
    return f"Typed. Not sure of: {', '.join(d['word'] for d in rows[-4:])}" if rows else ""


def as_said(place: str, box: str, got: dict) -> dict:
    """The order "as I said it": every um and stutter comes back."""
    w = voice_joins.record(place, box)
    return {**got, "do": "", "box": w["asis"] if w else box, "said": "As you said it" if w and w["asis"] != box else "It stands there as you said it"}


def told(opt, w: dict) -> dict:
    """What the page keeps beside the box. doubts: the words of the whole box the listener was not sure of."""
    return {"doubts": doubts.find(w["heard_base"] + w["heard"], w["shown"]) if opt("voice.doubts") is True else [],
            "asis": w["asis"] if not voice_joins.same(w["asis"], w["shown"]) else "", "again": bool(w["wait"] or w.get("model"))}


def by_model(app, text: str, names: str) -> str:
    """The loaded model makes it readable, when it is free: while it works in a chat he would wait too long."""
    state = app.server.status() if getattr(app, "server", None) else {}
    if turns.line():
        tidy_model.last["why"] = "the model is at work"
        return text
    return tidy_model.make(text, state.get("port") if state.get("state") == "ready" else None, said_aloud.listed(names))


def final(app, opt, place: str, names: str) -> dict | None:
    """All pieces as one, and for another program the model behind it when he wants that. None = the quick text is as good as it gets."""
    w = voice_joins._now.get(place)
    if not w or not (w["wait"] or w.get("model")):
        return None
    got = whole(app, opt, w, place, names) if w["wait"] else None
    if w.get("model"):
        w["model"], head = False, w["shown"][:len(w["base"])] if w["shown"].startswith(w["base"]) else ""
        text = w["shown"][len(head):]
        better = by_model(app, text.strip(), names)
        if better != text.strip():
            w["shown"] = head + text[:len(text) - len(text.lstrip())] + better
            w["last"] = voice_joins.tail(better, w["last"])
            got = {"box": w["shown"], "last": w["last"], **told(opt, w)}
    return got


def whole(app, opt, w: dict, place: str, names: str) -> dict | None:
    w["wait"] = False
    bigger = str(opt("voice.second"))
    bigger = bigger if bigger != str(opt("voice.model")) and bigger in voice.models(app.base) else ""
    raw = heard = voice.hear(app.base, voice_joins.whole(w), bigger or str(opt("voice.file") or "") or str(opt("voice.model")), names, "", 0.0, bool(bigger))
    said = said_orders.woke(raw, str(opt("voice.wake") or ""))
    raw = raw if said is None else said
    if opt("voice.orders") is True and (cut := said_orders.ends_with_send(raw)) is not None:
        raw = cut
    elif w.get("sends"):                              # it did not hear "send it" this time: who knows what stands there instead
        return None
    if not voice_joins.fits(raw, w):
        return None
    write, signs = writer(opt, names, place == "cursor"), opt("voice.signs") is True
    text = write(raw)
    if not text:
        return None
    box = put_behind(opt, names, w["base"], text, bool(w["base"].strip()) and way(opt, place == "cursor") != "off" and w.get("goes") is True)
    if w["shown"][:1] == " " and box[:1] not in (" ", "\n"):
        box = " " + box                               # the blank after a click, core/dictate.py _put
    pieces = {doubts.bare(x) for r in w["raws"] for x in r.split()}
    w.update(shown=box, heard=[(x, p if doubts.bare(x) in pieces or not doubts.risky(x) else min(p, .5)) for x, p in getattr(heard, "words", ())], asis=said_orders.join(w["asis_base"], write(raw, False), signs), last=voice_joins.tail(text, w["last"]).replace(said_aloud.CLOSES, '"'))
    return {"box": box, "last": w["last"], **told(opt, w)}


def again(app, req):
    """{box, talk, cursor}: nothing new came, so the sentence is listened to once more as a whole. -> {box, last, asis}, or {} when he changed the text meanwhile."""
    b, opt = req["body"], options.Options(app.settings.load())
    names, talk = str(opt("voice.names") or ""), str(b.get("talk") or "")[:40]
    if b.get("cursor") is not True:
        return (final(app, opt, "agent", names) or {}) if (w := voice_joins.record("agent", str(b.get("box") or ""))) and w["talk"] == talk else {}
    was, _last = dictate.before()
    w = voice_joins.record("cursor", was)
    if not w or w["talk"] != talk:
        return {}
    by, got = w.get("model"), final(app, opt, "cursor", names)
    kept = f"Light clean-up only: {tidy_model.last['why']}" if by and tidy_model.last["why"] else ""
    return {"said": (settle(app, opt, was, got) if got else "") or kept or (named(got["doubts"]) if got else "")}


def tidied(app, req):
    """{text}: the message he is about to send, dictated. -> {text, why}: made readable by the model; the same text with why when that did not work."""
    opt, text = options.Options(app.settings.load()), str(req["body"].get("text") or "")
    if way(opt, False) != "model" or not text.strip():
        return {"text": text, "why": ""}
    new = by_model(app, text.strip(), str(opt("voice.names") or ""))
    return {"text": new, "why": tidy_model.last["why"]}


def other(app, req):
    """{word, cursor}: he clicked on a marked word. -> {words}: his names that sound like it, and what the listener makes of the same sound when it may guess otherwise. The sound is that of the last sentence, still in memory; older ones only get the names."""
    b, opt = req["body"], options.Options(app.settings.load())
    word, names, out = str(b.get("word") or "")[:60], str(opt("voice.names") or ""), []
    out += doubts.near(word, said_aloud.listed(names))
    w = voice_joins._now.get("agent")
    if w and any(w["sounds"]) and any(doubts.bare(x) == doubts.bare(word) for x, _p in w["heard"]):
        for heat in (.4, .8):
            with contextlib.suppress(ValueError):
                out += doubts.instead([x for x, _p in w["heard"]], voice.hear(app.base, voice_joins.whole(w), str(opt("voice.file") or "") or str(opt("voice.model")), "" if heat > .5 else names, "", heat).split(), word)
    return {"words": [x for x in dict.fromkeys(out) if doubts.bare(x) != doubts.bare(word)][:5]}


def settle(app, opt, was: str, got: dict, key: str = "", ago: float = 0.0) -> str:
    """The better text takes the place of the quick one in the other program. "" = all went well."""
    if got["box"] == was and not key:
        return ""
    wrong = dictate.put(dictate.desk(), was, got["box"], got["last"], key, ago, manner.put_way(app.base, dictate.desk(), opt), str(opt("voice.line")))
    stands(wrong or key)
    return wrong


def stands(over) -> None:
    """What stands in the other program now. over: it went wrong, or he pressed Enter: nothing goes on there."""
    if over:
        voice_joins.drop("cursor")
    elif w := voice_joins._now.get("cursor"):
        w["shown"] = dictate._s["box"]


def one_go(app, opt) -> bool:
    """With a kept window or by the clipboard the text is put there once, when it is done, not first quickly and then better."""
    return dictate_pin.on() or manner.put_way(app.base, dictate.desk(), opt) == "paste"


ROUTES = {("POST", "/api/voice/again"): again, ("POST", "/api/voice/tidy"): tidied, ("POST", "/api/voice/other"): other}
