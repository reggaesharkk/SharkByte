"""Hostile regression tests for the SharkByte Studio Mobile proof-bundle verifier.

The preserved 2^34 receipt from the owner's phone must keep passing, and every resealed forgery
recorded under evidence/mobile-scale-20261215/hostile/ must be rejected for the right reason, under
normal Python, -O and -OO.  The 0.5.0-alpha verifier that shipped in the bundle is kept to show what
it wrongly accepted; it is never used to judge a receipt.
"""
import cmath
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
VERIFIER = ROOT / "mobile/android/app/src/main/assets/proof/verify.py"
EVIDENCE = ROOT / "evidence/mobile-scale-20261215"
ORIGINAL = EVIDENCE / "original/bundle"
OLD_VERIFIER = ORIGINAL / "verify.py"
FORGE = ROOT / "tools/mobile_proof_forge.py"
REPORT = ROOT / "mobile/android/app/src/main/assets/proof/report.html"
NODE_RUNNER = ROOT / "tools/mobile_report_verify.js"
NODE = shutil.which("node")
RECORD = "285bdb45abc24353ba0ab150ae53e180d9194114b27a279a2138964778a699fd"
V060 = EVIDENCE / "v0.6.0"
V060_BUNDLES = sorted(V060.glob("sharkbyte-proof-scale-*"))
EXPECTED_V060 = {
    "14-analytic-altered": ("state", "enumeration fingerprint"),
    "15-tolerance-negative": ("state", "enumeration fingerprint"),
    "16-partition-product-preserved": ("state", "enumeration coverage"),
    "17-timestamp-invalid": ("performance", "timing consistency"),
    "18-cross-check-method": ("state", "receipt rejected"),
}
# Not detectable without authenticated execution: kept as documented limits, not claimed as fixed.
UNDETECTABLE_V060 = ("19-probability-error-zero", "20-fabricated-fast-run")
V2 = ROOT / "tests/fixtures/mobile-scale-v2/bundle"
V2_SMALL = "scale-65c37733"      # 2^20, brute-forceable
V2_LARGE = "scale-b2d409ba"      # 2^32


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


forge = load("mobile_proof_forge", FORGE)
verify = load("sharkbyte_mobile_verify", VERIFIER)

# case -> (category, check name) of the failure that must be reported
EXPECTED = {
    "01-enumerated-zero": ("state", "populated amplitudes"),
    "02-timing-inconsistent": ("performance", "timing consistency"),
    "03-max-uniform-error-one": ("state", "recorded pass rule"),
    "04-component-membership": ("state", "components"),
    "05-fabricated-factored-sha": ("state", "factored state digest"),
    "06-gate-qubit-counts": ("state", "register and gate count"),
    "07-missing-field": ("state", "receipt rejected"),
    "08-repo-family-claim": ("state", "workload identity"),
    "09-unknown-field": ("state", "receipt rejected"),
    "10-hardware-claim": ("state", "backend claims"),
    "11-small-support-claim": ("state", "populated amplitudes"),
    "12-duplicate-key": ("state", "receipt rejected"),
    "13-nonfinite": ("state", "receipt rejected"),
}


def run(path, bundle, *extra, opt=()):
    env = dict(os.environ, NO_COLOR="1", PYTHONIOENCODING="utf-8")
    where = [] if bundle is None else ["--bundle", str(bundle)]
    return subprocess.run([sys.executable, *opt, "-I", "-B", str(path), *where, *extra],
                          capture_output=True, text=True, encoding="utf-8", env=env, timeout=300)


def run_json(bundle, *extra, opt=()):
    p = run(VERIFIER, bundle, "--json", *extra, opt=opt)
    return p.returncode, json.loads(p.stdout)


def failures(summary):
    return [(c["category"], c["name"]) for c in summary["checks"] if c["status"] == "FAIL"]


