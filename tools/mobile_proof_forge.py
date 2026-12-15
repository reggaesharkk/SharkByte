"""Build resealed, forged SharkByte Studio Mobile proof bundles for hostile verifier testing.

A receipt seal is an unkeyed SHA-256 of canonical JSON, so anyone can edit a receipt and reseal it.
This tool does exactly that, the way the app seals (sorted keys, compact separators, Java/Android
number and string formatting), to show which edits a verifier fails to catch.

    python tools/mobile_proof_forge.py --write-evidence   # regenerate evidence/.../hostile/
"""
import argparse
import copy
import decimal
import hashlib
import json
import math
import os
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "evidence" / "mobile-scale-20261215"
ORIGINAL = EVIDENCE / "original" / "bundle"
RECEIPT_DIR = "receipts/scale-285bdb45"


# ----------------------------------------------------------------- Android/Java canonical JSON
def java_double(x):
    """Format a float like java.lang.Double.toString (shortest round-trip digits)."""
    if math.isnan(x) or math.isinf(x):
        raise ValueError("non-finite number")
    if x == 0.0:
        return "-0.0" if math.copysign(1.0, x) < 0 else "0.0"
    sign = "-" if x < 0 else ""
    d = decimal.Decimal(repr(abs(x)))
    digits = "".join(str(t) for t in d.as_tuple().digits).rstrip("0") or "0"
    exp10 = d.adjusted()  # position of the leading digit
    if 1e-3 <= abs(x) < 1e7:
        if exp10 >= 0:
            int_part = digits[:exp10 + 1].ljust(exp10 + 1, "0")
            frac = digits[exp10 + 1:] or "0"
        else:
            int_part = "0"
            frac = "0" * (-exp10 - 1) + digits
        return "%s%s.%s" % (sign, int_part, frac)
    mant = digits[0] + "." + (digits[1:] or "0")
    return "%s%sE%d" % (sign, mant, exp10)


def java_quote(s):
    out = ['"']
    for ch in s:
        o = ord(ch)
        if ch == '"':
            out.append('\\"')
        elif ch == "\\":
            out.append("\\\\")
        elif ch == "/":
            out.append("\\/")
        elif ch == "\t":
            out.append("\\t")
        elif ch == "\b":
            out.append("\\b")
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\r":
            out.append("\\r")
        elif ch == "\f":
            out.append("\\f")
        elif o <= 0x1F or o in (0x2028, 0x2029):
            out.append("\\u%04x" % o)
        else:
            out.append(ch)
    out.append('"')
    return "".join(out)


def canonical(value):
    if value is None:
        return "null"
    if value is True:
        return "true"
    if value is False:
        return "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return java_double(value)
    if isinstance(value, str):
        return java_quote(value)
    if isinstance(value, list):
        return "[" + ",".join(canonical(v) for v in value) + "]"
    if isinstance(value, dict):
        return "{" + ",".join(java_quote(k) + ":" + canonical(value[k]) for k in sorted(value)) + "}"
    raise TypeError(type(value).__name__)


def seal(receipt):
    """Return (receipt with record_sha256, canonical text) exactly as the app would seal it."""
    body = {k: v for k, v in receipt.items() if k != "record_sha256"}
    text = canonical(body)
    sealed = dict(body)
    sealed["record_sha256"] = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return sealed, text


# ----------------------------------------------------------------- bundles
def load_original():
    base = ORIGINAL / RECEIPT_DIR
    receipt = json.loads((base / "receipt.json").read_text(encoding="utf-8"))
    source = (base / "source.sb").read_text(encoding="utf-8")
    return receipt, source


