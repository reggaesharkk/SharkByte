"""Verifier 2.3 on sharkbyte.frontier_mps.v1 receipts (connected circuits, MPS engine).

Sample receipts come from the app's own engine (FrontierSampleBundleTest, stored in
tests/fixtures/frontier-mps-v1). Hostile cases are built fresh by tools/frontier_mps_forge.py and
resealed as the app would. Python runs under normal, -O and -OO; the browser core runs under Node.
"""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import frontier_mps_forge as fm  # noqa: E402

NODE = shutil.which("node")
OPTS = ((), ("-O",), ("-OO",))
# Cases the browser page cannot catch because it replays only up to 2^12 amplitudes (verify.py catches them).
BROWSER_DENSE_ONLY = {"f03-relative-phase-conjugated", "f04-expectation-altered"}
UNDETECTABLE = {"u01-stop-reason-swapped", "u02-budget-stop-rewritten-as-success", "u03-bound-understated-but-consistent"}


class Workspace(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)


class Samples(Workspace):
    def test_every_outcome_family_is_present(self):
        index = json.loads((fm.SAMPLES / "bundle.json").read_text(encoding="utf-8"))
        outcomes = {e["title"].split(" · ")[1] for e in index["receipts"]}
        self.assertTrue({"NUMERICAL", "TRUNCATION_BOUNDED_APPROXIMATION", "UNCERTIFIED_APPROXIMATION",
                         "ACCURACY_BUDGET_EXCEEDED", "BUDGET_EXHAUSTED"} <= outcomes, outcomes)

    def test_single_receipts_pass_under_every_optimization_level(self):
        for sample in ("ghz100", "cluster60", "brick10_d6", "brick16_d8", "brick50_d4", "adversarial30_bond"):
            b, _ = fm.single(self.tmp / sample, sample)
            for opt in OPTS:
                with self.subTest(sample=sample, opt=opt):
                    code, s = fm.run_python(b, opt)
                    self.assertEqual(code, 0, [c for c in s["checks"] if c["status"] == "FAIL"])
                    self.assertEqual(s["verdicts"]["state_correctness"], "PASS")
                    self.assertEqual(s["verdicts"]["numerical_assurance"], "PASS")

    def test_replays_are_independent_and_recorded(self):
        b, _ = fm.single(self.tmp / "b", "brick16_d8")
        _, s = fm.run_python(b)
        replay = [c["detail"] for c in s["checks"] if c["name"] == "independent replay"]
        self.assertIn("this verifier's own MPS", replay[0])
        b, _ = fm.single(self.tmp / "g", "ghz100")
        _, s = fm.run_python(b)
        self.assertIn("PASS", [c["status"] for c in s["checks"] if c["name"] == "exact algebraic reference"])

    def test_truncated_receipt_beyond_replay_is_partial_not_pass(self):
        b, _ = fm.single(self.tmp / "t", "brick20_d12_uncertified")
        code, s = fm.run_python(b)
        self.assertEqual(code, 0)
        self.assertTrue(s["verdicts"]["state_correctness"].startswith("PARTIAL"), s["verdicts"])

    def test_numerical_is_never_called_exact(self):
        b, _ = fm.single(self.tmp / "n", "brick10_d6")
        _, s = fm.run_python(b)
        info = [c["detail"] for c in s["checks"] if c["name"] == "what NUMERICAL means"]
        self.assertIn("not an exact or symbolic result", info[0])

    @unittest.skipUnless(NODE, "node is not installed")
    def test_browser_core_agrees_on_the_whole_sample_bundle(self):
        code, s = fm.run_node(fm.SAMPLES)
        self.assertEqual(code, 0, [c for c in s["checks"] if c["status"] == "FAIL"])
        self.assertTrue(s["verdicts"]["state_correctness"].startswith("PARTIAL"))
        self.assertEqual(s["verdicts"]["numerical_assurance"], "PASS")


class Hostile(Workspace):
    def test_forgeries_are_rejected_by_python_at_every_level(self):
        for name, (_, _, _, expect, _) in fm.CASES.items():
            if name in UNDETECTABLE:
                continue
            b = fm.build_case(name, self.tmp / name)
            for opt in OPTS:
                with self.subTest(case=name, opt=opt):
                    code, s = fm.run_python(b, opt)
                    self.assertNotEqual(code, 0)
                    self.assertIn(expect, fm.failing(s))

    @unittest.skipUnless(NODE, "node is not installed")
    def test_forgeries_are_rejected_by_the_browser_core(self):
        for name, (_, _, _, expect, _) in fm.CASES.items():
            if name in UNDETECTABLE or name in BROWSER_DENSE_ONLY:
                continue
            with self.subTest(case=name):
                code, s = fm.run_node(fm.build_case(name, self.tmp / name))
                self.assertNotEqual(code, 0)
                self.assertIn(expect, fm.failing(s))

    @unittest.skipUnless(NODE, "node is not installed")
    def test_browser_withholds_pass_where_it_cannot_replay(self):
        for name in BROWSER_DENSE_ONLY:
            with self.subTest(case=name):
                code, s = fm.run_node(fm.build_case(name, self.tmp / name))
                self.assertTrue(s["verdicts"]["state_correctness"].startswith("PARTIAL"), s["verdicts"])

    def test_undetectable_cases_stay_documented(self):
        """These pass today. If one starts failing, move it to the detected set and update the evidence."""
        for name in sorted(UNDETECTABLE):
            with self.subTest(case=name):
                code, s = fm.run_python(fm.build_case(name, self.tmp / name))
                self.assertEqual(code, 0)
                self.assertEqual(s["verdicts"]["receipt_integrity"], "PASS")

    def test_evidence_matches_the_current_cases(self):
        results = json.loads((fm.EVIDENCE / "results.json").read_text(encoding="utf-8"))
        self.assertEqual(sorted(results["cases"]), sorted(fm.CASES))
        for name, row in results["cases"].items():
            self.assertEqual(row["detected_by_python"], name not in UNDETECTABLE, name)


if __name__ == "__main__":
    unittest.main()
