"""Bounded Phase 10 SCW3 parser and certificate differential replay.

This fixed offline corpus checks format and mathematical rejection boundaries.
It is not fuzzing, a security assessment, or a runtime-containment test.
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
from tools import replay_scw3_lean_adversarial as old

ROOT = Path(__file__).resolve().parents[1]
RUNNER = ROOT / "tools" / "verify_clifford_scw3_lean.py"


@dataclass(frozen=True)
class Fixture:
    name: str
    certificate: bytes
    expected_request: bytes
    lane: str
    python_stage: str
    lean_reason: str = ""


def require(flag, reason):
    if not flag:
        raise RuntimeError(reason)


def sha(payload):
    return hashlib.sha256(payload).hexdigest()


def le(value):
    """Minimal ULEB for the small length fields used by this fixed corpus."""
    if not 0 <= value < 16384:
        raise ValueError("fixture length out of scope")
    return bytes([value]) if value < 128 else bytes([(value & 127) | 128, value >> 7])


def cases():
    spec = old.mixed_request()
    expected = witness.canonical(spec) + b"\n"
    cert = witness.build_certificate(spec)
    raw = wire.encode(cert)
    rows = [Fixture("archive-preserved", (old.ARCHIVE / "example-witness.scw3").read_bytes(),
                    (old.ARCHIVE / "example-request.json").read_bytes(), "positive", "verified"),
            Fixture("signed-order-control", raw, expected, "positive", "verified")]

    def control(name, data, lane, stage, reason, request=expected):
        rows.append(Fixture(name, data, request, lane, stage, reason))

    high = old.request(1000, [], basis=1 << 999, amplitudes=[1 << 999, 0],
                       probabilities=[{"wires": [999, 0], "outcome": 1}])
    control("valid-1000-bit-basis", wire.encode(witness.build_certificate(high)), "positive",
            "verified", "", witness.canonical(high))

    # Syntactically valid edge values become envelope refusals, not parser
    # refusals: this explicitly tests both sides of the selected boundaries.
    for length in (127, 128, 256):
        control(f"text-length-{length}-parses", b"SCW3\x82" + le(length) + b"x" * length,
                "parser-positive-envelope-negative", "envelope", "expected SCW3 object")
    control("depth-16-parses", b"SCW3" + b"\x83\x01" * 16 + b"\x00",
            "parser-positive-envelope-negative", "envelope", "expected SCW3 object")
    control("unsigned-1000-bit-parses", b"SCW3\x80\x7d" + bytes(124) + b"\x80",
            "parser-positive-envelope-negative", "envelope", "expected SCW3 object")

    for name, data, reason in (
        ("depth-17-refused", b"SCW3" + b"\x83\x01" * 17 + b"\x00", "nesting budget"),
        ("text-257-refused", b"SCW3\x82" + le(257) + b"x" * 257, "count exceeds its budget"),
        ("map-count-65-refused", b"SCW3\x84" + le(65), "count exceeds its budget"),
        ("array-count-4097-refused", b"SCW3\x83" + le(4097), "count exceeds its budget"),
        ("unsigned-1001-bit-refused", b"SCW3\x80\x7e" + bytes(125) + b"\x01",
         "count exceeds its budget"),
        ("overlong-count-refused", b"SCW3\x82\x81\x00x", "nonminimal SCW3 count"),
        ("padded-integer-refused", b"SCW3\x80\x02\x80\x00", "nonminimal SCW3 integer"),
        ("extended-inline-refused", b"SCW3\x80\x01\x7f", "noncanonical SCW3 integer"),
        ("integer-truncation-refused", b"SCW3\x80\x02\x80", "truncated SCW3"),
        ("duplicate-key-refused", b"SCW3\x84\x02\x01x\x00\x01x\x00",
         "duplicate or unordered SCW3 map key"),
        ("out-of-order-key-refused", b"SCW3\x84\x02\x01z\x00\x01a\x00",
         "duplicate or unordered SCW3 map key"),
        ("alien-tag-refused", b"SCW3\x85", "unknown SCW3 tag"),
        ("trailing-leaf-refused", raw + b"\n", "trailing SCW3 bytes"),
    ):
        control(name, data, "transport", "transport", reason)

    outside = deepcopy(cert)
    outside["state"]["offset"] = 1 << 3
    control("resealed-physical-width", old.wire_without_envelope_validation(old.seal(outside)),
            "resealed-type-width", "envelope", "unsigned integer out of range: state offset")
    hint = deepcopy(cert)
    ordinal = 2  # H(0), H(1) grow; next H(1) contracts live rank two.
    kind, old_coord = hint["hadamards"][ordinal]
    require(kind == 1 and 0 < old_coord < 4, "fixture no longer has the intended live witness")
    hint["hadamards"][ordinal] = [1, old_coord | 4]  # Preserve all valid low coordinates.
    control("resealed-live-width-preserving-low-bits", wire.encode(old.seal(hint)),
            "resealed-math", "verification", "rejected compact circuit replay/Hadamard proof")
    sign = deepcopy(cert)
    sign["amplitudes"][1]["sign"] *= -1
    control("resealed-amplitude-sign", wire.encode(old.seal(sign)), "resealed-math", "verification",
            "rejected ordered binding, signed amplitude or exact projected marginal proof")
    dual = deepcopy(cert)
    dual["projections"][0][1][0] = 0
    control("resealed-projection-dual", wire.encode(old.seal(dual)), "resealed-math", "verification",
            "rejected ordered binding, signed amplitude or exact projected marginal proof")

    smaller = deepcopy(spec)
    smaller["probability_queries"].pop()
    control("resealed-omitted-request-query", wire.encode(witness.build_certificate(smaller)),
            "external-binding", "verification", "externally supplied expected request differs")
    other = deepcopy(spec)
    other["amplitude_queries"].reverse()
    control("different-expected-query-order", raw, "external-binding", "verification",
            "externally supplied expected request differs", witness.canonical(other) + b"\n")
    control("expected-extra-line", raw, "external-binding", "expected-request",
            "externally supplied expected request differs", expected + b"\n")
    stale = deepcopy(cert)
    before = stale["record_sha256"]
    stale["record_sha256"] = ("0" if before[0] != "0" else "1") + before[1:]
    control("stale-integrity-seal", old.wire_without_envelope_validation(stale), "integrity",
            "envelope", "SCW3 integrity seal mismatch")

    require(len({row.name for row in rows}) == len(rows), "nonunique fixture name")
    # Only first-order protocol controls: no large allocations or stress traffic.
    require(max(len(row.certificate) for row in rows) <= 4096, "fixture exceeds finite scope")
    return rows


def python_check(row):
    try:
        reader = wire._Reader(row.certificate)
        if reader.read(len(wire.MAGIC)) != wire.MAGIC:
            raise ValueError("wrong SCW3 magic")
        reader.value()
        if reader.pos != len(row.certificate):
            raise ValueError("trailing SCW3 bytes")
    except ValueError as exc:
        return "transport", str(exc)
    try:
        certificate = wire.decode(row.certificate)
    except ValueError as exc:
        return "envelope", str(exc)
    try:
        expected = contract.validate_request(
            contract._parse_json(row.expected_request, contract.MAX_REQUEST_BYTES)
        )
    except ValueError as exc:
        return "expected-request", str(exc)
    try:
        verdict = witness.verify(certificate, expected)
    except (ValueError, RuntimeError) as exc:
        return "verification", str(exc)
    require(verdict.get("status") == "VERIFIED", "Python oracle verdict differs")
    return "verified", ""


def corpus_fingerprint(rows):
    joined = b"".join(
        witness.canonical([row.name, row.lane, row.python_stage, row.lean_reason,
                           sha(row.certificate), sha(row.expected_request)]) + b"\n"
        for row in rows
    )
    return sha(joined)


def replay(lean=None, build_dir=None):
    fixtures = cases()
    results = []
    with tempfile.TemporaryDirectory(prefix="phase10-scw3-fixtures-") if lean else EmptyContext() as temp:
        for row in fixtures:
            actual, diagnostic = python_check(row)
            require(actual == row.python_stage,
                    f"{row.name}: Python stage differs: {actual}, {diagnostic}")
            item = {
                "case": row.name, "lane": row.lane, "python_stage": actual,
                "python_diagnostic": diagnostic,
                "certificate_bytes": len(row.certificate), "certificate_sha256": sha(row.certificate),
                "expected_request_sha256": sha(row.expected_request),
            }
            if lean:
                cert, req = Path(temp) / "fixture.scw3", Path(temp) / "expected.json"
                cert.write_bytes(row.certificate)
                req.write_bytes(row.expected_request)
                started = perf_counter_ns()
                proc = subprocess.run([
                    sys.executable, "-OO", "-B", "-m", "tools.verify_clifford_scw3_lean",
                    "--lean", str(lean), "--build-dir", str(build_dir), str(cert), str(req),
                ], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=300)
                elapsed = perf_counter_ns() - started
                reason = proc.stderr.strip()
                if actual == "verified":
                    require(proc.returncode == 0 and not reason, f"{row.name}: {reason}")
                    verdict = json.loads(proc.stdout)
                    require(verdict.get("status") == "VERIFIED_BY_LEAN"
                            and verdict.get("input_certificate_sha256") == sha(row.certificate)
                            and verdict.get("record_sha256") == wire.decode(row.certificate)["record_sha256"]
                            and verdict.get("authenticated") is False,
                            f"{row.name}: altered positive verdict")
                    item.update(lean="verified", lean_verdict=verdict)
                else:
                    require(proc.returncode == 1 and not proc.stdout.strip()
                            and row.lean_reason in reason
                            and "Traceback" not in reason and "timed out" not in reason.lower(),
                            f"{row.name}: not a definite expected Lean refusal: {reason}")
                    item.update(lean="refused", lean_diagnostic=reason.splitlines()[-1][-500:])
                item.update(command_wall_ns=elapsed)
            results.append(item)
    report = {
        "schema": "sharkbyte-phase10-scw3-boundary-differential/v1",
        "status": "PASS", "platform": {"system": platform.system(), "arch": platform.machine()},
        "optimization": sys.flags.optimize, "python_version": platform.python_version(),
        "fixture_stream_sha256": corpus_fingerprint(fixtures),
        "fixture_count": len(fixtures),
        "intended_verifies": sum(row.python_stage == "verified" for row in fixtures),
        "intended_refuses": sum(row.python_stage != "verified" for row in fixtures),
        "max_fixture_bytes": max(len(row.certificate) for row in fixtures),
        "source_sha256": {
            str(path.relative_to(ROOT)): sha(path.read_bytes()) for path in
            (Path(__file__), RUNNER, Path(wire.__file__), Path(witness.__file__), Path(old.__file__))
        },
        "checked_lean": lean is not None, "authenticated": False, "cases": results,
    }
    if lean:
        manifest = json.loads((build_dir / "phase9-manifest.json").read_bytes())
        report["checked_build_identity"] = manifest["identity"]
    return report


class EmptyContext:
    def __enter__(self):
        return None

    def __exit__(self, *_):
        return False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lean", type=Path, help="run the frozen Lean checker as well as Python")
    parser.add_argument("--build-dir", type=Path, help="fresh or matching Lean build cache")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if bool(args.lean) != bool(args.build_dir):
        parser.error("--lean and --build-dir are required together")
    result = replay(args.lean.resolve(strict=True) if args.lean else None,
                    args.build_dir.resolve() if args.build_dir else None)
    if args.output:
        with args.output.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(json.dumps({key: value for key, value in result.items() if key != "cases"},
                     sort_keys=True))


if __name__ == "__main__":
    main()
