"""Scoped cleanup for the experimental Rust batch worker (not a sandbox)."""

from contextlib import contextmanager
import os
from pathlib import Path
import signal
import subprocess
from threading import Thread
import time

_CLEANUP_SECONDS = 1.0

if os.name == "nt":
    import ctypes
    from ctypes import wintypes

    _PROCESS_TERMINATE = 0x0001
    _PROCESS_SET_QUOTA = 0x0100
    _JOB_OBJECT_EXTENDED_LIMIT_INFORMATION = 9
    _JOB_OBJECT_BASIC_ACCOUNTING_INFORMATION = 1
    _JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x2000

    class _BasicLimits(ctypes.Structure):
        _fields_ = [
            ("PerProcessUserTimeLimit", ctypes.c_longlong),
            ("PerJobUserTimeLimit", ctypes.c_longlong),
            ("LimitFlags", wintypes.DWORD),
            ("MinimumWorkingSetSize", ctypes.c_size_t),
            ("MaximumWorkingSetSize", ctypes.c_size_t),
            ("ActiveProcessLimit", wintypes.DWORD),
            ("Affinity", ctypes.c_size_t),
            ("PriorityClass", wintypes.DWORD),
            ("SchedulingClass", wintypes.DWORD),
        ]

    class _IoCounters(ctypes.Structure):
        _fields_ = [(name, ctypes.c_ulonglong) for name in (
            "ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
            "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]

    class _ExtendedLimits(ctypes.Structure):
        _fields_ = [
            ("BasicLimitInformation", _BasicLimits),
            ("IoInfo", _IoCounters),
            ("ProcessMemoryLimit", ctypes.c_size_t),
            ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryUsed", ctypes.c_size_t),
            ("PeakJobMemoryUsed", ctypes.c_size_t),
        ]

    class _Accounting(ctypes.Structure):
        _fields_ = [(name, ctypes.c_longlong) for name in (
            "TotalUserTime", "TotalKernelTime", "ThisPeriodTotalUserTime",
            "ThisPeriodTotalKernelTime")] + [(name, wintypes.DWORD) for name in (
            "TotalPageFaultCount", "TotalProcesses", "ActiveProcesses",
            "TotalTerminatedProcesses")]

    _kernel = ctypes.WinDLL("kernel32", use_last_error=True)

    def _api(name, args, result=wintypes.BOOL):
        function = getattr(_kernel, name)
        function.argtypes = args
        function.restype = result
        return function

    _create_job = _api("CreateJobObjectW", [wintypes.LPVOID, wintypes.LPCWSTR], wintypes.HANDLE)
    _set_job = _api("SetInformationJobObject", [
        wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD])
    _query_job = _api("QueryInformationJobObject", [
        wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD, wintypes.LPDWORD])
    _assign_job = _api("AssignProcessToJobObject", [wintypes.HANDLE, wintypes.HANDLE])
    _terminate_job = _api("TerminateJobObject", [wintypes.HANDLE, wintypes.UINT])
    _open_process = _api("OpenProcess", [
        wintypes.DWORD, wintypes.BOOL, wintypes.DWORD], wintypes.HANDLE)
    _close_handle = _api("CloseHandle", [wintypes.HANDLE])

    def _windows_check(ok):
        if not ok:
            raise ctypes.WinError(ctypes.get_last_error())

    class _WindowsJob:
        def __init__(self):
            self.handle = _create_job(None, None)
            _windows_check(self.handle)
            limits = _ExtendedLimits()
            limits.BasicLimitInformation.LimitFlags = _JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            try:
                _windows_check(_set_job(self.handle, _JOB_OBJECT_EXTENDED_LIMIT_INFORMATION,
                                        ctypes.byref(limits), ctypes.sizeof(limits)))
            except BaseException:
                _close_handle(self.handle)
                raise

        def assign(self, pid):
            handle = _open_process(_PROCESS_TERMINATE | _PROCESS_SET_QUOTA, False, pid)
            _windows_check(handle)
            try:
                _windows_check(_assign_job(self.handle, handle))
            finally:
                _close_handle(handle)

        def terminate(self, deadline):
            _windows_check(_terminate_job(self.handle, 1))
            data = _Accounting()
            while True:
                _windows_check(_query_job(self.handle, _JOB_OBJECT_BASIC_ACCOUNTING_INFORMATION,
                                          ctypes.byref(data), ctypes.sizeof(data), None))
                if not data.ActiveProcesses:
                    return
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise RuntimeError("Rust batch Windows Job cleanup could not be confirmed")
                time.sleep(min(0.01, remaining))

        def close(self):
            _windows_check(_close_handle(self.handle))


def _posix_observe(proc):
    if proc.returncode is not None:
        raise RuntimeError("Rust batch worker was reaped before process-group cleanup")
    try:
        return os.waitid(os.P_PID, proc.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)
    except ChildProcessError as exc:
        raise RuntimeError("Rust batch worker ownership lost before process-group cleanup") from exc


def finish_worker(proc, timeout):
    """Observe normal exit without reaping early on POSIX. Call inside managed_worker."""
    if os.name == "nt":
        return proc.wait(timeout=max(0.0, timeout))
    deadline = time.monotonic() + max(0.0, timeout)
    while True:
        result = _posix_observe(proc)
        if result is not None and result.si_pid:
            return result.si_status if result.si_code == os.CLD_EXITED else -result.si_status
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise subprocess.TimeoutExpired(proc.args, timeout)
        time.sleep(min(0.002, remaining))


def _reap(proc, deadline):
    try:
        proc.wait(timeout=max(0.0, deadline - time.monotonic()))
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("Rust batch direct-worker cleanup could not be confirmed") from exc


def _feed_input(source, stream):
    try:
        with stream:
            while chunk := source.read(64 * 1024):
                pending = memoryview(chunk)
                while pending:
                    size = stream.write(pending)
                    if not size:
                        raise OSError("Rust batch worker stdin made no progress")
                    pending = pending[size:]
    except (OSError, ValueError):
        # On termination a blocked pipe writer can see a broken pipe. A
        # premature EOF during normal execution is a worker framing error.
        pass


@contextmanager
def managed_worker(worker: Path, stdin, profile=None):
    """Start one scoped batch process. The caller owns reading/closing stdout."""
    job = None
    proc = None
    assigned = False
    feeder = None
    posix = os.name == "posix"
    if os.name == "nt":
        try:
            job = _WindowsJob()
        except OSError as exc:
            raise RuntimeError("Rust batch Windows Job setup refused") from exc
    elif not posix or not all(hasattr(os, name) for name in (
        "waitid", "P_PID", "WEXITED", "WNOHANG", "WNOWAIT", "CLD_EXITED", "killpg"
    )):
        raise RuntimeError("Rust batch process cleanup is unsupported on this platform")

    try:
        started = time.perf_counter_ns() if profile is not None else None
        proc = subprocess.Popen([str(worker)], cwd=worker.parent,
                                stdin=subprocess.PIPE if job is not None else stdin,
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                bufsize=0, close_fds=True, start_new_session=posix)
        if profile is not None:
            profile["process_launch_ns"] = time.perf_counter_ns() - started
        if job is not None:
            try:
                # Do not release any request bytes before job assignment.
                # The trusted worker's startup still precedes this step.
                job.assign(proc.pid)
                assigned = True
            except OSError as exc:
                raise RuntimeError("Rust batch worker Windows Job assignment refused") from exc
            feeder = Thread(target=_feed_input, args=(stdin, proc.stdin), daemon=True)
            feeder.start()
        yield proc
    finally:
        deadline = time.monotonic() + _CLEANUP_SECONDS
        try:
            if proc is not None:
                if posix:
                    # Keep the direct child unreaped through killpg. A live
                    # child or its waitable zombie reserves this PID/PGID.
                    _posix_observe(proc)
                    try:
                        os.killpg(proc.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    _reap(proc, deadline)
                else:
                    try:
                        if assigned:
                            job.terminate(deadline)
                    finally:
                        try:
                            if proc.poll() is None:
                                proc.kill()
                        except ProcessLookupError:
                            pass
                        _reap(proc, deadline)
        finally:
            if job is not None:
                job.close()
            if proc is not None and job is not None:
                if feeder is not None and feeder.ident is not None:
                    feeder.join(timeout=max(0.0, deadline - time.monotonic()))
                elif proc.stdin is not None:
                    proc.stdin.close()
                if not assigned:
                    proc.stdout.close()
