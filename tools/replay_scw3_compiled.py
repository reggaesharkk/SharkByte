"""Process-level agreement controls for compiled/interpretive Lean SCW3 paths."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from time import perf_counter_ns

from tools import replay_scw3_lean_adversarial as controls
from tools import verify_clifford_scw3_compiled as compiled
from tools import verify_clifford_scw3_lean as interpreted


def replay(lean, executable, exe_hash):
    """Independent process build/load check; actual acceptance uses identical mathematical core."""
    lean = Path(lean).resolve(strict=True)
    executable = Path(executable).resolve(strict=True)
    cases = controls.make_cases()
    observations = []
    with tempfile.TemporaryDirectory(prefix="scw3-compiled-replay-") as tmp:
        work = Path(tmp)
        obj = work / "fresh-interpreted"
        obj.mkdir()
        _, env = interpreted.prepare(lean, obj)
        cert, req = work / "candidate.scw3", work / "expected.json"
        for case in cases:
            print(f"Replaying {case.name}", file=sys.stderr, flush=True)
            cert.write_bytes(case.certificate)
            req.write_bytes(case.expected)
            phases = {}
            begin = perf_counter_ns()
            try:
                observed = compiled.verify(executable, exe_hash, cert, req, profile=phases)
                compiled_status, diagnostic = "ACCEPTED", ""
            except ValueError as exc:
                observed, compiled_status, diagnostic = None, "REFUSED", str(exc)
            compiled_ns = perf_counter_ns() - begin

            active_env = env | {"SHARKBYTE_SCW3_CERTIFICATE": str(cert),
                                "SHARKBYTE_SCW3_EXPECTED": str(req)}
            begin = perf_counter_ns()
            try:
                output = interpreted.lean_run([lean, "--trust=0", interpreted.ENTRY], active_env, 20)
                expected_record = compiled.accepted_seal(output)
                interpreted_status, interp_diagnostic = "ACCEPTED", ""
            except ValueError as exc:
                output = expected_record = None
                interpreted_status, interp_diagnostic = "REFUSED", str(exc)[:1000]
            except subprocess.TimeoutExpired:
                output = expected_record = None
                interpreted_status, interp_diagnostic = "TIMEOUT", "20-second direct process limit"
            interpreted_ns = perf_counter_ns() - begin

            wanted = "ACCEPTED" if case.accepts else "REFUSED"
            if compiled_status != wanted or interpreted_status not in (wanted, "TIMEOUT"):
                raise RuntimeError(f"execution mode disagreement on {case.name}: "
                                   f"{compiled_status} != {interpreted_status}, wanted {wanted}")
            record = {
                "case": case.name, "category": case.category, "expected": wanted,
                "decision": "OPEN_INTERPRETED_TIMEOUT" if interpreted_status == "TIMEOUT" else "PASS_AGREEMENT",
                "certificate_bytes": len(case.certificate), "certificate_sha256": compiled.sha(case.certificate),
                "expected_request_sha256": compiled.sha(case.expected),
                "compiled": {"status": compiled_status, "duration_ns": compiled_ns,
                             "phases": phases, "diagnostic": diagnostic},
                "interpreted": {"status": interpreted_status, "duration_ns": interpreted_ns,
                                "diagnostic": interp_diagnostic},
            }
            if case.accepts and interpreted_status == "ACCEPTED":
                if observed["record_sha256"] != expected_record:
                    raise RuntimeError(f"record seal disagreement on {case.name}")
                # Direct packet comparison, in addition to independent pinned
                # verifier outcomes. This second process is not part of timing.
                native_output = compiled.run_process(executable, cert, req)
                if native_output != output:
                    raise RuntimeError(f"canonical output disagreement on {case.name}")
                record["exact_canonical_packet_equality"] = True
                record["output_sha256"] = compiled.sha(output)
                record["record_sha256"] = expected_record
            observations.append(record)

        cert.write_bytes(cases[0].certificate)
        req.write_bytes(cases[0].expected)
        try:
            compiled.verify(executable, "0" * 64, cert, req)
        except ValueError as exc:
            if "SHA-256 mismatch" not in str(exc):
                raise RuntimeError("unexpected wrong-pin error") from exc
            wrong_pin = {"status": "REFUSED", "diagnostic": str(exc)}
        else:
            raise RuntimeError("executable with wrong pin was accepted")

    return {
        "scope": "Linux process execution agreement on bounded fixtures, not compiler correctness.",
        "compiled_executable_sha256": exe_hash,
        "lean_executable_sha256": compiled.sha(lean.read_bytes()),
        "host_and_fixture_source_sha256": {
            Path(m.__file__).name: compiled.sha(Path(m.__file__).read_bytes())
            for m in (compiled, interpreted, controls)
        } | {Path(__file__).name: compiled.sha(Path(__file__).read_bytes())},
        "wrong_pin": wrong_pin, "cases": observations,
        "timing_scope": "One same-case replay sample per execution mode; not a benchmark. Exact packets compared on a separate untimed compiled run.",
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--lean", required=True)
    p.add_argument("--compiled", required=True, type=Path)
    p.add_argument("--sha256", required=True)
    args = p.parse_args()
    if not (lean := shutil.which(args.lean)):
        p.error("Lean not found")
    data = replay(lean, args.compiled, args.sha256)
    print(json.dumps(data, indent=2))


if __name__ == "__main__":
    main()
