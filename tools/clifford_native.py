"""Offline Rust witness producer adapter; an output is never a verification verdict.

Run only an executable whose SHA-256 was independently approved and supplied
by the caller. Staged digest equality is not publisher authentication.
The existing managed worker provides scoped cleanup, not sandboxing. The
deadline bounds I/O and exit waits, not uninterruptible OS launch/staging calls.
"""
from copy import deepcopy
import hashlib
import hmac
import math
from queue import Empty, Queue
import struct
import subprocess
from tempfile import TemporaryFile
from threading import Thread
from time import monotonic, perf_counter_ns

from sharkbyte_alpha.rust_batch_process import finish_worker, managed_worker
from sharkbyte_alpha.rust_quantum import _pinned_worker
from tools import clifford_contract_v2 as v2
from tools import clifford_witness_v3 as v3

REQUEST_MAGIC = b"SCWR"
RESPONSE_MAGIC = b"SCWS"
MAX_REQUEST_BYTES = v2.MAX_REQUEST_BYTES
MAX_RESPONSE_BYTES = v3.MAX_CERTIFICATE_BYTES
WORKER_NAME = "clifford_witness_native"
MAX_TIMEOUT = 120.0
_OPS = {"h": 0, "x": 1, "z": 2, "cx": 3}


def _encode(request, digest):
    circuit = request["circuit"]
    n = circuit["qubits"]
    gates, amps, probs = circuit["gates"], request["amplitude_queries"], request["probability_queries"]
    width = (n + 7) // 8
    frame = bytearray(REQUEST_MAGIC + digest)
    frame.extend(struct.pack("<4H", n, len(gates), len(amps), len(probs)))
    frame.extend(circuit["initial_basis"].to_bytes(width, "little"))
    for op, wires in gates:
        frame.extend(struct.pack("<BHH", _OPS[op], wires[0], wires[1] if op == "cx" else 65535))
    for basis in amps:
        frame.extend(basis.to_bytes(width, "little"))
    for query in probs:
        wires = query["wires"]
        frame.extend(struct.pack("<H", len(wires)))
        for wire in wires:
            frame.extend(struct.pack("<H", wire))
        frame.extend(query["outcome"].to_bytes(width, "little"))
    if len(frame) > MAX_REQUEST_BYTES:
        raise ValueError("native Clifford request byte limit exceeded")
    return bytes(frame)


def _admit(expected_request):
    request = deepcopy(v2.validate_request(expected_request))
    return request, hashlib.sha256(v3.canonical(request)).digest()


def encode_request(expected_request):
    """Validate the authoritative v2 request and encode the exact ordered payload."""
    return _encode(*_admit(expected_request))


class _Reader:
    def __init__(self, blob):
        if type(blob) is not bytes or not 0 < len(blob) <= MAX_RESPONSE_BYTES:
            raise ValueError("native Clifford response must be bounded bytes")
        self.blob = blob
        self.index = 0

    def take(self, size):
        end = self.index + size
        if end > len(self.blob):
            raise ValueError("truncated native Clifford response")
        chunk = self.blob[self.index:end]
        self.index = end
        return chunk

    def u8(self):
        return self.take(1)[0]

    def u16(self):
        return int.from_bytes(self.take(2), "little")

    def word(self, width, bits):
        value = int.from_bytes(self.take(width), "little")
        if value.bit_length() > bits:
            raise ValueError("nonzero native Clifford response padding bits")
        return value


