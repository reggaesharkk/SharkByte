"""Hostile cases for sharkbyte.frontier_mps.v1 receipts (connected circuits, MPS engine).

Each case copies one receipt out of the sample bundle (tests/fixtures/frontier-mps-v1/bundle), edits the
receipt and/or its source, and reseals it exactly as the app would (an unkeyed SHA-256 anyone can recompute).
The verifiers must then reject it with the named check, or the case is recorded as not detectable.

    python tools/frontier_mps_forge.py --write-evidence   # evidence/frontier-v0.8.0/hostile/
"""
import argparse
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import mobile_proof_forge as forge  # noqa: E402  (canonical JSON and resealing, shared with the Scale Lab cases)

SAMPLES = ROOT / "tests" / "fixtures" / "frontier-mps-v1" / "bundle"
VERIFIER = ROOT / "mobile" / "android" / "app" / "src" / "main" / "assets" / "proof" / "verify.py"
REPORT = ROOT / "mobile" / "android" / "app" / "src" / "main" / "assets" / "proof" / "report.html"
NODE_RUNNER = ROOT / "tools" / "mobile_report_verify.js"
EVIDENCE = ROOT / "evidence" / "frontier-v0.8.0" / "hostile"


def receipt_id(title_prefix):
    index = json.loads((SAMPLES / "bundle.json").read_text(encoding="utf-8"))
    hits = [e["id"] for e in index["receipts"] if e["title"].split(" · ")[0] == title_prefix]
    if len(hits) != 1:
        raise SystemExit("sample %r not found exactly once" % title_prefix)
    return hits[0]


def single(dst, title_prefix, include_tools=True):
    """A bundle holding just one sample receipt (fresh bundle.json and manifest). Evidence copies leave out
    verify.py and report.html: they are run from the shipped assets, and the copies would only add weight."""
    rid = receipt_id(title_prefix)
    dst = Path(dst)
    if dst.exists():
        shutil.rmtree(dst)
    dst.mkdir(parents=True)
    for name in ("README.txt",) + (("verify.py", "report.html") if include_tools else ()):
        shutil.copyfile(SAMPLES / name, dst / name)
    shutil.copytree(SAMPLES / "receipts" / rid, dst / "receipts" / rid)
    index = json.loads((SAMPLES / "bundle.json").read_text(encoding="utf-8"))
    index["receipts"] = [e for e in index["receipts"] if e["id"] == rid]
    (dst / "bundle.json").write_text(json.dumps(index, indent=2), encoding="utf-8", newline="\n")
    _refresh_manifest(dst)
    return dst, rid


def edit_source(bundle, rid, edit):
    """Change source.sb and rebind source_sha256 to it (the receipt is resealed by the caller)."""
    p = Path(bundle) / "receipts" / rid / "source.sb"
    text = edit(p.read_text(encoding="utf-8"))
    p.write_text(text, encoding="utf-8", newline="\n")
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# ----------------------------------------------------------------- mutations
def _first_amp(r, f):
    a = r["result"]["amplitudes"][0]
    a["re"], a["im"] = f(a["re"], a["im"])


def _drop_gate(text):
    lines = text.split("\n")
    i = next(k for k, ln in enumerate(lines) if ln.strip().startswith(("cz ", "cx ", "rzz ", "cp ")))
    return "\n".join(lines[:i] + lines[i + 1:])


def _hide_truncation(r):
    e = r["error"]
    e["truncated_weight"], e["truncation_events"] = 0.0, 0
    e["truncation_bound"] = math.sqrt(e["floor_weight"]) if e["floor_events"] else 0.0
    e["norm_identity_residual"] = abs(r["result"]["norm_squared"] - (1.0 - e["floor_weight"]))
    r["result"]["outcome"], r["result"]["outcome_label"] = "NUMERICAL", "numerical (floating point, no truncation)"
    r["execution"]["budget"]["policy"] = "NO_TRUNCATION"
    r["resources"]["max_rank_before_truncation"] = r["resources"]["max_bond"]


