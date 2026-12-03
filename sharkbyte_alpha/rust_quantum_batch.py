"""Experimental SBB2 batching; SBQ1 and the Python single-run path stay independent."""
import hashlib
import json
import math
import os
from pathlib import Path
from queue import Empty, Full, Queue
import stat
import struct
import subprocess
from tempfile import TemporaryFile
from threading import Event, Thread
from time import monotonic, perf_counter_ns

from . import quantum
from .rust_quantum import _encode_request, _pinned_worker

MAGIC = b"SBB2"
MAX_ITEMS = 1000
MAX_MANIFEST = 4 * 1024 * 1024
MAX_STATE_VISITS = 16_384_000
MAX_SHOT_SLOTS = 16_384_000
MAX_SHOTS = 4096
_FRAME_SECONDS = 5.0
_SESSION_SECONDS = 30.0
_HOST_SECONDS = 120.0
_HEADER = struct.Struct("<4sH")
_FRAME = struct.Struct("<HH")
_U16 = struct.Struct("<H")
_CHUNK = 8192


def _sha(value):
    return hashlib.sha256(value).hexdigest()


def _tick(metrics):
    return perf_counter_ns() if metrics is not None else 0


def _stage(metrics, name, started):
    if metrics is not None:
        metrics[name] = metrics.get(name, 0) + perf_counter_ns() - started


def _parse_manifest(raw):
    from .cli import parse_quantum

    if not 0 < len(raw) <= MAX_MANIFEST:
        raise ValueError("batch manifest exceeds the 4 MiB limit or is empty")
    sources = json.loads(raw.decode("utf-8"))
    if not isinstance(sources, list) or not 1 <= len(sources) <= MAX_ITEMS:
        raise ValueError("batch manifest must be a JSON array of 1 to 1000 source strings")
    visits = slots = 0
    entries = []
    for index, source in enumerate(sources):
        if not isinstance(source, str):
            raise ValueError(f"batch item {index} is not a source string")
        try:
            circuit = parse_quantum(source)
            request = _encode_request(circuit)
        except ValueError as exc:
            raise ValueError(f"batch item {index}: {exc}") from exc
        n_state = 1 << circuit["n"]
        shots = circuit["shots"]
        if shots > MAX_SHOTS:
            raise ValueError(f"batch item {index} exceeds the 4096-shot limit")
        visits += n_state * max(1, len(circuit["gates"]))
        slots += n_state * shots
        if visits > MAX_STATE_VISITS or slots > MAX_SHOT_SLOTS:
            raise ValueError(f"batch item {index} exceeds the cumulative work budget")
        entries.append((circuit, request, _sha(source.encode("utf-8")), _sha(request)))
    return entries


def _encode_batch(requests):
    parts = [_HEADER.pack(MAGIC, len(requests))]
    parts.extend(_FRAME.pack(i, len(request)) + request for i, request in enumerate(requests))
    return b"".join(parts)


def _read_response(read_exact, index, request):
    # Compare to the host's plan before reading any worker-declared length.
    frame_index, size = _FRAME.unpack(read_exact(_FRAME.size))
    if frame_index != index or size != len(request):
        raise RuntimeError("SBB2 response index or request length mismatch")
    if read_exact(len(request)) != request:
        raise RuntimeError("SBB2 response request binding mismatch")
    (size,) = _U16.unpack(read_exact(_U16.size))
    if size != 8 * (1 << request[4]):
        raise RuntimeError("SBB2 response amplitude length mismatch")
    return read_exact(size)


class _PipeReader:
    """Small reader queue; at most the expected batch bytes plus one are read."""

    def __init__(self, stream, limit):
        self.queue = Queue(maxsize=4)
        self.stop = Event()
        self.pending = bytearray()
        self.thread = Thread(target=self._pump, args=(stream, limit + 1), daemon=True)

    def _put(self, value):
        while not self.stop.is_set():
            try:
                self.queue.put(value, timeout=0.05)
                return
            except Full:
                pass

    def _pump(self, stream, remaining):
        try:
            with stream:
                while remaining:
                    block = stream.read(min(_CHUNK, remaining))
                    if not block:
                        self._put(None)
                        return
                    remaining -= len(block)
                    self._put(block)
                    if self.stop.is_set():
                        return
                # The host's EOF read will see the excess byte, not this marker.
                self._put(None)
        except (OSError, ValueError) as exc:
            self._put(exc)

    def _get(self, deadline):
        if monotonic() >= deadline:
            raise RuntimeError("SBB2 worker response timed out")
        try:
            value = self.queue.get(timeout=max(0.0, deadline - monotonic()))
        except Empty as exc:
            raise RuntimeError("SBB2 worker response timed out") from exc
        if monotonic() >= deadline:
            raise RuntimeError("SBB2 worker response timed out")
        if isinstance(value, Exception):
            raise RuntimeError("SBB2 worker output could not be read") from value
        return value

    def read(self, size, deadline):
        if monotonic() >= deadline:
            raise RuntimeError("SBB2 worker response timed out")
        while len(self.pending) < size:
            block = self._get(deadline)
            if block is None:
                raise RuntimeError("truncated SBB2 response")
            self.pending.extend(block)
        result = bytes(self.pending[:size])
        del self.pending[:size]
        return result

    def eof(self, deadline):
        if self.pending or self._get(deadline) is not None:
            raise RuntimeError("trailing or oversized SBB2 response")


