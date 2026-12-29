"""Окна, мониторы, буфер обмена, нажатия клавиш и папка «Загрузки» в Windows.

Большая часть перенесена из другого проекта автора (Cateye-dev, MIT).
"""
import base64
import ctypes
import os
import struct
import time
from ctypes import wintypes as W
from pathlib import Path

from .winapi import GUID, MONITORENUMPROC, WNDENUMPROC, crypt32, dwmapi, gdi32, kernel32, ntdll, ole32, shell32, user32

CF_UNICODETEXT, CF_HDROP, CF_DIB = 13, 15, 8
FOLDER_DOWNLOADS = '{374DE290-123F-4565-9164-39C4925E467B}'


def make_dpi_aware():
    """Считать координаты в настоящих пикселях экрана, а не в растянутых. Зовём один раз при запуске."""
    try:
        user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))      # PER_MONITOR_AWARE_V2
    except (AttributeError, OSError):
        pass


def system_scale():
    try:
        return (user32.GetDpiForSystem() or 96) / 96.0
    except AttributeError:
        return 1.0


# --- окна ---

def windows():
    """Все видимые окна верхнего уровня."""
    found = []

    def cb(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            found.append(hwnd)
        return True
    user32.EnumWindows(WNDENUMPROC(cb), 0)
    return found


def desktop_windows():
    """Окна обоев: они лежат внутри служебных окон рабочего стола и среди обычных не видны. Только верхний слой."""
    found = []

    def child(hwnd, _):
        if user32.GetAncestor(hwnd, 1) in tops:                        # GA_PARENT
            found.append(hwnd)
        return True

    def top(hwnd, _):
        if window_class(hwnd) in ('WorkerW', 'Progman'):
            tops.append(hwnd)
            user32.EnumChildWindows(hwnd, inner, 0)
        return True

    tops, inner = [], WNDENUMPROC(child)
    user32.EnumWindows(WNDENUMPROC(top), 0)
    return found


def window_title(hwnd):
    n = user32.GetWindowTextLengthW(hwnd)
    if not n:
        return ''
    buf = ctypes.create_unicode_buffer(n + 1)
    user32.GetWindowTextW(hwnd, buf, n + 1)
    return buf.value


def window_class(hwnd):
    buf = ctypes.create_unicode_buffer(128)
    user32.GetClassNameW(hwnd, buf, 128)
    return buf.value


def window_pid(hwnd):
    pid = W.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


def process_path(pid):
    """Полный путь программы по номеру процесса или пустая строка."""
    h = kernel32.OpenProcess(0x1000, False, pid)                       # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return ''
    try:
        buf, size = ctypes.create_unicode_buffer(1024), W.DWORD(1024)
        return buf.value if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)) else ''
    finally:
        kernel32.CloseHandle(h)


def command_line(pid):
    """Строка, которой запущен процесс, вместе с ключами. Не узнали: пустая."""
    h = kernel32.OpenProcess(0x1000, False, pid)                       # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return ''
    try:
        size = W.ULONG()
        ntdll.NtQueryInformationProcess(h, 60, None, 0, ctypes.byref(size))                # ProcessCommandLineInformation: сколько места нужно
        buf = ctypes.create_string_buffer(size.value + 2)
        if ntdll.NtQueryInformationProcess(h, 60, buf, size, None) or size.value < 16:
            return ''
        length, _, text = struct.unpack_from('HH4xQ', buf)             # UNICODE_STRING: сама строка лежит следом в этом же буфере
        return ctypes.wstring_at(text, length // 2)
    finally:
        kernel32.CloseHandle(h)


def window_exe(hwnd):
    """Имя программы окна маленькими буквами, например msedge.exe."""
    return os.path.basename(process_path(window_pid(hwnd))).lower()


def is_top_window(hwnd):
    return user32.GetAncestor(hwnd, 2) == hwnd                         # GA_ROOT


def window_alive(hwnd):
    return bool(hwnd) and bool(user32.IsWindow(hwnd)) and bool(user32.IsWindowVisible(hwnd))


def window_rect(hwnd):
    """(слева, сверху, справа, снизу) в точках экрана."""
    r = W.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    return r.left, r.top, r.right, r.bottom


def visible_rect(hwnd):
    """То же без невидимой рамки, которую Windows оставляет вокруг окна."""
    r = W.RECT()
    ok = dwmapi.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(r), ctypes.sizeof(r)) == 0 and r.right > r.left
    return (r.left, r.top, r.right, r.bottom) if ok else window_rect(hwnd)


