"""Rebuild the pinned scalable Clifford Lean modules and runtime controls."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
NEW = ROOT / "research/clifford-scalable"
HISTORY = {
    "AffineFoundations": "research/clifford-contract/AffineFoundations.lean",
    "HadamardContraction": "research/clifford-contract/HadamardContraction.lean",
    "TerminalWitness": "research/clifford-witness/TerminalWitness.lean",
    "ProjectionWitness": "research/clifford-convergence/ProjectionWitness.lean",
}
NEW_MODULES = (
    "ContractionPointwise", "ExactScale", "ScalableTransition", "PackedPhase",
    "NormalizeModel", "OrderedTerminal", "ScalableCircuit", "CircuitDenominator",
    "OriginalSemantics", "ScalableDemo",
)
LINE = re.compile(r"'([^']+)' (?:depends on axioms: \[(.*?)\]|does not depend on any axioms)",
                  flags=re.DOTALL)
ALLOWED = {"propext", "Quot.sound", "Classical.choice"}


def require(predicate, diagnosis):
    if not predicate:
        raise ValueError(diagnosis)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def execute(args, env):
    done = subprocess.run(list(map(str, args)), cwd=ROOT, env=env, text=True,
                          encoding="utf-8", stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, timeout=120, check=False)
    if done.returncode:
        raise RuntimeError(f"Lean invocation failed: {args[-1]}\n{done.stdout}")
    return done.stdout


def run(executable):
    lean = Path(executable).resolve(strict=True)
    sources = {name: ROOT / path for name, path in HISTORY.items()}
    sources.update({name: NEW / (name + ".lean") for name in NEW_MODULES})
    original_hashes = {p: sha(p) for p in sources.values()}
    with tempfile.TemporaryDirectory(prefix="sharkbyte-scalable-proof-") as tmp:
        env = dict(os.environ, LEAN_PATH=tmp)
        version = execute((lean, "--version"), env).strip()
        require("version 4.35.0," in version and "eb6cafb7290e8bd5f2937522d8d804f58f02bafc" in version,
                "Lean executable is not the pinned 4.35.0 build")
        logs = {}
        visited = set()

        def compile_one(name):
            if name in visited:
                return
            p = sources[name]
            for line in p.read_text(encoding="utf-8").splitlines():
                m = re.fullmatch(r"import (\w+)", line)
                if m and m[1] in sources:
                    compile_one(m[1])
            logs[name] = execute((lean, "--trust=0", f"--root={p.parent}", "-o",
                                  Path(tmp) / (name + ".olean"), p), env)
            require("sorryAx" not in logs[name] and "warning:" not in logs[name],
                    f"Admission or compiler warning in {name}: {logs[name]}")
            visited.add(name)

        for name in sources:
            compile_one(name)
        controls = execute((lean, "--trust=0", "--run", NEW / "ScalableDemo.lean"), env).splitlines()
        require(len(controls) >= 8 and all(x.startswith("PASS ") for x in controls),
                "unexpected or incomplete runtime controls")
    inventory = {}
    for name in NEW_MODULES:
        found = {}
        for m in LINE.finditer(logs[name]):
            axioms = m[2].replace("\n", " ").split(",") if m[2] else []
            axioms = [a.strip() for a in axioms]
            require(set(axioms) <= ALLOWED and m[1] not in found, f"unexpected {m[1]} axioms")
            found[m[1]] = axioms
        inventory[name] = found
    required = {
        ("ScalableTransition", "SharkByte.ScalableTransition.checkStep_sound"),
        ("ScalableCircuit", "SharkByte.ScalableCircuit.circuitCheck_sound"),
        ("OriginalSemantics", "SharkByte.OriginalSemantics.accepted_original_circuit"),
    }
    require(all(t in inventory[m] for m,t in required), "missing composed proof inventory")
    require(original_hashes == {p: sha(p) for p in sources.values()}, "source changed during replay")
    return {
        "status": "PASS", "lean": version, "trust": 0, "lean_sha256": sha(lean),
        "driver_sha256": sha(Path(__file__)),
        "source_sha256": {str(p.relative_to(ROOT)): h for p,h in original_hashes.items()},
        "phase8_exact_axioms": inventory, "runtime_executable_controls": controls,
        "kernel_logs": logs,
        "scope": "typed compact reference only; no byte/production-language/compiler refinement",
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--lean", type=Path, required=True)
    p.add_argument("--out", type=Path)
    args = p.parse_args()
    result = json.dumps(run(args.lean), sort_keys=True, indent=2) + "\n"
    if args.out is None:
        print(result, end="")
    else:
        with args.out.open("x", encoding="utf-8", newline="\n") as out:
            out.write(result)


if __name__ == "__main__":
    main()
