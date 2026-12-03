"""Generate deterministic SCW3 controls and replay the offline Lean CLI.

The unchanged Python producer/checker are fixture oracles only. The Lean
runner receives only the wire certificate and a separately supplied request.
"""
import argparse
from copy import deepcopy
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
from time import perf_counter_ns

from tools import clifford_contract_v2 as contract
from tools import clifford_witness_binary as wire
from tools import clifford_witness_v3 as witness

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "evidence" / "rust-quantum-phase6"


@dataclass(frozen=True)
class Case:
    name: str
    category: str
    certificate: bytes
    expected: bytes
    accepts: bool


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def request(n, gates, *, basis=0, amplitudes=None, probabilities=None):
    return {
        "schema": contract.REQUEST_SCHEMA,
        "policy": contract.POLICY,
        "circuit": {"qubits": n, "initial_basis": basis, "gates": gates},
        "amplitude_queries": [0] if amplitudes is None else amplitudes,
        "probability_queries": ([{"wires": [], "outcome": 0}]
                                if probabilities is None else probabilities),
    }


def mixed_request():
    return request(
        3, [["h", [0]], ["cx", [0, 1]], ["z", [1]],
            ["h", [1]], ["h", [1]], ["h", [2]]],
        basis=4, amplitudes=[7, 3, 4, 1, 0],
        probabilities=[
            {"wires": [0, 1], "outcome": 0},
            {"wires": [1, 0], "outcome": 1},
            {"wires": [1, 0], "outcome": 3},
            {"wires": [], "outcome": 0},
        ],
    )


def path_graph(n):
    # H on every column, then adjacent signed CZ (H-CX-H) transitions.
    gates = [["h", [i]] for i in range(n)]
    for i in range(n - 1):
        gates.extend([["h", [i + 1]], ["cx", [i, i + 1]], ["h", [i + 1]]])
    return request(
        n, gates, basis=1 << (n - 1),
        amplitudes=[0, 1, 3, 1 << (n - 1), (1 << n) - 1],
        probabilities=[
            {"wires": [n - 1, 0], "outcome": 1},
            {"wires": [0, n - 1], "outcome": 1},
            {"wires": [0], "outcome": 1},
        ],
    )


def large_sparse(n):
    return request(
        n, [["h", [0]], *[["cx", [0, i]] for i in range(1, n)], ["z", [n - 1]]],
        amplitudes=[0, (1 << n) - 1, 1 << (n - 1)],
        probabilities=[
            {"wires": [n - 1, 0], "outcome": 3},
            {"wires": [0, n - 1], "outcome": 1},
            {"wires": [n - 1], "outcome": 1},
        ],
    )


def seal(cert):
    cert.pop("record_sha256", None)
    cert["record_sha256"] = sha(witness.canonical(cert))
    return cert


def wire_without_envelope_validation(cert):
    """Use the existing raw typed-value writer solely to build bad fixtures."""
    writer = wire._Writer()
    writer.value(cert)
    return bytes(writer.data)


