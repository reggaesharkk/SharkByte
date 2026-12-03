"""Lean 4.35.0 trust-zero kernel and executable replay for the two-wire compact-prefix audit."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
DEPENDENCIES = HERE.parent / "clifford-contract"
WITNESS = HERE.parent / "clifford-witness"
LEAN_VERSION = "4.35.0"
LEAN_COMMIT = "eb6cafb7290e8bd5f2937522d8d804f58f02bafc"
THEOREMS = (
    "step_sound", "fold_sound", "paired_claim_correct", "checkState_sound",
    "checkCompact_sound", "checkPrefixes_sound", "verify_sound",
)
ALLOWED_AXIOMS = {"propext", "Classical.choice", "Quot.sound"}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(command, env):
    proc = subprocess.run(command, cwd=HERE, env=env, check=False,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True, encoding="utf-8", timeout=120)
    if proc.returncode != 0:
        raise RuntimeError(f"failed ({proc.returncode}): {command}\n{proc.stdout}")
    return proc.stdout


def replay(lean, archive):
    with tempfile.TemporaryDirectory(prefix="sharkbyte-lean-two-wire-") as directory:
        env = dict(os.environ, LEAN_PATH=directory)
        version = run([lean, "--version"], env).strip()
        if f"version {LEAN_VERSION}," not in version or f"commit {LEAN_COMMIT}," not in version:
            raise RuntimeError("replay requires the pinned Lean toolchain")
        sources = {
            name: DEPENDENCIES / (name + ".lean")
            for name in ("AffineFoundations", "HadamardContraction")
        }
        sources.update(
            TerminalWitness=WITNESS / "TerminalWitness.lean",
            TwoWireAudit=HERE / "TwoWireAudit.lean",
            TwoWireDemo=HERE / "TwoWireDemo.lean",
        )
        logs = {}
        for name, path in sources.items():
            if name == "TwoWireDemo":
                command = [lean, "--trust=0", "--run", str(path)]
            else:
                # Module root must be the source's parent, not the scratch olean path.
                command = [lean, "--trust=0", "--root=" + str(path.parent), "-o",
                           str(Path(directory) / (name + ".olean")), str(path)]
            logs[name] = run(command, env)
            if re.search(r"(warning:|sorryAx)", logs[name]):
                raise RuntimeError(f"unexpected replay diagnostic for {name}:\n{logs[name]}")
    inventory = {}
    for row in logs["TwoWireAudit"].splitlines():
        match = re.fullmatch(
            r"'SharkByte\.TwoWireAudit\.(\w+)' (?:depends on axioms: \[(.*)\]|does not depend on any axioms)",
            row,
        )
        if match is None or match[1] in inventory:
            raise RuntimeError(f"unexpected axiom record: {row}")
        axioms = [] if match[2] is None else match[2].split(", ")
        if not set(axioms) <= ALLOWED_AXIOMS:
            raise RuntimeError(f"unexpected axiom dependency: {axioms}")
        inventory[match[1]] = axioms
    if tuple(inventory) != THEOREMS:
        raise RuntimeError(f"incomplete theorem inventory: {list(inventory)}")
    demos = logs["TwoWireDemo"].splitlines()
    if len(demos) != 13 or any(not row.startswith("PASS ") for row in demos):
        raise RuntimeError("incomplete executable demonstration")
    return {
        "status": "PASS",
        "scope": ("Typed two-wire exact dense X/Z/CX/H gate-chain audit of each compact prefix and "
                  "terminal state, with external request equality and ordered exact answers. "
                  "No scalable transition arithmetic or external language/decoder refinement."),
        "compiler": version,
        "compiler_sha256": digest(Path(lean)),
        "archive_sha256": digest(archive) if archive else None,
        "trust": 0,
        "source_sha256": {name: digest(path) for name, path in sources.items()},
        "driver_sha256": digest(Path(__file__)),
        "new_theorem_axioms": inventory,
        "runtime_demo": demos,
        "logs": logs,
    }


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--lean", default="lean")
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    lean = shutil.which(args.lean)
    if lean is None:
        parser.error("Lean executable not found")
    content = json.dumps(replay(str(Path(lean).resolve()), args.archive), indent=2) + "\n"
    if args.out:
        args.out.write_text(content, encoding="utf-8")
    else:
        print(content, end="")


if __name__ == "__main__":
    main()
