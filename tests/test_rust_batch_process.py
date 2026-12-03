"""Benign process-tree controls for the Rust batch supervisor."""

import os
from pathlib import Path
from queue import Queue
import subprocess
import sys
from tempfile import TemporaryFile
from threading import Thread
import time
import unittest
from unittest.mock import patch

from sharkbyte_alpha import rust_batch_process as batch


_WORKER = Path(sys.executable).resolve()
_CHILD = r"""
import subprocess, sys, time
if sys.stdin.buffer.read() != b"go":
    raise SystemExit(3)
child = subprocess.Popen([sys.executable, "-I", "-c", "import time; time.sleep(60)"],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)
print(child.pid, flush=True)
%s
"""


def _process_stopped(pid, deadline):
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes

        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
        kernel.OpenProcess.restype = wintypes.HANDLE
        kernel.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
        kernel.WaitForSingleObject.restype = wintypes.DWORD
        kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
        kernel.CloseHandle.restype = wintypes.BOOL
        handle = kernel.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
        if not handle:
            return ctypes.get_last_error() == 87  # ERROR_INVALID_PARAMETER: PID absent
        try:
            return kernel.WaitForSingleObject(handle, int(max(0.0, deadline - time.monotonic()) * 1000)) == 0
        finally:
            kernel.CloseHandle(handle)

    if sys.platform.startswith("linux"):
        stat = Path(f"/proc/{pid}/stat")
        while time.monotonic() < deadline:
            try:
                state = stat.read_text().rsplit(") ", 1)[1].split()[0]
                if state in ("Z", "X"):
                    return True  # stopped; grandchild reaping is the OS adopter's responsibility
            except (FileNotFoundError, ProcessLookupError):
                return True
            time.sleep(0.01)
    return False


def _line(stream):
    result = Queue(maxsize=1)
    reader = Thread(target=lambda: result.put(stream.readline()), daemon=True)
    reader.start()
    return result.get(timeout=8)


@unittest.skipUnless(os.name == "nt" or sys.platform.startswith("linux"),
                     "descendant-exit observation is available on Windows and Linux")
class BatchProcessCleanup(unittest.TestCase):
    def scenario(self, controlled_exit):
        launch = subprocess.Popen
        profile = {}
        worker = None
        with TemporaryFile() as source:
            source.write(b"go")
            source.seek(0)

            def start(_command, **kwargs):
                code = _CHILD % ("" if controlled_exit else "time.sleep(60)")
                return launch([str(_WORKER), "-I", "-c", code], **kwargs)

            with patch.object(batch.subprocess, "Popen", side_effect=start):
                try:
                    with batch.managed_worker(_WORKER, source, profile=profile) as worker:
                        pid = int(_line(worker.stdout))
                        if controlled_exit:
                            self.assertEqual(batch.finish_worker(worker, timeout=8), 0)
                            if os.name == "posix":
                                self.assertIsNone(worker.returncode, "POSIX cleanup must own reaping")
                        else:
                            with self.assertRaises(subprocess.TimeoutExpired):
                                batch.finish_worker(worker, timeout=0.02)
                            raise ValueError("simulate batch refusal")
                except ValueError as exc:
                    if controlled_exit or str(exc) != "simulate batch refusal":
                        raise
                finally:
                    if worker is not None and worker.stdout is not None:
                        worker.stdout.close()
        self.assertIsNotNone(worker.returncode, "direct child was not reaped")
        self.assertGreater(profile["process_launch_ns"], 0)
        self.assertTrue(_process_stopped(pid, time.monotonic() + 3), "grandchild is still live")

    def test_group_or_job_cleanup_on_normal_exit(self):
        self.scenario(controlled_exit=True)

    def test_group_or_job_cleanup_on_refusal_after_timeout(self):
        self.scenario(controlled_exit=False)
