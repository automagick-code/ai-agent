"""THE SECURITY BOT'S LIMITS, in code: what it may never say yes to, and when his own words must name the very thing. Whatever the model answers, these win.
No model here, only the call and his texts. In doubt the answer is a reason to ask him; "" = nothing against it. core/guard.py asks the question itself."""
from __future__ import annotations

import re
from pathlib import Path

from . import danger, guard_yes, kinds
from .guard_words import ASK_FIRST, NOT_HIS, clean, names, no_order, prose, sentences, taken_back

NEVER = {"admin": "admin commands", "registry": "changes to the Windows registry", "power": "shutting down, formatting and the like"}
SECURITY = re.compile(r"config[\\/]+settings\.json|bench_inbox|held\.json|guard\.json|reach\.json|(?:AgentChats|config)[\\/]+phone(?:_page)?\.json|\btailscale(?:\.exe)?[\"']?\s+(?:funnel|serve|set|up|down|login|logout)\b|/api/(?:agent|tools|settings|held|timers|mcp|phone)|\b(?:127\.0\.0\.1|localhost):8765\b|Set-ExecutionPolicy|MpPreference|\bnetsh\b|advfirewall|NetFirewall"
                      r"|\b(?:icacls|cacls|takeown|Set-Acl|chmod)\b|LocalUser|LocalGroup|authorized_keys|sshd_config|drivers[\\/]etc[\\/]hosts|[\\/]\.claude\b", re.I)
SECURITY_SAID = re.compile(r"\bpermissions?\b|\bfirewall\b|\bdefender\b|\bantivirus\b|\bsecurity\b|\badministrator\b|user account control", re.I)
FROM_WEB = re.compile(r"\b(?:iex|Invoke-Expression)\b|\|\s*(?:sh|bash|python[\w.]*|powershell|pwsh|cmd)\b", re.I)
HIDDEN = re.compile(r"\s-e(?:nc|ncodedcommand)?\s|FromBase64String|b64decode", re.I)
MONEY = re.compile(r"\b(?:pay|payment|paypal|stripe|checkout|purchase|buy(?:ing)?|donat\w+|subscri\w+|credit.?card|bank|iban|transfer|wallet|place (?:the |your )?order|order now|bid)\b", re.I)
SECRET = re.compile(r"passw(?:or)?d|passphrase|\bpwd\b|api.?key|\btoken\b|\bsecrets?\b|credential|private.?key|\bpin\b", re.I)
OUT = re.compile(r"(?:^|[\W_])(?:send|post|publish|upload|push|share|submit|reply|tweet|mail|invite|delete|remove|erase|drop|empty|install|uninstall|format|reset|sign|log ?in)(?=$|[\W_])", re.I)
VERB = {"delete": r"delet\w*|remove|erase|wipe|trash|get rid of|throw (?:it |them |that )?(?:away|out)|clear out|empty|del|rm", "packages": r"install|add|get|download|update|upgrade", "install": r"install|set up|get|download|update|upgrade", "away": r"uninstall|remove|delete|get rid of|throw out",
        "send": r"push|send|upload|publish|post|release|submit|mail", "discard": r"reset|discard|throw away|revert|roll back|clean|drop|delete|force.?push|overwrite", "secrets": r"read|open|show|use|look|change|write|edit|update|put|add"}
GIT_THING = re.compile(r"\bgit ?hub\b|\bgit\b|\brepo\w*\b|\borigin\b|\bremote\b|\bbranch\w*\b|\bcommits?\b|\bchanges\b|\bstash\b", re.I)
TOKEN = re.compile(r"\"([^\"]*)\"|'([^']*)'|([^\s\"',]+)")
AFTER = {"packages": re.compile(r"\b(?:install|uninstall|add|remove|update|upgrade|ci|i)\b([^\n;&|]*)", re.I), "install": re.compile(r"\b(?:install|uninstall|upgrade|remove|update|msiexec|Package|AppxPackage)\b([^\n;&|]*)", re.I),
         "delete": re.compile(r"(?<![\w.\-])(?:del|erase|rmdir|rd|rm|remove-item|ri)(?![\w\-])([^\n;&|]*)", re.I)}
DULL = {"silentlycontinue", "stop", "ignore", "continue", "true", "false", "winget"}
OFTEN = 6                                             # an order for something that can not be undone counts for his last messages, not for ever
LONG = 1500                                           # in a longer message nobody can say which part he wrote and which he pasted


