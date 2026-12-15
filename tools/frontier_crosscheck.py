"""Cross-check the frontier MPS engine against independent references (WP5).

Inputs: the corpus (validation/frontier_mps/corpus/*.sb) and the engine's own results, written by the
Android unit test FrontierCorpusDumpTest to mobile/android/app/build/frontier-dump/results.json.

References, none of which shares code with the engine:
  * n <= 24: Qiskit Aer statevector (double precision): queried amplitudes, Pauli expectations, norm,
    and the Schmidt entropy at every cut of the engine's final qubit order;
  * n <= 12: also the full complex state vector against both Qiskit Aer and Cirq;
  * n  > 24: Qiskit Aer's matrix-product-state simulator (C++, threshold 1e-16, no bond cap);
  * GHZ and linear cluster circuits: closed-form values, in addition to the above.
For runs the engine stopped (budget), the reference reports the exact maximum Schmidt rank so the stop
can be judged.

Usage: python3 tools/frontier_crosscheck.py [--results PATH] [--out DIR]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import platform
import sys
import time
from importlib.metadata import version
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from validation.frontier_mps import reference as ref  # noqa: E402
from validation.frontier_mps.corpus import OUT as CORPUS  # noqa: E402

TOL = 1e-10          # acceptance tolerance on |engine - reference| for amplitudes and expectations
ENTROPY_TOL = 1e-8


def cplx(d) -> complex:
    return complex(d["re"], d["im"])


def check(name: str, src: str, run: dict) -> dict:
    c = ref.parse(src)
    r = run["result"]
    row = {"case": name, "family": c.header.get("family"), "qubits": c.n, "gates": len(c.gates),
           "two_qubit_gates": sum(1 for g in c.gates if len(g[1]) == 2),
           "non_clifford_gates": sum(1 for g in c.gates if g[0] not in ("h", "x", "y", "z", "s", "sdg", "cx", "cz", "swap")),
           "engine_outcome": r["outcome"], "engine_reason": r["reason"],
           "engine_max_bond": run["resources"]["max_bond"], "engine_wall_millis": run["resources"]["wall_millis"],
           "truncation_bound": run["error"]["truncation_bound"], "checks": {}}
    t0 = time.perf_counter()
    if c.n <= 24:
        state = ref.qiskit_statevector(c)
        ref_amps = [state[ref.index_of(b)] for b in c.amplitudes]
        ref_exps = [ref.dense_expectation(state, c.n, ps) for _, ps in c.expects]
        row["reference"] = "qiskit-aer statevector"
        if not r["success"]:
            order = run["resources"]["final_qubit_order"]
            t = state.reshape([2] * c.n).transpose([c.n - 1 - q for q in range(c.n)])
            ranks = [int(np.sum(np.linalg.svd(t.reshape(2 ** k, -1), compute_uv=False) > 1e-12)) for k in range(1, c.n)]
            row["reference_max_schmidt_rank_identity_order"] = max(ranks)
            row["reference_final_order_used_by_engine"] = order
    elif not r["success"]:
        row["reference"] = "none: the engine stopped and an unbounded reference MPS for this circuit is not tractable here"
        row["verdict"] = "ENGINE STOPPED (no result to compare)"
        row["reference_seconds"] = round(time.perf_counter() - t0, 3)
        return row
    else:
        ref_amps, ref_exps, meta = ref.aer_mps(c)
        row["reference"] = "qiskit-aer matrix_product_state"
        state = None
    if r["success"]:
        ea = [cplx(a) for a in r["amplitudes"]]
        ee = [cplx(e) for e in r["expectations"]]
        assert [a["bits"] for a in r["amplitudes"]] == c.amplitudes
        assert [e["pauli"] for e in r["expectations"]] == [t for t, _ in c.expects]
        row["checks"]["amplitude_max_abs_diff"] = max((abs(x - y) for x, y in zip(ea, ref_amps)), default=0.0)
        row["checks"]["expectation_max_abs_diff"] = max((abs(x - y) for x, y in zip(ee, ref_exps)), default=0.0)
        row["checks"]["norm_squared_minus_1"] = abs(r["norm_squared"] - 1.0)
        # Relative phase between the first two nonzero queried amplitudes.
        nz = [(x, y) for x, y in zip(ea, ref_amps) if abs(y) > 1e-6]
        if len(nz) >= 2:
            (a1, b1), (a2, b2) = nz[0], nz[1]
            row["checks"]["relative_phase_diff"] = abs(np.angle((a2 / a1) / (b2 / b1)))
        if state is not None:
            ent = run["resources"]["entropy_bits"]
            if ent is not None:
                re_ = ref.schmidt_entropies(state, c.n, run["resources"]["final_qubit_order"])
                row["checks"]["entropy_max_abs_diff"] = max((abs(a - b) for a, b in zip(ent, re_)), default=0.0)
            if "full_state" in run:
                v = np.array(run["full_state"]).reshape(-1, 2)
                eng = v[:, 0] + 1j * v[:, 1]
                row["checks"]["full_state_max_abs_diff_qiskit"] = float(np.max(np.abs(eng - state)))
                cs = ref.cirq_statevector(c)
                row["checks"]["full_state_max_abs_diff_cirq"] = float(np.max(np.abs(eng - cs)))
                row["checks"]["qiskit_vs_cirq_max_abs_diff"] = float(np.max(np.abs(state - cs)))
        an = ref.analytic(c)
        if an is not None:
            aa, ae = an
            row["checks"]["analytic_amplitude_max_abs_diff"] = max((abs(x - y) for x, y in zip(ea, aa)), default=0.0)
            row["checks"]["analytic_expectation_max_abs_diff"] = max((abs(x - y) for x, y in zip(ee, ae)), default=0.0)
            row["checks"]["reference_vs_analytic_max_abs_diff"] = max(
                [abs(x - y) for x, y in zip(ref_amps, aa)] + [abs(x - y) for x, y in zip(ref_exps, ae)] or [0.0])
        limit = TOL + 2 * run["error"]["truncation_bound"]
        # A complex number known to within e has its phase known to within asin(e/|z|) <= (pi/2) e/|z|: the
        # relative phase of two amplitudes is held to that, not to the absolute limit (tiny amplitudes at n >= 30).
        phase_limit = None
        if "relative_phase_diff" in row["checks"]:
            small = min(abs(nz[0][1]), abs(nz[1][1]))
            phase_limit = math.pi / 2 * 2 * limit / small
            row["checks_phase_limit"] = phase_limit
        bad = [k for k, v in row["checks"].items()
               if k not in ("norm_squared_minus_1",)
               and v > (ENTROPY_TOL if "entropy" in k else phase_limit if k == "relative_phase_diff" else limit)]
        row["verdict"] = "AGREE" if not bad else "DISAGREE: " + ", ".join(bad)
    else:
        row["verdict"] = "ENGINE STOPPED (no result to compare)"
    row["reference_seconds"] = round(time.perf_counter() - t0, 3)
    return row


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", default=str(ROOT / "mobile/android/app/build/frontier-dump/results.json"))
    ap.add_argument("--out", default=str(ROOT / "evidence/frontier-v0.8.0/crosscheck"))
    a = ap.parse_args()
    raw = Path(a.results).read_bytes()
    data = json.loads(raw)
    rows = []
    for f in sorted(CORPUS.glob("*.sb")):
        rows.append(check(f.stem, f.read_text(encoding="utf-8"), data["runs"][f.name]))
        print(f"{rows[-1]['case']:34} {rows[-1]['verdict']}", flush=True)
    trunc_rows = []
    for key, run in sorted(data.get("truncated_runs", {}).items()):
        fname, chi = key.split("@")
        c = ref.parse((CORPUS / fname).read_text(encoding="utf-8"))
        state = ref.qiskit_statevector(c)
        r, e = run["result"], run["error"]
        if not r["success"]:
            trunc_rows.append({"case": key, "outcome": r["outcome"], "reason": r["reason"], "bound_holds": True,
                               "amplitude_error_over_bound": None, "note": "engine stopped; nothing to compare"})
            print(f"{key:40} {r['outcome']} {r['reason']}", flush=True)
            continue
        bound = e["truncation_bound"]
        amp_err = max(abs(cplx(x) - state[ref.index_of(x["bits"])]) for x in r["amplitudes"])
        exp_err = max(abs(cplx(x) - ref.dense_expectation(state, c.n, ps)) for x, (_, ps) in zip(r["expectations"], c.expects))
        row = {"case": key, "outcome": r["outcome"], "max_bond": run["resources"]["max_bond"],
               "truncation_bound": bound, "truncated_weight": e["truncated_weight"],
               "amplitude_max_abs_error": amp_err, "expectation_max_abs_error": exp_err,
               "amplitude_error_over_bound": amp_err / bound if bound > 0 else None,
               "bound_holds": amp_err <= bound + TOL and exp_err <= 2 * bound + TOL}
        trunc_rows.append(row)
        print(f"{key:40} bound={bound:.2e} amp_err={amp_err:.2e} exp_err={exp_err:.2e} holds={row['bound_holds']}", flush=True)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    summary = {
        "tool": "tools/frontier_crosscheck.py",
        "tolerance_abs": TOL, "entropy_tolerance_abs": ENTROPY_TOL,
        "acceptance": "|engine - reference| <= 1e-10 + 2 * engine truncation_bound for every amplitude and Pauli expectation",
        "engine_results_sha256": hashlib.sha256(raw).hexdigest(),
        "engine_budget": data["budget"],
        "corpus_manifest_sha256": hashlib.sha256((CORPUS / "MANIFEST.json").read_bytes()).hexdigest(),
        "environment": {"python": platform.python_version(), "numpy": version("numpy"), "qiskit": version("qiskit"),
                        "qiskit_aer": version("qiskit-aer"), "cirq_core": version("cirq-core"), "machine": platform.machine()},
        "counts": {
            "cases": len(rows),
            "agree": sum(r["verdict"] == "AGREE" for r in rows),
            "disagree": sum(r["verdict"].startswith("DISAGREE") for r in rows),
            "engine_stopped": sum(r["verdict"].startswith("ENGINE STOPPED") for r in rows),
            "full_state_compared": sum("full_state_max_abs_diff_qiskit" in r["checks"] for r in rows),
            "analytic_compared": sum("analytic_amplitude_max_abs_diff" in r["checks"] for r in rows),
        },
        "worst": {k: max((r["checks"].get(k, 0.0) for r in rows), default=0.0) for k in (
            "amplitude_max_abs_diff", "expectation_max_abs_diff", "full_state_max_abs_diff_qiskit",
            "full_state_max_abs_diff_cirq", "entropy_max_abs_diff", "analytic_amplitude_max_abs_diff",
            "analytic_expectation_max_abs_diff", "relative_phase_diff", "norm_squared_minus_1")},
        "rows": rows,
        "truncation_bound_test": {"cases": len(trunc_rows), "violations": sum(not t["bound_holds"] for t in trunc_rows),
                                  "max_error_over_bound": max((t["amplitude_error_over_bound"] or 0.0) for t in trunc_rows) if trunc_rows else None,
                                  "rows": trunc_rows},
    }
    (out / "crosscheck.json").write_text(json.dumps(summary, indent=1, default=float) + "\n", encoding="utf-8")
    print(json.dumps(summary["counts"]), json.dumps(summary["worst"]))
    print(json.dumps({k: v for k, v in summary["truncation_bound_test"].items() if k != "rows"}))
    return 0 if summary["counts"]["disagree"] == 0 and summary["truncation_bound_test"]["violations"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
