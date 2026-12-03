#!/usr/bin/env python3
"""Replay Lean's independent SCW3 framing and compare a bounded integrity digest."""
import argparse
from copy import deepcopy
import hashlib
import hmac
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
LEAN_SOURCE = HERE / "Scw3.lean"
ARCHIVE = REPO / "evidence" / "rust-quantum-phase6"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":")).encode("ascii")


def check(lean, certificate, expected_request):
    """Check shape, binding and seal only, with no Python SCW3 parser."""
    for path in (certificate, expected_request):
        if not Path(path).is_file():
            raise ValueError("regular certificate and request files required")
    proc = subprocess.run([lean, "--trust=0", "--run", str(LEAN_SOURCE), str(certificate),
                           str(expected_request)], capture_output=True, check=False, timeout=45)
    if proc.returncode != 0:
        if proc.returncode != 1 or proc.stdout:
            raise RuntimeError(f"Lean replay infrastructure failed: {proc.stdout!r} {proc.stderr!r}")
        raise ValueError(proc.stderr.decode("utf-8").strip())
    seal, sep, body_lf = proc.stdout.partition(b"\n")
    if not sep or not body_lf.endswith(b"\n") or not re.fullmatch(rb"[0-9a-f]{64}", seal):
        raise RuntimeError("invalid Lean replay result")
    actual = sha(body_lf[:-1])
    if not hmac.compare_digest(seal.decode("ascii"), actual):
        raise ValueError("record SHA-256 mismatch")
    return {"status": "FRAMING_SHAPE_BINDING_SEAL_ACCEPTED", "record_sha256": actual}


def _count(n):
    if n < 128:
        return bytes([n])
    return bytes([(n & 127) | 128, n >> 7])


def _text(s):
    raw = s.encode("ascii")
    return _count(len(raw)) + raw


def _encode(v):
    """Small fixture generator, not a production encoder; malformed fixtures bypass checks."""
    if type(v) is int:
        if 0 <= v < 128:
            return bytes([v])
        if v == -1:
            return b"\x81"
        width = (v.bit_length() + 7) // 8
        return b"\x80" + _count(width) + v.to_bytes(width, "little")
    if type(v) is str:
        return b"\x82" + _text(v)
    if type(v) is list:
        return b"\x83" + _count(len(v)) + b"".join(map(_encode, v))
    if type(v) is dict:
        return b"\x84" + _count(len(v)) + b"".join(_text(k) + _encode(v[k]) for k in sorted(v))
    raise TypeError(type(v))


def _reseal(cert):
    body = {k: v for k, v in cert.items() if k != "record_sha256"}
    cert["record_sha256"] = sha(canonical(body))
    return b"SCW3" + _encode(cert)


