"""Is a process of this machine still running? Used to recognise the stale run lock and the stale
staging folder of a crashed run.

On Windows os.kill(pid, 0) is no probe: it calls TerminateProcess (or sends Ctrl+C for signal 0 on
some versions) - so the process is opened with OpenProcess and asked for its exit code
(STILL_ACTIVE) through ctypes. Elsewhere os.kill(pid, 0) is the usual probe. In doubt (access
denied, unknown error) a process counts as running: a lock or folder of a living run is never
taken away."""
from __future__ import annotations

import os
import sys


class ProcessProbe:
    _QUERY_LIMITED_INFORMATION = 0x1000
    _STILL_ACTIVE = 259
    _ERROR_INVALID_PARAMETER = 87        # OpenProcess: no process with this id

    @classmethod
    def alive(cls, pid: int) -> bool:
        if pid <= 0:
            return False
        if pid == os.getpid():
            return True
        return cls._alive_windows(pid) if sys.platform == "win32" else cls._alive_posix(pid)

    @classmethod
    def _alive_windows(cls, pid: int) -> bool:
        import ctypes
        from ctypes import wintypes
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.OpenProcess.restype = wintypes.HANDLE
        kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
        kernel32.GetExitCodeProcess.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD))
        kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
        handle = kernel32.OpenProcess(cls._QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            return ctypes.get_last_error() != cls._ERROR_INVALID_PARAMETER
        try:
            code = wintypes.DWORD()
            if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return True
            return code.value == cls._STILL_ACTIVE
        finally:
            kernel32.CloseHandle(handle)

    @staticmethod
    def _alive_posix(pid: int) -> bool:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        except OSError:
            return True
        return True
