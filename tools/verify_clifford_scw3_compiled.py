"""Research-only independently compiled Lean SCW3 verifier and fresh build driver."""
import argparse
from contextlib import contextmanager
import hashlib
import hmac
import json
import os
from pathlib import Path
from queue import Empty, Queue
import re
import subprocess
import stat
import sys
import tempfile
from threading import Thread
from time import monotonic, perf_counter_ns

from tools import verify_clifford_scw3_lean as interpreted

ROOT = interpreted.ROOT
ENTRY = ROOT / "research/clifford-compiled/CompiledScw3Entry.lean"
PROFILE_ENTRY = ENTRY.with_name("ProfiledScw3Entry.lean")
CAP_CERT = interpreted.CAP_CERT
CAP_REQUEST = interpreted.CAP_REQUEST
CAP_OUTPUT = CAP_CERT + 128
WORKER = "scw3-compiled"
MAX_EXECUTABLE = 128 * 1024 * 1024
SCW3_SHA256 = "ae63158a97f2750e6f90798689ee584dd8f1f383eef16abfb111132e2ffa3410"
OLD_MAIN = b"def main (args : List String) : IO UInt32 := do"
NEW_MAIN = b"def phase8StandaloneMain (args : List String) : IO UInt32 := do"
AXIOMS = {"propext", "Classical.choice", "Quot.sound"}
sha = interpreted.sha


def _process(command, cwd, env, seconds):
    start = perf_counter_ns()
    out = subprocess.run(command, cwd=cwd, env=env, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, timeout=seconds, check=False)
    elapsed = perf_counter_ns() - start
    log = out.stdout.decode("utf-8", errors="replace")
    if out.returncode != 0:
        raise RuntimeError(f"build command failed ({out.returncode}): {log[:6000]}")
    return elapsed, log


def build(lean, directory, *, profiling=False):
    """Compile from fresh, audited local source. No project .olean cache is accepted."""
    lean = Path(lean).resolve(strict=True)
    leanc = lean.with_name("leanc")
    directory = Path(directory).absolute()
    directory.mkdir(parents=True, exist_ok=True)
    if any(directory.iterdir()) or directory.is_symlink():
        raise ValueError("compiled Lean build directory must be a fresh empty directory")
    srcdir, objdir = directory / "sources", directory / "objects"
    srcdir.mkdir()
    objdir.mkdir()
    env = {k: v for k, v in os.environ.items() if not k.startswith(("LEAN_", "LEANC_"))}
    env["LEAN_PATH"] = str(objdir)
    version = interpreted.check_version(lean)
    _, linker_version = _process([leanc, "--version"], directory, env, 20)
    files, logs, c_paths = {}, {}, []
    plan = [*interpreted.source_plan(), PROFILE_ENTRY if profiling else ENTRY]
    for original in plan:
        raw = original.read_bytes()
        staged = raw
        if original.stem == "Scw3":
            # Only the Phase 8 standalone CLI symbol conflicts with the new
            # main. All definitions called by the shared checker are unchanged.
            if sha(raw) != SCW3_SHA256 or raw.count(OLD_MAIN) != 1:
                raise ValueError("unchanged Phase 8 source identity required")
            staged = raw.replace(OLD_MAIN, NEW_MAIN, 1)
        src = srcdir / original.name
        src.write_bytes(staged)
        obj, cfile = objdir / (src.stem + ".olean"), objdir / (src.stem + ".c")
        elapsed, log = _process(
            [lean, "--trust=0", f"--root={srcdir}", "-o", obj, "-c", cfile, src],
            directory, env, 120,
        )
        if "sorryAx" in log or "uses 'sorry'" in log:
            raise RuntimeError("admitted declaration reported by Lean")
        for m in re.finditer(r"depends on axioms: \[(.*?)\]", log, re.DOTALL):
            axioms = {s.strip() for s in m[1].split(",")}
            if not axioms <= AXIOMS:
                raise RuntimeError(f"unexpected axioms during compiled build: {axioms}")
        files[str(original.relative_to(ROOT))] = {
            "source_sha256": sha(raw), "staged_source_sha256": sha(staged),
            "lean_object_sha256": sha(obj.read_bytes()), "generated_c_sha256": sha(cfile.read_bytes()),
            "lean_elapsed_ns": elapsed,
        }
        c_paths.append(cfile)
        logs[original.stem] = log
    executable = directory / (WORKER + (".exe" if os.name == "nt" else ""))
    link_ns, link_log = _process([leanc, "-O3", "-o", executable, *c_paths], directory, env, 300)
    data = {
        "lean_version": version, "lean_sha256": sha(lean.read_bytes()),
        "leanc_version": linker_version.strip(), "leanc_sha256": sha(leanc.read_bytes()),
        "executable": executable.name, "executable_sha256": sha(executable.read_bytes()),
        "profiling_only": profiling,
        "executable_bytes": executable.stat().st_size, "build_files": files, "build_logs": logs,
        "leanc_elapsed_ns": link_ns, "leanc_log": link_log,
        "build_scope": "Fresh trust=0 Lean sources; standalone main rename only; compiler/linker correctness not established.",
    }
    (directory / "compiled-build-manifest.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return data


def run_process(executable, certificate, expected, *, timeout=15.0):
    """Run approved checker bytes; bounded combined output, direct process cleanup only."""
    deadline = monotonic() + timeout
    results = Queue(maxsize=1)

    def read_output(stream):
        try:
            with stream:
                data = stream.read(CAP_OUTPUT + 1)
            results.put(data)
        except (OSError, ValueError) as exc:
            results.put(exc)

    cmd = [str(executable), str(certificate), str(expected)]
    proc = subprocess.Popen(cmd, cwd=Path(executable).parent, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
    reader = Thread(target=read_output, args=(proc.stdout,), daemon=True)
    reader.start()
    try:
        output = results.get(timeout=max(0.0, deadline - monotonic()))
        if isinstance(output, Exception):
            raise RuntimeError("compiled SCW3 output could not be read") from output
        if len(output) > CAP_OUTPUT:
            raise RuntimeError("compiled SCW3 output exceeded bound")
        status = proc.wait(timeout=max(0.0, deadline - monotonic()))
        if status == 1:
            raise ValueError(output.decode("utf-8", errors="replace")[:1000].strip()
                             or "compiled SCW3 mathematics refused")
        if status != 0:
            raise RuntimeError(f"compiled SCW3 process exited with {status}")
        return output
    except (Empty, subprocess.TimeoutExpired) as exc:
        raise RuntimeError("compiled SCW3 process timed out") from exc
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=2)
        reader.join(timeout=0.1)


def accepted_seal(output):
    digest, sep, body = output.partition(b"\n")
    if not sep or not body.endswith(b"\n") or b"\n" in body[:-1] or not re.fullmatch(b"[0-9a-f]{64}", digest):
        raise RuntimeError("invalid compiled SCW3 output framing")
    digest = digest.decode("ascii")
    if sha(body[:-1]) != digest:
        raise ValueError("SCW3 integrity seal mismatch")
    return digest


@contextmanager
def _pinned_executable(executable, expected_sha256):
    """Scope the byte identity to this large compiled Lean executable only."""
    if type(expected_sha256) is not str or not re.fullmatch(r"[0-9a-fA-F]{64}", expected_sha256):
        raise ValueError("compiled executable SHA-256 pin must be exactly 64 hexadecimal digits")
    source_path = Path(executable).resolve(strict=True)
    basename = WORKER + (".exe" if os.name == "nt" else "")
    if source_path.name != basename:
        raise ValueError(f"expected a compiled checker named {basename}")
    flags = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)
    with tempfile.TemporaryDirectory(prefix="scw3-compiled-pinned-") as tmp:
        staged = Path(tmp) / basename
        hasher = hashlib.sha256()
        with os.fdopen(os.open(source_path, flags), "rb") as src, staged.open("xb") as dst:
            info = os.fstat(src.fileno())
            if not stat.S_ISREG(info.st_mode) or not (0 < info.st_size <= MAX_EXECUTABLE):
                raise ValueError("compiled checker executable exceeds its 128 MiB cap or is not regular")
            remaining = MAX_EXECUTABLE
            while block := src.read(min(256 * 1024, remaining + 1)):
                remaining -= len(block)
                if remaining < 0:
                    raise ValueError("compiled checker executable exceeds its 128 MiB cap")
                hasher.update(block)
                dst.write(block)
        actual = hasher.hexdigest()
        if not hmac.compare_digest(actual, expected_sha256.lower()):
            raise ValueError("compiled checker SHA-256 mismatch; executable was not launched")
        if os.name != "nt":
            staged.chmod(0o500)
        yield staged, actual


