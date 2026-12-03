#!/usr/bin/env python3
"""Run the isolated Lean model, reject incomplete proofs, and record actual axioms."""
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

HERE = Path(__file__).resolve().parent
NAMESPACE = "SharkByte.ExactInteger."
VERSION = "4.19.0"
LEAN_COMMIT = "6caaee842e94"
UPSTREAM_RELEASE = "https://github.com/leanprover/lean4/releases/tag/v4.19.0"
LINUX_ARCHIVE_SHA256 = "6fe3ce97a58f44e2b3567d455b994eacec5bfe9ae7774f2a573444480ba813fe"
PUBLIC_BASELINE = "ebc9858e406bb3ef5a6368b7e040695fceb2324b"
NO_AXIOMS = (
    "x_pair_transition", "z_pair_transition", "cx_pair_disabled",
    "cx_pair_enabled", "h_pair_transition",
)
PROPEXT = (
    "x_pair_energy", "z_pair_energy", "cx_pair_energy", "layer_width",
    "zero_pairs_energy", "energy_append", "basis_energy", "int_pow_add",
    "basis_normalized", "run_width",
)
PROPEXT_QUOT = (
    "h_pair_energy", "gate_pair_energy", "layer_energy", "tick_normalized",
    "run_normalized", "run_h_count", "basis_prefix_energy",
)
EXPECTED = {NAMESPACE + name: axioms for names, axioms in (
    (NO_AXIOMS, ()), (PROPEXT, ("propext",)), (PROPEXT_QUOT, ("propext", "Quot.sound")),
) for name in names}
AXIOM_FREE = re.compile(r"'([^']+)' does not depend on any axioms")
AXIOM_LIST = re.compile(r"'([^']+)' depends on axioms: \[([^\]]*)\]")


def require(condition, explanation):
    if not condition:
        raise RuntimeError(explanation)


def hash_path(path):
    with path.open("rb") as stream:
        digest = hashlib.sha256()
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
        return digest.hexdigest()


def invoke(lean, args, env):
    result = subprocess.run(
        [lean, *args], capture_output=True, text=True, encoding="utf-8",
        timeout=90, env=env, cwd=HERE, check=False,
    )
    require(result.returncode == 0 and not result.stderr,
            f"Lean failed (exit {result.returncode}):\n{result.stdout}{result.stderr}")
    return result.stdout


def inventory(stdout):
    observed = {}
    for line in stdout.splitlines():
        free = AXIOM_FREE.fullmatch(line)
        full = AXIOM_LIST.fullmatch(line)
        require(free is not None or full is not None, f"Unexpected Lean diagnostic: {line}")
        name = (free or full).group(1)
        require(name not in observed, f"Duplicate axiom report: {name}")
        observed[name] = () if free else tuple(x.strip() for x in full.group(2).split(","))
    require(observed == EXPECTED, f"Unexpected axiom inventory: {observed!r}")
    return observed


def replay(lean_command, archive):
    lean = shutil.which(lean_command)
    require(lean is not None, f"Lean executable not found: {lean_command}")
    env = os.environ.copy()
    for key in ("LEAN_PATH", "LEAN_SRC_PATH", "LEAN_SYSROOT"):
        env.pop(key, None)
    version_line = invoke(lean, ["--version"], env).strip()
    require(re.fullmatch(rf"Lean \(version {re.escape(VERSION)}, [^,]+, "
                         rf"commit {LEAN_COMMIT}[a-f0-9]*, Release\)", version_line),
            f"Expected pinned Lean v{VERSION} release: {version_line}")
    prefix = Path(invoke(lean, ["--print-prefix"], env).strip())
    native_binary = prefix / "bin" / ("lean.exe" if sys.platform == "win32" else "lean")
    archive_sha = None
    if archive is not None:
        require(platform.system() == "Linux" and platform.machine() == "x86_64",
                "--linux-distribution-archive is for the pinned x86_64 Linux distribution")
        archive_sha = hash_path(archive)
        require(archive_sha == LINUX_ARCHIVE_SHA256,
                f"Unexpected Linux distribution archive SHA-256: {archive_sha}")
    model = HERE / "ExactInteger.lean"
    declared = {NAMESPACE + name for name in re.findall(
        r"(?m)^theorem ([A-Za-z0-9_]+)\b", model.read_text(encoding="utf-8"))}
    require(declared == EXPECTED.keys(), "Lean theorem declarations and replay inventory differ")
    with tempfile.TemporaryDirectory(prefix="sharkbyte-lean-exact-") as directory:
        artifact = Path(directory) / "ExactInteger.olean"
        stdout = invoke(lean, ["-t=0", "-o", str(artifact), model.name], env)
        axioms = inventory(stdout)
        artifact_sha = hash_path(artifact)
    counts = Counter(tuple(dependencies) for dependencies in axioms.values())
    return {
        "schema": "sharkbyte-phase3-standalone-lean-replay-v1",
        "status": "PASS",
        "scope": "Standalone integer model, not implementation refinement, interval proof, or certificate verification.",
        "public_baseline_commit": PUBLIC_BASELINE,
        "lean": {"version": version_line, "upstream_release": UPSTREAM_RELEASE,
                 "native_executable_sha256": hash_path(native_binary),
                 "linux_distribution_archive_sha256": archive_sha},
        "host": {"system": platform.system(), "machine": platform.machine(),
                 "python": platform.python_version()},
        "inputs_sha256": {"ExactInteger.lean": hash_path(model), "replay.py": hash_path(HERE / "replay.py")},
        "accepted_olean_sha256": artifact_sha,
        "theorem_count": len(axioms),
        "standard_axiom_counts": {"none": counts[()], "propext_only": counts[("propext",)],
                                  "propext_and_Quot.sound": counts[("propext", "Quot.sound")]},
        "observed_axioms_per_theorem": axioms,
        "lean_stdout": stdout.splitlines(),
        "lean_exit_code": 0,
        "lean_trust_level": 0,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lean", default="lean")
    parser.add_argument("--linux-distribution-archive", type=Path)
    parser.add_argument("--output", type=Path, help="write a new replay JSON; refuse overwrite")
    args = parser.parse_args()
    try:
        record = replay(args.lean, args.linux_distribution_archive)
        if args.output:
            with args.output.open("x", encoding="utf-8", newline="\n") as stream:
                stream.write(json.dumps(record, indent=2, sort_keys=True) + "\n")
        print(f"Lean standalone model PASS: {record['theorem_count']} theorems; exact axiom inventory checked")
        return 0
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        print(f"Lean standalone model replay failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
