"""Функции Windows в одном месте: библиотеки ctypes и типы всех вызываемых функций.

На 64-битной Windows указатели и описатели занимают 64 бита, а ctypes без типов передаёт числа как int (32 бита) и
молча обрезает. Поэтому у каждой функции здесь свои типы. Библиотеки свои (ctypes.WinDLL, а не общий ctypes.windll),
код ошибки читается через ctypes.get_last_error().

Перенесено из другого проекта автора (Cateye-dev, MIT) и сокращено до нужного.
"""
import ctypes
import sys
from ctypes import wintypes as W

IS_WINDOWS = sys.platform == 'win32'
WINFUNCTYPE = getattr(ctypes, 'WINFUNCTYPE', ctypes.CFUNCTYPE)   # не на Windows: только чтобы модуль импортировался

P = ctypes.c_void_p                 # указатель на структуру, буфер или массив; None это NULL
LRESULT = ctypes.c_ssize_t
HRESULT = ctypes.c_long             # код результата без исключения: вызывающий сам сравнивает с 0
HRESULT_RAISE = getattr(ctypes, 'HRESULT', ctypes.c_long)        # отрицательный станет OSError
SIZE_T = ctypes.c_size_t

WNDENUMPROC = WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
WNDPROC = WINFUNCTYPE(LRESULT, W.HWND, W.UINT, W.WPARAM, W.LPARAM)
MONITORENUMPROC = WINFUNCTYPE(W.BOOL, W.HANDLE, W.HDC, ctypes.POINTER(W.RECT), W.LPARAM)
WINEVENTPROC = WINFUNCTYPE(None, W.HANDLE, W.DWORD, W.HWND, W.LONG, W.LONG, W.DWORD, W.DWORD)

