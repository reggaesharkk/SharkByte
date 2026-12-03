"""Pin and invoke the opt-in, bounded SharkByte Rust simulator."""
from contextlib import contextmanager
import hashlib
import hmac
import math
import os
from pathlib import Path
from queue import Empty, Queue
import re
import stat
import struct
import subprocess
from tempfile import TemporaryDirectory, TemporaryFile
from threading import Thread
import time

from . import quantum

_PROTOCOL = "SBQ1"
_GATE_CODES = {"x": ord("x"), "z": ord("z"), "h": ord("h"), "cx": ord("c")}
_MAX_WORKER_BYTES = 64 * 1024 * 1024
_MAX_REQUEST_BYTES = 5 + 3 * quantum.MAX_GATES
_MAX_RESPONSE_BYTES = 8 * (1 << quantum.MAX_QUBITS)
_CLEANUP_SECONDS = 1.0


def _encode_request(circuit):
    n = circuit["n"]
    gates = circuit["gates"]
    if type(n) is not int or not 1 <= n <= quantum.MAX_QUBITS or len(gates) > quantum.MAX_GATES:
        raise ValueError("Rust circuit exceeds the bounded simulator limits")
    request = bytearray(_PROTOCOL.encode("ascii"))
    request.append(n)
    for op, args in gates:
        if op not in _GATE_CODES:
            raise ValueError(f"Rust quantum backend does not support {op}; use --backend vm")
        arity = 2 if op == "cx" else 1
        if (len(args) != arity or any(type(q) is not int or not 0 <= q < n for q in args)
                or (arity == 2 and args[0] == args[1])):
            raise ValueError("Invalid Rust quantum gate operands")
        request.extend((_GATE_CODES[op], args[0], args[1] if arity == 2 else 0))
    return bytes(request)


@contextmanager
def _pinned_worker(worker_path, expected_sha256):
    """Copy and hash in one pass, then execute the staged bytes, not the source path."""
    if not isinstance(expected_sha256, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", expected_sha256):
        raise ValueError("Rust worker SHA-256 pin must be exactly 64 hexadecimal digits")
    worker = Path(worker_path).resolve(strict=True)
    if not worker.is_file():
        raise ValueError("--rust-worker must name a regular compiled worker file")
    name = worker.name.lower()
    allowed = {"sharkbyte-quantum-worker.exe"} if os.name == "nt" else {"sharkbyte-quantum-worker", "sharkbyte-quantum-worker.exe"}
    if name not in allowed:
        raise ValueError("--rust-worker must name sharkbyte-quantum-worker (or its .exe)")
    hasher = hashlib.sha256()
    with TemporaryDirectory(prefix="sharkbyte-rust-") as directory:
        staged = Path(directory) / name
        # O_NONBLOCK prevents opening a raced-in FIFO from hanging on POSIX.
        flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NONBLOCK", 0)
        with os.fdopen(os.open(worker, flags), "rb") as source, staged.open("xb") as target:
            info = os.fstat(source.fileno())
            if not stat.S_ISREG(info.st_mode):
                raise ValueError("--rust-worker must name a regular compiled worker file")
            if not 0 < info.st_size <= _MAX_WORKER_BYTES:
                raise ValueError("Rust worker executable size is outside the 64 MiB limit")
            remaining = _MAX_WORKER_BYTES
            while chunk := source.read(min(128 * 1024, remaining + 1)):
                remaining -= len(chunk)
                if remaining < 0:
                    raise ValueError("Rust worker executable exceeds the 64 MiB limit")
                hasher.update(chunk)
                target.write(chunk)
        actual = hasher.hexdigest()
        if not hmac.compare_digest(actual, expected_sha256.lower()):
            raise ValueError("Rust worker SHA-256 mismatch; executable was not launched")
        if os.name != "nt":
            staged.chmod(0o500)
        yield staged, actual


def _run_worker(worker: Path, request: bytes, expected_size: int, timeout: float = 5.0) -> bytes:
    """Retain no more than expected_size+1 stdout bytes and reap the direct child."""
    if not 1 <= expected_size <= _MAX_RESPONSE_BYTES or len(request) > _MAX_REQUEST_BYTES:
        raise ValueError("Rust worker request or response exceeds the protocol limit")

    results = Queue(maxsize=1)

    def read_stdout(stream):
        try:
            with stream:
                data = bytearray()
                while len(data) <= expected_size:
                    chunk = stream.read(expected_size + 1 - len(data))
                    if not chunk:
                        break
                    data.extend(chunk)
            results.put(bytes(data))
        except (OSError, ValueError) as exc:
            results.put(exc)

    # Feed finite input through a file handle so no stdin writer can block the
    # caller. Discard stderr rather than delivering worker-controlled diagnostics.
    with TemporaryFile() as stdin:
        stdin.write(request)
        stdin.seek(0)
        deadline = time.monotonic() + timeout
        proc = subprocess.Popen([str(worker)], cwd=worker.parent, stdin=stdin,
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0)
        reader = Thread(target=read_stdout, args=(proc.stdout,), daemon=True)
        try:
            reader.start()
            output = results.get(timeout=max(0.0, deadline - time.monotonic()))
            if isinstance(output, Exception):
                raise RuntimeError("Rust quantum worker response could not be read") from output
            if len(output) > expected_size:
                raise RuntimeError("Rust quantum worker returned an oversized response")
            code = proc.wait(timeout=max(0.0, deadline - time.monotonic()))
            if code:
                raise RuntimeError(f"Rust quantum worker exited with status {code}")
            if len(output) != expected_size:
                raise RuntimeError("Rust quantum worker returned an invalid response length")
            return output
        except (Empty, subprocess.TimeoutExpired) as exc:
            raise RuntimeError("Rust quantum worker timed out") from exc
        finally:
            if proc.poll() is None:
                try:
                    proc.kill()
                except ProcessLookupError:
                    pass
                try:
                    proc.wait(timeout=_CLEANUP_SECONDS)
                except subprocess.TimeoutExpired as exc:
                    raise RuntimeError("Rust quantum worker cleanup could not be confirmed") from exc


def evaluate(circuit, worker_path, expected_sha256):
    request = _encode_request(circuit)
    size = 1 << circuit["n"]
    with _pinned_worker(worker_path, expected_sha256) as (worker, sha256):
        response = _run_worker(worker, request, 8 * size)
    amplitudes = struct.unpack(f"<{size}d", response)
    if not all(math.isfinite(value) for value in amplitudes):
        raise RuntimeError("Rust quantum worker returned a nonfinite amplitude")
    if any(abs(value) > 1.0 + 1e-11 for value in amplitudes):
        raise RuntimeError("Quantum reference mismatch: Rust amplitude exceeds unit range")
    result = quantum.evaluate(circuit, state=[complex(value) for value in amplitudes],
                              backend="rust_statevector_simulator")
    return {**result, "worker_sha256": sha256, "worker_protocol": _PROTOCOL}
