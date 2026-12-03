"""Measure a standalone Rust packed-word affine kernel against the same Python bitset work."""

import argparse
import cProfile
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import platform
import random
import statistics
import struct
import subprocess
from time import perf_counter_ns

from tools import clifford_affine as affine

ROOT = Path(__file__).resolve().parents[1]
SEED = 524083
CASES = ((10, 10, 64), (100, 65, 128), (1000, 512, 128), (1000, 1000, 128))


def require(condition, label):
    if not condition:
        raise RuntimeError(label)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def pack(x, bits):
    return x.to_bytes(((bits + 63) // 64) * 8, "little")


def coordinates_to_basis(state, mask):
    out = state.offset
    for i in affine._positions(mask):
        out ^= state.columns[i]
    return out


def make_case(n, rank, q):
    """Construct a seeded real Clifford circuit and fixed ordered basis queries."""
    rng = random.Random(SEED + n * 1001 + rank)
    gates = [("h", (i,)) for i in range(rank)]
    for i in list(range(0, rank - 1, max(1, rank // 128)))[:(affine.MAX_HADAMARDS - rank) // 2]:
        # Implement CZ using the admitted real gates to induce quadratic terms.
        gates.extend((("h", (i + 1,)), ("cx", (i, i + 1)), ("h", (i + 1,))))
    for _ in range(min(n * 2, 1800)):
        a, b = rng.sample(range(n), 2)
        gates.append(("cx", (a, b)))
        if rng.getrandbits(2) == 0:
            gates.append(("z", (b,)))
    produced = affine.run(n, gates, basis=(1 << (n - 1)))
    require(produced.rank == rank, "unexpected fixture rank")
    queries = [produced.offset, coordinates_to_basis(produced, (1 << rank) - 1)]
    for i in range(q - 2):
        if rank < n and i % 4 == 0:
            queries.append(rng.getrandbits(n))
        else:
            queries.append(coordinates_to_basis(produced, rng.getrandbits(rank)))
    require(len(queries) == q, "unexpected fixture query count")
    return gates, produced, queries


def request_for(state, queries):
    return b"".join([
        struct.pack("<4sHHHB", b"AFP1", state.n, state.rank, len(queries), state.global_phase),
        pack(state.offset, state.n),
        *(pack(v, state.n) for v in state.columns),
        pack(state.linear, state.rank),
        *(pack(v, state.rank) for v in state.rows),
        *(pack(v, state.n) for v in queries),
    ])


def py_answer(state, queries, pivots, budget):
    witnesses = []
    for point in queries:
        coord = affine._solve(pivots, point ^ state.offset, budget)
        if coord is None:
            witnesses.append((0, 0, 0))
        else:
            neg = affine._phase(state.linear, state.rows, state.global_phase, coord, budget)
            witnesses.append((-1 if neg else 1, state.rank, coord))
    return witnesses


def run_python(state, queries):
    work = affine._Budget(affine.MAX_QUERY_WORK)
    t0 = perf_counter_ns()
    pivots = affine._linear_basis(state.columns, work, track_coefficients=True)
    t1 = perf_counter_ns()
    answer = py_answer(state, queries, pivots, work)
    t2 = perf_counter_ns()
    return answer, t1 - t0, t2 - t1


def run_process(kernel, request, *args):
    # Only for a trusted compiled research example. This is not a sandbox.
    return subprocess.run([str(kernel), *args], input=request, capture_output=True,
                          timeout=30, check=False)


def decode(response, rank, count):
    header = struct.pack("<4sH", b"AFP1", count)
    width = ((rank + 63) // 64) * 8
    frame = width + 3
    require(response.startswith(header) and len(response) == len(header) + frame * count,
            "bad response framing")
    results = []
    for i in range(count):
        start = len(header) + i * frame
        sign, claimed_rank = struct.unpack_from("<bH", response, start)
        coord = int.from_bytes(response[start + 3:start + frame], "little")
        require(sign in (0, -1, 1) and coord < (1 << rank), "bad response witness")
        require((claimed_rank == rank if sign else claimed_rank == 0 and coord == 0),
                "bad response rank")
        results.append((sign, claimed_rank, coord))
    return results


def verify_recomposition(state, queries, witnesses):
    for point, (sign, rank, mask) in zip(queries, witnesses):
        if not sign:
            continue  # zero-refusal checked via independent Python pivot reduction
        require(coordinates_to_basis(state, mask) == point and rank == state.rank,
                "affine witness did not reconstruct the point")
        q = state.global_phase
        for i in range(rank):
            if (mask >> i) & 1:
                q ^= (state.linear >> i) & 1
                q ^= (state.rows[i] & mask).bit_count() & 1
        require(sign == (-1 if q else 1), "affine witness phase did not match")


def check_negatives(kernel):
    _, state, queries = make_case(10, 10, 64)
    request = request_for(state, queries)
    dependent = bytearray(request)
    width = len(pack(0, state.n))
    dependent[11 + width:11 + 2 * width] = bytes(width)
    padding = bytearray(request)
    padding[11 + width - 1] |= 0x80
    triangular = bytearray(request)
    first_row = 11 + (1 + state.rank) * width + len(pack(0, state.rank))
    triangular[first_row] |= 1
    cases = {
        "bad_magic": b"BORK" + request[4:], "truncated": request[:-1],
        "trailing": request + b"\0", "count_zero": request[:8] + b"\0\0" + request[10:],
        "padding": padding, "dependency": dependent, "quadratic_diagonal": triangular,
    }
    for name, data in cases.items():
        result = run_process(kernel, data)
        require(result.returncode != 0 and not result.stdout, f"malformed input was accepted: {name}")
    return sorted(cases)


def profile_producer(n, gates):
    # Instrumented timings are a separate profiling observation, not an
    # attribution derived by subtracting two independent timing medians.
    profiler = cProfile.Profile()
    profiler.runcall(affine.run, n, gates, 1 << (n - 1))
    rows = []
    for item in profiler.getstats():
        code = item.code
        if not isinstance(code, str) and Path(code.co_filename).name == "clifford_affine.py":
            rows.append({"function": code.co_name, "calls": item.callcount,
                         "exclusive_seconds": item.inlinetime, "inclusive_seconds": item.totaltime})
    return sorted(rows, key=lambda row: row["exclusive_seconds"], reverse=True)


def med(values):
    return statistics.median(values)


def measure_case(kernel, n, rank, q, repeats, check_only):
    gates, state, queries = make_case(n, rank, q)
    request = request_for(state, queries)
    proc = run_process(kernel, request)
    require(proc.returncode == 0, f"Rust kernel failed: {proc.stderr.decode(errors='replace')}")
    expected, _, _ = run_python(state, queries)
    require(decode(proc.stdout, rank, q) == expected, "Python/Rust witness mismatch")
    verify_recomposition(state, queries, expected)
    row = {"n": n, "rank": rank, "queries": q, "zero_witnesses": sum(w[0] == 0 for w in expected),
           "gate_count": len(gates), "request_bytes": len(request), "request_sha256": sha(request),
           "response_sha256": sha(proc.stdout), "witnesses_verified": len(expected)}
    if check_only:
        return row

    raw = {"rust_process_roundtrip_ns": [], "python_factor_ns": [], "python_query_ns": []}
    for lap in range(repeats):
        # Swap local/Python and spawned order to reduce monotonic load bias.
        operations = ("rust", "python") if lap % 2 else ("python", "rust")
        for operation in operations:
            if operation == "rust":
                started = perf_counter_ns()
                actual = run_process(kernel, request)
                raw["rust_process_roundtrip_ns"].append(perf_counter_ns() - started)
                require(actual.returncode == 0 and actual.stdout == proc.stdout,
                        "Rust round trip changed its witness output")
            else:
                answer, factor, query = run_python(state, queries)
                require(answer == expected, "Python witness changed")
                raw["python_factor_ns"].append(factor)
                raw["python_query_ns"].append(query)
    timed = run_process(kernel, request, "--time", str(repeats))
    require(timed.returncode == 0, f"Rust timer refused: {timed.stderr.decode(errors='replace')}")
    phases = [tuple(map(int, line.split(","))) for line in timed.stdout.decode("ascii").splitlines()]
    require(len(phases) == repeats and all(len(v) == 2 and min(v) > 0 for v in phases),
            "bad Rust timing stream")
    raw["rust_factor_ns"], raw["rust_query_ns"] = [list(v) for v in zip(*phases)]
    for name in ("rust", "python"):
        raw[f"{name}_paired_factor_and_query_ns"] = [
            a + b for a, b in zip(raw[f"{name}_factor_ns"], raw[f"{name}_query_ns"])
        ]
    row["sample_ns"] = raw
    row["median_ns"] = {name: med(values) for name, values in raw.items()}
    row["producer_instrumented"] = profile_producer(n, gates)
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kernel", required=True, type=Path)
    parser.add_argument("--rustc", default="rustc")
    parser.add_argument("--repeats", type=int, default=9)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--check-only", action="store_true")
    args = parser.parse_args()
    if not 1 <= args.repeats <= 31:
        parser.error("--repeats must be within 1–31")
    if not args.check_only and not args.output:
        parser.error("--output required for measurement")
    kernel = args.kernel.resolve(strict=True)
    rows = [measure_case(kernel, *case, args.repeats, args.check_only) for case in CASES]
    negatives = check_negatives(kernel)
    count = sum(row["witnesses_verified"] for row in rows)
    if args.check_only:
        print(f"AFP1: {count} matching witnesses; {len(negatives)} malformed request refusals.")
        return 0

    record = {
        "schema": "sharkbyte-affine-packed-kernel-benchmark/v1",
        "utc": datetime.now(timezone.utc).isoformat(), "seed": SEED, "repeats": args.repeats,
        "compiler": subprocess.run([args.rustc, "-vV"], capture_output=True, text=True,
                                   timeout=10, check=True).stdout.strip(),
        "host": {"machine": platform.machine(), "system": platform.system(),
                 "release": platform.release(), "python": platform.python_version()},
        "executable_sha256": sha(kernel.read_bytes()),
        "source_sha256": {name: sha((ROOT / name).read_bytes()) for name in (
            "native/sharkbyte-rust/Cargo.toml", "native/sharkbyte-rust/Cargo.lock",
            "native/sharkbyte-rust/examples/affine_packed_kernel.rs",
            "tools/clifford_affine.py", "tools/benchmark_affine_packed_kernel.py",
        )},
        "method": [
            "Both executions factor once per sample and reuse the pivots for the identical ordered basis queries.",
            "Paired phase duration is the sum within each observation, not a sum or difference of independent medians.",
            "Rust round trip includes launch, input/output IPC, parsing, factor/solve, and serialization; no phase is inferred by subtracting medians.",
            "Python int bitsets and Rust packed u64 use equivalent mathematics but not identical data-structure choices.",
            "Compiled example only; no producer, checker or end-to-end backend speed claim.",
        ],
        "malformed_refused": negatives,
        "cases": rows,
    }
    with args.output.open("x", encoding="utf-8", newline="\n") as out:
        json.dump(record, out, indent=2, sort_keys=True, allow_nan=False)
        out.write("\n")
    print(f"AFP1: {count} matching witnesses; measured {args.repeats} samples per case.")
    for row in rows:
        print(row["n"], row["rank"], row["median_ns"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