def set_window_bounds(hwnd, rect):
    """Поставить окно так, чтобы его видимые края встали точно в rect (x, y, ширина, высота)."""
    x, y, w, h = (int(v) for v in rect)
    if user32.IsIconic(hwnd) or user32.IsZoomed(hwnd):                 # свёрнутому и развёрнутому размер не поменять
        user32.ShowWindow(hwnd, 9)                                     # SW_RESTORE
    flags = 0x0004 | 0x0010                                            # SWP_NOZORDER | SWP_NOACTIVATE
    user32.SetWindowPos(hwnd, None, x, y, w, h, flags)
    out, seen = window_rect(hwnd), visible_rect(hwnd)
    left, right, down = seen[0] - out[0], out[2] - seen[2], out[3] - seen[3]
    if (left, right, down) != (0, 0, 0) and max(left, right, down) < 40:
        user32.SetWindowPos(hwnd, None, x - left, y, w + left + right, h + down, flags)


def place(hwnd, rect, more=0):
    """То же для обычного окна, которое уже на экране, одним движением. rect: (слева, сверху, справа, снизу)."""
    out, seen = window_rect(hwnd), visible_rect(hwnd)
    left, top, right, bottom = (r + o - s for r, o, s in zip(rect, out, seen))
    user32.SetWindowPos(hwnd, None, left, top, right - left, bottom - top, 0x0004 | 0x0010 | more)


class FLASHWINFO(ctypes.Structure):
    _fields_ = [('cbSize', W.UINT), ('hwnd', W.HWND), ('dwFlags', W.DWORD), ('uCount', W.UINT), ('dwTimeout', W.DWORD)]


def flash(hwnd):
    """Мигнуть кнопкой на панели задач: она останется подсвеченной, пока человек не заглянет в окно."""
    if foreground_window() != hwnd:
        user32.FlashWindowEx(ctypes.byref(FLASHWINFO(ctypes.sizeof(FLASHWINFO), hwnd, 2, 3, 0)))        # FLASHW_TRAY


def show_desktop():
    """Свернуть все окна, как Win+M: посмотреть на обои."""
    user32.PostMessageW(user32.FindWindowW('Shell_TrayWnd', None), 0x0111, 419, 0)                         # WM_COMMAND


def close_window(hwnd):
    """Вежливо закрыть окно, как крестиком."""
    if hwnd and user32.IsWindow(hwnd):
        user32.PostMessageW(hwnd, 0x0010, 0, 0)                        # WM_CLOSE


def foreground_window():
    return user32.GetForegroundWindow() or None


def bring_to_front(hwnd):
    """Вывести окно вперёд. Windows не всегда даёт это фоновой программе, поэтому три попытки: как обычно, через
    поток окна, которое впереди, и после нажатия Alt. Возвращает способ ('plain', 'attach', 'alt') или None."""
    if not window_alive(hwnd):
        return None
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)                                     # SW_RESTORE
    user32.SetForegroundWindow(hwnd)
    if user32.GetForegroundWindow() == hwnd:
        return 'plain'
    fg = user32.GetForegroundWindow()
    mine = kernel32.GetCurrentThreadId()
    other = user32.GetWindowThreadProcessId(fg, None) if fg else 0
    if other and other != mine and user32.AttachThreadInput(mine, other, True):
        try:
            user32.BringWindowToTop(hwnd)
            user32.SetForegroundWindow(hwnd)
        finally:
            user32.AttachThreadInput(mine, other, False)
        if user32.GetForegroundWindow() == hwnd:
            return 'attach'
    send_keys('alt')
    user32.SetForegroundWindow(hwnd)
    if user32.GetForegroundWindow() == hwnd:
        return 'alt'
    return None


# --- мониторы ---

class MONITORINFO(ctypes.Structure):
    _fields_ = [('cbSize', W.DWORD), ('rcMonitor', W.RECT), ('rcWork', W.RECT), ('dwFlags', W.DWORD)]


