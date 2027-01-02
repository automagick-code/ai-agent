"""E-MAIL: a mailbox of its own for the agent, looked at every few minutes. It writes only to him. What makes a mail count as his stands in mail_trust.py."""
from __future__ import annotations

import email
import email.header
import email.policy
import imaplib
import re
import secrets
import smtplib
import ssl
import time
from email.message import EmailMessage
from email.utils import formatdate, parsedate_to_datetime

from . import kept, mail_text, mail_trust, way
from .way import Got, Later, Wrong

KNOWN = {"gmail.com": ("imap.gmail.com:993", "smtp.gmail.com:465"), "googlemail.com": ("imap.gmail.com:993", "smtp.gmail.com:465"), "gmx.net": ("imap.gmx.net:993", "mail.gmx.net:465"), "gmx.de": ("imap.gmx.net:993", "mail.gmx.net:465"), "gmx.com": ("imap.gmx.com:993", "mail.gmx.com:465"),
         "web.de": ("imap.web.de:993", "smtp.web.de:587"), "yahoo.com": ("imap.mail.yahoo.com:993", "smtp.mail.yahoo.com:465"), "icloud.com": ("imap.mail.me.com:993", "smtp.mail.me.com:587"), "fastmail.com": ("imap.fastmail.com:993", "smtp.fastmail.com:465")}
HERE = ("127.0.0.1", "localhost")
WHOLE, REMEMBER = 26_000_000, 40 * 86400              # bytes of one mail; so long an answer to a mail of the agent counts