def make_cases():
    raw = (ARCHIVE / "example-witness.scw3").read_bytes()
    original_request = (ARCHIVE / "example-request.json").read_bytes()
    cases = [Case("archived-original", "success", raw, original_request, True)]
    base_request = mixed_request()
    base = witness.build_certificate(base_request)
    expected = witness.canonical(base_request) + b"\n"
    original = wire.encode(base)
    cases.append(Case("ordered-signed-mixed", "success", original, expected, True))
    for name, item in (
        ("positive-empty-support-queries", request(1, [], amplitudes=[], probabilities=[])),
        ("positive-graph-9", path_graph(9)),
        ("positive-graph-33", path_graph(33)),
        ("positive-packed-boundary-ghz-65", large_sparse(65)),
        ("positive-sparse-high-wire-ghz-1000", large_sparse(1000)),
    ):
        cases.append(Case(name, "success", wire.encode(witness.build_certificate(item)),
                          witness.canonical(item) + b"\n", True))
    nonunique = deepcopy(base)
    nonunique["hadamards"][0][1] ^= 4  # Still separates e_0 from the zero span.
    cases.append(Case("positive-alternate-separator", "success", wire.encode(seal(nonunique)),
                      expected, True))

    ranked = len(base["state"]["columns"])
    semantic = {
        "forged-global-phase": lambda c: c["state"].update(global_phase=1 ^ c["state"]["global_phase"]),
        "forged-signed-amplitude": lambda c: c["amplitudes"][1].update(sign=1),
        "forged-growth-hint": lambda c: c["hadamards"].__setitem__(0, [0, 0]),
        "forged-contraction-hint": lambda c: c["hadamards"].__setitem__(2, [1, 0]),
        "forged-amplitude-separator": lambda c: c["amplitude_witnesses"].__setitem__(3, [0, 0]),
        "forged-marginal-separator": lambda c: c["probability_witnesses"].__setitem__(1, [0, 0]),
        "forged-projection-rank": lambda c: c["projections"].__setitem__(0, [[], [], [0] * ranked]),
        "forged-projection-dual": lambda c: c["projections"][0][1].__setitem__(0, 0),
        "forged-dependent-recomposition": lambda c: c["projections"][0][2].__setitem__(0, 1),
    }
    for name, change in semantic.items():
        forged = deepcopy(base)
        change(forged)
        cases.append(Case(name, "fresh-resealed-math", wire.encode(seal(forged)), expected, False))

    # Different from a padded wire integer: these are canonical integers
    # with a fresh digest but invalid for their decoded physical/live widths.
    offset_over_width = deepcopy(base)
    offset_over_width["state"]["offset"] = 1 << base_request["circuit"]["qubits"]
    cases.append(Case("fresh-reseal-offset-width", "fresh-resealed-width",
                      wire_without_envelope_validation(seal(offset_over_width)), expected, False))
    coordinate_over_rank = deepcopy(base)
    coordinate_over_rank["hadamards"][2] = [1, 4]  # 3 physical bits, live rank 2.
    cases.append(Case("fresh-reseal-h-live-coordinate", "fresh-resealed-width",
                      wire.encode(seal(coordinate_over_rank)), expected, False))

    missing = deepcopy(base)
    missing["amplitudes"].pop()
    missing["amplitude_witnesses"].pop()
    cases.append(Case("fresh-reseal-missing-claim", "structure",
                      wire_without_envelope_validation(seal(missing)), expected, False))
    missing_hint = deepcopy(base)
    missing_hint["hadamards"].pop()
    cases.append(Case("fresh-reseal-missing-transition", "structure",
                      wire_without_envelope_validation(seal(missing_hint)), expected, False))

    fewer = deepcopy(base_request)
    fewer["amplitude_queries"].pop()
    reordered = deepcopy(base_request)
    reordered["probability_queries"].reverse()
    substitute = deepcopy(base_request)
    substitute["circuit"]["gates"][2] = ["z", [0]]
    for name, new in (("withheld-request-query", fewer), ("reordered-query-request", reordered),
                      ("substituted-gate-request", substitute)):
        cases.append(Case(name, "external-request-binding",
                          wire.encode(witness.build_certificate(new)), expected, False))
    request_without_binding = b'{"schema":null,"schema":null}'
    cases.append(Case("duplicate-expected-json-key", "external-request-framing",
                      original, request_without_binding, False))

    stale = deepcopy(base)
    stale["record_sha256"] = ("0" if stale["record_sha256"][0] != "0" else "1") + stale["record_sha256"][1:]
    cases.append(Case("corrupted-record-hash", "integrity",
                      wire_without_envelope_validation(stale), expected, False))
    require(original[:6] == b"SCW3\x84\x0a", "fixture transport tag or envelope count changed")
    for name, malformed in {
        "noncanonical-count-varint": original[:5] + b"\x8a\x00" + original[6:],
        "duplicate-wire-map-key": b"SCW3\x84\x02\x01a\x00\x01a\x00",
        "out-of-order-wire-map-key": b"SCW3\x84\x02\x01b\x00\x01a\x00",
        "noncanonical-padded-integer": b"SCW3\x84\x01\x01a\x80\x02\x80\x00",
        "noncanonical-inline-as-extended": b"SCW3\x84\x01\x01a\x80\x01\x7f",
        "invalid-non-ascii-map-key": b"SCW3\x84\x01\x01\xff\x00",
        "wrong-wire-magic": b"SCB2" + original[4:],
        "truncated-certificate": original[:-1],
        "trailing-certificate-byte": original + b"\x00",
    }.items():
        cases.append(Case(name, "transport", malformed, expected, False))
    return cases


def oracle_result(case):
    """Pure, held-open baseline under the unchanged Python v2/v3 API."""
    try:
        request = contract.validate_request(
            contract._parse_json(case.expected, contract.MAX_REQUEST_BYTES)
        )
        return witness.verify(wire.decode(case.certificate), request)["status"] == "VERIFIED"
    except (ValueError, RuntimeError):
        return False


