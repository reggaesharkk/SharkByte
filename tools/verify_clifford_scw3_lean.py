"""Invoke the pinned Lean SCW3 mathematical checker, with bounded inputs and seal check."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
ENTRY = ROOT / "research/clifford-byte-bridge/Scw3Entry.lean"
CAP_CERT = 2 * 1024 * 1024
CAP_REQUEST = 256 * 1024 + 1
LEAN_ID = "eb6cafb7290e8bd5f2937522d8d804f58f02bafc"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def source_plan():
    dirs = ("clifford-contract", "clifford-witness", "clifford-convergence",
            "clifford-scalable", "clifford-encoding", "clifford-refinement", "clifford-byte-bridge")
    candidates = {}
    for name in dirs:
        for path in sorted((ROOT / "research" / name).glob("*.lean")):
            if path.stem in candidates:
                raise ValueError("duplicate Lean module")
            candidates[path.stem] = path
    plan = []

    def visit(path):
        for line in path.read_text(encoding="utf-8").splitlines():
            m = re.fullmatch(r"import ([A-Za-z0-9_]+)", line)
            if m and (src := candidates.get(m[1])) is not None and src not in plan:
                visit(src)
                plan.append(src)
    visit(ENTRY)
    return plan


def check_version(lean):
    version = subprocess.check_output([lean, "--version"], text=True, encoding="utf-8",
                                      timeout=15).strip()
    if "version 4.35.0," not in version or LEAN_ID not in version:
        raise ValueError("expected the pinned Lean 4.35.0 compiler")
    return version


def lean_run(cmd, env, seconds):
    # stdout is bounded by the certificate cap plus fixed framing for the
    # entry; compile output is local trusted-source diagnostics.
    result = subprocess.run(cmd, cwd=ROOT, env=env, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, timeout=seconds, check=False)
    if result.returncode != 0:
        raise ValueError(result.stdout.decode("utf-8", errors="replace")[:3000].strip()
                         or "Lean rejected the request or certificate")
    return result.stdout


def prepare(lean, directory):
    version = check_version(lean)
    plan = source_plan()
    sources = {str(p.relative_to(ROOT)): sha(p.read_bytes()) for p in [*plan, ENTRY]}
    identity = {"compiler": version, "lean_sha256": sha(lean.read_bytes()), "sources": sources}
    manifest = directory / "phase9-manifest.json"
    env = {**os.environ, "LEAN_PATH": str(directory)}

    def objects():
        return {p.stem: sha((directory / (p.stem + ".olean")).read_bytes()) for p in plan}
    if manifest.is_file():
        archived = json.loads(manifest.read_bytes())
        if archived.get("identity") == identity and archived.get("objects") == objects():
            return archived, env
        raise ValueError("build directory contains a different source/object inventory")
    if any(directory.iterdir()):
        raise ValueError("build directory must be empty or match an existing manifest")
    inventory, logs = {}, {}
    for src in plan:
        output = lean_run([lean, "--trust=0", f"--root={src.parent}", "-o",
                           directory / (src.stem + ".olean"), src], env, 90).decode("utf-8")
        if "sorryAx" in output or "uses 'sorry'" in output:
            raise ValueError("Lean reported an admission")
        logs[src.stem] = output
        for m in re.finditer(r"'([^']+)' (?:depends on axioms: \[(.*?)\]|does not depend on any axioms)",
                             output, re.DOTALL):
            axioms = [s.strip() for s in m[2].replace("\n", " ").split(",")] if m[2] else []
            if not set(axioms) <= {"propext", "Classical.choice", "Quot.sound"}:
                raise ValueError(f"unexpected axiom inventory for {m[1]}")
            inventory[m[1]] = axioms
    data = {"identity": identity, "objects": objects(), "axioms": inventory, "logs": logs}
    manifest.write_text(json.dumps(data, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    return data, env


def bounded_regular(path, cap):
    flags = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)
    with os.fdopen(os.open(path, flags), "rb") as source:
        if not stat.S_ISREG(os.fstat(source.fileno()).st_mode):
            raise ValueError("phase9 input must be a regular file")
        data = source.read(cap + 1)
    if not data or len(data) > cap:
        raise ValueError("phase9 input outside its byte limit")
    return data


def verify(lean, directory, cert, request):
    cdata = bounded_regular(cert, CAP_CERT)
    qdata = bounded_regular(request, CAP_REQUEST)
    manifest, env = prepare(lean, directory)
    # Snapshot inspected bytes into an isolated owned directory, rather than
    # asking Lean to reopen the caller's possibly changed paths.
    with tempfile.TemporaryDirectory(prefix="scw3-lean-input-") as t:
        dest = Path(t)
        cp, rq = dest / "certificate.scw3", dest / "expected.json"
        cp.write_bytes(cdata)
        rq.write_bytes(qdata)
        env |= {"SHARKBYTE_SCW3_CERTIFICATE": str(cp), "SHARKBYTE_SCW3_EXPECTED": str(rq)}
        out = lean_run([lean, "--trust=0", ENTRY], env, 120)
    lines = out.splitlines()
    if len(lines) != 2 or not re.fullmatch(b"[0-9a-f]{64}", lines[0]):
        raise ValueError("unexpected output from Lean checker")
    digest = lines[0].decode("ascii")
    if sha(lines[1]) != digest:
        raise ValueError("SCW3 integrity seal mismatch")
    canonical_request = qdata[:-1] if qdata.endswith(b"\n") else qdata
    return {"status": "VERIFIED_BY_LEAN", "authenticated": False,
            "record_sha256": digest, "input_certificate_sha256": sha(cdata),
            "request_sha256": sha(canonical_request),
            "lean_sha256": manifest["identity"]["lean_sha256"]}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--lean", required=True, type=Path)
    p.add_argument("--build-dir", type=Path)
    p.add_argument("certificate", type=Path)
    p.add_argument("expected", type=Path)
    args = p.parse_args()
    try:
        lean = args.lean.resolve(strict=True)
        if args.build_dir:
            directory = args.build_dir.resolve()
            directory.mkdir(parents=True, exist_ok=True)
            result = verify(lean, directory, args.certificate, args.expected)
        else:
            with tempfile.TemporaryDirectory(prefix="scw3-lean-build-") as tmp:
                result = verify(lean, Path(tmp), args.certificate, args.expected)
        print(json.dumps(result, sort_keys=True))
        return 0
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print(f"Phase 9 SCW3 refused: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
