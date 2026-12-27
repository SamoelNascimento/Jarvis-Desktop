# Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE.
"""Gmail app password protected by Windows DPAPI for this signed-in user."""
from __future__ import annotations
import base64
import ctypes
from ctypes import wintypes
import json
import os
from ultron.core.paths import get_config_dir


class Blob(ctypes.Structure):
    _fields_ = [('cbData', wintypes.DWORD), ('pbData', ctypes.POINTER(ctypes.c_ubyte))]


def _dpapi(value: bytes, protect: bool) -> bytes:
    if os.name != 'nt':
        raise RuntimeError('A credencial protegida requer Windows.')
    buffer = (ctypes.c_ubyte * len(value)).from_buffer_copy(value)
    source = Blob(len(value), buffer)
    target = Blob()
    crypt = ctypes.WinDLL('crypt32', use_last_error=True)
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    fn = crypt.CryptProtectData if protect else crypt.CryptUnprotectData
    fn.argtypes = [ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.c_void_p,
                   ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(Blob)]
    fn.restype = wintypes.BOOL
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    kernel.LocalFree.restype = ctypes.c_void_p
    if not fn(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(target)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(target.pbData, target.cbData)
    finally:
        kernel.LocalFree(target.pbData)


def configured() -> bool:
    return (get_config_dir() / 'gmail-protected.json').is_file() or bool(
        os.environ.get('GMAIL_ADDRESS') and os.environ.get('GMAIL_APP_PASSWORD'))


def save(address: str, password: str) -> None:
    payload = json.dumps({'address': address, 'password': password}).encode('utf-8')
    path = get_config_dir() / 'gmail-protected.json'
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps({'dpapi': base64.b64encode(_dpapi(payload, True)).decode('ascii')}), encoding='utf-8')
    os.replace(temporary, path)


def load() -> tuple[str, str]:
    path = get_config_dir() / 'gmail-protected.json'
    if path.is_file():
        value = json.loads(path.read_text(encoding='utf-8'))
        data = json.loads(_dpapi(base64.b64decode(value['dpapi']), False).decode('utf-8'))
        return data['address'], data['password']
    return os.environ.get('GMAIL_ADDRESS', '').strip(), os.environ.get('GMAIL_APP_PASSWORD', '').replace(' ', '').strip()
