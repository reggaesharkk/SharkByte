"""Compare the additive Lean theorem entry against pinned finite controls."""
import argparse
from copy import deepcopy
import json
import os
from pathlib import Path
import tempfile

from tools import clifford_witness_binary as wire, clifford_witness_v3 as witness
from tools.replay_scw3_phase10_adversarial import Fixture, cases, corpus_fingerprint, sha
from tools.replay_scw3_phase10_clean import PIN, ROOT, child, hash_path, require
from tools import replay_scw3_lean_adversarial as prior

ENTRY = ROOT / "research/clifford-interface/ReplayExternal.lean"


def fixtures():
    rows = cases()
    request = prior.mixed_request()
    baseline = wire.encode(witness.build_certificate(request))
    positive = witness.canonical(request)
    for name, edit in [
        ("external-register-width", lambda r: r["circuit"].__setitem__("qubits", 4)),
        ("external-initial-basis", lambda r: r["circuit"].__setitem__("initial_basis", 0)),
        ("external-gate-order", lambda r: r["circuit"]["gates"].reverse()),
        ("external-marginal-order", lambda r: r["probability_queries"].reverse()),
        ("external-marginal-wire-order", lambda r: r["probability_queries"][0]["wires"].reverse()),
        ("external-marginal-outcome", lambda r: r["probability_queries"][0].__setitem__(
            "outcome", r["probability_queries"][0]["outcome"] ^ 1)),
        ("external-policy", lambda r: r.__setitem__("policy", "different-offline-policy")),
    ]:
        other = deepcopy(request)
        edit(other)
        expected = witness.canonical(other)
        require(expected != positive, f"control did not alter request: {name}")
        rows.append(Fixture(name, baseline, expected, "external-binding", "verification",
                            "externally supplied expected request differs"))
    rows.append(Fixture("exact-no-lf", baseline, positive, "positive", "verified"))
    return rows


def replay(lean, objects, report):
    require(hash_path(lean) == PIN, "unexpected Lean executable")
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("LEAN_", "SHARKBYTE_SCW3_"))}
    rows = fixtures()
    report["fixture_stream_sha256"] = corpus_fingerprint(rows)
    report["entry_sha256"] = hash_path(ENTRY)
    require(len(rows) == 37, "unexpected fixture count")
    with tempfile.TemporaryDirectory(prefix="sb-phase11-fixtures-") as directory:
        root = Path(directory)
        (root / "count").write_text(str(len(rows)), encoding="ascii")
        for i, fixture in enumerate(rows):
            (root / f"{i}.scw3").write_bytes(fixture.certificate)
            (root / f"{i}.json").write_bytes(fixture.expected_request)
        log = []
        report["steps"] = log
        result = child(log, "external-acceptance-controls", [lean, "--trust=0", ENTRY], env | {
            "LEAN_PATH": str(objects),
            "SHARKBYTE_SCW3_PHASE11_FIXTURES": directory,
        }, seconds=90)
    output = iter(result["output"].splitlines())
    verdicts = []
    for i, fixture in enumerate(rows):
        parts = next(output, "").split("\t", 2)
        require(len(parts) == 3 and parts[0] == str(i), f"misordered verdict: {fixture.name}")
        status, message = parts[1:]
        if fixture.python_stage == "verified":
            require(status == "ACCEPTED", f"unexpected refusal: {fixture.name}: {message}")
            body = next(output, "").encode("ascii")
            require(message == sha(body) == wire.decode(fixture.certificate)["record_sha256"],
                    f"wrong or missing body integrity: {fixture.name}")
        else:
            if fixture.name == "stale-integrity-seal":
                # The Lean theorem's premise concerns acceptExternal; the independent
                # SHA-256 seal guard still belongs to the outside runner.
                require(status == "ACCEPTED", "unexpected frozen seal-handling boundary")
                body = next(output, "").encode("ascii")
                require(message != sha(body), "stale seal must be refused by the host")
                status, message = "HOST_REFUSED", "SCW3 integrity seal mismatch"
            else:
                require(status == "REFUSED" and fixture.lean_reason in message,
                        f"unexpected treatment: {fixture.name}: {status}: {message}")
        verdicts.append({"case": fixture.name, "status": status, "detail": message,
                         "certificate_sha256": sha(fixture.certificate),
                         "expected_request_sha256": sha(fixture.expected_request)})
    require(next(output, None) is None, "unexpected extra Lean output")
    report["cases"] = verdicts
    report["counts"] = {kind: sum(row["status"] == kind for row in verdicts)
                        for kind in ("ACCEPTED", "REFUSED", "HOST_REFUSED")}
    report["status"] = "PASS"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lean", type=Path, required=True)
    parser.add_argument("--objects", type=Path, required=True,
                        help="reviewer-owned locally rebuilt objects (never supplied by producer)")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    report = {"schema": "sharkbyte-phase11-external-controls/v1",
              "status": "FAIL", "driver_sha256": hash_path(__file__), "authenticated": False}
    with args.out.open("x", encoding="utf-8") as file:
        try:
            replay(args.lean.resolve(strict=True), args.objects.resolve(strict=True), report)
        except Exception as exc:
            report["failure"] = f"{type(exc).__name__}: {exc}"
            raise
        finally:
            json.dump(report, file, indent=2, sort_keys=True)
            file.write("\n")


if __name__ == "__main__":
    main()