# библиотека: функция: (что возвращает, типы аргументов)
SIGNATURES = {
    'user32': {
        'AllowSetForegroundWindow': (W.BOOL, [W.DWORD]),
        'AttachThreadInput': (W.BOOL, [W.DWORD, W.DWORD, W.BOOL]),
        'BringWindowToTop': (W.BOOL, [W.HWND]),
        'CallWindowProcW': (LRESULT, [P, W.HWND, W.UINT, W.WPARAM, W.LPARAM]),
        'CloseClipboard': (W.BOOL, []),
        'CreateWindowExW': (W.HWND, [W.DWORD, W.LPCWSTR, W.LPCWSTR, W.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                     W.HWND, W.HMENU, W.HINSTANCE, P]),
        'DestroyWindow': (W.BOOL, [W.HWND]),
        'DispatchMessageW': (LRESULT, [P]),
        'EmptyClipboard': (W.BOOL, []),
        'EnumDisplayMonitors': (W.BOOL, [W.HDC, P, MONITORENUMPROC, W.LPARAM]),
        'EnableWindow': (W.BOOL, [W.HWND, W.BOOL]),
        'EnumWindows': (W.BOOL, [WNDENUMPROC, W.LPARAM]),
        'EnumChildWindows': (W.BOOL, [W.HWND, WNDENUMPROC, W.LPARAM]),
        'GetAncestor': (W.HWND, [W.HWND, W.UINT]),
        'GetAsyncKeyState': (ctypes.c_short, [ctypes.c_int]),
        'GetLastInputInfo': (W.BOOL, [P]),
        'GetClassNameW': (ctypes.c_int, [W.HWND, W.LPWSTR, ctypes.c_int]),
        'GetClientRect': (W.BOOL, [W.HWND, P]),
        'GetClipboardData': (W.HANDLE, [W.UINT]),
        'GetClipboardSequenceNumber': (W.DWORD, []),
        'GetDC': (W.HDC, [W.HWND]),
        'GetDpiForSystem': (W.UINT, []),
        'GetDpiForWindow': (W.UINT, [W.HWND]),
        'GetForegroundWindow': (W.HWND, []),
        'GetMonitorInfoW': (W.BOOL, [W.HANDLE, P]),
        'GetSystemMetricsForDpi': (ctypes.c_int, [ctypes.c_int, W.UINT]),
        'GetWindow': (W.HWND, [W.HWND, W.UINT]),
        'GetWindowLongPtrW': (LRESULT, [W.HWND, ctypes.c_int]),
        'GetWindowPlacement': (W.BOOL, [W.HWND, P]),
        'GetWindowRect': (W.BOOL, [W.HWND, P]),
        'GetWindowTextLengthW': (ctypes.c_int, [W.HWND]),
        'GetWindowTextW': (ctypes.c_int, [W.HWND, W.LPWSTR, ctypes.c_int]),
        'GetWindowThreadProcessId': (W.DWORD, [W.HWND, P]),
        'IsClipboardFormatAvailable': (W.BOOL, [W.UINT]),
        'IsIconic': (W.BOOL, [W.HWND]),
        'IsWindow': (W.BOOL, [W.HWND]),
        'IsWindowEnabled': (W.BOOL, [W.HWND]),
        'IsWindowVisible': (W.BOOL, [W.HWND]),
        'IsZoomed': (W.BOOL, [W.HWND]),
        'FlashWindowEx': (W.BOOL, [P]),
        'MonitorFromWindow': (W.HANDLE, [W.HWND, W.DWORD]),
        'OpenClipboard': (W.BOOL, [W.HWND]),
        'PeekMessageW': (W.BOOL, [P, W.HWND, W.UINT, W.UINT, W.UINT]),
        'PostMessageW': (W.BOOL, [W.HWND, W.UINT, W.WPARAM, W.LPARAM]),
        'SendMessageW': (ctypes.c_ssize_t, [W.HWND, W.UINT, W.WPARAM, W.LPARAM]),
        'SendMessageTimeoutW': (LRESULT, [W.HWND, W.UINT, W.WPARAM, W.LPARAM, W.UINT, W.UINT, P]),
        'SetPropW': (W.BOOL, [W.HWND, W.LPCWSTR, W.HANDLE]),
        'GetPropW': (W.HANDLE, [W.HWND, W.LPCWSTR]),
        'MessageBoxW': (ctypes.c_int, [W.HWND, W.LPCWSTR, W.LPCWSTR, W.UINT]),
        'FindWindowExW': (W.HWND, [W.HWND, W.HWND, W.LPCWSTR, W.LPCWSTR]),
        'FindWindowW': (W.HWND, [W.LPCWSTR, W.LPCWSTR]),
        'PrintWindow': (W.BOOL, [W.HWND, W.HDC, W.UINT]),
        'ReleaseDC': (ctypes.c_int, [W.HWND, W.HDC]),
        'SendInput': (W.UINT, [W.UINT, P, ctypes.c_int]),
        'RegisterClipboardFormatW': (W.UINT, [W.LPCWSTR]),
        'SetClipboardData': (W.HANDLE, [W.UINT, W.HANDLE]),
        'SetForegroundWindow': (W.BOOL, [W.HWND]),
        'SetProcessDpiAwarenessContext': (W.BOOL, [W.HANDLE]),
        'SetWindowLongPtrW': (LRESULT, [W.HWND, ctypes.c_int, P]),
        'SetWindowPlacement': (W.BOOL, [W.HWND, P]),
        'SetWindowPos': (W.BOOL, [W.HWND, W.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, W.UINT]),
        'SetWinEventHook': (W.HANDLE, [W.DWORD, W.DWORD, W.HMODULE, WINEVENTPROC, W.DWORD, W.DWORD, W.DWORD]),
        'ShowWindow': (W.BOOL, [W.HWND, ctypes.c_int]),
        'ShowWindowAsync': (W.BOOL, [W.HWND, ctypes.c_int]),
        'SetTimer': (ctypes.c_size_t, [W.HWND, ctypes.c_size_t, W.UINT, ctypes.c_void_p]),
        'KillTimer': (W.BOOL, [W.HWND, ctypes.c_size_t]),
        'UnhookWinEvent': (W.BOOL, [W.HANDLE]),
        'UpdateLayeredWindow': (W.BOOL, [W.HWND, W.HDC, P, P, W.HDC, P, W.DWORD, P, W.DWORD]),
    },
    'dwmapi': {
        'DwmGetWindowAttribute': (HRESULT, [W.HWND, W.DWORD, P, W.DWORD]),
        'DwmSetWindowAttribute': (HRESULT, [W.HWND, W.DWORD, P, W.DWORD]),
    },
    'gdi32': {
        'CreateCompatibleBitmap': (W.HBITMAP, [W.HDC, ctypes.c_int, ctypes.c_int]),
        'CreateCompatibleDC': (W.HDC, [W.HDC]),
        'CreateDIBSection': (W.HBITMAP, [W.HDC, P, W.UINT, P, W.HANDLE, W.DWORD]),
        'DeleteDC': (W.BOOL, [W.HDC]),
        'DeleteObject': (W.BOOL, [W.HGDIOBJ]),
        'GetDIBits': (ctypes.c_int, [W.HDC, W.HBITMAP, W.UINT, W.UINT, P, P, W.UINT]),
        'SelectObject': (W.HGDIOBJ, [W.HDC, W.HGDIOBJ]),
    },
    'kernel32': {
        'GetTickCount': (W.DWORD, []),
        'CloseHandle': (W.BOOL, [W.HANDLE]),
        'CreateMutexW': (W.HANDLE, [P, W.BOOL, W.LPCWSTR]),
        'GetCurrentThreadId': (W.DWORD, []),
        'GlobalAlloc': (W.HANDLE, [W.UINT, SIZE_T]),
        'GlobalFree': (W.HANDLE, [W.HANDLE]),
        'GlobalLock': (W.LPVOID, [W.HANDLE]),
        'GlobalSize': (SIZE_T, [W.HANDLE]),
        'GlobalUnlock': (W.BOOL, [W.HANDLE]),
        'LocalFree': (P, [P]),
        'OpenProcess': (W.HANDLE, [W.DWORD, W.BOOL, W.DWORD]),
        'QueryFullProcessImageNameW': (W.BOOL, [W.HANDLE, W.DWORD, W.LPWSTR, P]),
    },
    'ntdll': {
        'NtQueryInformationProcess': (W.LONG, [W.HANDLE, ctypes.c_int, P, W.ULONG, P]),
    },
    'shell32': {
        'SHGetKnownFolderPath': (HRESULT, [P, W.DWORD, W.HANDLE, P]),
    },
    'ole32': {          # OleDLL и HRESULT_RAISE: ошибка COM сразу становится OSError
        'CLSIDFromString': (HRESULT_RAISE, [W.LPCWSTR, P]),
        'CoCreateInstance': (HRESULT_RAISE, [P, P, W.DWORD, P, P]),
        'CoInitializeEx': (HRESULT_RAISE, [P, W.DWORD]),
        'CoTaskMemFree': (None, [P]),
        'CoUninitialize': (None, []),
    },
    'oleaut32': {
        'SysFreeString': (None, [P]),
        'SysStringLen': (W.UINT, [P]),
    },
    'crypt32': {
        'CryptProtectData': (W.BOOL, [P, W.LPCWSTR, P, P, P, W.DWORD, P]),
        'CryptUnprotectData': (W.BOOL, [P, P, P, P, P, W.DWORD, P]),
    },
}

