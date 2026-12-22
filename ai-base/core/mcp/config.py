"""config/mcp.json, in the shape every project's README uses: {"mcpServers": {"name": {"command": ..., "args": [...], "env": {...}}}}.
Our own extra words in it: seconds (time limit of a call), start_seconds, path (folders for PATH), disabled."""
from __future__ import annotations

import json
import re
import shlex
from pathlib import Path

from ..store import JsonStore

NAME = re.compile(r"[a-z][a-z0-9-]{0,23}")
KEYS = ("command", "args", "env", "cwd", "path", "url", "headers", "type", "seconds", "start_seconds", "disabled", "title")
_BLANK = re.compile(r"<[^<>]{2,60}>|\b(?:your|my)[-_ ]?(?:\w+[-_ ])*(?:key|token|secret|password|id|path|dir)\b|/(?:absolute/)?path/to/|C:\\+path\\+to|x{4,}|\.\.\.$", re.I)


def store(base: Path) -> JsonStore:
    return JsonStore(base / "config" / "mcp.json", {"mcpServers": {}})


def load(base: Path) -> dict[str, dict]:
    rows = store(base).load().get("mcpServers")
    return {str(k): v for k, v in rows.items() if isinstance(v, dict)} if isinstance(rows, dict) else {}


def save(base: Path, rows: dict) -> None:
    store(base).update(mcpServers=rows)


def safe_name(text) -> str:
    """Short and plain: it becomes part of every tool's name."""
    name = re.sub(r"[^a-z0-9]+", "-", str(text or "").lower()).strip("-")
    name = re.sub(r"^(?:mcp-server-|server-|mcp-)|(?:-mcp-server|-mcp|-server)$", "", name) or name
    name = name[:24].strip("-")
    if name and not name[0].isalpha():
        name = ("s-" + name)[:24]
    if not NAME.fullmatch(name):
        raise ValueError("Give the server a short name, such as files or rea.")
    return name


def _lenient(text: str):
    """JSON as people paste it: with // remarks, a comma too many, or without the outer braces."""
    out, i, quote = [], 0, False
    while i < len(text):
        c = text[i]
        if quote:
            out.append(c)
            if c == "\\" and i + 1 < len(text):
                i += 1
                out.append(text[i])
            elif c == '"':
                quote = False
        elif c == '"':
            quote = True
            out.append(c)
        elif text.startswith("//", i):
            i = text.find("\n", i)
            if i < 0:
                break
            continue
        elif text.startswith("/*", i):
            i = text.find("*/", i)
            if i < 0:
                break
            i += 2
            continue
        elif c == "," and re.match(r"\s*(?://[^\n]*\s*)*[}\]]", text[i + 1:]):
            pass
        else:
            out.append(c)
        i += 1
    made = "".join(out).strip().rstrip(",")
    try:
        return json.loads(made)
    except ValueError as first:
        if made.startswith('"'):
            try:
                return json.loads("{" + made + "}")
            except ValueError:
                pass
        raise ValueError(f"This is not complete: {first}. Copy the whole block from the project's page, from the first {{ to the last }}.") from None


def _command_line(text: str) -> list[str]:
    """Windows paths keep their backslashes."""
    return [p[1:-1] if len(p) > 1 and p[0] == p[-1] and p[0] in "\"'" else p for p in shlex.split(text, posix=False)]


def one(conf: dict) -> dict:
    """One server's settings, checked."""
    out = {k: conf[k] for k in KEYS if conf.get(k) not in (None, "", [], {})}
    out |= {"url": conf[k] for k in ("serverUrl", "httpUrl") if conf.get(k) and not out.get("url")}
    if isinstance(out.get("command"), list):          # some programs write the whole line as a list
        out["command"], out["args"] = str(out["command"][0]), [*map(str, out["command"][1:]), *(out.get("args") or [])]
    if bool(out.get("command")) == bool(out.get("url")):
        raise ValueError("A server needs either a command (a program on this PC) or a url (a web address).")
    if out.get("url"):
        out["url"] = str(out["url"]).strip()
        if not re.match(r"https?://[^/\s]+", out["url"], re.I):
            raise ValueError(f"{out['url']} is not a web address (http:// or https://).")
        for word in ("command", "args", "env", "cwd", "path"):
            out.pop(word, None)
    else:
        out["command"] = str(out["command"]).strip().strip('"')
        out.pop("headers", None)
        if not isinstance(out.get("args", []), list):
            raise ValueError("args must be a list: [\"one\", \"two\"].")
        out["args"] = [str(a) for a in out.get("args") or []]
    for word in ("env", "headers"):
        if word in out:
            if not isinstance(out[word], dict):
                raise ValueError(f"{word} must be a block of names and values.")
            out[word] = {str(k): str(v) for k, v in out[word].items()}
            if any("\n" in v or "\r" in v for v in out[word].values()):
                raise ValueError(f"A value in {word} has a line break in it.")
    if "path" in out:
        out["path"] = [str(p) for p in (out["path"] if isinstance(out["path"], list) else str(out["path"]).splitlines()) if str(p).strip()]
    if out.get("type") != "sse":
        out.pop("type", None)
    if conf.get("timeout") and not out.get("seconds"):                      # Cline writes seconds, others milliseconds
        try:
            number = float(conf["timeout"])
            out["seconds"] = number / 1000 if number > 3600 else number
        except (TypeError, ValueError):
            pass
    for word in ("seconds", "start_seconds"):
        if word in out:
            out[word] = seconds(out[word])
    out["disabled"] = bool(out.get("disabled")) or conf.get("enabled") is False
    if not out["disabled"]:
        out.pop("disabled")
    return out