def _native_responses(worker, expected_sha256, requests, metrics, host_deadline):
    from .rust_batch_process import finish_worker, managed_worker
    expected_bytes = _HEADER.size + sum(6 + len(r) + 8 * (1 << r[4]) for r in requests)
    reader = None
    staged_at = _tick(metrics)
    with _pinned_worker(worker, expected_sha256, basename="sharkbyte-quantum-batch-worker") as (staged, actual), TemporaryFile() as stdin:
        _stage(metrics, "pin_stage_ns", staged_at)
        start = _tick(metrics)
        stdin.write(_encode_batch(requests))
        stdin.seek(0)
        _stage(metrics, "worker_request_write_ns", start)
        session_deadline = min(host_deadline, monotonic() + _SESSION_SECONDS)
        if monotonic() >= session_deadline:
            raise RuntimeError("SBB2 worker staging exceeded the host deadline")
        try:
            with managed_worker(staged, stdin, profile=metrics) as proc:
                reader = _PipeReader(proc.stdout, expected_bytes)
                reader.thread.start()
                try:
                    start = _tick(metrics)
                    header_deadline = min(session_deadline, monotonic() + _FRAME_SECONDS)
                    header = reader.read(_HEADER.size, header_deadline)
                    if header != _HEADER.pack(MAGIC, len(requests)):
                        raise RuntimeError("invalid SBB2 response header")
                    _stage(metrics, "worker_header_wait_ns", start)
                    start = _tick(metrics)
                    responses = []
                    for index, request in enumerate(requests):
                        deadline = min(session_deadline, monotonic() + _FRAME_SECONDS)
                        responses.append(_read_response(lambda n: reader.read(n, deadline), index, request))
                    _stage(metrics, "worker_frames_wait_ns", start)
                    start = _tick(metrics)
                    deadline = min(session_deadline, monotonic() + _FRAME_SECONDS)
                    reader.eof(deadline)
                    try:
                        status = finish_worker(proc, max(0.0, deadline - monotonic()))
                    except subprocess.TimeoutExpired as exc:
                        raise RuntimeError("SBB2 worker exit timed out") from exc
                    if status:
                        raise RuntimeError(f"SBB2 worker exited with status {status}")
                finally:
                    reader.stop.set()
            _stage(metrics, "worker_finish_ns", start)
        finally:
            if reader is not None and reader.thread.ident is not None:
                reader.thread.join(timeout=0.1)
    return responses, actual


def simulate_real(circuit):
    """Like-for-like Python real-binary64 kernel for the exact SBB2 gate subset."""
    state = [0.0] * (1 << circuit["n"])
    state[0] = 1.0
    size = len(state)
    for op, wires in circuit["gates"]:
        mask = 1 << wires[0]
        if op == "z":
            for i in range(size):
                if i & mask:
                    state[i] = -state[i]
        elif op == "cx":
            target = 1 << wires[1]
            for i in range(size):
                if i & mask and not i & target:
                    j = i | target
                    state[i], state[j] = state[j], state[i]
        elif op in ("h", "x"):
            for i in range(size):
                if not i & mask:
                    j = i | mask
                    a, b = state[i], state[j]
                    if op == "x":
                        state[i], state[j] = b, a
                    else:
                        state[i] = (a + b) * quantum.INV_SQRT2
                        state[j] = (a - b) * quantum.INV_SQRT2
        else:
            raise ValueError("unsupported real Python batch gate")
    return state


def _decode(raw, state_count):
    values = struct.unpack(f"<{state_count}d", raw)
    if any(not math.isfinite(value) or abs(value) > 1.0 + 1e-11 for value in values):
        raise RuntimeError("SBB2 worker returned an invalid amplitude")
    return values


