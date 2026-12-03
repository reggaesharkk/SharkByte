#!/usr/bin/env python3
"""Replay the standalone rank-decreasing Hadamard model with pinned Lean 4.35."""
import argparse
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

HERE = Path(__file__).resolve().parent
BASELINE = "cf4e41feed36916f811639723b5c88608e3b3205"
PREFIX = "SharkByte.HadamardContraction."
VERSION = "4.35.0"
COMPILER_COMMIT = "eb6cafb7290e8bd5f2937522d8d804f58f02bafc"
ARCHIVE_SHA256 = "7289597a44543246c9227b8cae501767e095ce17f6d448b95fc4a8dc97268f6d"
AXIOM_GROUPS = {
    "": "xor_regroup xor_square_delta hadamard_cancellation hRow_nonzero hRow_one_survivor and_xor_distrib_left and_xor_distrib_right linear_vadd".split(),
    "Quot.sound": "vadd_cancel_right".split(),
    "propext": "linear_append term_delta quadratic_derivative extend_at_pivot join_at_pivot survivor_sign_after_two_factor polynomial_append polynomial_linear_vars term_restrict_zero restrict_polynomial quadratic_fixed_left quadratic_bilinear affine_product_expansion affine_eval_law".split(),
    "propext, Quot.sound": "derivative_constant_at_zero restrict_extend extend_restrict join_after_split split_after_join join_false join_true contraction_amplitudes affine_implies_wire_flip putBit_same_other_bits surviving_coordinates_injective support_exactly_reduced_image support_unique_free_coordinate restrict_linear selector_free_affine contracted_phase_quadratic extend_vadd_zero extend_vzero reduced_embedding_affine".split(),
}
EXPECTED = {
    PREFIX + name: tuple(deps.split(", ")) if deps else ()
    for deps, names in AXIOM_GROUPS.items() for name in names
}


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def sha(path):
    out = hashlib.sha256()
    with path.open("rb") as f:
        while block := f.read(1024 * 1024):
            out.update(block)
    return out.hexdigest()


def checked(executable, args, cwd, env):
    result = subprocess.run([executable, *args], cwd=cwd, env=env, text=True, encoding="utf-8",
                            capture_output=True, check=False, timeout=120)
    require(result.returncode == 0 and not result.stderr,
            f"Lean exit {result.returncode}:\n{result.stdout}{result.stderr}")
    return result.stdout


def observed_axioms(output):
    result = {}
    for line in output.splitlines():
        plain = re.fullmatch(r"'([^']+)' does not depend on any axioms", line)
        listed = re.fullmatch(r"'([^']+)' depends on axioms: \[([^]]+)\]", line)
        require(plain or listed, f"Unexpected Lean diagnostic: {line}")
        name = (plain or listed).group(1)
        require(name not in result, f"Duplicate Lean theorem report: {name}")
        result[name] = () if plain else tuple(listed.group(2).split(", "))
    require(result == EXPECTED, f"Axiom inventory changed: {result}")
    return result


def replay(lean, archive):
    exe = shutil.which(lean)
    require(exe, f"Lean executable unavailable: {lean}")
    env = os.environ.copy()
    for key in ("LEAN_PATH", "LEAN_SRC_PATH", "LEAN_SYSROOT"):
        env.pop(key, None)
    banner = checked(exe, ["--version"], HERE, env).strip()
    commit = checked(exe, ["--githash"], HERE, env).strip()
    require(f"version {VERSION}," in banner and banner.endswith("Release)") and commit == COMPILER_COMMIT,
            f"Expected pinned Lean {VERSION} release: {banner} / {commit}")
    prefix = Path(checked(exe, ["--print-prefix"], HERE, env).strip())
    binary = prefix / "bin" / ("lean.exe" if sys.platform == "win32" else "lean")
    archive_hash = sha(archive) if archive else None
    require(archive_hash is None or archive_hash == ARCHIVE_SHA256,
            "Unexpected Lean 4.35 Linux x86_64 archive digest")
    model = HERE / "HadamardContraction.lean"
    declarations = {PREFIX + name for name in re.findall(
        r"(?m)^theorem ([A-Za-z_][A-Za-z0-9_]*)\b", model.read_text(encoding="utf-8"))}
    require(declarations == EXPECTED.keys(), "Model declarations differ from exact axiom inventory")
    with tempfile.TemporaryDirectory(prefix="sharkbyte-hadamard-lean-") as workdir:
        work = Path(workdir)
        shutil.copyfile(model, work / model.name)
        olean = model.with_suffix(".olean").name
        args = ["--trust=0", "-o", olean, model.name]
        stdout = checked(exe, args, work, env)
        axioms = observed_axioms(stdout)
        compiled_hash = sha(work / olean)
    return {
        "schema": "sharkbyte-phase5-hadamard-contraction-replay-v1",
        "status": "PASS", "public_base_commit": BASELINE, "trust_level": 0,
        "compiler": {"banner": banner, "release_commit": commit,
                     "official_release": "https://github.com/leanprover/lean4/releases/tag/v4.35.0",
                     "native_executable_sha256": sha(binary),
                     "linux_x86_64_archive_sha256": archive_hash},
        "host": {"system": platform.system(), "machine": platform.machine(),
                 "python": platform.python_version()},
        "inputs_sha256": {model.name: sha(model), Path(__file__).name: sha(Path(__file__))},
        "command_arguments": args, "lean_exit_code": 0, "olean_sha256": compiled_hash,
        "observed_axioms": axioms, "lean_stdout": stdout.splitlines(),
        "theorem_count": len(axioms),
        "axiom_counts": {group or "none": len(names) for group, names in AXIOM_GROUPS.items()},
        "scope": "Standalone Boolean affine/quadratic model of the rank-decreasing H branch.",
        "not_proved": ["rank-increase branch", "packed implementation or decoder refinement",
                       "normalization over the reals", "separate finite cardinality theorem",
                       "canonical coefficient and digest encoding", "verification provenance"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lean", required=True)
    parser.add_argument("--linux-archive", type=Path)
    parser.add_argument("--output", type=Path, help="write a new non-overwriting JSON record")
    args = parser.parse_args()
    try:
        record = replay(args.lean, args.linux_archive)
        if args.output:
            with args.output.open("x", encoding="utf-8", newline="\n") as f:
                f.write(json.dumps(record, indent=2, sort_keys=True) + "\n")
        print(f"Hadamard contraction Lean replay PASS: {record['theorem_count']} theorems")
        return 0
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        print(f"Hadamard contraction Lean replay FAIL: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
