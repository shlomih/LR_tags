"""Keeps the user's Gemini key. On Windows it is encrypted for the signed-in user."""
import ctypes
import os
import sys

from paths import default_path


def key_path():
    return default_path().with_name("gemini_key.bin")


def load():
    """Returns the key, or an empty string if there is none that can be read."""
    try:
        return _protect(key_path().read_bytes(), False).decode("utf-8")
    except (OSError, ValueError):
        return ""


def save(key):
    path = key_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.touch(mode=0o600)
    tmp.write_bytes(_protect(key.encode("utf-8"), True))
    os.replace(tmp, path)


def delete():
    key_path().unlink(missing_ok=True)


def _protect(data, encrypt):
    """Encrypt or decrypt with Windows' own data protection (DPAPI)."""
    if sys.platform != "win32":
        return data

    class Blob(ctypes.Structure):
        _fields_ = [("size", ctypes.c_uint32), ("data", ctypes.c_void_p)]

    crypt, kernel = ctypes.WinDLL("crypt32", use_last_error=True), ctypes.WinDLL("kernel32")
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    buffer = ctypes.create_string_buffer(data, len(data))
    given, result = Blob(len(data), ctypes.cast(buffer, ctypes.c_void_p)), Blob()
    work = crypt.CryptProtectData if encrypt else crypt.CryptUnprotectData
    no_dialogs = 1
    if not work(ctypes.byref(given), None, None, None, None, no_dialogs, ctypes.byref(result)):
        raise OSError(ctypes.get_last_error(), "Windows could not encrypt or decrypt the key")
    try:
        return ctypes.string_at(result.data, result.size)
    finally:
        kernel.LocalFree(result.data)
