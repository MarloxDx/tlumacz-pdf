"""Bezpieczne przechowywanie kluczy API w sejfie systemu.

* Windows – Menedżer poświadczeń (Credential Manager), przez ctypes,
* macOS   – Pęk kluczy (Keychain), przez narzędzie `security`,
* Linux   – Secret Service (`secret-tool`), jeśli jest zainstalowane.

Gdy sejf jest niedostępny, klucz zostaje w pliku ustawień (jak dawniej),
żeby program dalej działał. Nic tu nie wymaga dodatkowych bibliotek.
"""
import os
import shutil
import subprocess
import sys

SERVICE = "TlumaczPDF"


# ------------------------------------------------------------------ Windows
if os.name == "nt":
    import ctypes
    from ctypes import wintypes

    CRED_TYPE_GENERIC = 1
    CRED_PERSIST_LOCAL_MACHINE = 2

    class _CREDENTIAL(ctypes.Structure):
        _fields_ = [
            ("Flags", wintypes.DWORD),
            ("Type", wintypes.DWORD),
            ("TargetName", wintypes.LPWSTR),
            ("Comment", wintypes.LPWSTR),
            ("LastWritten", wintypes.FILETIME),
            ("CredentialBlobSize", wintypes.DWORD),
            ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)),
            ("Persist", wintypes.DWORD),
            ("AttributeCount", wintypes.DWORD),
            ("Attributes", ctypes.c_void_p),
            ("TargetAlias", wintypes.LPWSTR),
            ("UserName", wintypes.LPWSTR),
        ]

    _adv = ctypes.WinDLL("advapi32", use_last_error=True)
    _adv.CredWriteW.argtypes = [ctypes.POINTER(_CREDENTIAL), wintypes.DWORD]
    _adv.CredWriteW.restype = wintypes.BOOL
    _adv.CredReadW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                               ctypes.POINTER(ctypes.POINTER(_CREDENTIAL))]
    _adv.CredReadW.restype = wintypes.BOOL
    _adv.CredDeleteW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD]
    _adv.CredDeleteW.restype = wintypes.BOOL
    _adv.CredFree.argtypes = [ctypes.c_void_p]
    _adv.CredFree.restype = None

    def _target(name):
        return f"{SERVICE}:{name}"

    def _set(name, value):
        blob = value.encode("utf-16-le")
        buf = (ctypes.c_ubyte * len(blob)).from_buffer_copy(blob)
        cred = _CREDENTIAL()
        cred.Type = CRED_TYPE_GENERIC
        cred.TargetName = _target(name)
        cred.CredentialBlobSize = len(blob)
        cred.CredentialBlob = ctypes.cast(buf, ctypes.POINTER(ctypes.c_ubyte))
        cred.Persist = CRED_PERSIST_LOCAL_MACHINE
        cred.UserName = SERVICE
        return bool(_adv.CredWriteW(ctypes.byref(cred), 0))

    def _get(name):
        p = ctypes.POINTER(_CREDENTIAL)()
        if not _adv.CredReadW(_target(name), CRED_TYPE_GENERIC, 0, ctypes.byref(p)):
            return None
        try:
            c = p.contents
            raw = ctypes.string_at(c.CredentialBlob, c.CredentialBlobSize)
            return raw.decode("utf-16-le")
        finally:
            _adv.CredFree(p)

    def _delete(name):
        _adv.CredDeleteW(_target(name), CRED_TYPE_GENERIC, 0)
        return True

    def available():
        return True

# ------------------------------------------------------------------ macOS
elif sys.platform == "darwin":
    def _run(args, **kw):
        return subprocess.run(["security", *args], capture_output=True, text=True, timeout=10, **kw)

    def _set(name, value):
        # -U = nadpisz istniejący wpis
        r = _run(["add-generic-password", "-U", "-s", SERVICE, "-a", name, "-w", value])
        return r.returncode == 0

    def _get(name):
        r = _run(["find-generic-password", "-s", SERVICE, "-a", name, "-w"])
        if r.returncode != 0:
            return None
        out = r.stdout.rstrip("\n")
        # macOS `security -w` prints UTF-8 bytes as hex when the value contains non-ASCII characters
        if out and len(out) % 2 == 0 and all(c in "0123456789abcdefABCDEF" for c in out):
            try:
                raw = bytes.fromhex(out).decode("utf-8")
                if not raw.isascii():
                    return raw
            except (ValueError, UnicodeDecodeError):
                pass
        return out

    def _delete(name):
        _run(["delete-generic-password", "-s", SERVICE, "-a", name])
        return True

    def available():
        return shutil.which("security") is not None

# ------------------------------------------------------------------ Linux
else:
    def _set(name, value):
        r = subprocess.run(["secret-tool", "store", "--label", f"{SERVICE} {name}",
                            "service", SERVICE, "account", name],
                           input=value, capture_output=True, text=True, timeout=10)
        return r.returncode == 0

    def _get(name):
        r = subprocess.run(["secret-tool", "lookup", "service", SERVICE, "account", name],
                           capture_output=True, text=True, timeout=10)
        return r.stdout if r.returncode == 0 and r.stdout else None

    def _delete(name):
        subprocess.run(["secret-tool", "clear", "service", SERVICE, "account", name],
                       capture_output=True, timeout=10)
        return True

    def available():
        return shutil.which("secret-tool") is not None


# ------------------------------------------------------------------ API
def set_secret(name, value):
    """Zapisuje (albo usuwa, gdy pusty) klucz. Zwraca True, jeśli trafił do sejfu."""
    if not available():
        return False
    try:
        if not value:
            _delete(name)
            return True
        return _set(name, value)
    except Exception:
        return False


def get_secret(name):
    if not available():
        return None
    try:
        return _get(name)
    except Exception:
        return None
