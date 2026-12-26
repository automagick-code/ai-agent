"""Keeps short secrets (keys, passwords) on disk so that only this Windows user on this PC can open them (DPAPI).

seal(text) -> str for a settings file, open_(sealed) -> text. Never log, print or send to the local model what open_ gives.
"""
import base64
import sys

PREFIX = "dpapi:"


class SecretError(Exception):
    """The secret could not be locked or opened. The message never holds the secret."""


def _dpapi(data, lock):
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("n", wintypes.DWORD), ("p", ctypes.POINTER(ctypes.c_char))]

    crypt = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    buf = ctypes.create_string_buffer(data, len(data))
    src, out = Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), Blob()
    call = crypt.CryptProtectData if lock else crypt.CryptUnprotectData
    # 1 = never show a window
    if not call(ctypes.byref(src), None, None, None, None, 1, ctypes.byref(out)):
        raise SecretError("Windows could not %s this secret (error %d)" % ("lock" if lock else "open", ctypes.get_last_error()))
    try:
        return ctypes.string_at(out.p, out.n)
    finally:
        kernel.LocalFree(ctypes.cast(out.p, ctypes.c_void_p))


def _crypt(data, lock):
    if sys.platform != "win32":
        raise SecretError("secrets can only be kept on Windows")
    return _dpapi(data, lock)


def seal(text):
    if not text:
        raise SecretError("nothing to keep")
    return PREFIX + base64.b64encode(_crypt(text.encode("utf-8"), True)).decode("ascii")


def open_(sealed):
    if not isinstance(sealed, str) or not sealed.startswith(PREFIX):
        raise SecretError("this is not a kept secret")
    return _crypt(base64.b64decode(sealed[len(PREFIX):]), False).decode("utf-8")
