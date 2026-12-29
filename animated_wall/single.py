"""Одно окно на одну папку обоев. Программу запустили ещё раз: прежнее окно выходит вперёд и открывает файл, если его дали."""
import ctypes
import hashlib
import hmac
import os
import secrets
import time
from ctypes import wintypes as W
from pathlib import Path

from . import desktop
from .winapi import kernel32, user32

SIGN = 0x4157                                          # «AW»: по нему узнаём своё сообщение среди чужих
MOST = 40000                                           # длиннее пути к файлу не бывает
OPEN = 'AnimatedWall'                                  # по нему удаление видит, что программа ещё открыта (tools/installer.iss)
TOKEN_FILE = '.ipc-token'
_TOKENS = {}                                           # hwnd -> секрет текущего запуска для проверки WM_COPYDATA


class COPYDATASTRUCT(ctypes.Structure):
    _fields_ = [('dwData', ctypes.c_size_t), ('cbData', W.DWORD), ('lpData', ctypes.c_void_p)]


def is_unc_or_device(text):
    """Сетевой UNC/SMB-путь (\\\\server\\share, //server/share) или путь к устройству Windows (\\\\.\\, \\\\?\\)."""
    return text.startswith(('\\\\', '//'))


def local_file(text, must_exist=True, allow_relative=False):
    """Проверить, что путь ведёт к обычному локальному файлу на диске, а не к сетевой папке UNC/SMB или устройству.
    Возвращает Path или None."""
    if not isinstance(text, (str, os.PathLike)):
        return None
    raw = os.fspath(text)
    if not raw or any(ord(c) < 32 or ord(c) == 127 for c in raw) or is_unc_or_device(raw):
        return None
    if len(raw) >= 3 and raw[0].isascii() and raw[0].isalpha() and raw[1] == ':' and raw[2] in ('\\', '/'):
        candidate = raw
    elif allow_relative:
        candidate = os.path.abspath(raw)
        if is_unc_or_device(candidate) or not (len(candidate) >= 3 and candidate[0].isascii() and candidate[0].isalpha() and candidate[1] == ':' and candidate[2] in ('\\', '/')):
            return None
    else:
        return None
    path = Path(candidate)
    try:
        if path.is_symlink():
            target = os.readlink(path)
            if is_unc_or_device(target):
                return None
        if must_exist and not path.is_file():
            return None
    except OSError:
        return None
    return path


def name(home):
    return 'AnimatedWall-' + hashlib.sha1(str(Path(home).absolute()).lower().encode()).hexdigest()[:12]


def _token_path(home):
    return Path(home) / TOKEN_FILE


def claim(home):
    """Занять папку обоев. Ответ надо хранить, пока программа работает. None: её уже держит другое наше окно."""
    handle = kernel32.CreateMutexW(None, False, 'Local\\' + name(home))
    if handle and ctypes.get_last_error() == 183:      # ERROR_ALREADY_EXISTS
        kernel32.CloseHandle(handle)
        return None
    return handle or True


def release(handle):
    if handle is not True:
        kernel32.CloseHandle(handle)


def mark(hwnd, home):
    """Пометить окно, чтобы второй запуск его нашёл: заголовок «Animated Wall» бывает и у папки в проводнике."""
    user32.SetPropW(hwnd, name(home), 1)
    kernel32.CreateMutexW(None, False, 'Local\\' + OPEN)       # не закрываем: Windows сделает это сама вместе с программой
    if hwnd:
        token = secrets.token_hex(16)
        _TOKENS[hwnd] = token
        try:
            path = _token_path(home)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(token, encoding='ascii')
        except OSError:
            pass


def unmark(hwnd, home):
    """Убрать секрет окна при закрытии."""
    _TOKENS.pop(hwnd, None)
    try:
        _token_path(home).unlink(missing_ok=True)
    except OSError:
        pass


def enter(home, file=None, seconds=10):
    """Занять папку обоев или вывести вперёд наше окно, которое её держит. Ответ: (что хранить, пока программа работает, вышло ли то
    окно). (None, False): папка занята, а окна так и не видно."""
    end = time.monotonic() + seconds
    while True:                                        # прошлый запуск мог ещё не успеть показаться или как раз закрывается
        held = claim(home)
        shown = not held and wake(home, file)
        if held or shown or time.monotonic() > end:
            return held, shown
        time.sleep(0.1)


def wake(home, file=None):
    """Вывести вперёд уже открытое окно и отдать ему файл. False: его не видно."""
    hwnd = next((h for h in desktop.windows() if user32.GetPropW(h, name(home))), None)
    if not hwnd:
        return False
    safe = local_file(file, allow_relative=True) if file else None
    if safe:
        try:
            token = _token_path(home).read_text(encoding='ascii').strip()
        except OSError:
            token = ''
        if token:
            text = f'{token}\n{safe}'.encode('utf-16-le')
            data = COPYDATASTRUCT(SIGN, len(text), ctypes.cast(ctypes.c_char_p(text), ctypes.c_void_p))
            user32.SendMessageTimeoutW(hwnd, 0x004A, 0, ctypes.addressof(data), 0x0002, 3000, None)               # WM_COPYDATA
    desktop.bring_to_front(hwnd)
    return True


def given(lp, hwnd=None):
    """Путь к файлу из сообщения WM_COPYDATA или None: сообщение чужое, без нашего токена или путь небезопасен."""
    expected = _TOKENS.get(hwnd)
    if not expected:
        return None
    data = ctypes.cast(lp, ctypes.POINTER(COPYDATASTRUCT))[0]
    if data.dwData != SIGN or not 0 < data.cbData <= MOST or not data.lpData or data.cbData % 2:
        return None
    payload = ctypes.string_at(data.lpData, data.cbData).decode('utf-16-le', 'replace')
    token, sep, raw = payload.partition('\n')
    if sep != '\n' or not hmac.compare_digest(token, expected):
        return None
    path = local_file(raw)
    return str(path) if path else None