def replay(lean, build_dir, *, case_name=None):
    rows = []
    cases = make_cases()
    if case_name is not None:
        selected = [case for case in cases if case.name == case_name]
        require(len(selected) == 1, "unknown case name")
        # A focused negative replay still needs a positive control through
        # the same compiler, adapter and pinned build directory.
        cases = selected if selected[0].accepts else [cases[0], *selected]
    with tempfile.TemporaryDirectory(prefix="sharkbyte-scw3-lean-cases-") as temp:
        work = Path(temp)
        for case in cases:
            require(oracle_result(case) == case.accepts, f"fixture oracle mismatch: {case.name}")
            cert = work / (case.name + ".scw3")
            expected = work / (case.name + ".json")
            cert.write_bytes(case.certificate)
            expected.write_bytes(case.expected)
            command = [sys.executable, "-OO", "-B", "-m", "tools.verify_clifford_scw3_lean",
                       "--lean", str(lean), "--build-dir", str(build_dir), str(cert), str(expected)]
            started = perf_counter_ns()
            result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True,
                                    encoding="utf-8", timeout=300)
            elapsed = perf_counter_ns() - started
            lines = result.stdout.strip().splitlines()
            verdict = None
            if case.accepts:
                require(result.returncode == 0 and len(lines) == 1,
                        f"{case.name} did not verify: {result.stderr.strip()} {result.stdout.strip()}")
                verdict = json.loads(lines[0])
                require(verdict.get("status") == "VERIFIED_BY_LEAN", f"{case.name}: wrong verdict")
                request_bytes = case.expected[:-1] if case.expected.endswith(b"\n") else case.expected
                require(verdict.get("input_certificate_sha256") == sha(case.certificate)
                        and verdict.get("request_sha256") == sha(request_bytes)
                        and verdict.get("record_sha256") == wire.decode(case.certificate)["record_sha256"]
                        and verdict.get("authenticated") is False,
                        f"{case.name}: verdict did not bind checked bytes or overstated provenance")
                diagnostic = ""
            else:
                diagnostic = result.stderr.strip()
                require(0 < result.returncode < 128 and not lines and diagnostic,
                        f"{case.name}: no definite refusal ({result.returncode}): {lines}, {diagnostic}")
                infra = ("timed out", "traceback", "source/object inventory", "build directory",
                         "no such file or directory", "unexpected axiom", "lean reported an admission",
                         "pinned lean", "compiler error")
                require(diagnostic.startswith("Phase 9 SCW3 refused:")
                        and not any(term in diagnostic.lower() for term in infra),
                        f"{case.name}: runner or build failure is not protocol rejection: {diagnostic}")
            rows.append({
                "case": case.name, "category": case.category, "accepted": case.accepts,
                "certificate_sha256": sha(case.certificate), "certificate_bytes": len(case.certificate),
                "expected_request_file_sha256": sha(case.expected), "exit_code": result.returncode,
                "command_wall_ns": elapsed, "diagnostic": diagnostic[:500],
                "verdict": verdict,
            })
    manifest = build_dir / "phase9-manifest.json"
    identity = json.loads(manifest.read_bytes())["identity"] if manifest.is_file() else None
    return {
        "schema": "sharkbyte-offline-scw3-lean-replay/v1",
        "status": "PASS", "platform": platform.system(), "arch": platform.machine(),
        "python_optimization": sys.flags.optimize, "lean_binary_sha256": sha(lean.read_bytes()),
        "accepted": sum(row["accepted"] for row in rows),
        "refused": sum(not row["accepted"] for row in rows), "cases": rows,
        "authenticated": False,
        "checked_build_identity": identity,
        "runner_sha256": sha((ROOT / "tools" / "verify_clifford_scw3_lean.py").read_bytes()),
        "driver_sha256": sha(Path(__file__).read_bytes()),
        "timing_scope": "Whole command wall time; first case can include trust-zero Lean build.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lean", type=Path, required=True)
    parser.add_argument("--build-dir", type=Path, required=True)
    parser.add_argument("--case")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = replay(args.lean.resolve(strict=True), args.build_dir.resolve(), case_name=args.case)
    if args.output:
        with args.output.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(json.dumps(report, sort_keys=True, indent=2) + "\n")
    print(json.dumps({k: v for k, v in report.items() if k != "cases"}, sort_keys=True))


if __name__ == "__main__":
    main()