def seconds(value) -> float | int:
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError("The time limit must be a number of seconds.") from None
    if not 1 <= number <= 86400:
        raise ValueError("The time limit must be from 1 to 86400 seconds (a day).")
    return int(number) if number == int(number) else number


def read(text: str, name: str = "") -> dict[str, dict]:
    """What the user pasted: the README's JSON, a web address, a command line, or "claude mcp add ...". -> name -> settings."""
    text = str(text or "").strip().strip("`").strip()
    text = re.sub(r"^json\s*(?=[{\"])", "", text)
    if not text:
        raise ValueError("Paste the block from the project's page first.")
    if text[0] not in "{\"[" or re.match(r'"[^"\n]+"\s+\S', text):
        parts = _command_line(" ".join(text.replace("\\\n", " ").replace("^\n", " ").splitlines()))
        if re.match(r"https?://", parts[0], re.I):
            host = re.sub(r"^https?://(?:www\.|mcp\.|api\.)?", "", parts[0], flags=re.I)
            return {safe_name(name or re.split(r"[./:]", host)[0]): one({"url": parts[0]})}
        if [p.lower() for p in parts[1:3]] == ["mcp", "add"]:
            name, parts = _added(parts[3:], name)
            return {safe_name(name): one(parts)}
        guess = next((p for p in parts[1:] if not p.startswith("-") and p not in ("run", "exec", "-y")), parts[0])
        guess = re.sub(r"@[\d.]+$|@latest$", "", guess.replace("\\", "/")).rsplit("/", 1)[-1]
        return {safe_name(name or re.sub(r"\.\w{1,4}$", "", guess)): one({"command": parts[0], "args": parts[1:]})}
    data = _lenient(text)
    if not isinstance(data, dict):
        raise ValueError("This is not the block of a server. It starts with {\"mcpServers\": ...")
    for key in ("mcpServers", "servers", "context_servers", "mcp"):
        if isinstance(data.get(key), dict) and not (key == "mcp" and ("command" in data[key] or "url" in data[key])):
            data = data[key]
            break
    if isinstance(data.get("servers"), dict):
        data = data["servers"]
    if any(isinstance(data.get(k), (str, list)) for k in ("command", "url", "serverUrl", "httpUrl")):
        return {safe_name(name or data.get("name")): one(data)}
    rows = {k: v for k, v in data.items() if isinstance(v, dict) and any(v.get(x) for x in ("command", "url", "serverUrl", "httpUrl"))}
    if not rows:
        raise ValueError("No server found in this. It needs a command or a url.")
    if name and len(rows) == 1:
        rows = {name: next(iter(rows.values()))}
    out: dict = {}
    for key, conf in rows.items():
        short = safe_name(key)
        if short in out:
            raise ValueError(f"Two servers would be called {short}. Give one of them another name.")
        try:
            out[short] = one(conf)
        except ValueError as exc:
            raise ValueError(f"{key}: {exc}") from None
    return out


def _added(parts: list[str], name: str) -> tuple[str, dict]:
    """claude mcp add [--transport http] [--env K=V] [--header "K: V"] name [--] command args..."""
    env, headers, plain, kind, i = {}, {}, [], "", 0
    while i < len(parts):
        word = parts[i]
        if word == "--":
            plain += parts[i + 1:]
            break
        if word in ("--transport", "-t", "--scope", "-s", "--env", "-e", "--header", "-H") and i + 1 < len(parts) and len(plain) < 2:
            i += 1
            if word in ("--env", "-e"):
                key, _sign, value = parts[i].partition("=")
                env[key] = value
            elif word in ("--header", "-H"):
                key, _sign, value = parts[i].partition(":")
                headers[key.strip()] = value.strip()
            elif word in ("--transport", "-t"):
                kind = parts[i]
        else:
            plain.append(word)
        i += 1
    if len(plain) < 2:
        raise ValueError("This line is not complete: a name and a command (or address) are needed.")
    if re.match(r"https?://", plain[1], re.I):
        return name or plain[0], {"url": plain[1], "headers": headers, "type": kind}
    return name or plain[0], {"command": plain[1], "args": plain[2:], "env": env}


def warnings(conf: dict) -> list[str]:
    """What a README leaves for the reader to fill in."""
    out = []
    spots = [("the arguments", a) for a in conf.get("args") or []] + [(k, v) for w in ("env", "headers") for k, v in (conf.get(w) or {}).items()] + \
            [("the address", conf.get("url") or ""), ("the command", conf.get("command") or "")]
    for where, value in spots:
        if _BLANK.search(str(value)):
            out.append(f"Fill in your own value for {where}: it still says \"{str(value)[:60]}\".")
    url = str(conf.get("url") or "")
    if url.lower().startswith("http://") and not re.match(r"http://(?:localhost|127\.|\[::1\]|192\.168\.|10\.)", url, re.I):
        out.append("This address is not encrypted (http, not https): others on the way can read what is sent.")
    return out


def shown(conf: dict) -> str:
    """What will run, on one line. Without env and headers: they can hold keys."""
    return conf["url"] if conf.get("url") else " ".join(f'"{p}"' if " " in p else p for p in (conf["command"], *(conf.get("args") or [])))
