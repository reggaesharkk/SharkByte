"""Independent small dense control for the existing SCW3 Lean checker."""
import argparse
from collections import deque
from fractions import Fraction
import hashlib
import itertools
import json
from pathlib import Path
import sys
import tempfile

from tools import clifford_contract_v2 as contract
from tools import clifford_witness_binary as binary
from tools import clifford_witness_v3 as producer
from tools import verify_clifford_scw3_lean as lean_entry

N = 2
SIZE = 1 << N
GATES = tuple((op, (wire,)) for op in ("x", "z", "h") for wire in range(N)) + (
    ("cx", (0, 1)), ("cx", (1, 0)),
)
MARGINALS = tuple((wires, outcome)
                  for count in range(N + 1)
                  for wires in itertools.permutations(range(N), count)
                  for outcome in range(1 << count))
MAX_STATES = 512


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def step(state, gate):
    """Dense scatter and distinct pair butterflies, without compact helpers."""
    nums, power = state
    op, wires = gate
    mask = 1 << wires[0]
    out = [0] * SIZE
    if op == "h":
        for lower in range(SIZE):
            if lower & mask:
                continue
            upper = lower | mask
            out[lower] = nums[lower] + nums[upper]
            out[upper] = nums[lower] - nums[upper]
        power += 1
    else:
        for source, value in enumerate(nums):
            if op == "x":
                dest = source ^ mask
            elif op == "cx":
                dest = source ^ ((1 << wires[1]) if source & mask else 0)
            elif op == "z":
                dest = source
                value *= -1 if source & mask else 1
            else:
                raise ValueError("unsupported exact-control gate")
            out[dest] = value
    require(sum(v * v for v in out) == 2 ** power, "dense exact norm changed")
    # A factor 2 in all numerators is precisely two sqrt(2) factors. Keep
    # sign and rank exposed, instead of quotienting by global phase.
    while power >= 2 and all(v % 2 == 0 for v in out):
        power -= 2
        out = [v // 2 for v in out]
    return tuple(out), power


def orbit():
    seen = {}
    frontier = deque()
    for initial in range(SIZE):
        state = (tuple(int(i == initial) for i in range(SIZE)), 0)
        seen[state] = (initial, ())
        frontier.append(state)
    edges = 0
    while frontier:
        state = frontier.popleft()
        initial, path = seen[state]
        for gate in GATES:
            after = step(state, gate)
            edges += 1
            if after not in seen:
                require(len(seen) < MAX_STATES, "control orbit did not saturate within limit")
                seen[after] = (initial, (*path, gate))
                frontier.append(after)
    return seen, edges


def request(initial, path):
    return {
        "schema": contract.REQUEST_SCHEMA,
        "policy": contract.POLICY,
        "circuit": {"qubits": N, "initial_basis": initial,
                    "gates": [[op, list(wires)] for op, wires in path]},
        "amplitude_queries": list(range(SIZE)),
        "probability_queries": [{"outcome": o, "wires": list(ws)} for ws, o in MARGINALS],
    }


def sign(n):
    return (n > 0) - (n < 0)


def same_amplitude(value, rank, dense, power):
    return sign(value) == sign(dense) and value * value * 2**power == dense * dense * 2**rank


def compact_numerators(state):
    cols = state["columns"]
    rows = state["rows"]
    rank = len(cols)
    require(rank <= N, "compact rank outside bounded dense control")
    supported = {}
    for coord in range(1 << rank):
        dest = state["offset"]
        phase = state["global_phase"] ^ ((state["linear"] & coord).bit_count() & 1)
        for i, (col, row) in enumerate(zip(cols, rows, strict=True)):
            if (coord >> i) & 1:
                dest ^= col
                phase ^= (row & coord).bit_count() & 1
        require(dest not in supported, "dependent compact columns")
        supported[dest] = (-1) ** phase
    require(all(i in range(SIZE) for i in supported), "compact support outside width")
    return [supported.get(i, 0) for i in range(SIZE)], rank


def compare(cert, state):
    nums, power = state
    compact, rank = compact_numerators(cert["state"])
    for i, value in enumerate(compact):
        require(same_amplitude(value, rank, nums[i], power), "wrong signed compact state")
    claims = cert["amplitudes"]
    require([c["basis"] for c in claims] == list(range(SIZE)), "amplitude order mismatch")
    for i, claim in enumerate(claims):
        sign_value = claim["sign"]
        exponent = claim["denominator_sqrt2_power"]
        require(same_amplitude(sign_value, exponent, nums[i], power), "wrong signed claim")
    out = []
    require([(tuple(c["wires"]), c["outcome"]) for c in cert["probabilities"]] == list(MARGINALS),
            "ordered marginal keys mismatch")
    for (ws, outcome), claim in zip(MARGINALS, cert["probabilities"], strict=True):
        mass = sum(v*v for i, v in enumerate(nums)
                   if sum(((i >> wire) & 1) << j for j, wire in enumerate(ws)) == outcome)
        expected = Fraction(mass, 2**power)
        require(expected == Fraction(claim["numerator"], 2**claim["denominator_power_of_two"]),
                "wrong exact ordered marginal")
        out.append([expected.numerator, expected.denominator])
    return compact, rank, out


def run(lean):
    seen, edges = orbit()
    routes = [("shortest_signed_state", state, initial, path)
              for state, (initial, path) in seen.items()]
    for before, (initial, path) in seen.items():
        for gate in GATES:
            after = step(before, gate)
            if gate[0] == "h" and after[1] < before[1]:
                routes.append(("all_rank_decreasing_h_edges", after, initial, (*path, gate)))
    with tempfile.TemporaryDirectory(prefix="phase10-exact-orbit-") as d:
        directory = Path(d)
        build = directory / "build"
        build.mkdir()
        cp, qp = directory / "record.scw3", directory / "expected.json"
        rows = []
        for kind, state, initial, path in routes:
            req = request(initial, path)
            cert = producer.build_certificate(req)
            compact, rank, probs = compare(cert, state)
            bdata = binary.encode(cert)
            qdata = (json.dumps(req, sort_keys=True, separators=(",", ":")) + "\n").encode("ascii")
            cp.write_bytes(bdata)
            qp.write_bytes(qdata)
            verdict = lean_entry.verify(lean, build, cp, qp)
            require(verdict["status"] == "VERIFIED_BY_LEAN" and not verdict["authenticated"],
                    "unexpected Lean verdict")
            if kind == "all_rank_decreasing_h_edges":
                require(cert["hadamards"][-1][0] == 1,
                        "expected final membership witness on decreasing H edge")
            rows.append({
                "case": kind, "initial": initial,
                "last_hadamard_witness": cert["hadamards"][-1] if cert["hadamards"] else None,
                "path": req["circuit"]["gates"],
                "dense_numerators": state[0], "dense_h_power": state[1],
                "compact_numerators": compact, "compact_rank": rank,
                "ordered_marginals_reduced_pairs": probs,
                "amp_signs_and_exponents": [[c["sign"], c["denominator_sqrt2_power"]]
                                            for c in cert["amplitudes"]],
                "verdict": verdict,
            })
    return {
        "status": "PASS", "qubits": N, "gate_alphabet": GATES,
        "reachable_signed_states": len(seen), "enumerated_dense_edges": edges,
        "maximum_shortest_path": max(len(path) for _, path in seen.values()),
        "ordered_marginals": MARGINALS, "signed_amplitude_checks": SIZE * len(routes),
        "ordered_marginal_checks": len(MARGINALS) * len(routes),
        "lean_verified_records": len(routes), "rank_decreasing_edges_replayed": len(routes) - len(seen),
        "producer_input_scope": "one shortest path per signed orbit state, plus one per decreasing H edge",
        "tools": {"python": sys.version, "lean": lean_entry.check_version(lean),
                  "source_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest()},
        "records": rows,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--lean", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    result = run(a.lean.resolve(strict=True))
    a.output.write_text(json.dumps(result, sort_keys=True, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