def _decode(blob, request, digest):
    reader = _Reader(blob)
    if reader.take(4) != RESPONSE_MAGIC:
        raise ValueError("invalid native Clifford response magic")
    if not hmac.compare_digest(reader.take(32), digest):
        raise ValueError("native Clifford response differs from the external request digest")
    circuit = request["circuit"]
    n = circuit["qubits"]
    width = (n + 7) // 8
    rank = reader.u16()
    if rank > n:
        raise ValueError("invalid native Clifford state rank")
    phase = reader.u8()
    if phase > 1:
        raise ValueError("invalid native Clifford global phase")
    state = {
        "global_phase": phase,
        "offset": reader.word(width, n),
        "columns": [reader.word(width, n) for _ in range(rank)],
        "linear": reader.word(width, rank),
        "rows": [reader.word(width, rank) for _ in range(rank)],
    }

    def witness():
        kind = reader.u8()
        if kind > 1:
            raise ValueError("invalid native Clifford span witness kind")
        return [kind, reader.word(width, n)]

    hadamards = [witness() for op, _ in circuit["gates"] if op == "h"]
    amps, amp_witnesses = [], []
    for basis in request["amplitude_queries"]:
        amp_witnesses.append(witness())
        sign = int.from_bytes(reader.take(1), "little", signed=True)
        amps.append({"basis": basis, "sign": sign, "denominator_sqrt2_power": reader.u16()})

    masks = list(dict.fromkeys(
        sum(1 << wire for wire in query["wires"]) for query in request["probability_queries"]
    ))
    if reader.u16() != len(masks):
        raise ValueError("invalid native Clifford projection count")
    projections = []
    for mask in masks:
        projected_rank = reader.u16()
        if projected_rank > min(rank, mask.bit_count()):
            raise ValueError("invalid native Clifford projected rank")
        indices = [reader.u16() for _ in range(projected_rank)]
        duals = [reader.word(width, n) for _ in range(projected_rank)]
        complement = [reader.word(width, projected_rank) for _ in range(rank - projected_rank)]
        projections.append([indices, duals, complement])

    probs, prob_witnesses = [], []
    for query in request["probability_queries"]:
        prob_witnesses.append(witness())
        probs.append({**query, "numerator": reader.u8(), "denominator_power_of_two": reader.u16()})
    if reader.index != len(blob):
        raise ValueError("trailing native Clifford response bytes")

    cert = {
        "schema": v3.SCHEMA, "request": request, "state": state,
        "hadamards": hadamards, "amplitudes": amps, "amplitude_witnesses": amp_witnesses,
        "probabilities": probs, "projections": projections, "probability_witnesses": prob_witnesses,
    }
    cert["record_sha256"] = hashlib.sha256(v3.canonical(cert)).hexdigest()
    v3.validate_certificate(cert)
    return cert


def decode_response(blob, expected_request):
    """Return a sealed v3 certificate. Always separately verify against expected_request."""
    return _decode(blob, *_admit(expected_request))


def _exchange(staged, request, deadline):
    results = Queue(maxsize=1)

    def collect(stream):
        try:
            with stream:
                data = bytearray()
                while len(data) <= MAX_RESPONSE_BYTES:
                    block = stream.read(min(64 * 1024, MAX_RESPONSE_BYTES + 1 - len(data)))
                    if not block:
                        break
                    data.extend(block)
            results.put(bytes(data))
        except (OSError, ValueError) as exc:
            results.put(exc)

    reader = None
    try:
        with TemporaryFile() as source:
            source.write(request)
            source.seek(0)
            with managed_worker(staged, source) as proc:
                reader = Thread(target=collect, args=(proc.stdout,), daemon=True)
                reader.start()
                output = results.get(timeout=max(0.0, deadline - monotonic()))
                if isinstance(output, Exception):
                    raise RuntimeError("native Clifford stdout could not be read") from output
                if len(output) > MAX_RESPONSE_BYTES:
                    raise RuntimeError("oversized native Clifford response")
                ret = finish_worker(proc, max(0.0, deadline - monotonic()))
                if ret:
                    raise RuntimeError(f"native Clifford worker exited with status {ret}")
                return output
    except (Empty, subprocess.TimeoutExpired) as exc:
        raise RuntimeError("native Clifford worker timed out") from exc
    finally:
        if reader is not None and reader.ident is not None:
            reader.join(timeout=0.1)


def make_certificate(expected_request, executable, expected_sha256, *, timeout=30.0, profile=None):
    """Produce a v3 certificate from pinned native bytes. No fallback, no verifier."""
    if type(timeout) not in (int, float) or not (0 < timeout <= MAX_TIMEOUT) or not math.isfinite(timeout):
        raise ValueError("native Clifford timeout must be in (0, 120] seconds")
    deadline = monotonic() + timeout
    begin = perf_counter_ns()
    request, digest = _admit(expected_request)
    frame = _encode(request, digest)
    encoded = perf_counter_ns()
    with _pinned_worker(executable, expected_sha256, basename=WORKER_NAME) as (staged, actual):
        pinned = perf_counter_ns()
        if monotonic() >= deadline:
            raise RuntimeError("native Clifford worker timed out during staging")
        response = _exchange(staged, frame, deadline)
    finished = perf_counter_ns()
    cert = _decode(response, request, digest)
    decoded = perf_counter_ns()
    if monotonic() >= deadline:
        raise RuntimeError("native Clifford worker timed out")
    if profile is not None:
        profile.update({
            "request_sha256": digest.hex(), "worker_sha256": actual,
            "request_bytes": len(frame), "response_bytes": len(response),
            "encode_ns": encoded - begin, "pin_stage_ns": pinned - encoded,
            "worker_process_ns": finished - pinned, "decode_seal_ns": decoded - finished,
        })
    return cert
