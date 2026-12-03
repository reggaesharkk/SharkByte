"""Isolated exact X/Z/CX/H affine-support producer; not an installed backend.

A state has amplitude (-1)^q(u) / sqrt(2)^rank at offset XOR B*u,
where B's binary columns are independent and q is a binary quadratic.
Outside the affine support the amplitude vanishes. Bit 0 denotes wire 0.
The work counters bound explicit bitset operations, not seconds or RSS;
all bitsets have at most 1000 bits except for one internal 1001-bit mask.
"""

from dataclasses import dataclass
import random

MAX_QUBITS = 1000
MAX_GATES = 4096
MAX_HADAMARDS = 1024
MAX_SHOTS = 1024
MAX_RUN_WORK = 16_000_000
MAX_QUERY_WORK = 3_000_000
_ARITY = {"h": 1, "x": 1, "z": 1, "cx": 2}


class _Budget:
    def __init__(self, units):
        self.left = units

    def take(self, units=1):
        self.left -= units
        if self.left < 0:
            raise RuntimeError("affine bitset-work budget exceeded")


def _positions(bits):
    while bits:
        bit = bits & -bits
        yield bit.bit_length() - 1
        bits ^= bit


def _bit(bits, i):
    return (bits >> i) & 1


def _parity(bits):
    return bits.bit_count() & 1


def _omit(bits, i):
    return (bits & ((1 << i) - 1)) | ((bits >> (i + 1)) << i)


def _linear_basis(columns, work, track_coefficients=False):
    """Highest-wire Gaussian pivots; attached coefficient masks are optional."""
    pivots = {}
    for i, original in enumerate(columns):
        value = original
        coefficients = (1 << i) if track_coefficients else 0
        work.take()
        while value:
            pivot = value.bit_length() - 1
            work.take()
            known = pivots.get(pivot)
            if known is None:
                pivots[pivot] = value, coefficients
                break
            value ^= known[0]
            coefficients ^= known[1]
    return pivots


def _solve(pivots, value, work):
    coefficients = 0
    while value:
        work.take()
        known = pivots.get(value.bit_length() - 1)
        if known is None:
            return None
        value ^= known[0]
        coefficients ^= known[1]
    return coefficients


def _phase(linear, rows, global_phase, coordinates, work):
    value = global_phase ^ _parity(linear & coordinates)
    for i in _positions(coordinates):
        work.take()
        value ^= _parity(rows[i] & coordinates)
    return value


def _project(bits, wires):
    return sum(_bit(bits, wire) << i for i, wire in enumerate(wires))


@dataclass(frozen=True)
class AffineState:
    """Use run() to obtain a normalized state with independent columns."""
    n: int
    offset: int
    columns: tuple
    linear: int
    rows: tuple
    global_phase: int

    @property
    def rank(self):
        return len(self.columns)

    def amplitude(self, basis):
        """Return (sign, rank), representing sign/sqrt(2)^rank; zero = (0, 0)."""
        if type(basis) is not int or not 0 <= basis < (1 << self.n):
            raise ValueError("invalid basis query")
        work = _Budget(MAX_QUERY_WORK)
        pivots = _linear_basis(self.columns, work, track_coefficients=True)
        coordinate = _solve(pivots, basis ^ self.offset, work)
        if coordinate is None:
            return (0, 0)
        return (-1 if _phase(self.linear, self.rows, self.global_phase, coordinate, work)
                else 1, self.rank)

    def _marginal(self, wires, work):
        if (type(wires) not in (tuple, list) or len(wires) > self.n
                or any(type(wire) is not int or not 0 <= wire < self.n for wire in wires)
                or len(set(wires)) != len(wires)):
            raise ValueError("invalid terminal measurement wires")
        work.take((1 + self.rank) * max(1, len(wires)))
        offset = _project(self.offset, wires)
        pivots = _linear_basis((_project(column, wires) for column in self.columns), work)
        return offset, pivots

    def probability(self, wires, outcome):
        """Return (numerator, power), representing numerator / 2**power."""
        work = _Budget(MAX_QUERY_WORK)
        offset, pivots = self._marginal(wires, work)
        if type(outcome) is not int or not 0 <= outcome < (1 << len(wires)):
            raise ValueError("invalid terminal measurement outcome")
        if _solve(pivots, outcome ^ offset, work) is None:
            return (0, 0)
        return (1, len(pivots))

    def sample(self, wires, shots, seed):
        """Seeded independent terminal Z samples, in the caller's wire order."""
        if type(shots) is not int or not 1 <= shots <= MAX_SHOTS:
            raise ValueError("outside affine shot limit")
        if type(seed) is not int or not 0 <= seed < (1 << 64):
            raise ValueError("invalid affine sample seed")
        work = _Budget(MAX_QUERY_WORK)
        offset, pivots = self._marginal(wires, work)
        generators = tuple(value for value, _ in pivots.values())
        work.take(shots * max(1, len(generators)))
        rng = random.Random(seed)
        outcomes = []
        for _ in range(shots):
            value = offset
            for i in _positions(rng.getrandbits(len(generators))):
                value ^= generators[i]
            outcomes.append(value)
        return outcomes

    def enumerate_support(self):
        """Explicitly expand rank <= 10 only, independent of register width."""
        if self.rank > 10:
            raise ValueError("affine support enumeration requires rank <= 10")
        work = _Budget(MAX_QUERY_WORK)
        support = {}
        for mask in range(1 << self.rank):
            basis = self.offset
            for i in _positions(mask):
                work.take()
                basis ^= self.columns[i]
            sign = -1 if _phase(self.linear, self.rows, self.global_phase, mask, work) else 1
            support[basis] = sign, self.rank
        return support

    def enumerate_dense(self):
        """Explicitly expand n <= 10 only."""
        if self.n > 10:
            raise ValueError("affine dense enumeration requires n <= 10")
        support = self.enumerate_support()
        return [support.get(basis, (0, 0)) for basis in range(1 << self.n)]


