"""Independently rebuild the frozen Phase 9 SCW3 Lean proof closure from source."""
import argparse
import json
import hashlib
import os
from pathlib import Path
import platform
import re
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "evidence"
BASELINE = "a8bb98ef26f96c5e2eb22a964dc5f1c2c6936d3c"
PIN = "bf8d54e4714cc4b03d3f6bb34c83b7202b87e49c8bfcbff6895c085bb90ceb38"
ENTRY = "research/clifford-byte-bridge/Scw3Entry.lean"
PRIOR = EVIDENCE / "rust-quantum-phase9/byte-to-original-circuit-lean435-linux-x86_64.json"
ARCHIVE = EVIDENCE / "rust-quantum-phase6"
NAMES = (
    "Sharkbyte.Scw3.Correspondence.retained_bytes_sound",
    "Sharkbyte.Scw3.Correspondence.no_ast_substitution",
    "Sharkbyte.Scw3.Correspondence.validate_external_request",
    "SharkByte.TerminalStateBinding.check_sound",
    "SharkByte.ProjectionTranslation.translatedMarginal_sound",
    "SharkByte.ProjectionTranslation.deriveDuals_sound",
    "SharkByte.ScalableTransition.checkStep_sound",
    "SharkByte.OriginalSemantics.accepted_original_circuit",
    "SharkByte.CheckedBridge.accepted_original_circuit",
    "SharkByte.Scw3Mathematics.byte_to_original_circuit",
)
AXIOMS = re.compile(r"'([^']+)' (?:depends on axioms: \[(.*?)\]|does not depend on any axioms)", re.S)
ALLOWED = {"propext", "Classical.choice", "Quot.sound"}


def hash_bytes(data):
    return hashlib.sha256(data).hexdigest()


