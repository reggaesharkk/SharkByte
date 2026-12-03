#!/usr/bin/env python3
"""Fresh trust-zero Lean kernel replay of the public historical and wire models."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
HIST = ROOT / "research/exact-integer-verifier/ExactInteger.lean"
WIRE = ROOT / "research/clifford-formal/WirePairing.lean"
HIST_SHA = "8fab59620021eee88bf2b0f6f1bd66720b19a2e41cbe1647457224283f631b8e"
BASE = "25d0056f83b1dae475aa25b2b726d59151f72e1d"
RELEASES = {
    "4.19.0": ("6caaee842e9495688c1567e78c0e68dbb96942aa",
               "6fe3ce97a58f44e2b3567d455b994eacec5bfe9ae7774f2a573444480ba813fe"),
    "4.35.0": ("eb6cafb7290e8bd5f2937522d8d804f58f02bafc",
               "7289597a44543246c9227b8cae501767e095ce17f6d448b95fc4a8dc97268f6d"),
}
HIST_NONE = "x_pair_transition z_pair_transition cx_pair_disabled cx_pair_enabled h_pair_transition".split()
HIST_P = """x_pair_energy z_pair_energy cx_pair_energy layer_width zero_pairs_energy
energy_append basis_energy int_pow_add basis_normalized run_width""".split()
HIST_PQ = """h_pair_energy gate_pair_energy layer_energy tick_normalized run_normalized
run_h_count basis_prefix_energy""".split()
WIRE_NAMES = """mask_as_shift toggle_target_bit toggle_other_bit toggle_involution toggle_injective
toggle_ne_self toggle_lt_width high_as_or low_member_iff low_representative_bit
low_representative_bound pair_member_representative pair_complete
pair_representatives_disjoint pair_both_in_range pair_high_not_low cx_control_preserved
x_pair_refinement z_pair_refinement cx_pair_refinement h_pair_refinement
energy_map_of_pair_scale x_gathered_energy z_gathered_energy cx_gathered_energy
h_gathered_energy pair_indices_mem pair_indices_unique nat_perm_cons_erase
nodup_perm_from_membership nodup_append_fresh range_nodup_constructive
pair_indices_perm_range energy_pairs_to_flat gathered_matches_register x_register_energy
z_register_energy cx_register_energy h_register_energy""".split()
WIRE_P = {"mask_as_shift", "toggle_lt_width", "low_representative_bound",
          "energy_map_of_pair_scale", "nodup_append_fresh", "energy_pairs_to_flat"}
P, PQ = ("propext",), ("propext", "Quot.sound")


def demand(condition, message):
    if not condition:
        raise RuntimeError(message)


def sha(path):
    with path.open("rb") as stream:
        result = hashlib.sha256()
        while chunk := stream.read(1024 * 1024):
            result.update(chunk)
    return result.hexdigest()


def command(exe, args, cwd, env, check=True):
    result = subprocess.run([exe, *args], capture_output=True, text=True, encoding="utf-8",
                            timeout=120, env=env, cwd=cwd, check=False)
    if check:
        demand(result.returncode == 0 and not result.stderr,
               f"{args[0]} Lean error ({result.returncode}):\n{result.stdout}{result.stderr}")
    return result


def expected(version, wire):
    if not wire:
        return {"SharkByte.ExactInteger." + n: deps for names, deps in
                ((HIST_NONE, ()), (HIST_P, P), (HIST_PQ, PQ)) for n in names}
    only_p = WIRE_P if version == "4.19.0" else WIRE_P - {
        "toggle_lt_width", "low_representative_bound"}
    return {"SharkByte.CliffordWire." + n: P if n in only_p else PQ for n in WIRE_NAMES}


def inspect_stdout(stdout, inventory):
    seen = {}
    for line in stdout.splitlines():
        none = re.fullmatch(r"'([^']+)' does not depend on any axioms", line)
        some = re.fullmatch(r"'([^']+)' depends on axioms: \[([^\]]+)\]", line)
        demand(bool(none or some), f"Non-inventory Lean diagnostic: {line}")
        match = none or some
        name = match.group(1)
        demand(name not in seen, f"Duplicate theorem inventory: {name}")
        seen[name] = () if none else tuple(x.strip() for x in match.group(2).split(","))
    demand(seen == inventory, f"Unexpected Lean axiom inventory: {seen}")
    counts = Counter(seen.values())
    return {"status": "PASS", "exit_code": 0, "theorems": len(seen),
            "axiom_counts": {"none": counts[()], "propext_only": counts[P],
                             "propext_and_Quot.sound": counts[PQ]},
            "observed_axioms": seen, "stdout": stdout.splitlines()}


def run(version, lean, archive):
    exe = shutil.which(lean)
    demand(exe, f"Lean {version} executable not found: {lean}")
    env = os.environ.copy()
    for name in ("LEAN_PATH", "LEAN_SRC_PATH", "LEAN_SYSROOT"):
        env.pop(name, None)
    commit, archive_expected = RELEASES[version]
    banner = command(exe, ["--version"], ROOT, env).stdout.strip()
    actual_commit = command(exe, ["--githash"], ROOT, env).stdout.strip()
    demand(f"version {version}," in banner and actual_commit == commit and banner.endswith("Release)"),
           f"Not the pinned Lean {version} release: {banner}, {actual_commit}")
    prefix = Path(command(exe, ["--print-prefix"], ROOT, env).stdout.strip())
    executable = prefix / "bin" / ("lean.exe" if sys.platform == "win32" else "lean")
    archive_sha = sha(archive) if archive is not None else None
    demand(archive_sha is None or archive_sha == archive_expected,
           f"Unexpected Lean {version} Linux x86_64 archive digest")
    result = {"status": "PASS", "banner": banner, "compiler_commit": commit,
              "compiler_sha256": sha(executable), "linux_x86_64_archive_sha256": archive_sha,
              "official_release": f"https://github.com/leanprover/lean4/releases/tag/v{version}"}
    with tempfile.TemporaryDirectory(prefix="sharkbyte-wire-replay-") as folder:
        work = Path(folder)
        shutil.copyfile(HIST, work / HIST.name)
        shutil.copyfile(WIRE, work / WIRE.name)
        for source, label in ((HIST, "historical_unmodified"), (WIRE, "wire_pairing")):
            child_env = dict(env)
            if source == WIRE:
                child_env["LEAN_PATH"] = str(work)
            output = source.with_suffix(".olean").name
            args = ["--trust=0", "-o", output, source.name]
            proof = command(exe, args, work, child_env)
            record = inspect_stdout(proof.stdout, expected(version, source == WIRE))
            result[label] = dict(record, command_arguments=args, olean_sha256=sha(work / output))
        if version == "4.35.0":
            short = command(exe, ["-t=0", HIST.name], work, env, check=False)
            result["legacy_short_flag_control"] = {
                "command_arguments": ["-t=0", HIST.name], "exit_code": short.returncode,
                "stdout": short.stdout.splitlines(), "stderr": short.stderr.splitlines(),
                "note": "This option control is not a failure of historical Lean source.",
            }
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lean-419", required=True)
    parser.add_argument("--lean-435")
    parser.add_argument("--archive-419", type=Path)
    parser.add_argument("--archive-435", type=Path)
    parser.add_argument("--output", type=Path, help="write a new JSON report without overwriting")
    args = parser.parse_args()
    try:
        demand(sha(HIST) == HIST_SHA, "Historical Phase 3 model differs from the pinned bytes")
        result = {"4.19.0": run("4.19.0", args.lean_419, args.archive_419)}
        if args.lean_435:
            result["4.35.0"] = run("4.35.0", args.lean_435, args.archive_435)
        else:
            result["4.35.0"] = {"status": "NOT_RUN"}
        record = {
            "schema": "sharkbyte-phase4-wire-kernel-replay-v1", "trust_level": 0,
            "status": "PASS", "public_base_commit": BASE,
            "host": {"system": platform.system(), "machine": platform.machine(),
                     "python": platform.python_version()},
            "source_sha256": {str(path.relative_to(ROOT)): sha(path)
                              for path in (HIST, WIRE, Path(__file__).resolve())},
            "toolchains": result, "scope": "Lean indexed model to abstract pair model only.",
            "not_proved": ["Python or Rust code refinement", "binary64", "receipt verification",
                           "runtime/compiler provenance", "sandboxing"],
        }
        if args.output:
            with args.output.open("x", encoding="utf-8", newline="\n") as stream:
                stream.write(json.dumps(record, sort_keys=True, indent=2) + "\n")
        print(f"Wire kernel replay PASS: 22 historical and 39 new theorems; "
              f"Lean 4.35.0 {result['4.35.0']['status']}")
        return 0
    except (RuntimeError, OSError, subprocess.SubprocessError) as error:
        print(f"Wire kernel replay FAIL: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
