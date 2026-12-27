"""TELEGRAM: a bot of his own. The app asks Telegram for new messages (long polling), so no door of the PC is open. Only the one person who sent the code is heard, by the number Telegram gives him, and only in the private chat with the bot."""
from __future__ import annotations

import time

from . import telegram_api, way
from .way import Got

FORWARDED = ("forward_origin", "forward_from", "forward_from_chat", "forward_sender_name", "forward_date", "via_bot")      # not written by him


class Way(way.Way):
    id, title = "telegram", "Telegram"
    about = "The quickest: messages, pictures and voice both ways, and buttons for yes and no."
    steps = ("On your phone, get the app Telegram and make an account.",
             "In Telegram, search for @BotFather (with the blue check mark) and send it: /newbot",
             "It asks for a name (any) and a user name (has to end in bot). Then it shows a token: a long line with numbers, a colon and letters.",
             "Put the token in below and switch Telegram on. Then press \"Make the code\" and send the code to your new bot.")
    open = "Telegram's servers can read what you and the bot write to each other: bots have no end-to-end encryption. Send nothing there that they must not see."
    pairing = "Open your bot in Telegram, press Start, and send it this code:"
    fields = ({"id": "token", "label": "Token of the bot", "help": "From BotFather. Who has it can speak as your bot, so give it to nobody. Lost or shown to somebody: send BotFather /revoke and put in the new one.", "secret": True, "hint": "123456789:AA..."},)
    WAIT = 25                                         # seconds Telegram holds the line open until something comes

    def bot(self) -> telegram_api.Bot:
        return telegram_api.Bot(self.secret("token"))

    # ---------- hearing ----------
    def listen(self, stop, got, state) -> None:
        bot = self.bot()
        me = bot.call("getMe")
        state(f"Connected as @{me.get('username')}")
        while not stop.is_set():
            rows = bot.call("getUpdates", seconds=self.WAIT + 20, offset=int(self.keep("offset", 0)) + 1 if self.keep("offset") else None, timeout=self.WAIT, allowed_updates=["message", "callback_query"])
            for u in rows or []:
                if stop.is_set():                     # not marked as read: it comes again when he switches it on
                    return
                if int(u["update_id"]) <= int(self.keep("offset", 0)):
                    continue
                self.keep.put(offset=int(u["update_id"]))      # written down before the work: a crash never does an order twice
                if one := self._one(bot, u):
                    got(one)
            state("")

    def _one(self, bot, u: dict) -> Got | None:
        press, m = u.get("callback_query"), u.get("message")
        who, where = (press or m or {}).get("from") or {}, ((press or {}).get("message") or m or {}).get("chat") or {}
        name = f"{who.get('first_name') or ''} {'@' + who['username'] if who.get('username') else ''} ({who.get('id')})".strip()
        mine = self.keep("user")
        if where.get("type") != "private" or where.get("id") != who.get("id") or not who.get("id"):
            self.keep.stranger(name, "wrote in a group or channel")
            return None
        if mine is None or who["id"] != mine:
            if m and not any(k in m for k in FORWARDED) and self.keep.is_code(str(m.get("text") or "").removeprefix("/start")):
                self.keep.put(user=who["id"], name=name)
                bot.call("sendMessage", chat_id=who["id"], text="Hello. From now on I listen to you here, and to nobody else. Write what is to be done, or /help.")
            elif mine is not None or str((m or {}).get("text") or "") != "/start":      # his own Start before the code is no stranger
                self.keep.stranger(name, "is not the one with the code")
            return None
        if press:
            kind, _, number = str(press.get("data") or "").partition(":")
            bot.call("answerCallbackQuery", callback_query_id=press.get("id"))
            if (at := (press.get("message") or {}).get("message_id")):
                try:
                    bot.call("editMessageReplyMarkup", chat_id=mine, message_id=at)      # the buttons go: one answer for one question
                    bot.call("sendMessage", chat_id=mine, text="Yes." if kind == "y" else "No.", reply_parameters={"message_id": at, "allow_sending_without_reply": True})
                except OSError:
                    pass
            return Got(at=time.time(), answer=(number, kind == "y")) if kind in ("y", "n") else None
        return self._message(bot, m)

    def _message(self, bot, m: dict) -> Got:
        text, his = str(m.get("text") or m.get("caption") or "").strip(), not any(k in m for k in FORWARDED)
        out = Got(text=text if his else "", at=float(m.get("date") or 0), outside=[] if his or not text else [("a message he forwarded", text)])
        if (q := (m.get("quote") or {}).get("text") or (m.get("reply_to_message") or {}).get("text")) and (m.get("external_reply") or (m.get("reply_to_message") or {}).get("from", {}).get("is_bot") is not True):
            out.outside.append(("the message he answers to", str(q)))
        most = int(self.conf.get("most") or telegram_api.FETCH)
        for kind in ("photo", "document", "voice", "audio", "video", "video_note", "animation"):
            f = m.get(kind)
            f = f[-1] if kind == "photo" and f else f      # the biggest one stands last
            if not f or kind == "document" and "animation" in m:
                continue
            name = str(f.get("file_name") or "") or f"{kind}-{m.get('message_id')}" + {"photo": ".jpg", "voice": ".ogg", "audio": ".mp3"}.get(kind, ".mp4")
            try:
                if int(f.get("file_size") or 0) > min(most, telegram_api.FETCH):
                    raise ValueError
                data = bot.fetch(str(f["file_id"]), most)
            except ValueError:
                out.notes.append(f"{name} is too big for this way (at most {min(most, telegram_api.FETCH) // 1_000_000} MB), so it did not come through.")
                continue
            except OSError as exc:
                out.notes.append(f"{name} could not be fetched: {exc}. Please send it once more.")
                continue
            if kind == "voice" and his:
                out.voice = data
            else:
                out.files.append((name, data))
        if not (out.text or out.outside or out.files or out.voice or out.notes):
            out.notes.append("I can not read this kind of message. Text, pictures, files and voice messages work.")
        return out

    # ---------- speaking ----------
    def _to(self) -> int:
        if not (user := self.keep("user")):
            raise way.Later("Nobody is paired yet.", 60)
        return user

    def say(self, text: str, ask: str = "") -> None:
        to, bot, parts = self._to(), self.bot(), way.pieces(way.plain(text), self.LONGEST) or ["(nothing)"]
        for n, part in enumerate(parts):
            last = ask and n == len(parts) - 1
            bot.call("sendMessage", chat_id=to, text=part, link_preview_options={"is_disabled": True},
                     reply_markup={"inline_keyboard": [[{"text": "Yes", "callback_data": f"y:{ask}"}, {"text": "No", "callback_data": f"n:{ask}"}]]} if last else None)

    def file(self, name: str, data: bytes, text: str = "") -> None:
        if len(data) > telegram_api.SEND:
            raise ValueError("Telegram takes files up to 50 MB.")
        picture = name.lower().endswith((".jpg", ".jpeg", ".png", ".webp")) and len(data) <= telegram_api.PICTURE
        try:
            self.bot().upload("sendPhoto" if picture else "sendDocument", "photo" if picture else "document", name, data, chat_id=self._to(), caption=way.plain(text)[:1000])
        except OSError:
            if not picture:
                raise
            self.bot().upload("sendDocument", "document", name, data, chat_id=self._to(), caption=way.plain(text)[:1000])      # a very long picture is no "photo" for Telegram

    def busy(self) -> None:
        self.bot().call("sendChatAction", chat_id=self._to(), action="typing")
