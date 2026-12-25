"""Какие программы сейчас запущены."""
import ctypes
import os
from ctypes import wintypes as W

from . import desktop


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [('dwSize', W.DWORD), ('cntUsage', W.DWORD), ('th32ProcessID', W.DWORD),
                ('th32DefaultHeapID', ctypes.c_size_t), ('th32ModuleID', W.DWORD), ('cntThreads', W.DWORD),
                ('th32ParentProcessID', W.DWORD), ('pcPriClassBase', W.LONG), ('dwFlags', W.DWORD),
                ('szExeFile', W.WCHAR * 260)]


def processes(name):
    """[(номер, полный путь)] всех запущенных программ с этим именем, например lively.exe."""
    k = ctypes.WinDLL('kernel32', use_last_error=True)
    k.CreateToolhelp32Snapshot.restype, k.CreateToolhelp32Snapshot.argtypes = W.HANDLE, [W.DWORD, W.DWORD]
    k.Process32FirstW.argtypes = k.Process32NextW.argtypes = [W.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
    k.CloseHandle.argtypes = [W.HANDLE]
    snap = k.CreateToolhelp32Snapshot(0x2, 0)                          # TH32CS_SNAPPROCESS
    entry, found = PROCESSENTRY32W(ctypes.sizeof(PROCESSENTRY32W)), []
    try:
        more = k.Process32FirstW(snap, ctypes.byref(entry))
        while more:
            if entry.szExeFile.lower() == name:
                found.append((entry.th32ProcessID, desktop.process_path(entry.th32ProcessID)))
            more = k.Process32NextW(snap, ctypes.byref(entry))
    finally:
        k.CloseHandle(snap)
    return found


def find_process(name):
    """Путь первой запущенной программы с этим именем или None."""
    found = processes(name)
    return (found[0][1] or os.path.join('?', name)) if found else None