def hash_path(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def require(ok, problem):
    if not ok:
        raise ValueError(problem)


def plan_for(expected):
    by_name = {Path(k).stem: k for k in expected}
    require(len(expected) == len(by_name), "nonunique source identities")
    order, active = [], set()

    def visit(key):
        require(key not in active, "cycle in source closure")
        active.add(key)
        for line in (ROOT / key).read_text(encoding="utf-8").splitlines():
            match = re.fullmatch(r"import ([a-zA-Z][a-zA-Z0-9_]*)", line)
            if match and (path := by_name.get(match[1])) and path not in order:
                visit(path)
        active.remove(key)
        order.append(key)

    visit(ENTRY)
    require(set(order) == set(expected) and order[-1] == ENTRY, "source closure differs from pinned inventory")
    return order


def child(logs, label, command, env, seconds=100):
    """POSIX per-child wait4 accounting; timeout pertains to this trusted tool process."""
    start = time.perf_counter_ns()
    with tempfile.TemporaryFile() as combined:
        p = subprocess.Popen(list(map(str, command)), cwd=ROOT, env=env,
                             stdout=combined, stderr=subprocess.STDOUT)
        timed_out = False
        while True:
            pid, status, usage = os.wait4(p.pid, os.WNOHANG)
            if pid:
                break
            if time.perf_counter_ns() - start >= seconds * 10**9:
                timed_out = True
                p.kill()
                pid, status, usage = os.wait4(p.pid, 0)
                break
            time.sleep(0.004)
        p.returncode = os.waitstatus_to_exitcode(status)
        wall = time.perf_counter_ns() - start
        combined.seek(0)
        result = combined.read()
    record = {"name": label, "command": [str(x) for x in command], "wall_ns": wall,
              "status": p.returncode, "timed_out": timed_out, "max_rss_kib": usage.ru_maxrss,
              "user_cpu_s": usage.ru_utime, "system_cpu_s": usage.ru_stime,
              "output_sha256": hash_bytes(result), "output": result.decode("utf-8", errors="replace")}
    logs.append(record)
    require(not timed_out and p.returncode == 0, f"{label}: child failed (see retained log)")
    return record


def run(lean, evidence):
    require(platform.system() == "Linux" and platform.machine() == "x86_64",
            "this reproduction pins the archived Linux x86-64 build and wait4 units")
    require(hash_path(lean) == PIN, "Lean binary differs from the pinned Linux archive build")
    record = json.loads(PRIOR.read_bytes())
    expected = record["identity"]["sources"]
    actual = {p: hash_path(ROOT / p) for p in expected}
    evidence["source_sha256"] = actual
    require(expected == actual, "source differs from the archived Phase 9 identity")
    evidence["prior_record_sha256"] = hash_path(PRIOR)
    evidence["compiler_sha256"] = PIN
    order = plan_for(expected)
    logs = evidence["steps"]
    real_env = {k: v for k, v in os.environ.items()
                if not k.startswith(("LEAN_", "SHARKBYTE_SCW3_"))}
    generated = {}
    seen = {}
    with tempfile.TemporaryDirectory(prefix="sb-phase10-fresh-") as scratch:
        temp = Path(scratch)
        obj = temp / "objects"
        obj.mkdir()
        require(not any(obj.iterdir()), "repro requires an empty object path")
        env = real_env | {"LEAN_PATH": str(obj)}
        v = child(logs, "lean-version", [lean, "--version"], env, 15)["output"].strip()
        evidence["compiler"] = v
        require("version 4.35.0," in v and "eb6cafb7290e8bd5f2937522d8d804f58f02bafc" in v,
                "unexpected compiler identity")
        started = time.perf_counter_ns()
        for path in order[:-1]:
            source = ROOT / path
            target = obj / (source.stem + ".olean")
            step = child(logs, source.stem, [lean, "--trust=0",
                    f"--root={source.parent}", "-o", target, source], env)
            require("sorryAx" not in step["output"] and "uses 'sorry'" not in step["output"],
                    "Lean reported an admission")
            for m in AXIOMS.finditer(step["output"]):
                name = m[1]
                axioms = [] if m[2] is None else [s.strip() for s in m[2].replace("\n", " ").split(",")]
                require(name not in seen and set(axioms) <= ALLOWED,
                        f"unexpected inventory for {name}")
                seen[name] = axioms
            generated[source.stem] = hash_path(target)
        evidence["olean_build_wall_ns"] = time.perf_counter_ns() - started
        evidence["generated_olean_sha256"] = generated
        evidence["archived_olean_exact_matches"] = {
            mod: old == generated.get(mod) for mod, old in record["objects"].items()
        }
        evidence["axioms"] = seen
        require(record["axioms"] == seen, "exact theorem/axiom inventory differs from Phase 9")
        # The generated inspection source is fixed by this program, not a certificate input.
        inspect = temp / "Inspect.lean"
        inspect.write_text("import Scw3Mathematics\n" + "\n".join("#check " + n for n in NAMES) +
                           "\n", encoding="utf-8")
        evidence["statement_probe_sha256"] = hash_path(inspect)
        statement = child(logs, "kernel-theorem-statements", [lean, "--trust=0", inspect], env)
        require(all(n in statement["output"] for n in NAMES), "missing requested theorem statements")
        case = child(logs, "integrated-unaltered-archive", [lean, "--trust=0", ROOT / ENTRY], env | {
            "SHARKBYTE_SCW3_CERTIFICATE": str(ARCHIVE / "example-witness.scw3"),
            "SHARKBYTE_SCW3_EXPECTED": str(ARCHIVE / "example-request.json"),
        }, 120)
        split = case["output"].strip().splitlines()
        require(len(split) == 2 and hash_bytes(split[1].encode("ascii")) == split[0],
                "archived output is not a body with a matching seal")
        archived = record["archived_verdict"]
        require(split[0] == archived["record_sha256"] and
                hash_path(ARCHIVE / "example-witness.scw3") == archived["input_certificate_sha256"],
                "archived output does not match the pinned Phase 9 verdict")
        evidence["archive_record_sha256"] = split[0]
        evidence["archive_request_file_sha256"] = hash_path(ARCHIVE / "example-request.json")
        evidence["archive_certificate_sha256"] = archived["input_certificate_sha256"]
    evidence["scope"] = ("fresh locally owned objects only; official compiler and bundled stdlib; "
        "per-child observed Linux peak RSS, not simultaneous process-tree peak or bound")
    evidence["status"] = "PASS"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--lean", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    evidence = {"schema": "sharkbyte-phase10-clean-lean-reproduction/v1", "base": BASELINE,
                "trust": 0, "host": platform.platform(), "driver_sha256": hash_path(__file__),
                "steps": [], "status": "FAIL"}
    started = time.perf_counter_ns()
    with a.out.open("x", encoding="utf-8") as output:
        try:
            run(a.lean.resolve(strict=True), evidence)
        except Exception as exc:
            evidence["failure"] = f"{type(exc).__name__}: {exc}"
            raise
        finally:
            evidence["outer_wall_ns"] = time.perf_counter_ns() - started
            json.dump(evidence, output, indent=2, sort_keys=True)
            output.write("\n")


if __name__ == "__main__":
    main()
