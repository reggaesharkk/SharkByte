# Hostile cases against 0.6.0-alpha (scale.v2) receipts

Built from the owner's 2^34 receipt `ecc8c2b5` (`../v0.6.0/sharkbyte-proof-scale-ecc8c2b5/`). Each case
is resealed: its `record_sha256`, `bundle.json` and `MANIFEST.sha256` are valid. Each folder holds the
forged `receipt.json` and `receipt.canonical.json`. Rebuild a full bundle with:

```bash
python tools/mobile_proof_forge.py --case 16-partition-product-preserved --out /tmp/forged
```

Cases 14–18 come from the owner's independent audit of 0.6.0. 19 and 20 record the audit's two
structural findings as concrete receipts.

| Case | Forgery | Verifiers 2.0 (shipped in 0.6.0) | Verifiers 2.1 and later |
|---|---|---|---|
| 14 | `analytic_re` shifted by 0.01 | accepted | rejected: the analytic value must equal the independent product formula (1e-12) |
| 15 | `tolerance` = -1 | accepted | rejected: the tolerance must be exactly the engine's 1e-9 |
| 16 | `inner_size` doubled, `outer_count` halved | accepted | rejected: the partition must equal ScaleEngine's rule for the recomputed components and the reported threads |
| 17 | `timestamp_utc` = 2026-02-30T09:37:21Z | accepted | rejected: performance check FAIL (not a real calendar instant) |
| 18 | unknown `cross_check.method` | accepted | rejected: the method must be `brute_force_sparse_evolution_full_register` |
| 19 | `max_uniform_probability_error` = 0.0 | accepted | **accepted (cannot be detected)**, see below |
| 20 | timings rewritten as a 1 s run (1.7 × 10^10/s) | accepted | **accepted (cannot be detected)**, see below |

"Verifiers" means both `verify.py` (under `python`, `-O` and `-OO`) and the `report.html` core run with
`node tools/mobile_report_verify.js`. Exact outcomes, failed checks and verifier hashes are in
[`results.json`](results.json). `tests/test_mobile_proof_verifier.py` enforces them.

## Limits that remain

- **Device measurements (case 19).** `probability_sum` and `max_uniform_probability_error` are the device's
  own floating-point measurements over the amplitudes it computed. Its rounding cannot be reproduced
  here, so a forged value that still meets the thresholds (including 0) cannot be told apart from a real
  one. 2.1 checks the values against the thresholds and labels them self-reported. Separately, it
  computes the exact probability sum and largest |p − 1/N| of the recomputed state in rational
  arithmetic and reports those as its own measurement.
- **Fingerprint (case 20).** The phase-weighted sum is one complex linear functional of the 2^N
  amplitudes:
  - Any single omitted, duplicated, misplaced or sign-flipped amplitude moves it by at least 1/√N. At
    2^34 that is 7.6 × 10^-6, about 7,600 times the 1e-9 tolerance.
  - It is not injective. Two or more errors with Σ w_k e_k = 0 cancel exactly;
    `test_fingerprint_is_not_injective` constructs such a pair on the 2^17 circuit.
  - Its correct value is a product over components, so it can be computed without enumerating.
  - Case 20 is a receipt that claims a 1-second run, with no enumeration behind it; it passes every check.

  The fingerprint shows that a reported enumeration is consistent with the exact state. It does not show
  that an enumeration ran, or how fast. That would need authenticated execution, such as a key held in
  the phone's secure hardware signing a receipt the app produced. Nothing here provides that.
