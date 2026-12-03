"""Experimental exact ideal-state verifier; no change to the matrix default."""
from functools import lru_cache
import math

SCHEMA = "exact-integer-experimental/v1"
MAX_QUBITS = 6
MAX_GATES = 256
_COMPONENT_DENOM = 10**11
_NORM_DENOM = 10**10
_SQRT_BITS = 128
_SQRT_LO = math.isqrt(2 << (2 * _SQRT_BITS))
_SQRT_HI = _SQRT_LO + 1
_GATES = {"x": 1, "z": 1, "cx": 2, "h": 1}


@lru_cache(maxsize=64)
def _pairs(n, wire, control=None):
    mask = 1 << wire
    if control is None:
        return tuple((i, i | mask) for i in range(1 << n) if not i & mask)
    outer = 1 << control
    return tuple((i, i | mask) for i in range(1 << n) if i & outer and not i & mask)


def _evolve(n, gates, initial_basis=0):
    """Integer kernel. Caller must admit dimensions, basis, gates, and work first."""
    state = [0] * (1 << n)
    state[initial_basis] = 1
    h = 0
    for op, wires in gates:
        wire = wires[0]
        if op == "z":
            for _, j in _pairs(n, wire):
                state[j] = -state[j]
        elif op == "x":
            for i, j in _pairs(n, wire):
                state[i], state[j] = state[j], state[i]
        elif op == "cx":
            for i, j in _pairs(n, wires[1], wire):
                state[i], state[j] = state[j], state[i]
        elif op == "h":
            for i, j in _pairs(n, wire):
                a, b = state[i], state[j]
                state[i], state[j] = a + b, a - b
            h += 1
        else:
            raise ValueError("unsupported exact reference gate")
    if sum(x * x for x in state) != (1 << h):
        raise RuntimeError("Exact reference integer energy invariant failed")
    return state, h


def exact_state(circuit):
    """Return numerators and H count for an admitted real computational basis circuit."""
    if not isinstance(circuit, dict):
        raise ValueError("invalid exact reference circuit")
    n, gates = circuit.get("n"), circuit.get("gates")
    basis = circuit.get("initial_basis", 0)
    if type(n) is not int or not 1 <= n <= MAX_QUBITS:
        raise ValueError("exact reference qubit limit exceeded")
    if type(basis) is not int or not 0 <= basis < 1 << n:
        raise ValueError("invalid exact reference basis index")
    if not isinstance(gates, (tuple, list)) or len(gates) > MAX_GATES:
        raise ValueError("invalid exact reference gate list or gate limit exceeded")
    for gate in gates:
        if not isinstance(gate, (list, tuple)) or len(gate) != 2:
            raise ValueError("invalid exact reference gate")
        op, wires = gate
        if not isinstance(op, str) or op not in _GATES:
            raise ValueError("unsupported exact reference gate")
        if (not isinstance(wires, (list, tuple)) or len(wires) != _GATES[op]
                or any(type(q) is not int or not 0 <= q < n for q in wires)
                or (op == "cx" and wires[0] == wires[1])):
            raise ValueError("invalid exact reference gate operands")
    return _evolve(n, gates, basis)


def _dyadic(n, bits):
    if not n:
        return {"numerator": 0, "denominator_power_of_two": 0}
    remove = min(bits, (n & -n).bit_length() - 1)
    return {"numerator": n >> remove, "denominator_power_of_two": bits - remove}


def verify_state(circuit, supplied_state):
    """Prove component and norm error bounds for real binary64 candidates.

    Invalid states are refused rather than rounded into tolerance. A narrow
    interval of otherwise admissible states can be conservatively refused
    when an odd-H ideal irrational straddles the exact tolerance boundary.
    """
    numerators, h = exact_state(circuit)
    if not isinstance(supplied_state, (list, tuple)) or len(supplied_state) != len(numerators):
        raise ValueError("Exact candidate state length mismatch")

    odd = h & 1
    ideal_shift = (h + 1) // 2 + (_SQRT_BITS if odd else 0)
    max_error = max_bits = norm = norm_bits = 0
    for n, value in zip(numerators, supplied_state):
        if type(value) is complex:
            if value.imag != 0.0:
                raise RuntimeError("Exact reference only accepts real binary64 amplitudes")
            value = value.real
        if type(value) is not float or not math.isfinite(value):
            raise RuntimeError("Exact candidate amplitude must be finite binary64")
        p, q = value.as_integer_ratio()
        actual_shift = q.bit_length() - 1  # binary64 ratios have a power-of-two denominator
        scale = max(actual_shift, ideal_shift)
        scaled_candidate = p << (scale - actual_shift)
        if odd:
            lower = (n * _SQRT_LO) << (scale - ideal_shift)
            upper = (n * _SQRT_HI) << (scale - ideal_shift)
            # The maximum endpoint distance is invariant under reversing the endpoints
            # when n is negative. Both endpoints still enclose the ideal component.
            bound = max(abs(scaled_candidate - lower), abs(scaled_candidate - upper))
        else:
            bound = abs(scaled_candidate - (n << (scale - ideal_shift)))
        if bound * _COMPONENT_DENOM > (1 << scale):
            raise RuntimeError("Exact reference amplitude mismatch")
        if bound << max_bits > max_error << scale:
            max_error, max_bits = bound, scale
        if p:
            sq_shift = 2 * actual_shift
            square = p * p
            if sq_shift > norm_bits:
                norm = (norm << (sq_shift - norm_bits)) + square
                norm_bits = sq_shift
            else:
                norm += square << (norm_bits - sq_shift)
    norm_error = abs(norm - (1 << norm_bits))
    if norm_error * _NORM_DENOM > (1 << norm_bits):
        raise RuntimeError("Exact candidate normalization failed")
    return {
        "schema": SCHEMA,
        "hadamard_count": h,
        "max_component_error_upper": _dyadic(max_error, max_bits),
        "candidate_norm_squared_error": _dyadic(norm_error, norm_bits),
        "component_abs_tolerance_denominator": _COMPONENT_DENOM,
        "norm_squared_abs_tolerance_denominator": _NORM_DENOM,
    }


def display_upper(bound):
    """Outward float rendering only; acceptance uses the exact dyadic record."""
    n, bits = bound["numerator"], bound["denominator_power_of_two"]
    return math.nextafter(n / (1 << bits), math.inf) if n else 0.0
