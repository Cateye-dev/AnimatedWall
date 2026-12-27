"""Настоящий буфер обмена Windows, но не тот, что у человека: у каждой оконной станции он свой, и мы заводим отдельную.
Запускает tests/test_chat.py.
"""
import ctypes
import json
import sys
import threading
import time
from ctypes import wintypes as W

user32 = ctypes.WinDLL('user32', use_last_error=True)
user32.CreateWindowStationW.restype, user32.CreateWindowStationW.argtypes = W.HANDLE, [W.LPCWSTR, W.DWORD, W.DWORD, ctypes.c_void_p]
user32.CreateDesktopW.restype, user32.CreateDesktopW.argtypes = W.HANDLE, [W.LPCWSTR, W.LPCWSTR, ctypes.c_void_p, W.DWORD, W.DWORD, ctypes.c_void_p]
user32.GetProcessWindowStation.restype = W.HANDLE
user32.SetProcessWindowStation.argtypes = user32.SetThreadDesktop.argtypes = [W.HANDLE]
user32.GetUserObjectInformationW.argtypes = [W.HANDLE, ctypes.c_int, ctypes.c_void_p, W.DWORD, ctypes.c_void_p]
user32.CreateWindowExW.restype = W.HWND
user32.CreateWindowExW.argtypes = [W.DWORD, W.LPCWSTR, W.LPCWSTR, W.DWORD, *[ctypes.c_int] * 4, W.HWND, W.HANDLE, W.HANDLE, ctypes.c_void_p]
user32.OpenClipboard.argtypes = [W.HWND]
user32.RegisterClipboardFormatW.argtypes, user32.RegisterClipboardFormatW.restype = [W.LPCWSTR], W.UINT


def own_station():
    """Уйти на свою оконную станцию. Не вышло: дальше нельзя, там буфер обмена человека."""
    def name():
        text = ctypes.create_unicode_buffer(200)
        user32.GetUserObjectInformationW(user32.GetProcessWindowStation(), 2, text, 400, None)                 # UOI_NAME
        return text.value
    before = name()
    station = user32.CreateWindowStationW(None, 0, 0x10000000, None)                                           # GENERIC_ALL
    if not station or not user32.SetProcessWindowStation(station) or name() == before:
        raise SystemExit(f'своя оконная станция не вышла: {ctypes.get_last_error()}')
    desk = user32.CreateDesktopW('Default', None, None, 0, 0x10000000, None)
    user32.SetThreadDesktop(desk)
    if not user32.OpenClipboard(None):
        print(json.dumps('заблокирован'))                                                                      # здесь мы одни: занять его некому
        raise SystemExit
    user32.CloseClipboard()
    return desk


def held(desk, seconds):
    """Другая программа открыла буфер и держит его столько секунд. Возвращается, когда уже держит."""
    ready = threading.Event()

    def hold():
        user32.SetThreadDesktop(desk)
        hwnd = user32.CreateWindowExW(0, 'STATIC', 'чужая', 0, 0, 0, 0, 0, None, None, None, None)
        if not user32.OpenClipboard(hwnd):
            raise ctypes.WinError(ctypes.get_last_error())
        ready.set()
        time.sleep(seconds)
        user32.CloseClipboard()
    thread = threading.Thread(target=hold)
    thread.start()
    ready.wait(5)
    return thread


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    desk, out = own_station(), {}
    from animated_wall import desktop, paste
    from animated_wall.loop import Loop
    names = ('ExcludeClipboardContentFromMonitorProcessing', 'CanIncludeInClipboardHistory', 'CanUploadToCloudClipboard')
    marks = [user32.RegisterClipboardFormatW(name) for name in names]

    def there():
        return [desktop.clipboard_text(), *(bool(user32.IsClipboardFormatAvailable(mark)) for mark in marks)]

    def put(text, *more):
        desktop._clip_write([(13, text.encode('utf-16-le') + b'\0\0'), *more])                                 # CF_UNICODETEXT

    def pasted(seconds=0, scale=1.0):
        """Просьба легла в буфер, теперь его пора вернуть человеку. seconds: столько его держит другая программа."""
        run, done = paste.PasteRun(Loop(), 0, 'просьба', on_done=lambda *how: done.append(how)), []
        run.scale = scale
        run.write_clip(desktop.clipboard_set_text, run.text)
        ours, other, start = there(), seconds and held(desk, seconds), time.monotonic()
        run.close()
        run.loop.run(lambda: done, 15)
        took = time.monotonic() - start
        if other:
            other.join()
        return {'ours': ours, 'back': there(), 'took': took, 'lost': getattr(run, 'lost', None), 'same': run.left == desktop.clipboard_seq()}
    put('пароль', (marks[0], b'\0'), (marks[1], bytes(4)), (marks[2], bytes(4)))                              # так копирует менеджер паролей
    out['password'] = pasted()
    put('моё')
    out['usual'] = pasted()
    out['busy'] = pasted(1.5)
    out['stuck'] = pasted(2.5, 0.2)                                                                            # ждать будем секунду, а держат дольше
    print(json.dumps(out, ensure_ascii=False))


if __name__ == '__main__':
    main()
