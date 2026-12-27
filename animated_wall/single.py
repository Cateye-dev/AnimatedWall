"""Одно окно на одну папку обоев. Программу запустили ещё раз: прежнее окно выходит вперёд и открывает файл, если его дали."""
import ctypes
import hashlib
import time
from ctypes import wintypes as W
from pathlib import Path

from . import desktop
from .winapi import kernel32, user32

SIGN = 0x4157                                          # «AW»: по нему узнаём своё сообщение среди чужих
MOST = 40000                                           # длиннее пути к файлу не бывает
OPEN = 'AnimatedWall'                                  # по нему удаление видит, что программа ещё открыта (tools/installer.iss)


class COPYDATASTRUCT(ctypes.Structure):
    _fields_ = [('dwData', ctypes.c_size_t), ('cbData', W.DWORD), ('lpData', ctypes.c_void_p)]


def name(home):
    return 'AnimatedWall-' + hashlib.sha1(str(Path(home).absolute()).lower().encode()).hexdigest()[:12]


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
    if file:
        text = str(Path(file).absolute()).encode('utf-16-le')
        data = COPYDATASTRUCT(SIGN, len(text), ctypes.cast(ctypes.c_char_p(text), ctypes.c_void_p))
        user32.SendMessageTimeoutW(hwnd, 0x004A, 0, ctypes.addressof(data), 0x0002, 3000, None)               # WM_COPYDATA
    desktop.bring_to_front(hwnd)
    return True


def given(lp):
    """Путь к файлу из сообщения WM_COPYDATA или None: сообщение чужое."""
    data = ctypes.cast(lp, ctypes.POINTER(COPYDATASTRUCT))[0]
    if data.dwData != SIGN or not 0 < data.cbData <= MOST or not data.lpData:
        return None
    return ctypes.string_at(data.lpData, data.cbData).decode('utf-16-le', 'replace')
