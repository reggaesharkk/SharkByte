# Hostile corpus: resealed forgeries of receipt 285bdb45

Each folder holds a forged `receipt.json` and the `receipt.canonical.json` it was sealed from. Every
forgery is **resealed**: its `record_sha256` is the correct SHA-256 of its canonical bytes, and the
bundles built from them by `tools/mobile_proof_forge.py` carry a correct `MANIFEST.sha256`. The seal is
unkeyed, so resealing needs no secret. This is why a matching SHA-256 shows only that bytes were not
changed after sealing, never that a run happened.

Rebuild any forged bundle with:

```bash
python tools/mobile_proof_forge.py --case 04-component-membership --out /tmp/forged
```

## Results with the 0.5.0-alpha verifier that shipped in the bundle

Measured on 2026-12-15 with `evidence/mobile-scale-20261215/original/bundle/verify.py`
(SHA-256 `03b30434…1dad0bc`), Python 3.13, Linux:

| Case | Forgery | 0.5.0 `verify.py` | 0.5.0 `report.html` |
|---|---|---|---|
| 01 | `enumerated_amplitudes` = 0 | accepted (exit 0) | accepted |
| 02 | `enumerate_millis` = 1.0, throughput unchanged | accepted | accepted |
| 03 | `max_uniform_probability_error` = 1.0 | accepted | accepted |
| 04 | qubits 0 and 2 swapped between components | accepted | accepted |
| 05 | fabricated `factored_state_sha256` | accepted | accepted |
| 06 | `gates` 56, `qubits` 30 | accepted | accepted |
| 07 | `enumerate_millis` removed | accepted | accepted |
| 08 | `mode` claims the repository family for 2^34 | accepted | accepted |
| 09 | extra `attested_by` claim | accepted | accepted |
| 10 | `real_quantum_hardware_used` = true | accepted | accepted |
| 11 | `final_active_states` = 1,024 | rejected, but `--brute` then starts a full 2^34-state simulation (killed by a 768 MB cap with `MemoryError`) | rejected (count mismatch) |
| 12 | duplicate `status` keys (FAIL, then PASS) | accepted: Python keeps the last value | accepted: `JSON.parse` keeps the last value |
| 13 | `max_uniform_probability_error` = NaN | accepted: Python's `json` accepts `NaN` | rejected: `JSON.parse` refuses `NaN` |

Cases 01–06 are the six reported by the owner's hostile verification; 07–13 were found while
hardening. Separately, the 0.5.0 `verify.py` crashes under `python -OO` (it reads `__doc__`, which
`-OO` removes).

The `report.html` column was measured by running that page's own `checkReceipt()` under Node
(`node tools/mobile_report_verify.js --legacy OLD_REPORT.html PAGE_WITH_FORGED_DATA.html`).

## Results with the hardened verifiers

`verify.py` 2.0 and the `report.html` verifier core reject all 13 cases, each for the reason listed in
`results.json`, under normal Python, `-O` and `-OO`. `tests/test_mobile_proof_verifier.py` enforces this
(the browser tests run the page's own verifier core under Node and skip when Node is absent). Case 11
with `--brute` no longer starts any simulation: admission uses the support recomputed from the source,
not the receipt's count.
