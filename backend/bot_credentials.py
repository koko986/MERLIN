"""Store MERLIN's Telegram token in the current user's Windows Credential Manager."""
import ctypes as c
from ctypes import wintypes as w

TARGET = "MERLIN/Telegram"
api = c.WinDLL("Advapi32", use_last_error=True)


class Credential(c.Structure):
    _fields_ = [("flags", w.DWORD), ("type", w.DWORD), ("name", w.LPWSTR),
                ("comment", w.LPWSTR), ("modified", w.FILETIME), ("size", w.DWORD),
                ("blob", c.c_void_p), ("persist", w.DWORD), ("count", w.DWORD),
                ("attributes", c.c_void_p), ("alias", w.LPWSTR), ("user", w.LPWSTR)]


def load():
    pointer = c.POINTER(Credential)()
    if not api.CredReadW(TARGET, 1, 0, c.byref(pointer)):
        if c.get_last_error() == 1168:
            return ""
        raise OSError("Credential Manager unavailable")
    try:
        entry = pointer.contents
        return c.string_at(entry.blob, entry.size).decode()
    finally:
        api.CredFree(pointer)


def save(token):
    if not token:
        if not api.CredDeleteW(TARGET, 1, 0) and c.get_last_error() != 1168:
            raise OSError("Cannot remove credential")
        return
    blob = c.create_string_buffer(token.encode())
    entry = Credential(type=1, name=TARGET, size=len(token), blob=c.addressof(blob), persist=2)
    if not api.CredWriteW(c.byref(entry), 0):
        raise OSError("Cannot store credential")

