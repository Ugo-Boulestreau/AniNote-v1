"""Stockage de la session OAuth avec la protection DPAPI de l'utilisateur Windows."""

import ctypes
from ctypes import wintypes
from hashlib import sha256
from hmac import compare_digest
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import time

from pydantic import ValidationError

from aninote.models.anilist_account import StoredAniListSession
from aninote.storage.database import DEFAULT_DATABASE_PATH


SESSION_PATH = DEFAULT_DATABASE_PATH.with_name("anilist-session.dpapi")
CRYPTPROTECT_UI_FORBIDDEN = 1


class DataBlob(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("data", ctypes.c_void_p)]


def _dpapi(data: bytes, *, encrypt: bool) -> bytes:
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32")
    operation = crypt32.CryptProtectData if encrypt else crypt32.CryptUnprotectData
    operation.argtypes = (
        ctypes.POINTER(DataBlob), ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
        ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(DataBlob),
    )
    operation.restype = wintypes.BOOL
    kernel32.LocalFree.argtypes = (ctypes.c_void_p,)
    kernel32.LocalFree.restype = ctypes.c_void_p

    buffer = ctypes.create_string_buffer(data)
    source = DataBlob(len(data), ctypes.addressof(buffer))
    result = DataBlob()
    if not operation(ctypes.byref(source), None, None, None, None, CRYPTPROTECT_UI_FORBIDDEN, ctypes.byref(result)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(result.data, result.size)
    finally:
        kernel32.LocalFree(result.data)


def hash_session_cookie(cookie: str) -> str:
    return sha256(cookie.encode()).hexdigest()


class AniListSessionStore:
    def __init__(self, path: Path = SESSION_PATH) -> None:
        self.path = path

    def load(self, cookie: str | None) -> StoredAniListSession | None:
        if not cookie:
            return None
        try:
            data = _dpapi(self.path.read_bytes(), encrypt=False)
            session = StoredAniListSession.model_validate_json(data)
        except (OSError, ValidationError):
            return None
        if not compare_digest(session.cookie_hash, hash_session_cookie(cookie)) or session.expires_at <= time():
            return None
        return session

    def save(self, session: StoredAniListSession) -> None:
        encrypted = _dpapi(session.model_dump_json().encode(), encrypt=True)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        file = NamedTemporaryFile(dir=self.path.parent, prefix=".anilist-session-", delete=False)
        temporary = Path(file.name)
        try:
            with file:
                file.write(encrypted)
            temporary.replace(self.path)
        finally:
            temporary.unlink(missing_ok=True)

    def clear(self) -> None:
        self.path.unlink(missing_ok=True)
