"""Offline witness producer adapted from the Phase 4 affine producer.

This module has no dependency on the independent replay implementation.
Unchanged/strict-append affine bases retain a factor; CX that alters a column,
Hadamard clearing, and contraction invalidate it.
"""
from tools import clifford_witness_linear as gf
from tools.clifford_affine import (
    MAX_RUN_WORK, _Budget, _bit, _omit, _parity, _phase, _positions, _preflight,
)


def produce(request):
    """Construct witnesses from a validated request; no checker transition calls."""
    circuit = request["circuit"]
    n, basis = circuit["qubits"], circuit["initial_basis"]
    normalized = _preflight(n, circuit["gates"], basis)
    work = _Budget(MAX_RUN_WORK)
    offset, columns = basis, []
    linear, rows, global_phase = 0, [], 0
    hadamards, factor = [], None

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
            if any(column & target for column in columns):
                columns = [column ^ (flip if column & target else 0) for column in columns]
                factor = None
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
            if factor is None:
                factor = gf.make_span(columns, n, work)
            witness = factor.witness(target)
            if witness[0] == 1:
                relation = witness[1]
        else:
            # All input columns have zero on this target: e_target is a separator.
            witness = [0, target]
        hadamards.append(witness)
        if relation is None:
            # Injective projection leaves independent columns after removing the
            # target bit. Append a free output bit t and multiply phase by a*t.
            rank = len(columns)
            work.take(rank)
            if target_linear:
                columns = [column & ~target for column in columns] + [target]
                factor = None
            else:
                columns.append(target)
                if factor is not None:
                    factor.append(target)
            offset &= ~target
            for i in _positions(target_linear):
                work.take()
                rows[i] ^= 1 << rank
            rows.append(0)
            linear ^= target_const << rank
            continue

        # Reparametrize u = z*r + sum(v_i*e_i, i != pivot). The sum over z
        # selects output bit t = alpha + lambda(v) instead of doubling support.
        factor = None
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

    state = {"offset": offset, "columns": columns, "linear": linear,
             "rows": rows, "global_phase": global_phase}
    amplitude_witnesses, amplitudes = [], []
    for address in request["amplitude_queries"]:
        if factor is None:
            factor = gf.make_span(columns, n, work)
        witness = factor.witness(address ^ offset)
        amplitude_witnesses.append(witness)
        if witness[0]:
            sign = 1 - 2 * _phase(linear, rows, global_phase, witness[1], work)
            exponent = len(columns)
        else:
            sign, exponent = 0, 0
        amplitudes.append({"basis": address, "sign": sign,
                           "denominator_sqrt2_power": exponent})

    projections, probability_witnesses, probabilities = [], [], []
    seen = {}
    for query in request["probability_queries"]:
        wires = query["wires"]
        work.take(len(wires) + 1)
        mask = sum(1 << wire for wire in wires)
        if mask not in seen:
            work.take(len(columns))
            projected, proof = gf.make_projection([col & mask for col in columns], n, work)
            seen[mask] = projected, len(proof[0])
            projections.append(proof)
        projected, rank = seen[mask]
        target = sum(1 << wire for i, wire in enumerate(wires)
                     if query["outcome"] & (1 << i)) ^ (offset & mask)
        witness = projected.witness(target)
        probability_witnesses.append(witness)
        numerator, exponent = (1, rank) if witness[0] else (0, 0)
        probabilities.append({**query, "numerator": numerator,
                              "denominator_power_of_two": exponent})
    return {"state": state, "amplitudes": amplitudes, "probabilities": probabilities,
            "hadamards": hadamards, "amplitude_witnesses": amplitude_witnesses,
            "projections": projections, "probability_witnesses": probability_witnesses}