def monitors():
    """[(весь монитор, область без панели задач)], главный первым. Прямоугольники: левый, верхний, правый, нижний."""
    found = []

    def cb(hmon, _hdc, _rect, _data):
        mi = MONITORINFO(ctypes.sizeof(MONITORINFO))
        if user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
            m, w = mi.rcMonitor, mi.rcWork
            found.append((not mi.dwFlags & 1, (m.left, m.top, m.right, m.bottom), (w.left, w.top, w.right, w.bottom)))
        return True
    user32.EnumDisplayMonitors(None, None, MONITORENUMPROC(cb), 0)
    return [(full, work) for _, full, work in sorted(found, key=lambda f: f[0])]


def work_area(hwnd):
    """Место без панели задач на том мониторе, где это окно: (слева, сверху, справа, снизу)."""
    info = MONITORINFO(ctypes.sizeof(MONITORINFO))
    user32.GetMonitorInfoW(user32.MonitorFromWindow(hwnd, 2), ctypes.byref(info))
    r = info.rcWork
    return r.left, r.top, r.right, r.bottom


# --- буфер обмена ---

def _open_clipboard(owner=None):
    """Буфер бывает занят другой программой долю секунды, поэтому пробуем несколько раз."""
    for _ in range(20):
        if user32.OpenClipboard(owner):
            return True
        time.sleep(0.01)
    return False


def _clip_get(fmt):
    if not user32.IsClipboardFormatAvailable(fmt):
        return None
    h = user32.GetClipboardData(fmt)
    if not h:
        return None
    ptr = kernel32.GlobalLock(h)
    if not ptr:
        return None
    try:
        return ctypes.string_at(ptr, kernel32.GlobalSize(h))
    finally:
        kernel32.GlobalUnlock(h)


def _clip_put(fmt, data):
    h = kernel32.GlobalAlloc(0x0002, len(data))        # GMEM_MOVEABLE; после SetClipboardData память у системы
    if not h:
        return False
    ptr = kernel32.GlobalLock(h)
    if not ptr:
        kernel32.GlobalFree(h)
        return False
    ctypes.memmove(ptr, data, len(data))
    kernel32.GlobalUnlock(h)
    if not user32.SetClipboardData(fmt, h):
        kernel32.GlobalFree(h)
        return False
    return True


def _clip_write(items, owner=None, expected=None):
    """Заменить буфер: items это [(формат, байты)]. True, если всё записалось. С expected (номер буфера, который мы
    видели) пишет, только если буфер с тех пор не менялся (иначе None), и возвращает новый номер. Новый номер читаем
    после CloseClipboard: при закрытии Windows меняет его ещё раз."""
    if not _open_clipboard(owner):
        return False
    try:
        if expected is not None and clipboard_seq() != expected:
            return None
        ok = bool(user32.EmptyClipboard()) and all(_clip_put(fmt, data) for fmt, data in items)
    finally:
        user32.CloseClipboard()
    if not ok:
        return False
    return True if expected is None else clipboard_seq()


def _clip_marks():
    """Пометки «не показывать в истории Win+V» и «не отправлять в облако». Их ставят рядом с паролем менеджеры паролей."""
    return [user32.RegisterClipboardFormatW(name) for name in
            ('ExcludeClipboardContentFromMonitorProcessing', 'CanIncludeInClipboardHistory', 'CanUploadToCloudClipboard')]


def _clip_private():
    """Те же пометки для наших временных вставок, чтобы просьбы и картинки не попадали в историю Win+V и облако."""
    marks = _clip_marks()
    return [(fmt, payload) for fmt, payload in zip(marks, (b'\0', bytes(4), bytes(4))) if fmt]


def clipboard_seq():
    """Номер содержимого буфера: меняется при каждой записи, нашей или чужой."""
    return user32.GetClipboardSequenceNumber()


def clipboard_save():
    """Что лежит в буфере человека: текст, файлы, картинка и пометки к ним. Другие форматы (оформление Word, HTML) Windows
    надёжно сохранить не даёт, они пропадут. None: буфер не открылся."""
    if not _open_clipboard():
        return None
    try:
        marks = [(fmt, _clip_get(fmt) or bytes(4)) for fmt in _clip_marks() if user32.IsClipboardFormatAvailable(fmt)]      # бывают и пустыми
        return [(fmt, data) for fmt in (CF_UNICODETEXT, CF_HDROP, CF_DIB) for data in [_clip_get(fmt)] if data] + marks
    finally:
        user32.CloseClipboard()