def write_bundle(dst, receipt_text, canonical_text, record_sha256, source_text=None, include_tools=True):
    """Write a complete bundle (fresh MANIFEST.sha256 and bundle.json) around a receipt."""
    dst = Path(dst)
    if dst.exists():
        shutil.rmtree(dst)
    rdir = dst / RECEIPT_DIR
    rdir.mkdir(parents=True)
    _, original_source = load_original()
    files = {
        RECEIPT_DIR + "/receipt.json": receipt_text.encode("utf-8"),
        RECEIPT_DIR + "/receipt.canonical.json": canonical_text.encode("utf-8"),
        RECEIPT_DIR + "/source.sb": (original_source if source_text is None else source_text).encode("utf-8"),
        "README.txt": (ORIGINAL / "README.txt").read_bytes(),
    }
    bundle = json.loads((ORIGINAL / "bundle.json").read_text(encoding="utf-8"))
    bundle["receipts"][0]["record_sha256"] = record_sha256
    files["bundle.json"] = json.dumps(bundle, indent=2).encode("utf-8")
    if include_tools:
        files["verify.py"] = (ORIGINAL / "verify.py").read_bytes()
        files["report.html"] = (ORIGINAL / "report.html").read_bytes()
    for name, data in files.items():
        p = dst / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    manifest = "".join("%s  %s\n" % (hashlib.sha256(files[n]).hexdigest(), n) for n in sorted(files))
    (dst / "MANIFEST.sha256").write_text(manifest, encoding="utf-8", newline="\n")
    return dst


def report_data(bundle_dir):
    """The JSON a bundle's report.html embeds, built from the bundle's files the way ProofBundle.kt does."""
    root = Path(bundle_dir)
    index = json.loads((root / "bundle.json").read_text(encoding="utf-8"))
    entries = []
    for e in index["receipts"]:
        d = root / e["dir"]
        src = d / "source.sb"
        entries.append({
            "id": e["id"], "title": e.get("title", e["id"]), "workspace": e.get("workspace", ""),
            "timestamp": e.get("timestamp_utc", ""),
            "receipt": (d / "receipt.json").read_text(encoding="utf-8"),
            "canonical": (d / "receipt.canonical.json").read_text(encoding="utf-8"),
            "source": src.read_text(encoding="utf-8") if src.is_file() else None,
            "attestation": (d / "attestation.json").read_text(encoding="utf-8")
            if (d / "attestation.json").is_file() else None,
        })
    return {"env": index.get("env", {}), "receipts": entries}


def render_report(bundle_dir, template_path, out_path):
    """Write report.html for a bundle folder from a report template (the current one by default)."""
    data = json.dumps(report_data(bundle_dir), separators=(",", ":")).replace("<", "\\u003c")
    html = Path(template_path).read_text(encoding="utf-8").replace("__SHARKBYTE_BUNDLE_DATA__", data)
    Path(out_path).write_text(html, encoding="utf-8", newline="\n")
    return out_path


def resealed(mutate):
    receipt, _ = load_original()
    forged = copy.deepcopy(receipt)
    mutate(forged)
    sealed, text = seal(forged)
    return sealed, json.dumps(sealed, indent=2), text


def _set(path, value):
    def m(r):
        node = r
        for k in path[:-1]:
            node = node[k]
        node[path[-1]] = value
    return m


def _swap_membership(r):
    a, b = r["result"]["components"][0]["qubits"], r["result"]["components"][1]["qubits"]
    a[0], b[0] = b[0], a[0]
    a.sort()
    b.sort()


def _counts(r):
    r["result"]["gates"] = 56
    r["result"]["qubits"] = 30


def _drop(path):
    def m(r):
        node = r
        for k in path[:-1]:
            node = node[k]
        del node[path[-1]]
    return m


# The six forgeries reported by the owner's hostile verification, then further hostile cases found
# while hardening. Each is resealed: its record_sha256 and MANIFEST.sha256 are internally valid.
CASES = [
    ("01-enumerated-zero", "enumerated_amplitudes set to 0", _set(["result", "enumerated_amplitudes"], 0)),
    ("02-timing-inconsistent", "enumerate_millis 1.0 while throughput still claims 1.256e9/s",
     _set(["result", "enumerate_millis"], 1.0)),
    ("03-max-uniform-error-one", "max_uniform_probability_error set to 1.0",
     _set(["result", "max_uniform_probability_error"], 1.0)),
    ("04-component-membership", "qubits 0 and 2 swapped between components; supports unchanged", _swap_membership),
    ("05-fabricated-factored-sha", "factored_state_sha256 replaced by an unrelated digest",
     _set(["result", "factored_state_sha256"], hashlib.sha256(b"fabricated").hexdigest())),
    ("06-gate-qubit-counts", "gates 66 -> 56 and qubits 40 -> 30", _counts),
    ("07-missing-field", "result.enumerate_millis removed", _drop(["result", "enumerate_millis"])),
    ("08-repo-family-claim", "mode claims the repository family for a 2^34 mobile-only run",
     _set(["mode"], "support_scaling")),
    ("09-unknown-field", "adds an unverified attestation claim",
     _set(["attested_by"], "motorola-secure-element")),
    ("10-hardware-claim", "real_quantum_hardware_used set to true", _set(["real_quantum_hardware_used"], True)),
    ("11-small-support-claim", "final_active_states 1024: lures a verifier into a 2^34 brute-force run",
     _set(["result", "final_active_states"], 1024)),
]


