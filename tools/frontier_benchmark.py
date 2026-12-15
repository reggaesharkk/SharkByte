"""WP8 benchmark report for connected-circuit receipts (sharkbyte.frontier_mps.v1).

Input: a proof bundle (folder or .zip) holding the benchmark receipts, from the container
(FrontierBenchmarkTest) or from a phone (Frontier Lab > Run all). For every receipt it records what the
receipt says (circuit size, outcome, bond dimension, stored numbers, engine-accounted memory, work, wall time)
and adds two measurements made here:

  * reference disagreement: |engine - reference| against Qiskit Aer (statevector for n <= 24, its
    matrix-product-state simulator above), using tools/frontier_crosscheck.py; nothing for stopped runs;
  * verification cost: wall time of verify.py --json on a one-receipt bundle, at its default replay limits.

Usage:
  python3 tools/frontier_benchmark.py BUNDLE --label container --jvm mobile/android/app/build/frontier-bench/jvm.json
  python3 tools/frontier_benchmark.py PHONE_BUNDLE.zip --label phone
Writes evidence/frontier-v0.8.0/benchmark/<label>.json and <label>.md.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import platform
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT))
VERIFIER = ROOT / "mobile/android/app/src/main/assets/proof/verify.py"
OUT = ROOT / "evidence/frontier-v0.8.0/benchmark"
SCHEMA = "sharkbyte.frontier_mps.v1"


def open_bundle(path: Path, tmp: Path) -> Path:
    if path.is_dir():
        return path
    with zipfile.ZipFile(path) as z:
        for n in z.namelist():
            if n.startswith("/") or ".." in Path(n).parts:
                raise SystemExit("unsafe path in zip: %s" % n)
        z.extractall(tmp)
    dirs = [p for p in tmp.iterdir() if p.is_dir()]
    return dirs[0] if len(dirs) == 1 and (dirs[0] / "bundle.json").is_file() else tmp


def one_receipt_bundle(src: Path, index: dict, entry: dict, dst: Path) -> Path:
    if dst.exists():
        shutil.rmtree(dst)
    (dst / "receipts").mkdir(parents=True)
    shutil.copytree(src / entry["dir"], dst / entry["dir"])
    one = dict(index, receipts=[entry])
    (dst / "bundle.json").write_text(json.dumps(one, indent=2), encoding="utf-8")
    names = sorted(str(p.relative_to(dst)).replace("\\", "/") for p in dst.rglob("*") if p.is_file())
    (dst / "MANIFEST.sha256").write_text("".join("%s  %s\n" % (hashlib.sha256((dst / n).read_bytes()).hexdigest(), n)
                                                 for n in names), encoding="utf-8")
    return dst


def bench_index(e: dict) -> int:
    t = e.get("title") or ""
    if t.startswith("bench ") and "/" in t.split(" ")[1]:
        return int(t.split(" ")[1].split("/")[0])
    return 0


def run_numbers(entries: list) -> dict:
    """Benchmark suites are run back to back; a new run starts when the bench index stops increasing."""
    out, run, last = {}, 0, None
    for e in sorted(entries, key=lambda e: (e["timestamp_utc"], bench_index(e))):
        i = bench_index(e)
        if last is None or i <= last or i == 0:
            run += 1
        out[e["id"]] = run
        last = i if i else None
    return out


def verification_cost(bundle: Path) -> dict:
    t0 = time.perf_counter()
    p = subprocess.run([sys.executable, "-I", str(VERIFIER), "--bundle", str(bundle), "--json"],
                       capture_output=True, text=True, encoding="utf-8", timeout=3600)
    secs = time.perf_counter() - t0
    s = json.loads(p.stdout)
    replay = [c for c in s["checks"] if c["name"] in ("independent replay", "exact algebraic reference")]
    return {"seconds": round(secs, 3), "exit": p.returncode, "failed": s["failed"],
            "state_correctness": s["verdicts"]["state_correctness"],
            "numerical_assurance": s["verdicts"]["numerical_assurance"],
            "replay": ["%s %s: %s" % (c["status"], c["name"], c["detail"][:120]) for c in replay]}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("bundle")
    ap.add_argument("--label", required=True, help="container or phone (kept in separate files)")
    ap.add_argument("--jvm", help="jvm.json from FrontierBenchmarkTest (container only)")
    ap.add_argument("--no-reference", action="store_true", help="skip the Qiskit Aer references")
    ap.add_argument("--workspace", help="only receipts from this app workspace, e.g. 'Frontier Benchmark'")
    a = ap.parse_args()
    import frontier_crosscheck as cc  # needs numpy, qiskit, qiskit-aer, cirq (requirements-frontier-validation.txt)

    tmp = Path(tempfile.mkdtemp())
    try:
        src = open_bundle(Path(a.bundle), tmp / "in")
        index = json.loads((src / "bundle.json").read_text(encoding="utf-8"))
        jvm = {r["record_sha256"]: r for r in json.loads(Path(a.jvm).read_text())["runs"]} if a.jvm else {}
        rows = []
        entries = [e for e in index["receipts"] if not a.workspace or e.get("workspace") == a.workspace]
        run_of = run_numbers(entries)
        ref_cache = {}
        for e in sorted(entries, key=lambda e: (run_of[e["id"]], bench_index(e))):
            rec = json.loads((src / e["dir"] / "receipt.json").read_text(encoding="utf-8"))
            if rec.get("schema") != SCHEMA:
                continue
            source = (src / e["dir"] / "source.sb").read_text(encoding="utf-8")
            c, r, rs, er = rec["circuit"], rec["result"], rec["resources"], rec["error"]
            row = {
                "receipt": e["id"], "record_sha256": rec["record_sha256"], "title": e.get("title"),
                "circuit": c["name"], "qubits": c["qubits"], "depth": c["depth"], "gates": c["gates"],
                "two_qubit_gates": c["two_qubit_gates"], "non_clifford_gates": c["non_clifford_gates"],
                "budget": rec["execution"]["budget"], "outcome": r["outcome"], "reason": r["reason"],
                "max_bond": rs["max_bond"], "max_rank_before_truncation": rs["max_rank_before_truncation"],
                "representation": rs["representation"],
                "theoretical_state_space": rs["theoretical_state_space"],
                "stored_complex_numbers": rs["stored_complex_numbers"],
                "amplitudes_queried": len(r["amplitudes"]), "expectations_queried": len(r["expectations"]),
                "engine_accounted_peak_bytes": rs["accounted_peak_bytes"], "work_complex_madds": rs["work_complex_madds"],
                "wall_millis_self_reported": rs["wall_millis"], "truncation_bound": er["truncation_bound"],
                "producer": rec["producer"]["app_version"], "run": run_of[e["id"]],
                "timestamp_utc": rec["timestamp_utc"], "source_sha256": rec["source_sha256"],
                "result_sha256": hashlib.sha256(json.dumps([rec["result"], rec["error"], rs["final_bonds"],
                                                           rs["work_complex_madds"]], sort_keys=True).encode()).hexdigest(),
            }
            if rec["record_sha256"] in jvm:
                j = jvm[rec["record_sha256"]]
                row["jvm_heap_peak_above_baseline_bytes"] = j["heap_peak_above_baseline_bytes"]
                row["wall_millis_measured_by_test"] = j["wall_millis_measured_by_test"]
            if not a.no_reference:
                t0 = time.perf_counter()
                key = (row["source_sha256"], row["result_sha256"])
                if key not in ref_cache:
                    ref_cache[key] = cc.check(e["id"], source, rec)
                ref = ref_cache[key]
                row["reference"] = ref.get("reference")
                row["reference_verdict"] = ref.get("verdict")
                row["reference_disagreement"] = ref.get("checks")
                row["reference_seconds"] = round(time.perf_counter() - t0, 3)
                if "reference_max_schmidt_rank_identity_order" in ref:
                    row["reference_max_schmidt_rank"] = ref["reference_max_schmidt_rank_identity_order"]
            row["verification"] = verification_cost(one_receipt_bundle(src, index, e, tmp / "one"))
            rows.append(row)
            print("%-28s %-34s bond %4d  %9.1f ms  verify %.1f s  %s" % (
                c["name"], r["outcome"], rs["max_bond"], rs["wall_millis"], row["verification"]["seconds"],
                row.get("reference_verdict", "")), flush=True)
        env = index.get("env", {})
        out = {
            "label": a.label, "tool": "tools/frontier_benchmark.py",
            "bundle_env": env, "receipts": len(rows),
            "measurement_notes": {
                "wall_millis_self_reported": "the engine's own timing inside the app or test; not observed by any verifier",
                "engine_accounted_peak_bytes": "live tensor bytes plus predicted SVD workspace, counted by the engine (not a heap measurement)",
                "jvm_heap_peak_above_baseline_bytes": "container only: sampled JVM heap, over-approximates (see jvm.json)",
                "stored_complex_numbers": "numbers held in the final MPS; theoretical_state_space is 2^n and is never stored",
                "reference_disagreement": "max |engine - Qiskit Aer| on the queried values (container Python, not on the phone)",
                "verification": "verify.py --json on a one-receipt bundle in this environment, default replay limits",
            },
            "analysis_environment": {"python": platform.python_version(), "machine": platform.machine()},
            "runs": max(run_of.values(), default=0), "workspace_filter": a.workspace,
            "jvm": {k: v for k, v in json.loads(Path(a.jvm).read_text()).items() if k != "runs"} if a.jvm else None,
            "rows": rows,
        }
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / ("%s.json" % a.label)).write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
        (OUT / ("%s.md" % a.label)).write_text(markdown(out), encoding="utf-8")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return 0


def markdown(out: dict) -> str:
    def mib(b):
        return "%.2f" % (b / 1048576)

    def dis(r):
        d = r.get("reference_disagreement") or {}
        vals = [v for k, v in d.items() if k in ("amplitude_max_abs_diff", "expectation_max_abs_diff")]
        return "%.1e" % max(vals) if vals else "—"
    lines = ["# Frontier MPS benchmark: %s" % out["label"], "",
             "Device or host: %s; %s CPU cores reported; app %s. Generated by `tools/frontier_benchmark.py`."
             % (out["bundle_env"].get("device", "?"), out["bundle_env"].get("cores", "?"), out["bundle_env"].get("app_version", "?")), "",
             "Wall time and memory are the engine's own report. Stored numbers are what the final MPS holds; the "
             "2^n state space is never stored. Disagreement is the largest |engine − Qiskit Aer| over the queried "
             "amplitudes and expectations; verification is `verify.py` on that one receipt.", "",
             "| Workload | n | depth | gates (2q / non-Clifford) | outcome | max bond | stored / 2^n | accounted MiB | wall ms | disagreement | verify s | verifier state verdict |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    if out.get("runs", 1) > 1:
        lines[-2:-2] = summary_lines(out) + ["## Every receipt", ""]
    for r in out["rows"]:
        t = r.get("title") or ""
        name = t.split(" · ")[1] if t.startswith(("bench · ", "bench ")) and len(t.split(" · ")) > 2 else r["circuit"]
        verdict = r["verification"]["state_correctness"]
        if r["outcome"] not in ("NUMERICAL", "TRUNCATION_BOUNDED_APPROXIMATION", "UNCERTIFIED_APPROXIMATION"):
            verdict += " (stopped: nothing claimed)"
        lines.append("| %s | %d | %d | %d (%d / %d) | %s | %d | %s / 2^%d | %s | %.1f | %s | %.1f | %s |" % (
            name, r["qubits"], r["depth"], r["gates"], r["two_qubit_gates"], r["non_clifford_gates"],
            r["outcome"] + ("" if not r["reason"] else " (%s)" % r["reason"]), r["max_bond"],
            format(r["stored_complex_numbers"], ","), r["qubits"], mib(r["engine_accounted_peak_bytes"]),
            r["wall_millis_self_reported"], dis(r), r["verification"]["seconds"], verdict))
    return "\n".join(lines) + "\n"


def summary_lines(out: dict) -> list:
    import statistics
    by = {}
    for r in out["rows"]:
        t = r.get("title") or ""
        name = t.split(" · ")[1] if t.startswith("bench ") and len(t.split(" · ")) > 2 else r["circuit"]
        by.setdefault(name, []).append(r)
    runs = out["runs"]
    lines = ["## Repeat runs", "",
             "%d runs of the suite. \"Identical\" means every run produced byte-identical results, error record, final "
             "bonds and work count (timings excluded). Wall times are the engine's own report, in run order." % runs, "",
             "| Workload | n | outcome | max bond | identical across runs | wall ms per run | median ms |",
             "|---|---|---|---|---|---|---|"]
    for name, rs in by.items():
        rs = sorted(rs, key=lambda r: r["run"])
        walls = [r["wall_millis_self_reported"] for r in rs]
        same = len({r["result_sha256"] for r in rs}) == 1
        outcomes = sorted({r["outcome"] for r in rs})
        lines.append("| %s | %d | %s | %s | %s | %s | %.1f |" % (
            name, rs[0]["qubits"], " / ".join(outcomes), "/".join(sorted({str(r["max_bond"]) for r in rs})),
            "yes (%d)" % len(rs) if same else "**no**", ", ".join("%.1f" % w for w in walls), statistics.median(walls)))
    return lines + [""]


if __name__ == "__main__":
    sys.exit(main())
