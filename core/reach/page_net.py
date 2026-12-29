"""How the phone reaches the phone page: `tailscale serve`. The page itself listens on 127.0.0.1 only, so nothing on the net can knock at it, no firewall has to be opened and Windows asks nothing. Tailscale's own program, which keeps a line outward, brings what his own devices ask for, with HTTPS. Never `tailscale funnel`: that would be the whole internet."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

from .. import procs

DNS = "login.tailscale.com/admin/dns"


def program() -> str:
    """Tailscale's own command, "" = it is not on this PC."""
    usual = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Tailscale" / "tailscale.exe"
    return str(usual) if os.name == "nt" and usual.is_file() else shutil.which("tailscale") or ""


def ask(*args: str, seconds: float = 10) -> tuple[bool, str]:
    """(did it work, what it said). It may wait for a click on a web page: then what it said until now."""
    try:
        r = subprocess.run([program(), *args], capture_output=True, timeout=seconds, stdin=subprocess.DEVNULL, creationflags=procs.QUIET)
        return r.returncode == 0, (r.stdout + b"\n" + r.stderr).decode("utf-8", "replace").strip()
    except subprocess.TimeoutExpired as exc:
        return False, ((exc.stdout or b"") + b"\n" + (exc.stderr or b"")).decode("utf-8", "replace").strip()
    except OSError as exc:
        return False, str(exc)


def _json(*args: str) -> dict:
    text = ask(*args)[1]
    try:
        got = json.loads(text[text.index("{"):text.rindex("}") + 1])
        return got if isinstance(got, dict) else {}
    except ValueError:
        return {}


def _name() -> str:
    """This PC's name in his network, like my-pc.tail1234.ts.net. OSError says what he has to click."""
    if not program():
        raise OSError("Tailscale is not on this PC yet. Get it from tailscale.com/download, open it and sign in")
    now = _json("status", "--json")
    if now.get("BackendState") != "Running":
        raise OSError("Tailscale is not connected. Click its icon by the clock and sign in, or press Connect")
    name = str((now.get("Self") or {}).get("DNSName") or "").rstrip(".").lower()
    if not re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)*\.ts\.net", name) or (now.get("CurrentTailnet") or {}).get("MagicDNSEnabled") is False:
        raise OSError(f"Your Tailscale gives out no names yet. In the browser open {DNS} and press Enable MagicDNS")
    return name


def steps() -> list[dict]:
    """How far the setup is, each thing looked at for real: [{text, ok, more, link}]. The first one that is not done is the one he has to do (his word 12-28 23:04)."""
    out = [{"text": "Tailscale is on this PC", "ok": bool(program()), "more": "Get it and open it.", "link": "https://tailscale.com/download"}]
    if not program():
        return out
    now = _json("status", "--json")
    me, net = now.get("Self") or {}, now.get("CurrentTailnet") or {}
    account = str(((now.get("User") or {}).get(str(me.get("UserID"))) or {}).get("LoginName") or net.get("Name") or "")
    out.append({"text": f"This PC is connected{', account ' + account if account else ''}", "ok": now.get("BackendState") == "Running", "more": "Click Tailscale's icon by the clock and sign in, or press Connect.", "link": ""})
    if not out[-1]["ok"]:
        return out
    phones = [str(p.get("HostName") or "phone") for p in (now.get("Peer") or {}).values() if str(p.get("OS")).lower() in ("android", "ios")]
    who = f" Sign in there with {account}, the account of this PC, or it says \"node not found\"." if account else ""
    return [*out, {"text": f"Your phone is connected ({', '.join(phones[:3])})" if phones else "Your phone is connected", "ok": bool(phones), "more": f"Open Tailscale on the phone, sign in with {account or 'the same account'} and switch it on.", "link": ""},
            {"text": "MagicDNS is on", "ok": net.get("MagicDNSEnabled") is not False and str(me.get("DNSName") or "").rstrip(".").endswith(".ts.net"), "more": "On Tailscale's page DNS press Enable MagicDNS." + who, "link": f"https://{DNS}"},
            {"text": "HTTPS is on", "ok": bool(now.get("CertDomains")), "more": "On Tailscale's page DNS, at HTTPS Certificates (all the way down), press Enable HTTPS." + who, "link": f"https://{DNS}"}]


def serve(port: int) -> str:
    """HTTPS at that port, only for his own devices, handed on to 127.0.0.1. Returns the name. OSError says in plain words what is missing."""
    here = f"{(name := _name())}:{port}"
    before = _json("serve", "status", "--json")
    if (before.get("AllowFunnel") or {}).get(here):
        raise OSError(f"Tailscale opens port {port} to the whole internet (Funnel). The phone page never goes there. Take another port below, or switch Funnel off for this one")
    now = (((before.get("Web") or {}).get(here) or {}).get("Handlers") or {})
    if set(now) == {"/"} and now["/"].get("Proxy") == f"http://127.0.0.1:{port}":
        return name                                   # it stands there from the last time
    if now or str(port) in (before.get("TCP") or {}):
        raise OSError(f"Tailscale uses port {port} for something else already. Take another port below")
    ok, said = ask("serve", "--bg", f"--https={port}", f"http://127.0.0.1:{port}", seconds=20)
    if ok:
        return name
    if link := re.search(r"https://login\.tailscale\.com/[\w/?=&.-]+", said):
        raise OSError(f"Tailscale wants your OK once, for HTTPS. Open this address in the browser and say yes there: {link[0].rstrip(".")}")
    if re.search(r"https|cert", said, re.I):
        raise OSError(f"HTTPS is not switched on in your Tailscale. In the browser open {DNS}, and under HTTPS Certificates press Enable HTTPS")
    raise OSError(f"Tailscale did not do it: {' '.join(said.split())[:200] or 'it gave no answer'}")


def unserve(port: int) -> None:
    """What serve() set is taken back."""
    if program():
        ask("serve", f"--https={port}", "off")
