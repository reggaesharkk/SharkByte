"""Independent references for the frontier MPS engine: a separate parser, Qiskit Aer, Cirq and closed forms.

Nothing here imports or calls the Android engine. Bit strings put qubit 0 first; Qiskit indexes basis
states little-endian (bit k of the index is qubit k), Cirq big-endian (qubit 0 most significant).
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

import numpy as np

ONE_Q = {"h", "x", "y", "z", "s", "sdg", "t", "tdg"}
ROT = {"rx", "ry", "rz"}
TWO_Q = {"cx", "cz", "swap"}
TWO_Q_ANGLE = {"cp", "rzz"}


@dataclass
class Circuit:
    name: str
    n: int
    gates: list = field(default_factory=list)       # (name, qubits tuple, angle)
    amplitudes: list = field(default_factory=list)  # bit strings
    expects: list = field(default_factory=list)     # (text, [(qubit, 'X'|'Y'|'Z')])
    header: dict = field(default_factory=dict)


def parse(src: str) -> Circuit:
    import json
    header = {}
    first = src.lstrip().splitlines()[0]
    if first.startswith("// {"):
        header = json.loads(first[3:])
    body = "\n".join(line.split("//", 1)[0] for line in src.splitlines())
    m = re.fullmatch(r"\s*quantum\s+([A-Za-z_]\w*)\s*\{(.*)\}\s*", body, re.S)
    if not m:
        raise ValueError("not a quantum block")
    c = Circuit(m.group(1), -1, header=header)
    for stmt in (s.strip() for s in m.group(2).split(";")):
        if not stmt:
            continue
        op, *a = stmt.split()
        if op == "qubits":
            c.n = int(a[0])
        elif op in ONE_Q:
            c.gates.append((op, (int(a[0]),), 0.0))
        elif op in ROT:
            c.gates.append((op, (int(a[1]),), float(a[0])))
        elif op in TWO_Q:
            c.gates.append((op, (int(a[0]), int(a[1])), 0.0))
        elif op in TWO_Q_ANGLE:
            c.gates.append((op, (int(a[1]), int(a[2])), float(a[0])))
        elif op == "amplitude":
            c.amplitudes.append(a[0])
        elif op == "expect":
            ps = sorted((int(t[1:]), t[0]) for t in a)
            c.expects.append((" ".join(f"{p}{q}" for q, p in ps), ps))
        else:
            raise ValueError(op)
    return c


def index_of(bits: str) -> int:
    return sum(1 << k for k, b in enumerate(bits) if b == "1")


# ---- Qiskit ------------------------------------------------------------------------------------------

def qiskit_circuit(c: Circuit):
    from qiskit import QuantumCircuit
    qc = QuantumCircuit(c.n)
    for name, q, ang in c.gates:
        if name in ROT:
            getattr(qc, name)(ang, q[0])
        elif name in TWO_Q_ANGLE:
            getattr(qc, name)(ang, q[0], q[1])
        else:
            getattr(qc, name)(*q)
    return qc


def pauli_op(n: int, ps):
    from qiskit.quantum_info import SparsePauliOp
    return SparsePauliOp.from_sparse_list([("".join(p for _, p in ps), [q for q, _ in ps], 1.0)], num_qubits=n)


def qiskit_statevector(c: Circuit) -> np.ndarray:
    from qiskit_aer import AerSimulator
    qc = qiskit_circuit(c)
    qc.save_statevector()
    sim = AerSimulator(method="statevector", precision="double", max_parallel_threads=1)
    return np.asarray(sim.run(qc).result().get_statevector(), dtype=complex)


def dense_expectation(state: np.ndarray, n: int, ps) -> complex:
    from qiskit.quantum_info import Statevector
    return complex(Statevector(state).expectation_value(pauli_op(n, ps)))


def aer_mps(c: Circuit) -> tuple[list[complex], list[complex], dict]:
    """Queried amplitudes and expectations from Aer's own MPS simulator (C++), no bond cap.

    Aer indexes amplitudes with 64-bit integers, so <x|psi> is read as <0|X^x|psi>: the circuit is followed by
    X on every qubit where x has a 1, and the amplitude of the all-zero state is saved."""
    from qiskit_aer import AerSimulator
    sim = AerSimulator(method="matrix_product_state", precision="double", max_parallel_threads=1,
                       matrix_product_state_truncation_threshold=1e-16)
    jobs = []
    for b in c.amplitudes:
        qc = qiskit_circuit(c)
        for k, ch in enumerate(b):
            if ch == "1":
                qc.x(k)
        qc.save_amplitudes([0], label="a")
        jobs.append(qc)
    qc = qiskit_circuit(c)
    for i, (_, ps) in enumerate(c.expects):
        qc.save_expectation_value(pauli_op(c.n, ps), list(range(c.n)), label=f"e{i}")
    jobs.append(qc)
    res = sim.run(jobs).result()
    amps = [complex(res.data(i)["a"][0]) for i in range(len(c.amplitudes))]
    last = res.data(len(c.amplitudes))
    exps = [complex(last[f"e{i}"]) for i in range(len(c.expects))]
    return amps, exps, {"truncation_threshold": 1e-16, "max_bond": None}


# ---- Cirq --------------------------------------------------------------------------------------------

def cirq_statevector(c: Circuit) -> np.ndarray:
    """Little-endian state vector (bit k = qubit k) computed by Cirq."""
    import cirq
    qs = cirq.LineQubit.range(c.n)
    ops = []
    for name, q, a in c.gates:
        t = [qs[i] for i in q]
        g = {"h": cirq.H, "x": cirq.X, "y": cirq.Y, "z": cirq.Z, "s": cirq.S, "sdg": cirq.S ** -1,
             "t": cirq.T, "tdg": cirq.T ** -1, "cx": cirq.CNOT, "cz": cirq.CZ, "swap": cirq.SWAP}.get(name)
        if g is None:
            g = {"rx": lambda: cirq.rx(a), "ry": lambda: cirq.ry(a), "rz": lambda: cirq.rz(a),
                 "cp": lambda: cirq.CZPowGate(exponent=a / math.pi),
                 "rzz": lambda: cirq.ZZPowGate(exponent=a / math.pi, global_shift=-0.5)}[name]()
        ops.append(g.on(*t))
    sim = cirq.Simulator(dtype=np.complex128)
    big = sim.simulate(cirq.Circuit(ops), qubit_order=qs, initial_state=0).final_state_vector
    # Cirq: qubit 0 is the most significant bit. Reverse axis order to get bit k = qubit k.
    return np.asarray(big, dtype=complex).reshape([2] * c.n).transpose(list(range(c.n))[::-1]).reshape(-1)


# ---- closed forms (controls) ------------------------------------------------------------------------

def analytic(c: Circuit) -> tuple[list[complex], list[complex]] | None:
    """Exact values for the canonical GHZ and linear-cluster preparations; None for anything else."""
    n = c.n
    chain = [("h", (0,), 0.0)] + [("cx", (k, k + 1), 0.0) for k in range(n - 1)]
    star = [("h", (0,), 0.0)] + [("cx", (0, k), 0.0) for k in range(1, n)]
    clus = [("h", (k,), 0.0) for k in range(n)] + [("cz", (k, k + 1), 0.0) for k in range(n - 1)]
    if c.gates in (chain, star):
        amps = [complex(1 / math.sqrt(2)) if b in ("0" * n, "1" * n) else 0j for b in c.amplitudes]
        exps = []
        for _, ps in c.expects:
            ops = dict(ps)
            if all(p == "Z" for p in ops.values()):
                exps.append(complex(1.0 if len(ops) % 2 == 0 else 0.0))
            elif set(ops) == set(range(n)) and all(p in "XY" for p in ops.values()):
                ny = sum(1 for p in ops.values() if p == "Y")
                exps.append(complex(0.0) if ny % 2 else complex((-1) ** (ny // 2)))   # <X..XY..Y> on GHZ
            else:
                return None
        return amps, exps
    if c.gates == clus:
        def amp(b):
            s = sum(int(b[k]) * int(b[k + 1]) for k in range(n - 1))
            return complex((-1) ** s / math.sqrt(2) ** n)
        exps = []
        for _, ps in c.expects:
            ops = dict(ps)
            xs = [q for q, p in ops.items() if p == "X"]
            # Stabiliser K_j = Z_{j-1} X_j Z_{j+1} has expectation 1; any other single Pauli product
            # listed in the corpus anticommutes with some stabiliser and has expectation 0.
            if len(xs) == 1 and set(ops) == {q for q in (xs[0] - 1, xs[0], xs[0] + 1) if 0 <= q < n} \
                    and all(ops[q] == "Z" for q in ops if q != xs[0]):
                exps.append(1 + 0j)
            elif all(p == "Z" for p in ops.values()) or (len(ops) == 1 and "X" in ops.values()):
                exps.append(0j)
            else:
                return None
        return [amp(b) for b in c.amplitudes], exps
    return None


def schmidt_entropies(state: np.ndarray, n: int, order: list[int]) -> list[float]:
    """Entropy (bits) across each cut of the chain whose site k holds qubit order[k]."""
    t = state.reshape([2] * n)                      # axis j <-> qubit n-1-j (little-endian index)
    t = np.transpose(t, [n - 1 - q for q in order])  # axis k <-> qubit order[k]
    out = []
    for k in range(1, n):
        s = np.linalg.svd(t.reshape(2 ** k, -1), compute_uv=False)
        p = s ** 2 / np.sum(s ** 2)
        p = p[p > 1e-300]
        out.append(float(-np.sum(p * np.log2(p))))
    return out