user32 = gdi32 = kernel32 = ntdll = shell32 = ole32 = oleaut32 = dwmapi = crypt32 = None


def _load(name):
    """Своя копия библиотеки с таблицей типов."""
    lib = (ctypes.OleDLL if name == 'ole32' else ctypes.WinDLL)(name, use_last_error=True)
    for func, (restype, argtypes) in SIGNATURES[name].items():
        try:
            fn = getattr(lib, func)
        except AttributeError:      # в этой версии Windows такой функции нет: вызов даст AttributeError
            continue
        fn.restype = restype
        fn.argtypes = argtypes
    return lib


if IS_WINDOWS:
    user32, gdi32, kernel32, ntdll, shell32, ole32, oleaut32, dwmapi, crypt32 = (
        _load(name) for name in ('user32', 'gdi32', 'kernel32', 'ntdll', 'shell32', 'ole32', 'oleaut32', 'dwmapi', 'crypt32'))


class GUID(ctypes.Structure):
    _fields_ = [('a', ctypes.c_ulong), ('b', ctypes.c_ushort), ('c', ctypes.c_ushort), ('d', ctypes.c_ubyte * 8)]

    def __init__(self, text):
        super().__init__()
        ole32.CLSIDFromString(ctypes.c_wchar_p(text), ctypes.byref(self))


class VARIANT(ctypes.Structure):      # хватает VT_I4; размер как у настоящего VARIANT на x64
    _fields_ = [('vt', ctypes.c_ushort), ('r1', ctypes.c_ushort), ('r2', ctypes.c_ushort),
                ('r3', ctypes.c_ushort), ('val', ctypes.c_longlong), ('pad', ctypes.c_longlong)]


def com_method(obj, index, *argtypes):
    """Метод COM-объекта по номеру в таблице (первый аргумент вызова это сам объект, его подставляем мы)."""
    vtbl = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    proto = WINFUNCTYPE(HRESULT_RAISE, ctypes.c_void_p, *argtypes)
    return lambda *args: proto(vtbl[index])(obj, *args)


def com_release(obj):
    if obj:
        WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(
            ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents[2])(obj)