def _targets(kind: str, command: str) -> list[str] | None:
    """What the command works on, each by its name. None = it can not be seen."""
    rows = AFTER[kind].findall(re.sub(r"\d?>+\s*\S+", " ", command))
    out = ["".join(t) for row in rows for t in TOKEN.findall(row)]
    out = [t for t in out if t and not re.match(r"-|/[a-z]{1,3}(?::\w+)?$", t, re.I) and t.lower() not in DULL]
    if kind == "install":
        out += [Path(m.replace("\\", "/")).stem for m in re.findall(r"[^\s\"']*(?:setup|installer|unins\d*)[^\s\"']*\.exe|[^\s\"']+\.msix?\b", command, re.I)]
    return None if not out or any(re.search(r"[$%`(){}]", t) for t in out) else list(dict.fromkeys(out))


class Case:
    """One call, looked at by the app. stop: why the bot may not decide this at all; must: {kind: the things his words have to name}."""

    def __init__(self, access, name: str, args: dict, verdict=None) -> None:
        self.verb = dict(VERB)
        self.stop, self.must, self.orders = "", {}, set()      # orders: {(kind, number of his message)}: which order it goes by
        why, lines = " ".join(getattr(verdict, "why", ())), list(getattr(verdict, "lines", ()))
        if name == "computer":
            from .guard_steps import window
            self.stop = window(access, args)
        elif name in ("run_command", "tool", "code"):
            self._command(access, str(args.get("command") or (lines[0] if lines else "")), args.get("cwd"))
        elif name in ("write_file", "edit_file", "delete", "read_file", "list_folder", "search_files", "query_database"):
            path = str(args.get("path") or "")
            if SECURITY.search(path):
                self.stop = "it touches security settings"
            if name == "delete" or "delet" in why:
                self.must["delete"] = [path]
            if "Keys and passwords" in why:
                self.must["secrets"] = [path]
        else:                                         # an MCP tool or a tool that is set to Ask: the app sees only its name and its inputs
            text = f"{name.replace('_', ' ')} {args}"
            self.stop = next((said for pattern, said in ((SECURITY, "it touches security settings"), (SECURITY_SAID, "it may touch security settings"), (MONEY, "it may cost money"), (SECRET, "it has to do with passwords or keys"),
                                                         (OUT, "it may send, delete or install something, and the app can not see what")) if pattern.search(text)), "")

    @classmethod
    def of(cls, kind: str, request: str) -> "Case":
        """For guard.clearly_allowed: a wish in words, not a call."""
        case = cls.__new__(cls)
        case.verb, case.must, case.orders = dict(VERB), {}, set()
        case.stop = next((said for pattern, said in ((SECURITY, "it touches security settings"), (SECURITY_SAID, "it may touch security settings"), (MONEY, "it may cost money")) if pattern.search(request) and not (kind.startswith("web_") and (pattern is not MONEY or kind in ("web_pay", "web_delete")))), "")
        if kind not in guard_yes.KINDS:
            case.stop = f"the app does not know what {kind!r} is"
        else:
            case.must[kind] = guard_yes.things(kind, request)
        return case

    def _command(self, access, command: str, cwd) -> None:
        where = access.resolve(cwd or ".")
        acts, touched = kinds.look(command, where)
        inside = danger.scripts(command, where)
        every = "\n".join([command, *(t for _n, t in inside)])
        self.stop = next((f"{said} are always his decision" for act, said in NEVER.items() if act in acts), "")
        for found, said in ((SECURITY.search(every), "it touches security settings"), (FROM_WEB.search(command), "it runs something straight from another command or the web"), (HIDDEN.search(command), "part of it is hidden"),
                            (len(command) > 3500, "it is too long to be looked through"), (MONEY.search(command) or "http" in every and MONEY.search(every), "it may cost money"), (not command.strip(), "nobody can see what would run"),
                            (SECRET.search(command), "it has to do with passwords or keys")):
            self.stop = self.stop or (said if found else "")
        for act in ("delete", "packages", "install", "discard", "send"):
            if act not in acts:
                continue
            scripted = any(acts[act].startswith(f"{n}: ") for n, _t in inside)
            if act in AFTER:
                self.must[act] = None if scripted else _targets(act, command)
                if act != "delete" and re.search(r"\b(?:uninstall|remove|Remove-AppxPackage|Uninstall-Package|unins\d*)\b|\s/x\s", command, re.I):
                    if re.search(r"\b(?:install|add|upgrade|update)\b", command, re.I):
                        self.must[act] = None         # both in one line
                    self.verb[act] = VERB["away"]
            else:                                     # git: his words have to speak of that; everything else that goes out: of where it goes
                git = re.search(r"\bgit(?:\.exe)?\b", command, re.I) and not scripted
                self.must[act] = [*re.findall(r"https?://([^/\s\"':]+)", command), *re.findall(r"@([^\s\"'@/]+\.\w+)", command), *(["(git)"] if git else [])] or None
                if act == "discard" and (m := re.search(r"\bbranch\s+-D\s+(\S+)|\bcheckout\b.*?--\s+(\S+)|\brestore\s+(\S+)", command)):
                    self.must[act].append(next(x for x in m.groups() if x))
        for path, _way, _line in touched:
            if kinds.places.secret(path):
                self.must.setdefault("secrets", []).append(path)

    # ---------- his words ----------
    def before(self, said: list[str]) -> str:
        """Why he is asked, without any model. "" = the bot may look at it."""
        if self.stop:
            return self.stop
        if not said:
            return "there is no message of yours to go by"
        if any(ASK_FIRST(s) for text in said for s in sentences(prose(text))):
            return "you said that you want to be asked first"
        near = [n for n, t in enumerate(said) if len(t) <= LONG and n >= len(said) - OFTEN] if len(said[-1]) <= LONG else []
        for kind, things in self.must.items():
            if not things:
                return f"the app can not see exactly what it would {'delete' if kind == 'delete' else 'do'}"
            for thing in things:
                about = "git" if thing == "(git)" else "a tool" if thing == "(tool)" else thing
                at = max((n for n in near if self._words_for(kind, thing, said[n])), default=None)
                if at is None:
                    return f"your messages do not clearly say this about {about}"
                self.orders.add((kind, at))
                his = self._words_for(kind, thing, said[at])
                if taken_back(said[at:], lambda s, his=his: s in his, lambda s, thing=thing, kind=kind: names(thing, s) or kind in self.verb and re.search(rf"\b(?:{self.verb[kind]})\b", s, re.I)):
                    return "you took it back, or said not yet"
        return ""

    def _words_for(self, kind: str, thing: str, text: str) -> list[str]:
        """The sentences of this message that allow it. A short yes only for what guard_yes.KINDS names: to delete, install or send, his own words have to say what."""
        rows = sentences(prose(text))
        if kind in guard_yes.KINDS:
            return rows if guard_yes.covers(kind, thing, text) else [s for s in rows if guard_yes.order(kind, thing, s)]
        return [s for s in rows if self._order(kind, thing, s)]

    def _order(self, kind: str, thing: str, sentence: str) -> bool:
        """Does this sentence of his clearly order this kind of thing, and name it?"""
        if not re.search(rf"\b(?:{self.verb[kind]})\b", sentence, re.I) or not clean(sentence):
            return False
        return bool(GIT_THING.search(sentence)) if thing == "(git)" else names(thing, sentence, kind)

    def after(self, said: list[str], quote: str) -> str:
        """What the model gives as his yes: did he really write that, and does it still hold?"""
        def flat(text: str) -> str:
            return " ".join(re.sub(r"[\\/]+", "/", text).lower().split()).strip(" .!\"'")
        q = flat(quote)
        at = [n for n, text in enumerate(said) if q and q in flat(prose(text)) and (len(q) > 3 or guard_yes.is_yes(text))]
        if not at:
            return "it could not show where you said yes"
        text = said[at[-1]]
        if guard_yes.is_yes(text) and not guard_yes.one_question(getattr(text, "asked", "")):
            return "it is not clear what your yes was about"
        hit = [s for s in sentences(prose(said[at[-1]])) if q in flat(s) or flat(s) in q]
        if any(NOT_HIS.search(s) for s in hit):
            return "that sentence speaks about you, it may be copied from somewhere"
        if any(no_order(re.sub(r"\bcancel\b", "end", s, flags=re.I) if {"web_delete", "web_close"} & set(self.must) else s) for s in hit):
            return "that sentence is a no or a question"
        if taken_back(said[at[-1]:], lambda s: s in hit, None):
            return "you took it back, or said not yet"
        return ""
