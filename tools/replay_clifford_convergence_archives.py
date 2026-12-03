"""Replay immutable Phase 5/6 example certificates in the typed Lean exact checker."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

from tools import clifford_binary_v2 as b2
from tools import clifford_contract_v2 as v2
from tools import clifford_witness_binary as b3
from tools import clifford_witness_linear as gf
from tools import clifford_witness_v3 as v3

ROOT = Path(__file__).resolve().parents[1]
FROZEN = ROOT / "evidence"
RESEARCH = ROOT / "research"
PROOF = RESEARCH / "clifford-convergence"
SOURCE = {
    "AffineFoundations": RESEARCH / "clifford-contract/AffineFoundations.lean",
    "HadamardContraction": RESEARCH / "clifford-contract/HadamardContraction.lean",
    "TerminalWitness": RESEARCH / "clifford-witness/TerminalWitness.lean",
    "ArchiveContract": PROOF / "ArchiveContract.lean",
}
INVENTORY = ("scaledTest_sound", "checkA_sound", "checkP_sound", "archive_verify_sound",
             "address_mem", "checked_at", "accepted_compact_at_every_basis")


def require(b, diagnostic):
    if not b:
        raise ValueError(diagnostic)


def sha(x):
    return hashlib.sha256(x).hexdigest()


def ls(items):
    return "[" + ", ".join(items) + "]"


def bv(n, v):
    return f"(BitVec.ofNat {n} {v})"


def fi(w):
    return f"⟨{w}, by decide⟩"


def rows(n, vals):
    return "(fun i => (#[" + ", ".join(bv(n, v) for v in vals) + f"] : Array (BitVec {n}))[i.val]!)"


def claim(n, r, num, proof):
    kind, mask = proof
    token = ".coordinate " + bv(r, mask) if kind else ".separator " + bv(n, mask)
    return f"⟨({num} : Int), {r}, {token}⟩"


def scan_phase(state, coordinate):
    v = state["global_phase"] ^ ((state["linear"] & coordinate).bit_count() & 1)
    for i, row in enumerate(state["rows"]):
        if coordinate & (1 << i):
            v ^= (row & coordinate).bit_count() & 1
    return 1 - 2 * v


def convert(label, request, cert):
    n = request["circuit"]["qubits"]
    state = cert["state"]
    cols = state["columns"]
    rank = len(cols)
    require(1 <= n <= 5 and rank <= n, "archive is outside the exhaustive typed profile")
    span, (indices, duals, dependent) = gf.make_projection(cols, n)
    require(indices == list(range(rank)) and not dependent, "archive lacks an independent basis")
    expected = request["circuit"]
    gates = ls(["." + op + " " + " ".join(map(fi, wires)) for op, wires in expected["gates"]])
    amps = ls([bv(n, v) for v in request["amplitude_queries"]])
    probabilities = ls([f"⟨{ls(list(map(fi, q['wires'])))}, {q['outcome']}⟩"
                        for q in request["probability_queries"]])
    proofs = cert.get("amplitude_witnesses")
    if proofs is None:
        proofs = [span.witness(x ^ state["offset"]) for x in request["amplitude_queries"]]
    selected = ls([claim(n, rank, item["sign"], proof)
                   for item, proof in zip(cert["amplitudes"], proofs, strict=True)])
    prob_claims = ls([f"⟨{item['numerator']}, {item['denominator_power_of_two']}⟩"
                      for item in cert["probabilities"]])
    full = []
    for x in range(1 << n):
        proof = span.witness(x ^ state["offset"])
        full.append(claim(n, rank, scan_phase(state, proof[1]) if proof[0] else 0, proof))
    compact = (f"⟨{bv(n,state['offset'])}, {rows(n,cols)}, "
               f"{'true' if state['global_phase'] else 'false'}, "
               f"{bv(rank,state['linear'])}, {rows(rank,state['rows'])}⟩")
    text = rf"""
def req{label} : Request {n} :=
  ⟨7, 1, {bv(n,expected['initial_basis'])}, {gates}, {amps}, {probabilities}⟩
def crt{label} : Certificate {n} {rank} :=
  ⟨req{label}, {compact}, {rows(n,duals)}, {ls(full)}, {selected}, {prob_claims}⟩