def _claim_success(r):
    """A budget stop rewritten as a NUMERICAL success with invented answers, kept internally consistent."""
    n = r["circuit"]["qubits"]
    res = r["result"]
    res.update(outcome="NUMERICAL", success=True, outcome_label="numerical (floating point, no truncation)",
               reason=None, gates_applied=r["circuit"]["gates"], norm_squared=1.0)
    res["amplitudes"] = [{"bits": "0" * n, "re": 0.0001, "im": 0.0}]
    res["expectations"] = []
    r["error"]["norm_identity_residual"] = abs(1.0 - (1.0 - r["error"]["floor_weight"]))
    rs = r["resources"]
    rs["max_bond"] = rs["max_rank_before_truncation"] = 128
    rs["final_bonds"] = [min(128, 2 ** min(k + 1, n - k - 1)) for k in range(n - 1)]
    rs["entropy_bits"] = None
    rs["stored_complex_numbers"] = sum(2 * (1 if k == 0 else rs["final_bonds"][k - 1]) *
                                       (1 if k == n - 1 else rs["final_bonds"][k]) for k in range(n))


def _swap_stop_reason(r):
    r["result"]["reason"] = "memory" if r["result"]["reason"] == "work" else "work"



# name: (sample, mutation of the receipt, optional source edit, expected failing check or None when undetectable,
#        what the case shows)
CASES = {
    "f01-amplitude-altered": ("brick10_d6", lambda r: _first_amp(r, lambda a, b: (a + 1e-3, b)), None,
                              "independent replay", "one amplitude moved by 1e-3"),
    "f02-phase-flipped": ("brick10_d6", lambda r: _first_amp(r, lambda a, b: (-a, -b)), None,
                          "independent replay", "one amplitude's phase rotated by pi (sign flip)"),
    "f03-relative-phase-conjugated": ("brick16_d8", lambda r: _first_amp(r, lambda a, b: (a, -b)), None,
                                      "independent replay", "one amplitude conjugated (relative phase), MPS replay"),
    "f04-expectation-altered": ("brick16_d8",
                                lambda r: r["result"]["expectations"][0].update(re=r["result"]["expectations"][0]["re"] + 1e-4),
                                None, "independent replay", "a Pauli expectation moved by 1e-4"),
    "f05-ghz-amplitude-altered": ("ghz100", lambda r: _first_amp(r, lambda a, b: (a * 0.99, b)), None,
                                  "exact algebraic reference", "100-qubit GHZ amplitude off its closed form by 1%"),
    "f06-omitted-gate-summary-kept": ("brick10_d6", None, _drop_gate, "circuit summary",
                                      "a two-qubit gate removed from source.sb, receipt summary left as it was"),
    "f07-omitted-gate-summary-recomputed": ("brick10_d6", None, _drop_gate, "independent replay",
                                            "a gate removed and every count recomputed: the answers no longer fit"),
    "f08-fabricated-two-site-updates": ("brick10_d6", lambda r: r["resources"].update(two_site_updates=r["resources"]["two_site_updates"] + 1),
                                        None, "contraction record", "one extra two-site update claimed"),
    "f09-fabricated-bond": ("brick10_d6", lambda r: r["resources"]["final_bonds"].__setitem__(0, 4), None,
                            "contraction record", "first bond set beyond its Schmidt-rank ceiling 2"),
    "f10-contraction-claims-exact": ("brick10_d6", lambda r: r["execution"]["contraction"].update(method="exact symbolic contraction"),
                                     None, "contraction strategy", "contraction strategy rewritten to claim exactness"),
    "f11-budget-below-usage": ("brick16_d8", lambda r: r["execution"]["budget"].update(max_bond=4), None,
                               "contraction record", "declared bond budget lowered below the bond actually used"),
    "f12-truncation-hidden": ("brick20_d12_uncertified", _hide_truncation, None, "error accounting",
                              "a truncated run relabelled NUMERICAL with its truncation erased"),
    "f13-bound-understated": ("brick20_d12_bounded",
                              lambda r: r["error"].update(truncation_bound=r["error"]["truncation_bound"] / 1000), None,
                              "error accounting", "truncation bound divided by 1000"),
    "f14-norm-forged": ("brick20_d12_bounded", lambda r: (r["result"].update(norm_squared=1.0),
                                                          r["error"].update(norm_identity_residual=abs(1.0 - (1.0 - r["error"]["floor_weight"] - r["error"]["truncated_weight"])))),
                        None, "error accounting", "||psi||^2 forged to 1 on a truncated state"),
    "f15-false-precision-tolerance": ("brick20_d12_tolerance_exceeded",
                                      lambda r: r["result"].update(outcome="TRUNCATION_BOUNDED_APPROXIMATION", success=True,
                                                                   outcome_label="approximation within declared truncation bound",
                                                                   reason=None),
                                      None, "receipt rejected", "a tolerance stop relabelled as a success within tolerance"),
    "f16-entropy-inflated": ("brick16_d8", lambda r: r["resources"]["entropy_bits"].__setitem__(0, 1.5), None,
                             "contraction record", "entanglement entropy above log2 of its bond"),
    "f17-stopped-run-with-results": ("adversarial30_bond",
                                     lambda r: r["result"].update(amplitudes=[{"bits": "0" * 30, "re": 0.1, "im": 0.0}]),
                                     None, "error accounting", "a budget stop that still reports an amplitude"),
    "f18-unresealed-edit": ("brick10_d6", None, None, "seal", "an edit without resealing"),
    # Not detectable by these verifiers: recorded, not claimed as fixed.
    "u01-stop-reason-swapped": ("brick30_work", _swap_stop_reason, None, None,
                                "a work stop relabelled as a memory stop: stop reasons are self-reported and not replayed"),
    "u02-budget-stop-rewritten-as-success": ("adversarial30_bond", _claim_success, None, None,
                                             "a 30-qubit bond stop rewritten as a NUMERICAL success with an invented "
                                             "amplitude: it needs bond 256, beyond the verifier's replay, so the state "
                                             "verdict is PARTIAL and nothing contradicts it"),
    "u03-bound-understated-but-consistent": ("brick20_d12_bounded",
                                             lambda r: r["error"].update(truncation_bound=math.sqrt(r["error"]["floor_weight"] + r["error"]["truncated_weight"])),
                                             None, None,
                                             "bound lowered to sqrt(total discarded weight), still a valid lower limit for "
                                             "the sum of square roots; the per-event weights are not in the receipt"),
}


