"""Запустить программу на отдельном невидимом рабочем столе Windows: окна там настоящие, но на экране человека ничего не
появляется и фокус не уходит. Через секунду после срока закрываем её вместе со всем, что она открыла.

На серверах GitHub рабочий стол обычный: смотреть на него там некому, а программы запускает администратор. Такой программе Windows
открывает WebView2 через Проводник, и окно на другом рабочем столе WebView2 не находит."""
import ctypes
import itertools
import os
import subprocess
import tempfile
import time
from ctypes import wintypes as W
from pathlib import Path

P = ctypes.c_void_p
user32, kernel32 = ctypes.WinDLL('user32', use_last_error=True), ctypes.WinDLL('kernel32', use_last_error=True)
user32.CreateDesktopW.restype, user32.CreateDesktopW.argtypes = W.HANDLE, [W.LPCWSTR, W.LPCWSTR, P, W.DWORD, W.DWORD, P]
user32.CloseDesktop.argtypes = [W.HANDLE]
kernel32.CreateProcessW.argtypes = [W.LPCWSTR, W.LPWSTR, P, P, W.BOOL, W.DWORD, P, W.LPCWSTR, P, P]
kernel32.WaitForSingleObject.argtypes = [W.HANDLE, W.DWORD]
kernel32.GetExitCodeProcess.argtypes = [W.HANDLE, P]
kernel32.CreateJobObjectW.restype, kernel32.CreateJobObjectW.argtypes = W.HANDLE, [P, W.LPCWSTR]
kernel32.AssignProcessToJobObject.argtypes = [W.HANDLE, W.HANDLE]
kernel32.TerminateJobObject.argtypes = [W.HANDLE, W.UINT]
kernel32.QueryInformationJobObject.argtypes = [W.HANDLE, ctypes.c_int, P, W.DWORD, P]
kernel32.ResumeThread.argtypes = kernel32.CloseHandle.argtypes = [W.HANDLE]
kernel32.SetHandleInformation.argtypes = [W.HANDLE, W.DWORD, W.DWORD]
count = itertools.count(1)
SERVER = os.environ.get('GITHUB_ACTIONS') == 'true'


class STARTUPINFO(ctypes.Structure):
    _fields_ = [('cb', W.DWORD), ('lpReserved', W.LPWSTR), ('lpDesktop', W.LPWSTR), ('lpTitle', W.LPWSTR),
                *[(n, W.DWORD) for n in ('dwX', 'dwY', 'dwXSize', 'dwYSize', 'dwXChars', 'dwYChars', 'dwFill', 'dwFlags')],
                ('wShowWindow', W.WORD), ('cbReserved2', W.WORD), ('lpReserved2', P), ('hStdInput', W.HANDLE),
                ('hStdOutput', W.HANDLE), ('hStdError', W.HANDLE)]


class PROCESS_INFORMATION(ctypes.Structure):
    _fields_ = [('hProcess', W.HANDLE), ('hThread', W.HANDLE), ('dwProcessId', W.DWORD), ('dwThreadId', W.DWORD)]


class JOB_COUNTS(ctypes.Structure):
    _fields_ = [('times', ctypes.c_longlong * 4), ('faults', W.DWORD), ('total', W.DWORD), ('active', W.DWORD), ('killed', W.DWORD)]


def close_all(job, seconds=10):
    """Закрыть всё, что открыла программа, и дождаться этого: пока браузер жив, его папку не удалить."""
    kernel32.TerminateJobObject(job, 1)
    counts, end = JOB_COUNTS(), time.monotonic() + seconds
    while time.monotonic() < end:
        kernel32.QueryInformationJobObject(job, 1, ctypes.byref(counts), ctypes.sizeof(counts), None)
        if not counts.active:
            break
        time.sleep(0.05)
    time.sleep(0.3)                                    # файлы, открытые в памяти, Windows отпускает чуть позже


def check(result):
    if not result:
        raise ctypes.WinError(ctypes.get_last_error())
    return result


def run(args, seconds, cwd=None):
    """(код возврата или None, если не успела, всё, что программа напечатала)."""
    import msvcrt
    name = None if SERVER else f'animated-wall-test-{os.getpid()}-{next(count)}'
    desktop = name and check(user32.CreateDesktopW(name, None, None, 0, 0x10000000, None))      # GENERIC_ALL
    job = check(kernel32.CreateJobObjectW(None, None))
    with tempfile.TemporaryDirectory() as folder:
        log = Path(folder, 'out.txt')
        with open(log, 'wb') as f:
            handle = msvcrt.get_osfhandle(f.fileno())
            kernel32.SetHandleInformation(handle, 1, 1)                        # программа унаследует только этот файл
            si, pi = STARTUPINFO(), PROCESS_INFORMATION()
            si.cb, si.lpDesktop, si.dwFlags, si.hStdOutput, si.hStdError = ctypes.sizeof(si), name, 0x100, handle, handle
            line = ctypes.create_unicode_buffer(subprocess.list2cmdline([str(a) for a in args]))
            check(kernel32.CreateProcessW(None, line, None, None, True, 0x08000000 | 0x4, None, cwd and str(cwd),
                                          ctypes.byref(si), ctypes.byref(pi)))             # без консоли, пока стоит
            kernel32.AssignProcessToJobObject(job, pi.hProcess)
            kernel32.ResumeThread(pi.hThread)
            late = kernel32.WaitForSingleObject(pi.hProcess, int(seconds * 1000)) != 0
            code = W.DWORD()
            kernel32.GetExitCodeProcess(pi.hProcess, ctypes.byref(code))
            close_all(job)
            for h in (pi.hThread, pi.hProcess, job):
                kernel32.CloseHandle(h)
        if desktop:
            user32.CloseDesktop(desktop)
        return None if late else code.value, log.read_text(encoding='utf-8', errors='replace')
