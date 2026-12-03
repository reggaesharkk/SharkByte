"""Fresh Linux x86-64 reproduction of the Phase 11 request-interface theorems."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import tempfile
import time

from tools.replay_scw3_phase11_controls import replay as external_controls

from tools.replay_scw3_phase10_clean import (
    ALLOWED, ARCHIVE, AXIOMS, ENTRY, PIN, PRIOR, ROOT, child, hash_path, plan_for, require,
)

BASE = "697cf77a8ab744303866237ff5334cb7ddedfc54"
BASE_TREE = "15684c99ce6e7b7af696cf16f42f9ab64a4268dd"
MODULES = ("ExternalRequest", "ExternalSoundness", "PackedKernel", "ReplayReuse")
NEW_DIR = ROOT / "research/clifford-interface"


def file_sha(data):
    return hashlib.sha256(data).hexdigest()


def collect_axioms(output, dst):
    require("sorryAx" not in output and "uses 'sorry'" not in output,
            "admissions in the kernel report")
    for name, raw in AXIOMS.findall(output):
        inventory = [item.strip() for item in raw.split(",") if item.strip()]
        require(name not in dst and set(inventory) <= ALLOWED,
                f"duplicate theorem or unexpected axiom: {name}")
        dst[name] = inventory


def replay(lean, report):
    require((platform.system(), platform.machine()) == ("Linux", "x86_64"),
            "this replay pins the Linux x86-64 distribution and wait4 units")
    require(hash_path(lean) == PIN, "unexpected Lean compiler hash")
    archive = json.loads(PRIOR.read_bytes())
    legacy = plan_for(archive["identity"]["sources"])[:-1]
    source_paths = [ROOT / path for path in legacy] + [
        NEW_DIR / f"{name}.lean" for name in MODULES]
    report["sources_sha256"] = {
        str(path.relative_to(ROOT)): hash_path(path) for path in [*source_paths, ROOT / ENTRY]}
    report["objects_sha256"] = {}
    report["historical_axioms"] = {}
    report["phase11_axioms"] = {}
    log = report["steps"]
    clean_env = {k: v for k, v in os.environ.items()
                 if not k.startswith(("LEAN_", "SHARKBYTE_SCW3_"))}

    with tempfile.TemporaryDirectory(prefix="sb-phase11-fresh-") as temp:
        scratch = Path(temp)
        objects = scratch / "objects"
        objects.mkdir(mode=0o700)
        env = clean_env | {"LEAN_PATH": str(objects)}
        version = child(log, "lean-version", [lean, "--version"], env, 15)["output"].strip()
        require("version 4.35.0," in version and
                "eb6cafb7290e8bd5f2937522d8d804f58f02bafc" in version,
                "unexpected Lean version")
        report["lean_version"] = version
        for path in source_paths:
            key = str(path.relative_to(ROOT))
            historical = key in legacy
            if historical:
                require(report["sources_sha256"][key] == archive["identity"]["sources"][key],
                        f"modified historical source: {key}")
            out = objects / f"{path.stem}.olean"
            step = child(log, path.stem, [lean, "--trust=0", f"--root={path.parent}",
                                          "-o", out, path], env, 180)
            report["objects_sha256"][path.stem] = hash_path(out)
            if historical:
                require(report["objects_sha256"][path.stem] == archive["objects"][path.stem],
                        f"modified historical object: {path.stem}")
            collect_axioms(step["output"], report[
                "historical_axioms" if historical else "phase11_axioms"])
        require(archive["axioms"] == report["historical_axioms"],
                "historical axiom inventory did not reproduce")
        require(bool(report["phase11_axioms"]), "new axiom inventory is empty")
        mains = report["phase11_axioms"]
        require(any(name.endswith(".external_request_original_circuit") for name in mains),
                "consolidated external theorem missing")
        probe = scratch / "ExternalStatementProbe.lean"
        probe.write_text("\n".join([*(f"import {m}" for m in MODULES),
                           *(f"#check {name}" for name in sorted(mains))]) + "\n",
                         encoding="utf-8")
        report["statement_probe_sha256"] = hash_path(probe)
        child(log, "phase11-theorem-statements", [lean, "--trust=0", probe], env, 90)
        entry_key = ENTRY
        require(report["sources_sha256"][entry_key] == archive["identity"]["sources"][entry_key],
                "historical archive entry changed")
        case = child(log, "frozen-archive", [lean, "--trust=0", ROOT / ENTRY], env | {
            "SHARKBYTE_SCW3_CERTIFICATE": str(ARCHIVE / "example-witness.scw3"),
            "SHARKBYTE_SCW3_EXPECTED": str(ARCHIVE / "example-request.json"),
        }, 120)
        out = case["output"].strip().splitlines()
        cert = hash_path(ARCHIVE / "example-witness.scw3")
        require(len(out) == 2 and file_sha(out[1].encode("ascii")) == out[0] ==
                archive["archived_verdict"]["record_sha256"] and
                cert == archive["archived_verdict"]["input_certificate_sha256"],
                "archived packet no longer reproduces")
        report["archive"] = {"record_sha256": out[0], "certificate_sha256": cert,
                             "request_sha256": hash_path(ARCHIVE / "example-request.json")}
        report["external_controls"] = {"status": "FAIL"}
        external_controls(lean, objects, report["external_controls"])
    report["historical_object_exact_count"] = len(archive["objects"])
    report["historical_axiom_exact_count"] = len(report["historical_axioms"])
    report["phase11_axiom_inventory_count"] = len(report["phase11_axioms"])
    report["status"] = "PASS"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lean", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    report = {"schema": "sharkbyte-phase11-interface-replay/v1", "base": BASE,
              "base_tree": BASE_TREE, "trust": 0, "compiler_sha256": PIN,
              "driver_sha256": hash_path(__file__), "steps": [], "status": "FAIL",
              "host": platform.platform(),
              "time_scope": "Local elapsed clocks and per-waited-child Linux RSS; not a memory bound."}
    start = time.perf_counter_ns()
    with args.out.open("x", encoding="utf-8") as handle:
        try:
            replay(args.lean.resolve(strict=True), report)
        except Exception as exc:
            report["failure"] = f"{type(exc).__name__}: {exc}"
            raise
        finally:
            report["wall_ns"] = time.perf_counter_ns() - start
            json.dump(report, handle, sort_keys=True, indent=2)
            handle.write("\n")


if __name__ == "__main__":
    main()