def verify(executable, digest, certificate, expected, *, profile=None):
    start = perf_counter_ns()
    cert = interpreted.bounded_regular(certificate, CAP_CERT)
    req = interpreted.bounded_regular(expected, CAP_REQUEST)
    with _pinned_executable(executable, digest) as (staged, actual):
        cp, rq = staged.parent / "certificate.scw3", staged.parent / "expected.json"
        cp.write_bytes(cert)
        rq.write_bytes(req)
        staged_at = perf_counter_ns()
        output = run_process(staged, cp, rq)
        process_done = perf_counter_ns()
        record = accepted_seal(output)
        done = perf_counter_ns()
    if profile is not None:
        profile.update({"pin_stage_inputs_ns": staged_at - start,
                        "process_ns": process_done - staged_at, "seal_ns": done - process_done})
    return {
        "status": "VERIFIED_BY_COMPILED_LEAN", "authenticated": False,
        "executable_sha256": actual, "record_sha256": record,
        "input_certificate_sha256": sha(cert), "request_sha256": sha(req.removesuffix(b"\n")),
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    new = sub.add_parser("build")
    new.add_argument("--lean", required=True, type=Path)
    new.add_argument("--build-dir", required=True, type=Path)
    new.add_argument("--profiling", action="store_true")
    check = sub.add_parser("verify")
    check.add_argument("--executable", required=True, type=Path)
    check.add_argument("--sha256", required=True)
    check.add_argument("certificate", type=Path)
    check.add_argument("expected", type=Path)
    args = p.parse_args()
    try:
        if args.command == "build":
            data = build(args.lean, args.build_dir, profiling=args.profiling)
            result = {"executable": str(args.build_dir / data["executable"]),
                      "executable_sha256": data["executable_sha256"]}
        else:
            result = verify(args.executable, args.sha256, args.certificate, args.expected)
        print(json.dumps(result, sort_keys=True))
        return 0
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f"Compiled SCW3 refused: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