def build_case(name, dst, include_tools=True):
    sample, mutate, src_edit, _, _ = CASES[name]
    bundle, rid = single(dst, sample, include_tools)
    if name == "f18-unresealed-edit":
        p = bundle / "receipts" / rid / "receipt.json"
        r = json.loads(p.read_text(encoding="utf-8"))
        r["result"]["amplitudes"][0]["re"] += 0.5
        p.write_text(json.dumps(r, indent=2), encoding="utf-8", newline="\n")
        _refresh_manifest(bundle)
        return bundle
    new_src = edit_source(bundle, rid, src_edit) if src_edit else None

    def m(r):
        if new_src:
            r["source_sha256"] = new_src
            if name == "f07-omitted-gate-summary-recomputed":
                r["circuit"] = summary(bundle / "receipts" / rid / "source.sb")
                r["result"]["gates_applied"] = r["circuit"]["gates"]
        if mutate:
            mutate(r)
    forge.reseal_bundle(bundle, rid, m)
    if name in ("f07-omitted-gate-summary-recomputed", "u02-budget-stop-rewritten-as-success"):
        _recompute_routing(bundle, rid)
    if name == "u02-budget-stop-rewritten-as-success":
        _answer_every_query(bundle, rid)
    return bundle


def _answer_every_query(bundle, rid):
    """Invent an answer for every query in the source, in order, so the receipt's shape is flawless."""
    v = _verifier_module()
    c = v.fmps_parse((Path(bundle) / "receipts" / rid / "source.sb").read_text(encoding="utf-8"))

    def m(r):
        r["result"]["amplitudes"] = [{"bits": q[1], "re": 0.0001, "im": 0.0} for q in c["queries"] if q[0] == "amp"]
        r["result"]["expectations"] = [{"pauli": q[1], "re": 0.0, "im": 0.0} for q in c["queries"] if q[0] == "exp"]
    forge.reseal_bundle(bundle, rid, m)