def _preflight(n, gates, basis):
    if type(n) is not int or not 1 <= n <= MAX_QUBITS:
        raise ValueError("outside affine qubit limit")
    if type(basis) is not int or not 0 <= basis < (1 << n):
        raise ValueError("invalid affine initial basis")
    if type(gates) not in (tuple, list) or len(gates) > MAX_GATES:
        raise ValueError("outside affine gate-count limit")
    normalized = []
    hadamards = 0
    for gate in gates:
        if type(gate) not in (tuple, list) or len(gate) != 2:
            raise ValueError("invalid affine gate")
        op, wires = gate
        if type(op) is not str or op not in _ARITY:
            raise ValueError("unsupported affine gate")
        if (type(wires) not in (tuple, list) or len(wires) != _ARITY[op]
                or any(type(wire) is not int or not 0 <= wire < n for wire in wires)
                or (op == "cx" and wires[0] == wires[1])):
            raise ValueError("invalid affine gate operands")
        hadamards += int(op == "h")
        normalized.append((op, tuple(wires)))
    if hadamards > MAX_HADAMARDS:
        raise ValueError("outside affine Hadamard-count limit")
    return normalized


def run(n, gates, basis=0):
    """Produce an exact bounded affine state for a computational basis input."""
    normalized = _preflight(n, gates, basis)
    work = _Budget(MAX_RUN_WORK)
    offset, columns = basis, []
    linear, rows, global_phase = 0, [], 0

    for op, wires in normalized:
        work.take()
        target = 1 << wires[0]
        if op == "x":
            offset ^= target
            continue
        if op == "cx":
            flip = 1 << wires[1]
            work.take(len(columns))
            offset ^= flip if offset & target else 0
            columns = [column ^ (flip if column & target else 0) for column in columns]
            continue

        work.take(len(columns))
        target_const = int(bool(offset & target))
        target_linear = sum(1 << i for i, col in enumerate(columns) if col & target)

        if op == "z":
            global_phase ^= target_const
            linear ^= target_linear
            continue

        # The Hadamard couples coordinates iff e_target lies in the current span.
        relation = None
        if target_linear:
            pivots = _linear_basis(columns, work, track_coefficients=True)
            relation = _solve(pivots, target, work)
        if relation is None:
            # Injective projection leaves independent columns after removing the
            # target bit. Append a free output bit t and multiply phase by a*t.
            rank = len(columns)
            work.take(rank)
            columns = [column & ~target for column in columns] + [target]
            offset &= ~target
            for i in _positions(target_linear):
                work.take()
                rows[i] ^= 1 << rank
            rows.append(0)
            linear ^= target_const << rank
            continue

        # Reparametrize u = z*r + sum(v_i*e_i, i != pivot). The sum over z
        # selects output bit t = alpha + lambda(v) instead of doubling support.
        pivot = (relation & -relation).bit_length() - 1
        alpha = _phase(linear, rows, 0, relation, work)
        lambda_mask = 0
        work.take(len(rows))
        for i, row in enumerate(rows):
            if _bit(relation, i):
                lambda_mask ^= row
            lambda_mask ^= _parity(row & relation) << i
        lam = _omit(lambda_mask, pivot)
        a = _omit(target_linear, pivot)
        columns = [((col & ~target) | (target if _bit(lambda_mask, i) else 0))
                   for i, col in enumerate(columns) if i != pivot]
        offset = (offset & ~target) | (target if alpha else 0)

        # Restricted phase q(u with u_p=0) plus affine product (a0+a*v)*(alpha+lam*v).
        work.take(len(rows))
        rows = [_omit(row, pivot) for i, row in enumerate(rows) if i != pivot]
        linear = _omit(linear, pivot) ^ (a & lam)
        linear ^= lam if target_const else 0
        linear ^= a if alpha else 0
        global_phase ^= target_const & alpha
        work.take(len(rows))
        for i in range(len(rows)):
            upper = ~((1 << (i + 1)) - 1)
            cross = (lam if _bit(a, i) else 0) ^ (a if _bit(lam, i) else 0)
            rows[i] ^= cross & upper

    return AffineState(n, offset, tuple(columns), linear, tuple(rows), global_phase)
