"""Cross-check complete small signed states and terminal marginals with Phase 3."""
import hashlib
import itertools
import json
import random
import sys

from sharkbyte_alpha.quantum_exact import exact_state
from tools import clifford_contract_v2 as v2
from tools import clifford_witness_v3 as witness


def circuits():
    gates = [[op, [wire]] for op in ("x", "z", "h") for wire in range(2)]
    gates.extend((["cx", [0, 1]], ["cx", [1, 0]]))
    for length in range(4):
        for chain in itertools.product(gates, repeat=length):
            for basis in range(4):
                yield 2, list(chain), basis
    rng = random.Random(605413)
    for _ in range(64):
        chain = []
        for _ in range(32):
            op = rng.choice(("x", "z", "h", "cx"))
            chain.append([op, rng.sample(range(3), 2 if op == "cx" else 1)])
        yield 3, chain, rng.randrange(8)


def run():
    result = {"circuits": 0, "signed_amplitudes": 0, "marginals": 0,
              "optimization": sys.flags.optimize, "phase3_reference": True}
    corpus = hashlib.sha256()
    for n, gates, basis in circuits():
        # Equivalent terminal marginals include reversed wires and the empty set.
        queries = [{"wires": wires, "outcome": outcome}
                   for wires in ([], [0], [n - 1], [0, n - 1], [n - 1, 0])
                   for outcome in range(1 << len(wires))]
        req = {"schema": v2.REQUEST_SCHEMA, "policy": v2.POLICY,
               "circuit": {"qubits": n, "initial_basis": basis, "gates": gates},
               "amplitude_queries": list(range(1 << n)), "probability_queries": queries}
        corpus.update(witness.canonical(req) + b"\n")
        cert = witness.build_certificate(req)
        if witness.verify(cert, req)["status"] != "VERIFIED":
            raise RuntimeError("valid witness did not verify")
        nn, h = exact_state({"n": n, "gates": gates, "initial_basis": basis})
        for i, item in enumerate(cert["amplitudes"]):
            sign, exponent = item["sign"], item["denominator_sqrt2_power"]
            if sign != (nn[i] > 0) - (nn[i] < 0) or (
                    sign and nn[i] ** 2 << exponent != 1 << h):
                raise RuntimeError("signed exact amplitude mismatch")
        for item in cert["probabilities"]:
            energy = sum(x ** 2 for i, x in enumerate(nn)
                         if sum(((i >> wire) & 1) << j for j, wire in
                                enumerate(item["wires"])) == item["outcome"])
            if energy << item["denominator_power_of_two"] != item["numerator"] << h:
                raise RuntimeError("exact marginal mismatch")
        result["circuits"] += 1
        result["signed_amplitudes"] += len(cert["amplitudes"])
        result["marginals"] += len(queries)
    result["request_stream_sha256"] = corpus.hexdigest()
    return result


if __name__ == "__main__":
    print(json.dumps(run(), sort_keys=True))