def _refresh_manifest(bundle):
    names = sorted(str(p.relative_to(bundle)).replace(os.sep, "/") for p in Path(bundle).rglob("*")
                   if p.is_file() and p.name != "MANIFEST.sha256")
    (Path(bundle) / "MANIFEST.sha256").write_text(
        "".join("%s  %s\n" % (hashlib.sha256((Path(bundle) / n).read_bytes()).hexdigest(), n) for n in names),
        encoding="utf-8", newline="\n")


def _verifier_module():
    import importlib.util
    spec = importlib.util.spec_from_file_location("sb_verify", str(VERIFIER))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def summary(source_path):
    v = _verifier_module()
    return v.fmps_stats(v.fmps_parse(Path(source_path).read_text(encoding="utf-8")))


def _recompute_routing(bundle, rid):
    """Make the contraction record match the edited circuit too, so only the answers can give it away."""
    v = _verifier_module()
    c = v.fmps_parse((Path(bundle) / "receipts" / rid / "source.sb").read_text(encoding="utf-8"))
    swaps, updates, order = v.fmps_routing(c)
    forge.reseal_bundle(bundle, rid, lambda r: r["resources"].update(swaps=swaps, two_site_updates=updates,
                                                                     final_qubit_order=order))


# ----------------------------------------------------------------- running the verifiers
def run_python(bundle, opt=()):
    p = subprocess.run([sys.executable, "-I", *opt, str(VERIFIER), "--bundle", str(bundle), "--json"],
                       capture_output=True, text=True, encoding="utf-8", timeout=900)
    return p.returncode, json.loads(p.stdout)


def run_node(bundle):
    node = shutil.which("node")
    if not node:
        return None, None
    page = Path(tempfile.mkdtemp()) / "report.html"
    forge.render_report(str(bundle), str(REPORT), str(page))
    p = subprocess.run([node, str(NODE_RUNNER), str(page)], capture_output=True, text=True, encoding="utf-8", timeout=600)
    shutil.rmtree(page.parent, ignore_errors=True)
    return p.returncode, json.loads(p.stdout)


def failing(summary_json):
    return sorted(set(c["name"].lower() for c in summary_json["checks"] if c["status"] == "FAIL"))


def write_evidence():
    out = {"generated_by": "tools/frontier_mps_forge.py --write-evidence", "samples": "tests/fixtures/frontier-mps-v1/bundle",
           "cases": {}}
    if EVIDENCE.exists():
        shutil.rmtree(EVIDENCE)
    EVIDENCE.mkdir(parents=True)
    for name, (sample, _, _, expect, what) in CASES.items():
        b = build_case(name, EVIDENCE / name, include_tools=False)
        row = {"sample": sample, "what": what, "expected_failing_check": expect, "python": {}}
        for opt in ((), ("-O",), ("-OO",)):
            code, s = run_python(b, opt)
            row["python"][" ".join(opt) or "normal"] = {"exit": code, "failing_checks": failing(s),
                                                        "state_correctness": s["verdicts"]["state_correctness"]}
        code, s = run_node(b)
        if s is not None:
            row["browser"] = {"exit": code, "failing_checks": failing(s), "state_correctness": s["verdicts"]["state_correctness"]}
        row["detected_by_python"] = all(v["exit"] != 0 for v in row["python"].values())
        row["detected_by_browser"] = None if s is None else code != 0
        out["cases"][name] = row
        print(name, "python:", row["detected_by_python"], "browser:", row["detected_by_browser"],
              row["python"]["normal"]["failing_checks"], row["python"]["normal"]["state_correctness"])
    (EVIDENCE / "results.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8", newline="\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--case", choices=sorted(CASES))
    ap.add_argument("--out")
    ap.add_argument("--write-evidence", action="store_true")
    a = ap.parse_args()
    if a.write_evidence:
        write_evidence()
    elif a.case and a.out:
        print(build_case(a.case, a.out))
    else:
        ap.error("give --write-evidence, or --case with --out")


if __name__ == "__main__":
    main()
