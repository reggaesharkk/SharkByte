"""Standalone 7–10-qubit exact-integer research profile, not a public backend."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import platform
import random
from time import perf_counter_ns
import tracemalloc

from sharkbyte_alpha import quantum_exact as exact


_MIN_QUBITS = 7
_MAX_QUBITS = 10
_MAX_GATES = 128
_MAX_HADAMARDS = 48
_MAX_STATE_VISITS = 98_304
_SAMPLES = 5
_SEED = 26_120_303
_ARITY = {"h": 1, "x": 1, "z": 1, "cx": 2}
_ROOT = Path(__file__).resolve().parents[1]


def _preflight(n, gates, initial):
    if type(n) is not int or not _MIN_QUBITS <= n <= _MAX_QUBITS:
        raise ValueError("outside research qubit range")
    size = 1 << n
    if type(initial) is not int or not 0 <= initial < size:
        raise ValueError("invalid research initial basis index")
    if type(gates) not in (tuple, list) or len(gates) > _MAX_GATES:
        raise ValueError("outside research gate-count limit")
    work = size * max(1, len(gates))
    if work > _MAX_STATE_VISITS:
        raise ValueError("outside research state-visit limit")

    count_h = 0
    for gate in gates:
        if type(gate) not in (tuple, list) or len(gate) != 2:
            raise ValueError("invalid research gate")
        op, wires = gate
        if type(op) is not str or op not in _ARITY:
            raise ValueError("unsupported research gate")
        if (type(wires) not in (tuple, list) or len(wires) != _ARITY[op]
                or any(type(wire) is not int or not 0 <= wire < n for wire in wires)
                or (op == "cx" and wires[0] == wires[1])):
            raise ValueError("invalid research gate operands")
        count_h += op == "h"
    if count_h > _MAX_HADAMARDS:
        raise ValueError("outside research numerator-growth limit")
    return size, work, count_h


def _target_gather(n, gates, initial):
    """Separate out-of-place exact reference, indexed by each output position."""
    size = 1 << n
    vector = [int(i == initial) for i in range(size)]
    for op, wires in gates:
        mask = 1 << wires[0]
        if op == "h":
            vector = [
                vector[i & ~mask] + (-1 if i & mask else 1) * vector[i | mask]
                for i in range(size)
            ]
        elif op == "x":
            vector = [vector[i ^ mask] for i in range(size)]
        elif op == "z":
            vector = [-vector[i] if i & mask else vector[i] for i in range(size)]
        elif op == "cx":
            target = 1 << wires[1]
            vector = [vector[i ^ target] if i & mask else vector[i] for i in range(size)]
        else:
            raise ValueError("unknown gate in research reference")
    return vector


def _seeded_gates(n, count, seed):
    rng = random.Random(seed)
    cycle = ("h", "x", "z", "cx", "h", "cx", "z")
    result = []
    for i in range(count):
        op = cycle[i % len(cycle)]
        result.append((op, tuple(rng.sample(range(n), _ARITY[op]))))
    return result


def _corpus():
    for n in range(_MIN_QUBITS, _MAX_QUBITS + 1):
        ghz = [("h", (0,))] + [("cx", (0, q)) for q in range(1, n)]
        yield "ghz_lsb", n, 0, ghz, None
        seed = _SEED + n
        mixed = _seeded_gates(n, 80, seed)
        yield "seeded_mixed", n, (1 << (n - 1)) | 1, mixed, seed
        prefix = _seeded_gates(n, 42, seed + 100)
        yield "uncompute", n, (1 << n) - 2, prefix + prefix[::-1], seed + 100
    yield "hadamard_growth_limit", 10, 0, [("h", (9,))] * _MAX_HADAMARDS, None


def _exercise_refusals():
    invalid = [
        ("qubit_min", (6, [], 0), "qubit range"),
        ("qubit_max", (11, [], 0), "qubit range"),
        ("initial_basis", (8, [], 256), "initial basis"),
        ("gate_count", (7, [("x", (0,))] * 129, 0), "gate-count"),
        ("state_visits", (10, [("x", (0,))] * 97, 0), "state-visit"),
        ("numerator_growth", (7, [("h", (0,))] * 49, 0), "numerator-growth"),
        ("unsupported_gate", (7, [("rx", (0,))], 0), "unsupported"),
        ("invalid_operands", (7, [("cx", (6, 6))], 0), "operands"),
        ("boolean_wire", (7, [("h", (True,))], 0), "operands"),
    ]
    outcomes = []
    for name, arguments, expected in invalid:
        try:
            _preflight(*arguments)
        except ValueError as exc:
            if expected not in str(exc):
                raise RuntimeError(f"{name}: incorrect refusal: {exc}") from exc
            outcomes.append({"case": name, "status": "REFUSED", "detail": str(exc)})
        else:
            raise RuntimeError(f"{name}: invalid research request was accepted")
    return outcomes


def _check_case(family, n, initial, gates, seed):
    size, visits, expected_h = _preflight(n, gates, initial)
    reference = _target_gather(n, gates, initial)
    exact._pairs.cache_clear()
    warmed_state, warmed_h = exact._evolve(n, gates, initial_basis=initial)
    if warmed_state != reference or warmed_h != expected_h:
        raise RuntimeError(f"{family}/{n}q: cache warm-up differs")
    samples = []
    for _ in range(_SAMPLES):
        start = perf_counter_ns()
        state, h_count = exact._evolve(n, gates, initial_basis=initial)
        samples.append(perf_counter_ns() - start)
        if h_count != expected_h or len(state) != size or state != reference:
            raise RuntimeError(f"{family}/{n}q: independent target-gather comparison failed")

    exact._pairs.cache_clear()
    tracemalloc.start()
    try:
        traced_state, traced_h = exact._evolve(n, gates, initial_basis=initial)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    if traced_state != reference or traced_h != expected_h:
        raise RuntimeError(f"{family}/{n}q: traced run differs")

    energy = sum(value * value for value in state)
    expected_energy = 1 << h_count
    max_bits = max(abs(value).bit_length() for value in state)
    if energy != expected_energy or max_bits > h_count + 1:
        raise RuntimeError(f"{family}/{n}q: exact energy or growth invariant failed")

    nonzero = [(i, value) for i, value in enumerate(state) if value]
    analytic = None
    if family == "ghz_lsb":
        analytic, expected = "ghz_support", [(0, 1), (size - 1, 1)]
    elif family in ("uncompute", "hadamard_growth_limit"):
        if h_count % 2:
            raise RuntimeError("uncompute controls require even Hadamard count")
        analytic, expected = "initial_basis_recovered", [(initial, 1 << (h_count // 2))]
    if analytic is not None and nonzero != expected:
        raise RuntimeError(f"{family}/{n}q: closed-form check failed")

    return {
        "family": family, "qubits": n, "initial_basis": initial, "seed": seed,
        "gates": gates, "gate_count": len(gates), "state_coordinates": size,
        "state_gate_product": visits, "hadamard_count": h_count,
        "pair_index_scan_upper": size * len(gates),
        "gate_pair_update_upper": (size // 2) * len(gates),
        "numerator_growth_bound_bits": h_count + 1,
        "observed_largest_numerator_bits": max_bits, "numerator_squared_norm": energy,
        "expected_numerator_squared_norm": expected_energy,
        "nonzero_numerators": nonzero, "independent_target_gather": "PASS",
        "analytic_control": analytic, "exact_evolve_ns_raw": samples,
        "exact_evolve_tracemalloc_peak_bytes": peak,
    }


def _source_digest(path):
    return str(path.relative_to(_ROOT)), hashlib.sha256(path.read_bytes()).hexdigest()


def run():
    refusals = _exercise_refusals()
    for n in (_MIN_QUBITS, _MAX_QUBITS):
        try:
            exact.exact_state({"n": n, "gates": []})
        except ValueError as exc:
            if "qubit limit" not in str(exc):
                raise RuntimeError(f"expected a public qubit refusal at {n}q") from exc
        else:
            raise RuntimeError(f"existing exact-state verifier admitted {n}q")
    cases = [_check_case(*case) for case in _corpus()]
    return {
        "schema": "sharkbyte-exact-quantum-larger-research-v1",
        "status": "PASS",
        "research_only": True,
        "public_cli_or_rust_worker_invoked": False,
        "existing_exact_state_refused_qubits": [_MIN_QUBITS, _MAX_QUBITS],
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "host": {
            "python": platform.python_version(), "implementation": platform.python_implementation(),
            "system": platform.system(), "machine": platform.machine(), "release": platform.release(),
        },
        "source_sha256": dict(_source_digest(path) for path in (
            Path(__file__).resolve(), Path(exact.__file__).resolve(),
        )),
        "profile_limits": {
            "min_qubits": _MIN_QUBITS, "max_qubits": _MAX_QUBITS,
            "max_state_coordinates": 1 << _MAX_QUBITS, "max_gates": _MAX_GATES,
            "max_hadamards": _MAX_HADAMARDS, "max_numerator_bits": 1 + _MAX_HADAMARDS,
            "max_state_gate_product": _MAX_STATE_VISITS,
            "max_pair_cache_entries": exact._pairs.cache_parameters()["maxsize"],
            "max_pairs_per_cache_entry": (1 << _MAX_QUBITS) // 2,
        },
        "base_seed": _SEED,
        "timing_scope": "perf_counter_ns around warm-cache exact evolution and its energy check; excludes preflight, oracle and serialization",
        "memory_scope": "one cold-cache exact evolution per case, including pair indices; Python traced allocations, not RSS",
        "cases": cases,
        "refusals": refusals,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path, help="new JSON evidence file")
    args = parser.parse_args()
    evidence = run()
    with args.output.open("x", encoding="utf-8", newline="\n") as out:
        json.dump(evidence, out, indent=2, allow_nan=False)
        out.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
