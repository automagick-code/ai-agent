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
        raise OSError(f"Tailscale wants your OK once, for HTTPS. Open this address in the browser and say yes there: {link[0]}")
    if re.search(r"https|cert", said, re.I):
        raise OSError(f"HTTPS is not switched on in your Tailscale. In the browser open {DNS}, and under HTTPS Certificates press Enable HTTPS")
    raise OSError(f"Tailscale did not do it: {' '.join(said.split())[:200] or 'it gave no answer'}")


def unserve(port: int) -> None:
    """What serve() set is taken back."""
    if program():
        ask("serve", f"--https={port}", "off")
