"""Verify that archived Phase 6 evidence is bound to the checked-out sources."""
import gzip
import hashlib
import json
from pathlib import Path

from tools.clifford_certificate import canonical

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "evidence/rust-quantum-phase6"


def need(ok, what):
    if not ok:
        raise ValueError(f"evidence mismatch: {what}")


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def file_digest(path, digest):
    need(sha(path.read_bytes()) == digest, path.relative_to(ROOT))


def main():
    formal = json.loads((EVIDENCE / "terminal-witness-lean435-linux-x86_64.json").read_bytes())
    names = {"TerminalWitness", "Demo", "HadamardContraction", "AffineFoundations"}
    need(set(formal["source_sha256"]) == names, "formal source inventory")
    for name, digest in formal["source_sha256"].items():
        area = "clifford-witness" if name in ("TerminalWitness", "Demo") else "clifford-contract"
        file_digest(ROOT / "research" / area / (name + ".lean"), digest)
    file_digest(ROOT / "research/clifford-witness/replay.py", formal["driver_sha256"])
    need(formal["status"] == "PASS" and formal["trust"] == 0, "formal replay status")
    inv = formal["new_theorem_axioms"]
    allowed = {"propext", "Classical.choice", "Quot.sound"}
    need(len(inv) == 16 and set(inv["verify_sound"]) == allowed and
         all(set(used) <= allowed for used in inv.values()), "formal axiom inventory")

    sample = EVIDENCE / "kernel-incremental-linux-x86_64.csv"
    kernel = json.loads((EVIDENCE / "kernel-incremental-metadata.json").read_bytes())
    file_digest(sample, kernel["raw_samples_sha256"])
    for rel, digest in kernel["source_sha256"].items():
        file_digest(ROOT / rel, digest)

    with gzip.open(EVIDENCE / "witness-benchmark-linux-x86_64.json.gz", "rb") as stream:
        bench = json.load(stream)
    need(sha(canonical({k: v for k, v in bench.items() if k != "record_sha256"})) ==
         bench["record_sha256"], "raw benchmark self-hash")
    for rel, digest in bench["source"]["source_file_sha256"].items():
        file_digest(ROOT / rel, digest)
    file_digest(ROOT / bench["source"]["archived_phase5_path"],
                bench["source"]["archived_phase5_file_sha256"])
    print("PASS: archived evidence source/digest consistency; not a kernel replay or authentication")


if __name__ == "__main__":
    main()