def build_case(name, dst):
    for case, _, mutate in CASES:
        if case == name:
            sealed, text, canon = resealed(mutate)
            return write_bundle(dst, text, canon, sealed["record_sha256"])
    if name == "12-duplicate-key":
        receipt, _ = load_original()
        sealed, canon = seal(receipt)
        # Two "status" keys: first-wins parsers read FAIL, last-wins parsers (Python, JS) read PASS.
        canon = canon.replace('"result":{', '"result":{"status":"FAIL",', 1)
        record = hashlib.sha256(canon.encode("utf-8")).hexdigest()
        text = canon[:-1] + ',"record_sha256":"%s"}' % record
        return write_bundle(dst, text, canon, record)
    if name == "13-nonfinite":
        receipt, _ = load_original()
        sealed, canon = seal(receipt)
        old = '"max_uniform_probability_error":' + java_double(receipt["result"]["max_uniform_probability_error"])
        canon = canon.replace(old, '"max_uniform_probability_error":NaN', 1)
        record = hashlib.sha256(canon.encode("utf-8")).hexdigest()
        text = canon[:-1] + ',"record_sha256":"%s"}' % record
        return write_bundle(dst, text, canon, record)
    raise KeyError(name)


ALL_CASES = [c[0] for c in CASES] + ["12-duplicate-key", "13-nonfinite"]
DESCRIPTIONS = dict((c[0], c[1]) for c in CASES)
DESCRIPTIONS["12-duplicate-key"] = 'duplicate "status" keys in result (FAIL then PASS)'
DESCRIPTIONS["13-nonfinite"] = "max_uniform_probability_error written as NaN"


def write_evidence():
    """Store each forged receipt (receipt.json + canonical bytes) under evidence/.../hostile/."""
    out = EVIDENCE / "hostile"
    tmp = out / "_tmp"
    for name in ALL_CASES:
        build_case(name, tmp)
        case_dir = out / name
        case_dir.mkdir(parents=True, exist_ok=True)
        for f in ("receipt.json", "receipt.canonical.json"):
            shutil.copyfile(tmp / RECEIPT_DIR / f, case_dir / f)
        shutil.rmtree(tmp)


# ---------------------------------------------------------------- 0.6.0-alpha (scale.v2) forgeries
V060 = EVIDENCE / "v0.6.0"
V060_BASE = "sharkbyte-proof-scale-ecc8c2b5"     # owner's 2^34 run with a cross_check entry


def reseal_bundle(bundle, rid, mutate):
    """Edit one receipt of a bundle folder, reseal it as the app would, refresh bundle.json and the manifest."""
    bundle = Path(bundle)
    rdir = bundle / "receipts" / rid
    receipt = json.loads((rdir / "receipt.json").read_text(encoding="utf-8"))
    mutate(receipt)
    sealed, text = seal(receipt)
    (rdir / "receipt.json").write_text(json.dumps(sealed, indent=2), encoding="utf-8", newline="\n")
    (rdir / "receipt.canonical.json").write_text(text, encoding="utf-8", newline="\n")
    index = json.loads((bundle / "bundle.json").read_text(encoding="utf-8"))
    for e in index["receipts"]:
        if e["id"] == rid:
            e["record_sha256"] = sealed["record_sha256"]
    (bundle / "bundle.json").write_text(json.dumps(index, indent=2), encoding="utf-8", newline="\n")
    names = sorted(str(p.relative_to(bundle)).replace(os.sep, "/") for p in bundle.rglob("*")
                   if p.is_file() and p.name != "MANIFEST.sha256")
    (bundle / "MANIFEST.sha256").write_text(
        "".join("%s  %s\n" % (hashlib.sha256((bundle / n).read_bytes()).hexdigest(), n) for n in names),
        encoding="utf-8", newline="\n")
    return bundle


