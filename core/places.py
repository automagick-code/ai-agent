"""What kind of place is a file in? Decided from its path alone (and a few short lists), so it costs nothing."""
from __future__ import annotations

import os
import re
from pathlib import Path

_SECRET_NAME = re.compile(r"^(\.env(\..+)?|.*\.(pem|pfx|p12|ppk|kdbx|key)|id_(rsa|dsa|ecdsa|ed25519)|\.git-credentials|\.netrc|_netrc|\.pgpass"
                          r"|mcp\.json|browser_(?:extension_key|line\.json|details\.json)|pair\.json|credentials(\.json|\.xml|\.ini)?|secrets?\.(json|ya?ml|toml|ini|txt)|login data|cookies|key[34]\.db|logins\.json"
                          r"|web data|local state)$", re.I)
_NOT_SECRET = re.compile(r"\.(example|sample|template|dist)$", re.I)
_SECRET_FOLDER = re.compile(r"/(\.ssh|\.gnupg|\.aws|\.azure|\.kube|microsoft/(credentials|protect|vault))(/|$)", re.I)
_WINDOWS = re.compile(r"^[a-z]:/(windows|boot|recovery|\$recycle\.bin|system volume information|efi)(/|$)"
                      r"|^[a-z]:/(bootmgr|pagefile\.sys|hiberfil\.sys|swapfile\.sys|ntldr)$", re.I)
_PROGRAMS = re.compile(r"^[a-z]:/program files( \(x86\))?(/|$)|/appdata/local/programs(/|$)|/steamapps/common(/|$)|^[a-z]:/(gog games|xboxgames)(/|$)", re.I)
_USERDATA = re.compile(r"^[a-z]:/programdata(/|$)|/appdata(/|$)|/saved games(/|$)|/my games(/|$)|/documents/(my games|electronic arts)(/|$)", re.I)
_installed: list[str] | None = None


def plain(path) -> str:
    return str(path).replace("\\", "/")


def installed() -> list[str]:
    """Where Windows says programs are installed (read once)."""
    global _installed
    if _installed is not None:
        return _installed
    found: set[str] = set()
    if os.name == "nt":
        try:
            import winreg
            spot = r"Software\Microsoft\Windows\CurrentVersion\Uninstall"
            for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
                for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
                    try:
                        with winreg.OpenKey(root, spot, 0, winreg.KEY_READ | view) as key:
                            for n in range(winreg.QueryInfoKey(key)[0]):
                                try:
                                    with winreg.OpenKey(key, winreg.EnumKey(key, n)) as one:
                                        found.add(str(winreg.QueryValueEx(one, "InstallLocation")[0]))
                                except OSError:
                                    continue
                    except OSError:
                        continue
        except Exception:                    # never stop the work for this
            pass
    home = plain(Path.home()).lower()
    out = []
    for place in found:
        name = plain(place.strip().strip('"')).rstrip("/").lower()
        if name.count("/") >= 1 and name != home and not home.startswith(name + "/"):      # not a whole drive or the user's folder
            out.append(name)
    _installed = out
    return out


def secret(path) -> bool:
    text = plain(path)
    name = text.rstrip("/").rsplit("/", 1)[-1]
    return bool(_SECRET_FOLDER.search(text) or (_SECRET_NAME.match(name) and not _NOT_SECRET.search(name)))


def system(path) -> str:
    """windows, programs, userdata, or ""."""
    text = plain(path)
    if _WINDOWS.search(text):
        return "windows"
    low = text.lower()
    if _PROGRAMS.search(text) or any(low == p or low.startswith(p + "/") for p in installed()):
        return "programs"
    return "userdata" if _USERDATA.search(text) else ""


def kind(access, path: Path) -> str:
    """One of options.PLACES."""
    if secret(path):
        return "secrets"
    where = system(path)
    inside = any(path == r or r in path.parents for r in access.roots)
    if re.search(r"/appdata/local/temp/", plain(path), re.I) and not inside:
        return "mine"                        # the temporary folder is there to be used
    if where == "windows" or (where and not inside):
        return where
    if access.why_important(path):
        return "important"
    if access.made_it(path):
        return "mine"
    return "project" if inside else "outside"