class Workspace(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def copy_original(self):
        dst = self.tmp / "bundle"
        shutil.copytree(ORIGINAL, dst)
        return dst

    def forged(self, case):
        dst = self.tmp / case
        forge.build_case(case, str(dst))
        return dst


class OriginalReceipt(Workspace):
    def test_preserved_bytes_match_manifest(self):
        for line in (ORIGINAL / "MANIFEST.sha256").read_text(encoding="utf-8").splitlines():
            digest, name = line.split(None, 1)
            data = (ORIGINAL / name.strip().lstrip("*")).read_bytes()
            self.assertEqual(digest, __import__("hashlib").sha256(data).hexdigest(), name)
        receipt = json.loads((ORIGINAL / "receipts/scale-285bdb45/receipt.json").read_text(encoding="utf-8"))
        self.assertEqual(receipt["record_sha256"], RECORD)

    def test_passes_under_every_optimization_level(self):
        for opt in ((), ("-O",), ("-OO",)):
            with self.subTest(opt=opt):
                code, summary = run_json(ORIGINAL, opt=opt)
                self.assertEqual(code, 0, failures(summary))
                self.assertEqual(summary["verdicts"], {
                    "receipt_integrity": "PASS", "state_correctness": "PASS",
                    "performance_claims": "SELF-REPORTED, CONSISTENT",
                    "execution_provenance": "NOT ESTABLISHED"})

    def test_text_output_states_the_four_verdicts(self):
        p = run(VERIFIER, ORIGINAL, opt=("-OO",))
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        for phrase in ("receipt integrity", "state correctness", "performance claims",
                       "execution provenance  NOT ESTABLISHED", "SHA-256 is not proof of execution"):
            self.assertIn(phrase, p.stdout)

    def test_factored_digest_is_recomputed_not_copied(self):
        code, summary = run_json(ORIGINAL)
        detail = [c["detail"] for c in summary["checks"] if c["name"] == "factored state digest"]
        self.assertEqual(len(detail), 1)
        self.assertIn("befb3a407fcf6e00", detail[0])

    def test_brute_force_is_not_admitted_at_2_34(self):
        code, summary = run_json(ORIGINAL, "--brute")
        self.assertEqual(code, 0)
        brute = [c for c in summary["checks"] if c["name"] == "brute force"]
        self.assertEqual([c["status"] for c in brute], ["SKIP"])
        self.assertIn("17,179,869,184", brute[0]["detail"])

    def test_forge_tool_reproduces_canonical_bytes(self):
        receipt, _ = forge.load_original()
        body = {k: v for k, v in receipt.items() if k != "record_sha256"}
        sealed, text = forge.seal(body)
        self.assertEqual(text.encode("utf-8"),
                         (ORIGINAL / "receipts/scale-285bdb45/receipt.canonical.json").read_bytes())
        self.assertEqual(sealed["record_sha256"], RECORD)


class ResealedForgeries(Workspace):
    def test_every_recorded_case_is_built(self):
        self.assertEqual(sorted(forge.ALL_CASES), sorted(EXPECTED))
        for case in EXPECTED:
            self.assertTrue((EVIDENCE / "hostile" / case / "receipt.json").is_file(), case)

    def test_recorded_evidence_matches_forge_output(self):
        for case in EXPECTED:
            with self.subTest(case=case):
                built = self.forged(case) / "receipts/scale-285bdb45"
                for name in ("receipt.json", "receipt.canonical.json"):
                    self.assertEqual((built / name).read_bytes(),
                                     (EVIDENCE / "hostile" / case / name).read_bytes(), name)

    def test_each_forgery_has_a_valid_reseal(self):
        # Integrity checks pass: the seal is unkeyed, so only recomputation can catch these.
        for case in EXPECTED:
            with self.subTest(case=case):
                code, summary = run_json(self.forged(case))
                seal = [c["status"] for c in summary["checks"] if c["name"] == "seal"]
                if case in ("12-duplicate-key", "13-nonfinite"):
                    continue
                self.assertEqual(seal, ["PASS"])

    def test_rejected_for_the_right_reason_at_every_optimization_level(self):
        for case, expected in EXPECTED.items():
            bundle = self.forged(case)
            for opt in ((), ("-O",), ("-OO",)):
                with self.subTest(case=case, opt=opt):
                    code, summary = run_json(bundle, opt=opt)
                    self.assertEqual(code, 1)
                    self.assertIn(expected, failures(summary))
                    self.assertEqual(summary["verdicts"]["execution_provenance"], "NOT ESTABLISHED")

    def test_small_support_claim_never_starts_brute_force(self):
        bundle = self.forged("11-small-support-claim")
        code, summary = run_json(bundle, "--brute", "--brute-max", str(1 << 22))
        self.assertEqual(code, 1)
        self.assertFalse([c for c in summary["checks"]
                          if c["name"] == "brute force" and c["status"] == "PASS"])

    def test_old_verifier_accepted_the_recorded_forgeries(self):
        # Kept as a record of the weakness; the old verifier must not be used to judge receipts.
        for case in EXPECTED:
            if case == "11-small-support-claim":
                continue   # without --brute it also passes; with --brute it attempts 2^34 states
            with self.subTest(case=case):
                bundle = self.forged(case)   # the forged bundle carries the 0.5.0 verify.py unchanged
                self.assertEqual((bundle / "verify.py").read_bytes(), OLD_VERIFIER.read_bytes())
                p = run(bundle / "verify.py", None)
                self.assertEqual(p.returncode, 0, p.stdout[-400:] + p.stderr[-400:])
                self.assertIn("ALL CHECKS PASSED", p.stdout)

    def test_old_verifier_crashes_under_OO(self):
        p = run(OLD_VERIFIER, None, opt=("-OO",))
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("AttributeError", p.stderr)


class BundleTampering(Workspace):
    RDIR = "receipts/scale-285bdb45"

    def assert_fails(self, bundle, category, name):
        code, summary = run_json(bundle)
        self.assertEqual(code, 1)
        self.assertIn((category, name), failures(summary))

    def test_edit_without_reseal(self):
        b = self.copy_original()
        p = b / self.RDIR / "receipt.json"
        data = p.read_bytes()
        self.assertIn(b'"threads": 8', data)
        p.write_bytes(data.replace(b'"threads": 8', b'"threads": 9'))
        self.assert_fails(b, "integrity", "MANIFEST.sha256")
        self.assert_fails(b, "integrity", "seal")

    def test_unlisted_file(self):
        b = self.copy_original()
        (b / "extra.txt").write_text("x", encoding="utf-8")
        self.assert_fails(b, "integrity", "MANIFEST.sha256")

    def test_source_swapped_and_resealed(self):
        b = self.copy_original()
        src = (b / self.RDIR / "source.sb").read_text(encoding="utf-8")
        rd = ORIGINAL / self.RDIR
        swapped = src.replace("    measure_all;", "    x q[0];\n    measure_all;", 1)
        self.assertNotEqual(swapped, src)
        forge.write_bundle(str(b), (rd / "receipt.json").read_text(encoding="utf-8"),
                           (rd / "receipt.canonical.json").read_text(encoding="utf-8"), RECORD,
                           source_text=swapped)
        code, summary = run_json(b)
        self.assertEqual(code, 1)
        self.assertNotEqual(summary["verdicts"]["state_correctness"], "PASS")

    def test_receipt_folder_not_in_bundle_json(self):
        b = self.copy_original()
        shutil.copytree(b / self.RDIR, b / "receipts/scale-copy")
        self.assert_fails(b, "integrity", "bundle.json")

    def test_path_traversal_in_bundle_json(self):
        b = self.copy_original()
        bj = json.loads((b / "bundle.json").read_text(encoding="utf-8"))
        bj["receipts"][0]["dir"] = "../../outside/"
        (b / "bundle.json").write_text(json.dumps(bj), encoding="utf-8")
        code, summary = run_json(b)
        self.assertEqual(code, 1)

    def test_deeply_nested_json_is_rejected_not_crashed(self):
        b = self.copy_original()
        (b / "bundle.json").write_text("[" * 100000 + "]" * 100000, encoding="utf-8")
        p = run(VERIFIER, b, "--json")
        self.assertEqual(p.returncode, 1, p.stderr[-300:])
        self.assertNotIn("Traceback", p.stderr)

    def test_brute_max_is_bounded(self):
        p = run(VERIFIER, ORIGINAL, "--brute-max", str((1 << 22) + 1))
        self.assertEqual(p.returncode, 2)


def reseal(bundle, rid, mutate):
    """Edit one receipt, reseal it exactly as the app would, and refresh bundle.json and the manifest."""
    import hashlib
    rdir = Path(bundle) / "receipts" / rid
    receipt = json.loads((rdir / "receipt.json").read_text(encoding="utf-8"))
    mutate(receipt)
    sealed, text = forge.seal(receipt)
    (rdir / "receipt.json").write_text(json.dumps(sealed, indent=2), encoding="utf-8", newline="\n")
    (rdir / "receipt.canonical.json").write_text(text, encoding="utf-8", newline="\n")
    bj = json.loads((Path(bundle) / "bundle.json").read_text(encoding="utf-8"))
    for e in bj["receipts"]:
        if e["id"] == rid:
            e["record_sha256"] = sealed["record_sha256"]
    (Path(bundle) / "bundle.json").write_text(json.dumps(bj, indent=2), encoding="utf-8", newline="\n")
    names = sorted(str(p.relative_to(bundle)).replace(os.sep, "/") for p in Path(bundle).rglob("*")
                   if p.is_file() and p.name != "MANIFEST.sha256")
    (Path(bundle) / "MANIFEST.sha256").write_text(
        "".join("%s  %s\n" % (hashlib.sha256((Path(bundle) / n).read_bytes()).hexdigest(), n) for n in names),
        encoding="utf-8", newline="\n")


class SchemaV2(Workspace):
    def copy_v2(self):
        dst = Path(tempfile.mkdtemp(dir=str(self.tmp))) / "v2"
        shutil.copytree(V2, dst)
        return dst

    def test_fixture_passes_with_full_register_brute_force(self):
        for opt in ((), ("-O",), ("-OO",)):
            with self.subTest(opt=opt):
                code, summary = run_json(V2, "--brute", opt=opt)
                self.assertEqual(code, 0, failures(summary))
                passed = {(c["receipt"], c["name"]) for c in summary["checks"] if c["status"] == "PASS"}
                for rid in (V2_SMALL, V2_LARGE):
                    self.assertIn((rid, "enumeration fingerprint"), passed)
                    self.assertIn((rid, "factored state digest"), passed)
                self.assertIn((V2_SMALL, "brute force: full register"), passed)

    def test_reseal_of_unchanged_receipt_still_passes(self):
        b = self.copy_v2()
        reseal(b, V2_LARGE, lambda r: None)
        code, summary = run_json(b)
        self.assertEqual(code, 0, failures(summary))

    def forged_v2(self, rid, mutate):
        b = self.copy_v2()
        reseal(b, rid, mutate)
        code, summary = run_json(b)
        self.assertEqual(code, 1)
        return failures(summary)

    def test_one_missing_amplitude_moves_the_fingerprint(self):
        def drop_one(r):
            ec = r["result"]["enumeration_check"]
            ec["sum_re"] -= 1.0 / (r["result"]["final_active_states"] ** 0.5)
        for rid in (V2_SMALL, V2_LARGE):
            with self.subTest(rid=rid):
                self.assertIn(("state", "enumeration fingerprint"), self.forged_v2(rid, drop_one))

    def test_sign_flip_of_one_amplitude_moves_the_fingerprint(self):
        def flip(r):
            r["result"]["enumeration_check"]["sum_im"] += 2.0 / (r["result"]["final_active_states"] ** 0.5)
        self.assertIn(("state", "enumeration fingerprint"), self.forged_v2(V2_LARGE, flip))

    def test_analytic_value_in_the_receipt_is_not_trusted(self):
        def both(r):
            ec = r["result"]["enumeration_check"]
            ec["sum_re"] += 0.01
            ec["analytic_re"] += 0.01
        self.assertIn(("state", "enumeration fingerprint"), self.forged_v2(V2_LARGE, both))

    def test_partition_and_count_must_cover_N_exactly(self):
        mutations = {
            "outer_count": lambda r: r["result"]["partition"].__setitem__("outer_count", r["result"]["partition"]["outer_count"] - 1),
            "inner_size": lambda r: r["result"]["partition"].__setitem__("inner_size", r["result"]["partition"]["inner_size"] * 2),
            "chunks": lambda r: r["result"]["partition"].__setitem__("chunks", 0),
            "count": lambda r: r["result"]["enumeration_check"].__setitem__("count", r["result"]["final_active_states"] - 1),
        }
        for name, m in mutations.items():
            with self.subTest(field=name):
                self.assertIn(("state", "enumeration coverage"), self.forged_v2(V2_LARGE, m))

    def test_fingerprint_status_fail_is_not_accepted(self):
        def fail_status(r):
            r["result"]["enumeration_check"]["status"] = "FAIL"
        self.assertIn(("state", "enumeration fingerprint"), self.forged_v2(V2_LARGE, fail_status))

    def test_v2_fields_are_required_and_closed(self):
        mutations = {
            "no producer": lambda r: r.pop("producer"),
            "producer extra": lambda r: r["producer"].__setitem__("signed", True),
            "producer type": lambda r: r.__setitem__("producer", "SharkByte"),
            "no enumeration_check": lambda r: r["result"].pop("enumeration_check"),
            "no partition": lambda r: r["result"].pop("partition"),
            "method": lambda r: r["result"]["enumeration_check"].__setitem__("method", "trust_me"),
            "tolerance type": lambda r: r["result"]["enumeration_check"].__setitem__("tolerance", "1e-9"),
            "v1 label on v2 body": lambda r: r.__setitem__("schema", "sharkbyte.scale.v1"),
        }
        for name, m in mutations.items():
            with self.subTest(case=name):
                self.assertIn(("state", "receipt rejected"), self.forged_v2(V2_SMALL, m))


@unittest.skipUnless(NODE, "node is not installed")
class BrowserVerifier(Workspace):
    """The report.html verifier core, run under Node exactly as shipped in the page."""

    def page(self, bundle, name="report.html"):
        out = Path(tempfile.mkdtemp(dir=str(self.tmp))) / name
        forge.render_report(str(bundle), str(REPORT), str(out))
        return out

    def node(self, *args):
        p = subprocess.run([NODE, str(NODE_RUNNER), *map(str, args)], capture_output=True, text=True,
                           encoding="utf-8", timeout=300)
        return p.returncode, json.loads(p.stdout)

    def test_original_passes_and_reproduces_the_phone_digest(self):
        code, out = self.node(self.page(ORIGINAL))
        self.assertEqual(code, 0, out)
        self.assertEqual(out["verdicts"], {
            "receipt_integrity": "PASS", "state_correctness": "PASS",
            "performance_claims": "SELF-REPORTED, CONSISTENT", "execution_provenance": "NOT ESTABLISHED"})
        digest = [c["detail"] for c in out["checks"] if c["name"] == "Factored state digest"]
        self.assertIn("befb3a407fcf6e00", digest[0])

    def test_every_forgery_is_rejected_for_the_same_reason_as_python(self):
        for case, (category, name) in EXPECTED.items():
            with self.subTest(case=case):
                code, out = self.node(self.page(self.forged(case)))
                self.assertEqual(code, 1)
                got = [(c["category"], c["name"].lower()) for c in out["checks"] if c["status"] == "FAIL"]
                self.assertIn((category, name), got)

    def test_old_page_accepted_most_forgeries(self):
        old = ORIGINAL / "report.html"
        accepted = []
        for case in EXPECTED:
            code, _ = self.node("--legacy", old, self.page(self.forged(case)))
            if code == 0:
                accepted.append(case)
        self.assertEqual(sorted(set(EXPECTED) - set(accepted)), ["11-small-support-claim", "13-nonfinite"])

    def test_v2_fingerprint_and_brute_force(self):
        code, out = self.node(self.page(V2), "--brute")
        self.assertEqual(code, 0, [c for c in out["checks"] if c["status"] == "FAIL"])
        by = {(c["receipt"], c["name"]): c["status"] for c in out["checks"]}
        self.assertEqual(by[(V2_SMALL, "Brute force: full register")], "PASS")
        self.assertEqual(by[(V2_LARGE, "Brute force: full register")], "SKIP")
        self.assertEqual(by[(V2_LARGE, "Enumeration fingerprint")], "PASS")

    def test_v2_resealed_forgeries(self):
        def drop_one(r):
            r["result"]["enumeration_check"]["sum_re"] -= 1.0 / (r["result"]["final_active_states"] ** 0.5)
        def partition(r):
            r["result"]["partition"]["outer_count"] -= 1
        def producer(r):
            r["producer"]["signed"] = True
        for mutate, expect in ((drop_one, "enumeration fingerprint"), (partition, "enumeration coverage"),
                               (producer, "receipt rejected")):
            with self.subTest(expect=expect):
                b = Path(tempfile.mkdtemp(dir=str(self.tmp))) / "v2"
                shutil.copytree(V2, b)
                reseal(b, V2_LARGE, mutate)
                code, out = self.node(self.page(b))
                self.assertEqual(code, 1)
                self.assertIn(("state", expect), [(c["category"], c["name"].lower()) for c in out["checks"]
                                                  if c["status"] == "FAIL"])

    def test_strict_json_and_formatting_match_python(self):
        script = (
            "const v=require(process.argv[1]);const out={};"
            "for(const t of ['{\"a\":1,\"a\":2}','{\"a\":NaN}','{\"a\":1e999}','['.repeat(100)+']'.repeat(100),'{\"a\":1} x']){"
            "try{v.strictParse(t,'t');out[t.slice(0,12)]='accepted'}catch(e){out[t.slice(0,12)]=e instanceof v.Invalid?'rejected':'crash'}}"
            "out.doubles=[1,0.001,1e-4,1e7,1234567,1.255781653e9,-0,5.820766091346741e-11].map(v.javaDouble);"
            "console.log(JSON.stringify(out))")
        core = Path(tempfile.mkdtemp(dir=str(self.tmp))) / "core.js"
        html = REPORT.read_text(encoding="utf-8")
        start = html.index('<script id="sharkbyte-verifier-core">') + len('<script id="sharkbyte-verifier-core">')
        core.write_text(html[start:html.index("</script>", start)], encoding="utf-8")
        p = subprocess.run([NODE, "-e", script, str(core)], capture_output=True, text=True, encoding="utf-8", timeout=60)
        out = json.loads(p.stdout)
        doubles = out.pop("doubles")
        self.assertEqual(set(out.values()), {"rejected"}, out)
        self.assertEqual(doubles, [verify.java_double(x) for x in (1.0, 0.001, 1e-4, 1e7, 1234567.0, 1.255781653e9, -0.0,
                                                                   5.820766091346741e-11)])


class PhoneReceiptsV060(Workspace):
    """The owner's five 0.6.0-alpha bundles from the Edge 60 Fusion and the forgeries built from them."""

    def test_five_bundles_preserved_and_passing(self):
        self.assertEqual(len(V060_BUNDLES), 5)
        for b in V060_BUNDLES:
            for opt in ((), ("-O",), ("-OO",)):
                with self.subTest(bundle=b.name, opt=opt):
                    code, summary = run_json(b, opt=opt)
                    self.assertEqual(code, 0, failures(summary))
                    names = {c["name"] for c in summary["checks"] if c["status"] == "PASS"}
                    for n in ("seal", "factored state digest", "enumeration coverage", "enumeration fingerprint",
                              "independent probability measurement"):
                        self.assertIn(n, names)

    def test_benchmark_table_matches_receipts(self):
        table = json.loads((V060 / "benchmarks.json").read_text(encoding="utf-8"))
        self.assertEqual(len(table["runs"]), 5)
        for row in table["runs"]:
            r = json.loads(next((V060 / row["bundle"] / "receipts").glob("*/receipt.json")).read_text(encoding="utf-8"))
            self.assertEqual(row["record_sha256"], r["record_sha256"])
            self.assertEqual(row["states_per_second"], r["result"]["states_per_second"])
        self.assertIn("self-reported", table["note"])

    def test_app_canonical_form_reproduced_for_every_phone_receipt(self):
        for b in V060_BUNDLES:
            d = next((b / "receipts").glob("*/"))
            sealed, text = forge.seal(json.loads((d / "receipt.json").read_text(encoding="utf-8")))
            self.assertEqual(text.encode("utf-8"), (d / "receipt.canonical.json").read_bytes())

    def test_2_20_full_register_brute_force(self):
        small = [b for b in V060_BUNDLES if b.name.endswith("19a32c74")][0]
        code, summary = run_json(small, "--brute")
        self.assertEqual(code, 0)
        self.assertIn(("state", "brute force: full register"),
                      [(c["category"], c["name"]) for c in summary["checks"] if c["status"] == "PASS"])

    def test_recorded_forgeries_match_forge_output(self):
        for case in list(EXPECTED_V060) + list(UNDETECTABLE_V060):
            with self.subTest(case=case):
                b = Path(tempfile.mkdtemp(dir=str(self.tmp))) / case
                forge.build_v060_case(case, b)
                d = next((b / "receipts").glob("*/"))
                for name in ("receipt.json", "receipt.canonical.json"):
                    self.assertEqual((d / name).read_bytes(),
                                     (EVIDENCE / "hostile-v0.6.0" / case / name).read_bytes())

    def test_metadata_forgeries_rejected_at_every_level(self):
        for case, expected in EXPECTED_V060.items():
            b = Path(tempfile.mkdtemp(dir=str(self.tmp))) / case
            forge.build_v060_case(case, b)
            for opt in ((), ("-O",), ("-OO",)):
                with self.subTest(case=case, opt=opt):
                    code, summary = run_json(b, opt=opt)
                    self.assertEqual(code, 1)
                    self.assertIn(expected, failures(summary))

    def test_undetectable_cases_are_labelled_not_claimed(self):
        for case in UNDETECTABLE_V060:
            with self.subTest(case=case):
                b = Path(tempfile.mkdtemp(dir=str(self.tmp))) / case
                forge.build_v060_case(case, b)
                code, summary = run_json(b)
                self.assertEqual(code, 0)
                self.assertEqual(summary["verdicts"]["execution_provenance"], "NOT ESTABLISHED")
                self.assertEqual(summary["verdicts"]["performance_claims"], "SELF-REPORTED, CONSISTENT")
                detail = {c["name"]: c["detail"] for c in summary["checks"]}
                self.assertIn("self-reported", detail["recorded pass rule"])
                self.assertIn("computed here, not taken from the receipt", detail["independent probability measurement"])
                self.assertIn("not that the enumeration ran", detail["enumeration fingerprint"])

    def test_calendar_timestamps(self):
        for t, ok in (("2026-12-15T09:37:21Z", True), ("2024-02-29T00:00:00Z", True), ("2026-02-29T00:00:00Z", False),
                      ("2026-02-30T09:37:21Z", False), ("2026-12-15T24:00:00Z", False), ("2026-12-15T23:59:60Z", False),
                      ("2026-13-01T00:00:00Z", False), ("2026-12-15 09:37:21Z", False)):
            self.assertEqual(verify.valid_timestamp(t), ok, t)

    def test_fingerprint_is_not_injective(self):
        # Two amplitude errors chosen so that w1*e1 + w2*e2 = 0 leave F unchanged: one linear functional
        # cannot detect cancelling errors. The verifiers therefore claim only single-error detection.
        lines = forge.load_original()[1].split("\n")
        mi = lines.index("    measure_all;")
        base = "\n".join(lines[:mi - 17] + lines[mi:])            # the 2^17 repository circuit
        self.assertEqual(__import__("hashlib").sha256(base.encode()).hexdigest(), verify.REPO_BASE_SHA256)
        circuit = verify.parse_circuit(base, 40)
        psi = verify.sparse_simulate(circuit["n"], circuit["gates"], 1 << 20)
        def w(k):
            return cmath.exp(1j * sum(verify.scale_weight_phase(q) for q in range(40) if (k >> q) & 1))
        F = sum(w(k) * a for k, a in psi.items())
        k1, k2 = sorted(psi)[:2]
        e1 = 0.5 * abs(psi[k1])
        bad = dict(psi)
        bad[k1] += e1
        bad[k2] -= e1 * w(k1) / w(k2)
        G = sum(w(k) * a for k, a in bad.items())
        self.assertLess(abs(G - F), 1e-12)
        self.assertGreater(abs(bad[k1] - psi[k1]), 1e-6)

    @unittest.skipUnless(NODE, "node is not installed")
    def test_browser_core_agrees(self):
        for b in V060_BUNDLES:
            page = Path(tempfile.mkdtemp(dir=str(self.tmp))) / "r.html"
            forge.render_report(str(b), str(REPORT), str(page))
            p = subprocess.run([NODE, str(NODE_RUNNER), str(page)], capture_output=True, text=True, encoding="utf-8", timeout=300)
            self.assertEqual(p.returncode, 0, p.stdout[-500:])
        for case, (category, name) in EXPECTED_V060.items():
            with self.subTest(case=case):
                b = Path(tempfile.mkdtemp(dir=str(self.tmp))) / case
                forge.build_v060_case(case, b)
                page = b.parent / "r.html"
                forge.render_report(str(b), str(REPORT), str(page))
                p = subprocess.run([NODE, str(NODE_RUNNER), str(page)], capture_output=True, text=True, encoding="utf-8", timeout=300)
                self.assertEqual(p.returncode, 1)
                got = [(c["category"], c["name"].lower()) for c in json.loads(p.stdout)["checks"] if c["status"] == "FAIL"]
                self.assertIn((category, name), got)


class StrictParsing(unittest.TestCase):
    def test_duplicates_nonfinite_and_overflow(self):
        for text in ('{"a":1,"a":1}', '{"a":NaN}', '{"a":Infinity}', '{"a":-Infinity}', '{"a":1e999}'):
            with self.subTest(text=text):
                with self.assertRaises(verify.Invalid):
                    verify.strict_loads(text.encode(), "t")

    def test_invalid_utf8(self):
        with self.assertRaises(verify.Invalid):
            verify.strict_loads(b'{"a":"\xff"}', "t")

    def test_java_double_matches_android_formatting(self):
        cases = {1.0: "1.0", 0.001: "0.001", 1e-4: "1.0E-4", 1e7: "1.0E7", 1234567.0: "1234567.0",
                 1.255781653e9: "1.255781653E9", -0.0: "-0.0", 5.820766091346741e-11: "5.820766091346741E-11"}
        for value, text in cases.items():
            self.assertEqual(verify.java_double(value), text)

    def test_canonical_escapes_slash_like_android(self):
        self.assertEqual(verify.canonical({"b": "a/b", "a": [1, 2.5]}), '{"a":[1,2.5],"b":"a\\/b"}')


if __name__ == "__main__":
    unittest.main()