def clipboard_restore(saved, owner=None, expected=None):
    """Вернуть то, что сохранил clipboard_save(). None значит «сохранить не удалось», тогда не трогаем."""
    if saved is None:
        return False
    return _clip_write(saved, owner, expected)


def clipboard_text():
    """Текст из буфера: строка, '' если текста нет, None если буфер занят другой программой."""
    if not _open_clipboard():
        return None
    try:
        data = _clip_get(CF_UNICODETEXT)
    finally:
        user32.CloseClipboard()
    if not data:
        return ''
    return data[:len(data) // 2 * 2].decode('utf-16-le', 'replace').split('\0', 1)[0]


def clipboard_set_text(text, owner=None, expected=None):
    text = str(text).encode('utf-16-le', 'replace') + b'\0\0'
    return _clip_write([(CF_UNICODETEXT, text), *_clip_private()], owner, expected)


def clipboard_set_files(paths, owner=None, expected=None):
    """Файлы в буфер, как «Копировать» в Проводнике: структура DROPFILES и пути, в конце двойной ноль."""
    body = ''.join(str(p) + '\0' for p in paths) + '\0'
    head = struct.pack('<IiiII', 20, 0, 0, 0, 1)       # pFiles=20, точка (0,0), fNC=0, fWide=1
    return _clip_write([(CF_HDROP, head + body.encode('utf-16-le', 'surrogatepass')), *_clip_private()], owner, expected)


# --- защита секретов (Windows DPAPI) ---

DPAPI_PREFIX = 'dpapi:'


class DATA_BLOB(ctypes.Structure):
    _fields_ = [('cbData', W.DWORD), ('pbData', ctypes.c_void_p)]


def protect_secret(text):
    """Зашифровать строку через Windows DPAPI (доступна только текущему пользователю на этом компьютере)."""
    if not text:
        return ''
    if not crypt32:
        return str(text)
    raw = str(text).encode('utf-8')
    buf = ctypes.create_string_buffer(raw, len(raw))
    in_blob, out_blob = DATA_BLOB(len(raw), ctypes.cast(buf, ctypes.c_void_p)), DATA_BLOB()
    if not crypt32.CryptProtectData(ctypes.byref(in_blob), 'AnimatedWall', None, None, None, 0x01, ctypes.byref(out_blob)):
        raise OSError(f'CryptProtectData failed: {ctypes.get_last_error()}')
    try:
        protected = ctypes.string_at(out_blob.pbData, out_blob.cbData)
    finally:
        if out_blob.pbData:
            kernel32.LocalFree(out_blob.pbData)
    return DPAPI_PREFIX + base64.b64encode(protected).decode('ascii')


def unprotect_secret(text):
    """Расшифровать строку DPAPI. Обычную (старую незашифрованную) строку возвращает как есть для мягкого перехода."""
    if not isinstance(text, str) or not text:
        return ''
    if not text.startswith(DPAPI_PREFIX):
        return text
    if not crypt32:
        return ''
    try:
        raw = base64.b64decode(text[len(DPAPI_PREFIX):], validate=True)
    except ValueError:
        return ''
    if not raw:
        return ''
    buf = ctypes.create_string_buffer(raw, len(raw))
    in_blob, out_blob = DATA_BLOB(len(raw), ctypes.cast(buf, ctypes.c_void_p)), DATA_BLOB()
    if not crypt32.CryptUnprotectData(ctypes.byref(in_blob), None, None, None, None, 0x01, ctypes.byref(out_blob)):
        return ''
    try:
        return ctypes.string_at(out_blob.pbData, out_blob.cbData).decode('utf-8', 'replace')
    finally:
        if out_blob.pbData:
            kernel32.LocalFree(out_blob.pbData)


# --- клавиши ---

class KEYBDINPUT(ctypes.Structure):
    _fields_ = [('wVk', W.WORD), ('wScan', W.WORD), ('dwFlags', W.DWORD), ('time', W.DWORD),
                ('dwExtraInfo', ctypes.c_size_t)]


class MOUSEINPUT(ctypes.Structure):                    # только ради размера: INPUT должен быть как в Windows
    _fields_ = [('dx', W.LONG), ('dy', W.LONG), ('mouseData', W.DWORD), ('dwFlags', W.DWORD), ('time', W.DWORD),
                ('dwExtraInfo', ctypes.c_size_t)]


class _INPUTU(ctypes.Union):
    _fields_ = [('ki', KEYBDINPUT), ('mi', MOUSEINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [('type', W.DWORD), ('u', _INPUTU)]


VK = {'ctrl': 0x11, 'alt': 0x12, 'shift': 0x10, 'enter': 0x0D, 'esc': 0x1B, 'v': 0x56, 'backspace': 0x08, 'end': 0x23}


def send_keys(combo):
    """Нажать сочетание, например 'ctrl+v' или 'enter': вниз по порядку, вверх в обратном."""
    vks = [VK[k] for k in combo.lower().split('+')]
    seq = [(vk, 0) for vk in vks] + [(vk, 2) for vk in reversed(vks)]  # 2 это KEYEVENTF_KEYUP
    arr = (INPUT * len(seq))()
    for i, (vk, flags) in enumerate(seq):
        arr[i].type = 1                                                # INPUT_KEYBOARD
        arr[i].u.ki = KEYBDINPUT(vk, 0, flags, 0, 0)
    return user32.SendInput(len(seq), arr, ctypes.sizeof(INPUT)) == len(seq)


def key_pressed(name):
    """Клавиша нажата сейчас или её нажимали после прошлой проверки (короткий Esc между шагами не теряется)."""
    return bool(user32.GetAsyncKeyState(VK[name]) & 0x8001)


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [('cbSize', W.UINT), ('dwTime', W.DWORD)]


def idle():
    """Сколько секунд человек не трогал мышь и клавиатуру."""
    last = LASTINPUTINFO(ctypes.sizeof(LASTINPUTINFO), 0)
    user32.GetLastInputInfo(ctypes.byref(last))
    return ((kernel32.GetTickCount() - last.dwTime) & 0xFFFFFFFF) / 1000


# --- папки ---

def known_folder(guid):
    """Путь системной папки. Спрашиваем у Windows: «Загрузки» человек мог перенести на другой диск."""
    out = ctypes.c_void_p()
    if shell32.SHGetKnownFolderPath(ctypes.byref(GUID(guid)), 0, None, ctypes.byref(out)) != 0 or not out.value:
        return None
    try:
        return Path(ctypes.wstring_at(out.value))
    finally:
        ole32.CoTaskMemFree(out)


def downloads_folder():
    return known_folder(FOLDER_DOWNLOADS)


# --- снимок окна ---

class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [('biSize', W.DWORD), ('biWidth', W.LONG), ('biHeight', W.LONG), ('biPlanes', W.WORD),
                ('biBitCount', W.WORD), ('biCompression', W.DWORD), ('biSizeImage', W.DWORD),
                ('biXPelsPerMeter', W.LONG), ('biYPelsPerMeter', W.LONG), ('biClrUsed', W.DWORD),
                ('biClrImportant', W.DWORD)]


def window_image(hwnd):
    """Снимок содержимого одного окна (PIL.Image), даже если его перекрыли другие окна. None: снять не вышло."""
    from PIL import Image
    rc = W.RECT()
    if not user32.GetClientRect(hwnd, ctypes.byref(rc)) or rc.right <= 0 or rc.bottom <= 0:
        return None
    w, h = rc.right, rc.bottom
    screen = user32.GetDC(None)
    dc = gdi32.CreateCompatibleDC(screen)
    bmp = gdi32.CreateCompatibleBitmap(screen, w, h)
    old = gdi32.SelectObject(dc, bmp)
    try:
        if not user32.PrintWindow(hwnd, dc, 1 | 2):                    # PW_CLIENTONLY | PW_RENDERFULLCONTENT
            return None
        info = BITMAPINFOHEADER(ctypes.sizeof(BITMAPINFOHEADER), w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
        data = ctypes.create_string_buffer(w * h * 4)
        if gdi32.GetDIBits(dc, bmp, 0, h, data, ctypes.byref(info), 0) != h:
            return None
        return Image.frombuffer('RGB', (w, h), data, 'raw', 'BGRX', 0, 1).copy()
    finally:
        gdi32.SelectObject(dc, old)
        gdi32.DeleteObject(bmp)
        gdi32.DeleteDC(dc)
        user32.ReleaseDC(None, screen)
