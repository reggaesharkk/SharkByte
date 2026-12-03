"""Opt-in bridge to the bounded, standalone SharkByte Rust simulator."""
import math
from pathlib import Path
import struct
import subprocess

from . import quantum

_GATE_CODES = {"x": ord("x"), "z": ord("z"), "h": ord("h"), "cx": ord("c")}


def evaluate(circuit, worker_path):
    n = circuit["n"]
    gates = circuit["gates"]
    if not 1 <= n <= quantum.MAX_QUBITS or len(gates) > quantum.MAX_GATES:
        raise ValueError("Rust circuit exceeds the bounded simulator limits")
    request = bytearray(b"SBQ1")
    request.append(n)
    for op, args in gates:
        if op not in _GATE_CODES:
            raise ValueError(f"Rust quantum backend does not support {op}; use --backend vm")
        arity = 2 if op == "cx" else 1
        if (len(args) != arity or any(type(q) is not int or not 0 <= q < n for q in args)
                or (arity == 2 and args[0] == args[1])):
            raise ValueError("Invalid Rust quantum gate operands")
        request.extend((_GATE_CODES[op], args[0], args[1] if arity == 2 else 0))

    worker = Path(worker_path).resolve(strict=True)
    if not worker.is_file():
        raise ValueError("--rust-worker must name a compiled SharkByte worker file")
    # Do not resolve via PATH or execute scripts implicitly on Windows.
    if worker.name.lower() not in {"sharkbyte-quantum-worker", "sharkbyte-quantum-worker.exe"}:
        raise ValueError("--rust-worker must name sharkbyte-quantum-worker (or its .exe)")
    try:
        result = subprocess.run([str(worker)], input=bytes(request), capture_output=True,
                                timeout=5, check=False)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("Rust quantum worker timed out") from exc
    if result.returncode:
        raise RuntimeError(f"Rust quantum worker exited with status {result.returncode}")
    size = 1 << n
    if len(result.stdout) != 8 * size:
        raise RuntimeError("Rust quantum worker returned an invalid response length")
    amplitudes = struct.unpack(f"<{size}d", result.stdout)
    if not all(math.isfinite(value) for value in amplitudes):
        raise RuntimeError("Rust quantum worker returned a nonfinite amplitude")
    return quantum.evaluate(circuit, state=[complex(value) for value in amplitudes],
                            backend="rust_statevector_simulator")