def replay(lean):
    scw = (ARCHIVE / "example-witness.scw3").read_bytes()
    expected = (ARCHIVE / "example-request.json").read_bytes()
    example = json.loads((ARCHIVE / "example-witness.json").read_bytes())
    if b"SCW3" + _encode(example) != scw:
        raise RuntimeError("fixture builder does not reproduce historical bytes")
    accepted = check(lean, ARCHIVE / "example-witness.scw3", ARCHIVE / "example-request.json")
    cases = [
        ("magic", b"BAD3" + scw[4:], expected, "invalid SCW3 magic"),
        ("unknown_tag", scw[:4] + b"\xff" + scw[5:], expected, "unknown SCW3 tag"),
        ("truncated", scw[:-1], expected, "truncated SCW3"),
        ("trailing", scw + b"\0", expected, "trailing SCW3 bytes"),
        ("overlong_map_count", scw[:5] + bytes([scw[5] | 128, 0]) + scw[6:],
         expected, "nonminimal SCW3 count"),
        ("oversized_map_count", scw[:5] + b"\x7f" + scw[6:], expected, "count exceeds"),
        ("non_ascii_key", scw[:7] + b"\xff" + scw[8:], expected, "non-ASCII SCW3 text"),
        ("duplicate_map_key", b"SCW3\x84\x02\x01a\x00\x01a\x01", expected, "duplicate or unordered"),
        ("unordered_map_keys", b"SCW3\x84\x02\x01z\x00\x01a\x01", expected, "duplicate or unordered"),
        ("overlong_integer", b"SCW3\x80\x02\x80\x00", expected, "nonminimal SCW3 integer"),
        ("nesting_limit", b"SCW3" + b"\x83\x01" * 17 + b"\x00", expected, "nesting budget exhausted"),
        ("file_byte_limit", b"SCW3" + bytes(2 * 1024 * 1024), expected, "file byte budget exceeded"),
    ]
    mutated = deepcopy(example)
    mutated["record_sha256"] = "0" * 64
    cases.append(("forged_seal", b"SCW3" + _encode(mutated), expected, "record SHA-256 mismatch"))

    wrong_request = deepcopy(example)
    wrong_request["request"]["amplitude_queries"][:2] = wrong_request["request"]["amplitude_queries"][1::-1]
    wrong_request["amplitudes"][:2] = wrong_request["amplitudes"][1::-1]
    wrong_request["amplitude_witnesses"][:2] = wrong_request["amplitude_witnesses"][1::-1]
    cases.append(("resealed_request_and_claim_reorder", _reseal(wrong_request), expected,
                  "embedded request differs"))
    wrong_claim = deepcopy(example)
    wrong_claim["amplitudes"][:2] = wrong_claim["amplitudes"][1::-1]
    cases.append(("resealed_claim_reorder", _reseal(wrong_claim), expected, "claim order/binding mismatch"))
    malformed_projection = deepcopy(example)
    malformed_projection["projections"][0][1][0] = 4
    cases.append(("resealed_out_of_projection_dual", _reseal(malformed_projection), expected,
                  "projection dual outside wire mask"))
    observed = []
    with tempfile.TemporaryDirectory(prefix="sharkbyte-scw3-") as work:
        root = Path(work)
        for name, data, req, diagnosis in cases:
            cert, request = root / "attempt.scw3", root / "expected.json"
            cert.write_bytes(data)
            request.write_bytes(req)
            try:
                check(lean, cert, request)
            except ValueError as exc:
                if diagnosis not in str(exc):
                    raise RuntimeError(f"{name}: unexpected diagnostic: {exc}") from exc
                observed.append({"case": name, "status": "REJECTED", "diagnostic": str(exc),
                                 "input_sha256": sha(data)})
            else:
                raise RuntimeError(f"{name}: malformed input was accepted")
        numerical = deepcopy(example)
        numerical["amplitudes"][0]["sign"] = -numerical["amplitudes"][0]["sign"]
        cert.write_bytes(_reseal(numerical))
        boundary = check(lean, cert, request)
    version = subprocess.check_output([lean, "--version"], text=True, timeout=10).strip()
    return {
        "lean": version,
        "lean_executable_sha256": sha(Path(lean).read_bytes()),
        "input": {"certificate_sha256": sha(scw), "externally_supplied_request_sha256": sha(expected)},
        "sources": {p.name: sha(p.read_bytes()) for p in (LEAN_SOURCE, Path(__file__))},
        "archived_acceptance": accepted,
        "negative_replays": observed,
        "boundary_deliberately_false_signed_claim": boundary,
        "boundary": "Framing, shape, ordered binding, unkeyed integrity only; no numerical verdict.",
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--lean", default="lean")
    p.add_argument("--certificate", type=Path)
    p.add_argument("--expected-request", type=Path)
    args = p.parse_args()
    if bool(args.certificate) != bool(args.expected_request):
        p.error("--certificate and --expected-request must be set together")
    lean = shutil.which(args.lean)
    if not lean:
        p.error("Lean executable not found")
    if args.certificate:
        try:
            result = check(lean, args.certificate, args.expected_request)
        except ValueError as exc:
            p.exit(1, str(exc) + "\n")
    else:
        result = replay(lean)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