def _ec(key, f):
    def m(r):
        r["result"]["enumeration_check"][key] = f(r["result"]["enumeration_check"][key])
    return m


def _fake_partition(r):
    p = r["result"]["partition"]
    p["inner_size"], p["outer_count"] = p["inner_size"] * 2, p["outer_count"] // 2


def _fast_run(r):
    # 20x faster than measured, internally consistent; the fingerprint is already the analytic value.
    res = r["result"]
    res["enumerate_millis"] = 1000.0
    res["total_millis"] = 1002.0
    res["states_per_second"] = res["final_active_states"] / 1.0


V060_CASES = [
    ("14-analytic-altered", "enumeration_check.analytic_re shifted by 0.01 (the device sum is untouched)",
     _ec("analytic_re", lambda v: v + 0.01)),
    ("15-tolerance-negative", "enumeration_check.tolerance set to -1", _ec("tolerance", lambda v: -1.0)),
    ("16-partition-product-preserved", "partition inner_size doubled and outer_count halved (same product)",
     _fake_partition),
    ("17-timestamp-invalid", "timestamp_utc set to 2026-02-30T09:37:21Z (no such day)",
     _set(["timestamp_utc"], "2026-02-30T09:37:21Z")),
    ("18-cross-check-method", "cross_check.method set to an unknown identifier",
     lambda r: r["result"]["cross_check"].__setitem__("method", "trusted_by_device")),
    ("19-probability-error-zero", "max_uniform_probability_error set to 0.0",
     _set(["result", "max_uniform_probability_error"], 0.0)),
    ("20-fabricated-fast-run", "timings rewritten as a 1 s run (1.7e10 amplitudes/s); no enumeration needed",
     _fast_run),
]
ALL_V060_CASES = [c[0] for c in V060_CASES]
for _c in V060_CASES:
    DESCRIPTIONS[_c[0]] = _c[1]


def build_v060_case(name, dst):
    dst = Path(dst)
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(V060 / V060_BASE, dst)
    rid = "scale-" + V060_BASE.rsplit("-", 1)[1]
    for case, _, mutate in V060_CASES:
        if case == name:
            return reseal_bundle(dst, rid, mutate)
    raise KeyError(name)


def write_v060_evidence():
    out = EVIDENCE / "hostile-v0.6.0"
    tmp = out / "_tmp"
    rid = "scale-" + V060_BASE.rsplit("-", 1)[1]
    for name in ALL_V060_CASES:
        build_v060_case(name, tmp)
        case_dir = out / name
        case_dir.mkdir(parents=True, exist_ok=True)
        for f in ("receipt.json", "receipt.canonical.json"):
            shutil.copyfile(tmp / "receipts" / rid / f, case_dir / f)
        shutil.rmtree(tmp)


def main():
    ap = argparse.ArgumentParser(description="Build resealed forged SharkByte mobile proof bundles.")
    ap.add_argument("--case", choices=ALL_CASES + ALL_V060_CASES)
    ap.add_argument("--out", help="directory for --case")
    ap.add_argument("--write-evidence", action="store_true")
    ap.add_argument("--check-canonical", action="store_true",
                    help="confirm this emulation reproduces the original receipt's canonical bytes")
    args = ap.parse_args()
    if args.check_canonical:
        receipt, _ = load_original()
        _, text = seal(receipt)
        original = (ORIGINAL / RECEIPT_DIR / "receipt.canonical.json").read_text(encoding="utf-8")
        print("canonical emulation matches original:", text == original)
        return 0 if text == original else 1
    if args.write_evidence:
        write_evidence()
        write_v060_evidence()
        return 0
    if args.case and args.out:
        print(build_v060_case(args.case, args.out) if args.case in ALL_V060_CASES else build_case(args.case, args.out))
        return 0
    ap.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