class Way(way.Way):
    id, title = "mail", "E-mail"
    about = "Slower: the mailbox is looked at every few minutes. Works with any phone, without another app."
    steps = ("Make a new mailbox only for the agent, not the one you use yourself. Gmail, GMX, Yahoo, iCloud and Fastmail work. Outlook.com does not: it takes no app passwords any more.",
             "Switch on two-step sign-in there and make an \"app password\" (in the security settings of that mailbox). Some providers also want IMAP switched on.",
             "Fill in the boxes below and switch E-mail on. Then press \"Make the code\" and send the code from your own address, as the subject of a mail to the agent's mailbox.")
    open = "Mails go through your provider and the agent's, and both can read them. Send nothing there that they must not see."
    pairing = "Send a mail from your own address to the agent's mailbox, with this code as the subject:"
    fields = ({"id": "mine", "label": "Your address", "help": "Only mails from here are looked at. But an address can be forged, so that alone is never enough: your provider has to confirm the sender (DMARC or DKIM), and the mail needs your secret word or has to be an answer to a mail of the agent.", "hint": "you@example.com"},
              {"id": "address", "label": "Agent mailbox", "help": "A mailbox of its own for the agent. You write to it, and it answers from there.", "hint": "my.agent@example.com"},
              {"id": "password", "label": "App password", "help": "Not the usual password. An app password can be taken back at the provider at any time.", "secret": True, "hint": ""},
              {"id": "word", "label": "Secret word", "help": "At least 8 letters or numbers, no blanks. Write it anywhere in the subject or the text of a new mail; the app takes it out before the model sees the mail. Whoever can read your mails can read it too, so change it now and then.", "secret": True, "hint": ""},
              {"id": "imap", "label": "Incoming server", "help": "IMAP, for reading. Name and port. Empty = the usual one of the big providers.", "free": True, "hint": "imap.example.com:993"},
              {"id": "smtp", "label": "Outgoing server", "help": "SMTP, for sending. Name and port. Empty = the usual one of the big providers.", "free": True, "hint": "smtp.example.com:465"})
    LONGEST = 200_000

    def missing(self) -> str:
        if said := super().missing():
            return said
        if self.conf["mine"].strip().lower() == self.conf["address"].strip().lower():
            return "The agent needs a mailbox of its own, not yours."
        return "" if all(self._server(k)[0] for k in ("imap", "smtp")) else "Fill in the two servers: the app does not know those of this provider."

    def _server(self, kind: str) -> tuple[str, int]:
        text = str(self.conf.get(kind) or "").strip() or KNOWN.get(self.conf["address"].rpartition("@")[2].strip().lower(), ("", ""))[kind == "smtp"]
        host, _, port = text.partition(":")
        return host.strip(), int(port) if port.strip().isdigit() else 993 if kind == "imap" else 465

    # ---------- reading ----------
    def listen(self, stop, got, state) -> None:
        self._now = False
        while not stop.is_set():
            box = self._open()
            try:
                state(f"Looks every {self._minutes()} minutes")
                self._new(box, stop, got)
            except imaplib.IMAP4.error as exc:
                raise OSError(f"the mailbox did not answer as it should ({str(exc)[:120]})") from None
            finally:
                try:
                    box.logout()
                except (OSError, imaplib.IMAP4.error):
                    pass
            end = time.monotonic() + self._minutes() * 60
            while time.monotonic() < end and not self._now and not stop.wait(.5):
                pass
            self._now = False

    def look(self) -> None:
        self._now = True

    def _minutes(self) -> float:
        if self.keep.code() or self.keep("waits", 0) > time.time():      # he sits in front of it, or a question waits for his answer
            return .5
        return float(kept.opt(self.base, self.id)("phone.minutes"))

    def _open(self):
        host, port = self._server("imap")
        try:
            if port == 993 and host not in HERE:
                box = imaplib.IMAP4_SSL(host, port, ssl_context=ssl.create_default_context(), timeout=40)
            else:
                box = imaplib.IMAP4(host, port, timeout=40)
                if host not in HERE:
                    box.starttls(ssl.create_default_context())
        except imaplib.IMAP4.error as exc:
            raise OSError(f"{host}: {str(exc)[:120]}") from None
        except OSError as exc:
            raise OSError(f"{host} could not be reached ({type(exc).__name__})") from None
        try:
            box.login(self.conf["address"].strip(), self.secret("password"))
        except imaplib.IMAP4.abort as exc:
            box.shutdown()
            raise OSError(f"{host}: {str(exc)[:120]}") from None
        except imaplib.IMAP4.error:
            box.shutdown()
            raise Wrong("The mailbox did not take the address and the app password. Look at both, and whether IMAP is switched on there.") from None
        return box

    def _new(self, box, stop, got) -> None:
        box.select("INBOX")
        valid = int((box.response("UIDVALIDITY")[1] or [b"0"])[0] or 0)
        rows = [int(n) for n in (box.uid("SEARCH", None, "ALL" if self.keep("valid") != valid else f"UID {int(self.keep('last', 0)) + 1}:*")[1][0] or b"").split()]
        if self.keep("valid") != valid:               # the first time: what lies there already is not for the agent
            self.keep.put(valid=valid, last=max(rows, default=0))
            return
        for n in sorted(r for r in rows if r > int(self.keep("last", 0))):
            if stop.is_set():
                return
            self.keep.put(last=n)                     # written down before the work: a crash never does an order twice
            if one := self._one(box, str(n)):
                got(one)

    def _fetch(self, box, n: str, what: str) -> bytes:
        rows = box.uid("FETCH", n, what)[1] or []
        return next((r[1] for r in rows if isinstance(r, tuple) and len(r) > 1), b"")

    def _one(self, box, n: str) -> Got | None:
        """First only the head: of a stranger's mail nothing else is ever fetched."""
        size = re.search(rb"RFC822\.SIZE (\d+)", b" ".join(r if isinstance(r, bytes) else r[0] for r in box.uid("FETCH", n, "(RFC822.SIZE)")[1] or [] if r))
        head = email.message_from_bytes(self._fetch(box, n, "(BODY.PEEK[HEADER])"), policy=email.policy.compat32)
        who, domain = mail_trust.sender(head) or "a sender that can not be read", self.conf["mine"].strip().lower().rpartition("@")[2]
        if why := mail_trust.his(head, self.conf["mine"]):
            return self.keep.stranger(who, why)
        ok, by = mail_trust.passed(head, domain, self.keep("server", "") if self.keep("user") else "")
        if not ok:
            return self.keep.stranger(f"{who} (perhaps forged)", by)
        number, known = str(head.get("Message-ID") or "").strip()[:200], self.keep("seen", [])
        if not number or number in known:
            return self.keep.stranger(who, "the same mail came a second time" if number else "a mail without a number of its own")
        self.keep.put(seen=[*known, number][-500:])
        if self.keep("user") != self.conf["mine"].strip().lower():
            if self.keep.is_code(str(email.header.make_header(email.header.decode_header(str(head.get("Subject") or ""))))):
                self.keep.put(user=self.conf["mine"].strip().lower(), name=who, server=by, word_from=time.time())
                self.say("Hello. From now on I listen to your mails. Write what is to be done; a new mail needs your secret word, an answer to one of mine does not.")
            else:
                self.keep.stranger(who, "you are not paired yet: the code was not in the subject")
            return None
        if size and int(size[1]) > WHOLE:
            return Got(at=time.time(), notes=["Your mail is bigger than 25 MB, so I did not read it."])
        return self._his(email.message_from_bytes(self._fetch(box, n, "(BODY.PEEK[])"), policy=email.policy.default), head, who)

    def _his(self, msg, head, who: str) -> Got | None:
        word, sent = self.secret("word"), self.keep("sent", {})
        own, came, files, notes = mail_text.read(msg, int(self.conf.get("most") or WHOLE))
        subject = " ".join(str(msg.get("Subject") or "").split())
        tag = next((t for t in mail_trust.tags(head) if t in sent and sent[t]["at"] > time.time() - REMEMBER), "")
        if not tag and not mail_trust.has_word(f"{subject}\n{own}", word):
            return self.keep.stranger(who, "your secret word was not in it, and it was no answer to a mail of the agent")
        own, subject = mail_trust.without(own, word), mail_trust.without(subject, word)
        try:
            at = parsedate_to_datetime(str(msg.get("Date"))).timestamp()
        except (TypeError, ValueError):
            at = time.time()
        answer = None
        if tag and (ask := sent[tag].get("ask")):
            first = next((x.strip(" .!,").lower() for x in own.splitlines() if x.strip()), "")
            if first in ("yes", "no", "ja", "nein"):
                answer = (ask, first in ("yes", "ja"))
        if not tag and subject and not re.match(r"(?:re|fwd?|aw|wg)\s*:", subject, re.I):
            own = f"{subject}\n{own}".strip()
        return Got(text="" if answer else own, at=at, outside=[("a mail he quoted or forwarded", came)] if came and not tag else [], files=files, notes=notes, answer=answer)

    # ---------- writing ----------
    def _send(self, text: str, ask: str = "", files=()) -> None:
        if not self.keep("user"):
            raise Later("Nobody is paired yet.", 60)
        host, port = self._server("smtp")
        msg, tag, mine = EmailMessage(), secrets.token_hex(16), self.conf["address"].strip()
        first = next((x.strip() for x in text.splitlines() if x.strip()), "a message")
        msg["Subject"] = ("Yes or no? " if ask else "Symphony: ") + (first if len(first) < 70 else first[:67] + "...")
        msg["From"], msg["To"], msg["Date"], msg["Message-ID"] = f"Symphony <{mine}>", self.keep("user"), formatdate(localtime=True), f"<symphony.{tag}@{mine.rpartition('@')[2]}>"
        msg.set_content(text + ("\n\nAnswer this mail with yes or no as the first line." if ask else "") + "\n\n-- \nAnswer this mail to go on. No secret word is needed in an answer.\n")
        for name, data in files:
            msg.add_attachment(data, maintype="application", subtype="octet-stream", filename=name)
        old = {t: r for t, r in self.keep("sent", {}).items() if r["at"] > time.time() - REMEMBER}
        self.keep.put(sent={**dict(list(old.items())[-400:]), tag: {"at": time.time(), "ask": ask}}, **({"waits": time.time() + 3600} if ask else {}))
        try:
            with (smtplib.SMTP_SSL(host, port, timeout=60, context=ssl.create_default_context()) if port == 465 and host not in HERE else smtplib.SMTP(host, port, timeout=60)) as out:
                if port != 465 and host not in HERE:
                    out.starttls(context=ssl.create_default_context())
                if host not in HERE or out.has_extn("auth") or out.ehlo() and out.has_extn("auth"):
                    out.login(mine, self.secret("password"))
                out.send_message(msg)
        except smtplib.SMTPAuthenticationError:
            raise Wrong("The server for sending did not take the address and the app password.") from None
        except (smtplib.SMTPException, OSError) as exc:
            raise OSError(f"{host}: the mail could not be sent ({type(exc).__name__})") from None

    def say(self, text: str, ask: str = "") -> None:
        self._send(way.plain(text), ask)

    def file(self, name: str, data: bytes, text: str = "") -> None:
        if len(data) > 18_000_000:
            raise ValueError("A mail takes files up to about 18 MB.")
        self._send(text or f"The file {name}", files=[(name, data)])