def evaluate_batch(raw, backend, worker=None, expected_sha256=None, metrics=None, *,
                   experimental_exact=False):
    if backend not in {"python", "python-real", "rust-batch"}:
        raise ValueError("unsupported batch backend")
    if backend == "rust-batch" and (not worker or not expected_sha256):
        raise ValueError("rust-batch requires --rust-worker and --rust-worker-sha256")
    if backend != "rust-batch" and (worker is not None or expected_sha256 is not None):
        raise ValueError("worker options require --backend rust-batch")

    overall_deadline = monotonic() + _HOST_SECONDS
    start = _tick(metrics)
    entries = _parse_manifest(raw)
    _stage(metrics, "parse_prepare_ns", start)
    if monotonic() >= overall_deadline:
        raise RuntimeError("batch preparation timed out")
    receipt = {"schema": "sharkbyte-quantum-batch/v1", "backend": backend, "count": len(entries),
               "manifest_sha256": _sha(raw), "results": []}
    if experimental_exact:
        from .quantum_exact import SCHEMA
        receipt["verification"] = SCHEMA
    if backend == "rust-batch":
        responses, actual = _native_responses(worker, expected_sha256, [r[1] for r in entries],
                                               metrics, overall_deadline)
        receipt.update(worker_sha256=actual, worker_protocol="SBB2")
    for i, (circuit, request, source_digest, request_digest) in enumerate(entries):
        item_deadline = min(overall_deadline, monotonic() + _FRAME_SECONDS)
        if monotonic() >= item_deadline:
            raise RuntimeError("batch host evaluation timed out")
        start = _tick(metrics)
        if backend == "rust-batch":
            state = [complex(value) for value in _decode(responses[i], 1 << circuit["n"])]
            _stage(metrics, "rust_decode_ns", start)
        elif backend == "python-real":
            state = [complex(value) for value in simulate_real(circuit)]
            _stage(metrics, "python_execution_ns", start)
        else:
            state = quantum.simulate(circuit)
            _stage(metrics, "python_execution_ns", start)
        # Matrix verification is the default. The separately opted-in
        # verifier also checks every state before the same seeded sampling.
        result = quantum.evaluate(circuit, state=state, _profile=metrics,
                                  _experimental_exact=experimental_exact)
        if monotonic() >= item_deadline:
            raise RuntimeError(f"batch item {i} host verification timed out")
        receipt["results"].append({"index": i, "source_sha256": source_digest,
                                   "request_sha256": request_digest, "result": result})
    return receipt


def run_command(args):
    from .cli import canonical

    started = perf_counter_ns()
    metrics = {} if args.profile else None
    source = Path(args.manifest)
    output = Path(args.output) if args.output else None
    profile = Path(args.profile) if args.profile else None
    paths = [path.resolve() for path in (source, output, profile) if path is not None]
    if len(set(paths)) != len(paths):
        raise ValueError("batch manifest, output and profile must be distinct")
    for path in (output, profile):
        if path is not None and path.exists():
            raise FileExistsError(f"batch output already exists: {path}")
    start = _tick(metrics)
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(source, flags), "rb") as f:
        if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
            raise ValueError("batch manifest must be a regular file")
        raw = f.read(MAX_MANIFEST + 1)
    _stage(metrics, "manifest_read_ns", start)
    receipt = evaluate_batch(raw, args.backend, args.rust_worker, args.rust_worker_sha256, metrics,
                             experimental_exact=args.experimental_exact_reference)
    start = _tick(metrics)
    receipt["record_sha256"] = _sha(canonical(receipt))
    _stage(metrics, "receipt_seal_ns", start)
    start = _tick(metrics)
    encoded = canonical(receipt).decode("ascii")
    _stage(metrics, "json_encode_ns", start)
    start = _tick(metrics)
    if output is None:
        print(encoded, flush=metrics is not None)
    else:
        with output.open("x", encoding="utf-8", newline="\n") as f:
            f.write(encoded + "\n")
    _stage(metrics, "output_ns", start)
    if profile is not None:
        profile_record = {"schema": "sharkbyte-quantum-batch-profile/v1", "backend": args.backend,
                          "count": receipt["count"], "stages_ns": metrics,
                          "command_instrumented_ns": perf_counter_ns() - started}
        with profile.open("x", encoding="utf-8", newline="\n") as f:
            json.dump(profile_record, f, sort_keys=True)
            f.write("\n")
    return 0
