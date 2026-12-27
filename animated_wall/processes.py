"""Какие программы сейчас запущены и как закрыть ту, что запустили мы, вместе со всеми её процессами."""
import ctypes
import os
import subprocess
from contextlib import suppress
from ctypes import wintypes as W

from . import desktop


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [('dwSize', W.DWORD), ('cntUsage', W.DWORD), ('th32ProcessID', W.DWORD),
                ('th32DefaultHeapID', ctypes.c_size_t), ('th32ModuleID', W.DWORD), ('cntThreads', W.DWORD),
                ('th32ParentProcessID', W.DWORD), ('pcPriClassBase', W.LONG), ('dwFlags', W.DWORD),
                ('szExeFile', W.WCHAR * 260)]


class LIMITS(ctypes.Structure):                         # JOBOBJECT_EXTENDED_LIMIT_INFORMATION
    _fields_ = [('PerProcessUserTimeLimit', ctypes.c_int64), ('PerJobUserTimeLimit', ctypes.c_int64), ('LimitFlags', W.DWORD),
                ('MinimumWorkingSetSize', ctypes.c_size_t), ('MaximumWorkingSetSize', ctypes.c_size_t), ('ActiveProcessLimit', W.DWORD),
                ('Affinity', ctypes.c_size_t), ('PriorityClass', W.DWORD), ('SchedulingClass', W.DWORD), ('IoInfo', ctypes.c_uint64 * 6),
                ('ProcessMemoryLimit', ctypes.c_size_t), ('JobMemoryLimit', ctypes.c_size_t),
                ('PeakProcessMemoryUsed', ctypes.c_size_t), ('PeakJobMemoryUsed', ctypes.c_size_t)]


class COUNTS(ctypes.Structure):                         # JOBOBJECT_BASIC_ACCOUNTING_INFORMATION
    _fields_ = [('times', ctypes.c_int64 * 4), ('faults', W.DWORD), ('total', W.DWORD), ('active', W.DWORD), ('killed', W.DWORD)]


class Leash:
    """Поводок: программа, которую мы запускаем, и все процессы, которые она потом запустит сама. Закрываются они разом. А если
    оборвут нашу программу, их закроет Windows: невидимый браузер не останется жить сам по себе."""

    def __init__(self, args, quiet=False):
        """args: что запустить. quiet: все эти процессы уступают процессор остальным."""
        k = self.k = ctypes.WinDLL('kernel32', use_last_error=True)
        k.CreateJobObjectW.restype, k.CreateJobObjectW.argtypes = W.HANDLE, [ctypes.c_void_p, W.LPCWSTR]
        k.SetInformationJobObject.argtypes = [W.HANDLE, ctypes.c_int, ctypes.c_void_p, W.DWORD]
        k.AssignProcessToJobObject.argtypes = [W.HANDLE, W.HANDLE]
        k.TerminateJobObject.argtypes = [W.HANDLE, W.UINT]
        k.QueryInformationJobObject.argtypes = [W.HANDLE, ctypes.c_int, ctypes.c_void_p, W.DWORD, ctypes.c_void_p]
        k.CloseHandle.argtypes = [W.HANDLE]
        self.job = k.CreateJobObjectW(None, None)
        limits = LIMITS(LimitFlags=0x2000)                             # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if quiet:
            limits.LimitFlags, limits.PriorityClass = 0x2020, 0x4000   # ещё JOB_OBJECT_LIMIT_PRIORITY_CLASS: BELOW_NORMAL_PRIORITY_CLASS
        k.SetInformationJobObject(self.job, 9, ctypes.byref(limits), ctypes.sizeof(limits))
        # Без окна консоли и пока стоит на месте (CREATE_SUSPENDED): иначе успела бы запустить кого-то ещё раньше, чем мы возьмём её на поводок
        self.proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=0x08000000 | 0x4)
        handle = W.HANDLE(int(self.proc._handle))
        self.held = k.AssignProcessToJobObject(self.job, handle)
        ctypes.WinDLL('ntdll').NtResumeProcess(handle)

    def alive(self):
        """Жив ли на поводке хоть кто-то. Первого уже может не быть: Edge иногда закрывается и запускает вместо себя новый."""
        if self.proc.poll() is None or not self.held:
            return self.proc.returncode is None
        counts = COUNTS()
        self.k.QueryInformationJobObject(self.job, 1, ctypes.byref(counts), ctypes.sizeof(counts), None)
        return counts.active > 0

    def kill(self):
        """Можно из любого потока и сколько угодно раз."""
        if self.held:
            self.k.TerminateJobObject(self.job, 1)
        else:                                                          # на поводок не взялась: хотя бы её саму
            with suppress(OSError):
                self.proc.kill()

    def __del__(self):
        self.k.CloseHandle(self.job)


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