"""
    return text


def build_fixture():
    output = ["import ArchiveContract", "open SharkByte.ArchiveContract", ""]
    controls = []
    evidence = []
    for phase, name, loader, checker in (
            (5, "example-certificate.scb2", b2.decode, v2.verify),
            (6, "example-witness.scw3", b3.decode, v3.verify)):
        request_file = FROZEN / f"rust-quantum-phase{phase}/example-request.json"
        cert_file = FROZEN / f"rust-quantum-phase{phase}/{name}"
        req = v2.load_request(request_file)
        raw = cert_file.read_bytes()
        cert = loader(raw)
        verdict = checker(cert, req)
        require(verdict["status"] == "VERIFIED" and not verdict["authenticated"],
                "historical independent archive checker did not accept")
        label = str(phase)
        output.append(convert(label, req, cert))
        a, b = f"req{label}", f"crt{label}"
        controls.extend([
            (f"phase-{label} immutable archive", f"verify {a} {b}"),
            (f"phase-{label} wrong signed phase", f"!verify {a} {{ {b} with compact := "
             f"{{ {b}.compact with phaseConstant := !{b}.compact.phaseConstant }} }}"),
            (f"phase-{label} missing ordered amplitude", f"!verify {a} {{ {b} with "
             f"selectedAmps := {b}.selectedAmps.drop 1 }}"),
            (f"phase-{label} reversed marginal requests", f"!verify {{ {a} with "
             f"probs := {a}.probs.reverse }} {b}"),
            (f"phase-{label} wrong marginal", f"!verify {a} {{ {b} with selectedProbs := "
             f"{{ numerator := 2, power := 0 }} :: {b}.selectedProbs.drop 1 }}"),
            (f"phase-{label} missing transition", f"!verify {{ {a} with orderedGates := "
             f"{a}.orderedGates.drop 1 }} {b}"),
        ])
        evidence.append({"certificate_path": str(cert_file.relative_to(ROOT)),
                         "certificate_sha256": sha(raw),
                         "request_path": str(request_file.relative_to(ROOT)),
                         "request_sha256": sha(request_file.read_bytes()),
                         "old_check_schema": verdict["schema"]})
    output.append("def main : IO Unit := do")
    for label, expr in controls:
        output.append(f'  unless ({expr}) do throw (IO.userError "{label}")')
        output.append(f'  IO.println "PASS {label}"')
    return "\n".join(output) + "\n", evidence, ["PASS " + x for x, _ in controls]


def run(args):
    text, archived, wanted = build_fixture()
    lean = str(args.lean.resolve(strict=True))
    env = dict(os.environ)
    result = subprocess.check_output([lean, "--version"], text=True, encoding="utf-8").strip()
    require("version 4.35.0," in result and "eb6cafb7290e8bd5f2937522d8d804f58f02bafc" in result,
            "unrecognized Lean version/commit")
    with tempfile.TemporaryDirectory(prefix="sharkbyte-archive-contract-") as tmp:
        target = Path(tmp)
        env["LEAN_PATH"] = str(target)
        out = {}
        for name, src in SOURCE.items():
            cmd = [lean, "--trust=0", f"--root={src.parent}", "-o", str(target / (name + ".olean")),
                   str(src)]
            out[name] = subprocess.check_output(cmd, cwd=ROOT, env=env, text=True,
                                                encoding="utf-8", timeout=90).splitlines()
        demo = target / "ArchiveFixture.lean"
        demo.write_text(text, newline="\n", encoding="utf-8")
        observed = subprocess.check_output([lean, "--trust=0", "--run", str(demo)], cwd=ROOT,
                                           env=env, text=True, encoding="utf-8",
                                           timeout=90).splitlines()
        require(observed == wanted, "archive tests differ from exact control list")
    inventory = {}
    for line in out["ArchiveContract"]:
        match = re.fullmatch(r"'SharkByte\.ArchiveContract\.(\w+)' (?:depends on axioms: \[(.*)\]|does not depend on any axioms)", line)
        require(match is not None and match[1] not in inventory, "unexpected axiom line")
        axioms = match[2].split(", ") if match[2] else []
        require(set(axioms) <= {"propext", "Quot.sound", "Classical.choice"}, "unexpected axiom")
        inventory[match[1]] = axioms
    require(tuple(inventory) == INVENTORY, "incomplete theorem inventory")
    return {"status": "PASS", "trust": 0, "lean": result, "lean_sha256": sha(Path(lean).read_bytes()),
            "scope": "typed 1–5 wire dense exact audit of compact terminal claims; not SCB2/SCW3 byte refinement",
            "new_axioms": inventory, "formal_source_sha256": {k: sha(v.read_bytes()) for k, v in SOURCE.items()},
            "driver_sha256": sha(Path(__file__).read_bytes()), "archived_products": archived,
            "deterministic_generated_fixture_sha256": sha(text.encode("utf-8")),
            "runtime_samples": observed, "kernel_log": out}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lean", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    data = json.dumps(run(args), sort_keys=True, indent=2) + "\n"
    if args.output is None:
        print(data, end="")
    else:
        with args.output.open("x", encoding="utf-8", newline="\n") as out:
            out.write(data)


if __name__ == "__main__":
    main()
