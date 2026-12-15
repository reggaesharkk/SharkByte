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

| Case | Forgery | 0.5.0 `verify.py` |
|---|---|---|
| 01 | `enumerated_amplitudes` = 0 | accepted (exit 0) |
| 02 | `enumerate_millis` = 1.0, throughput unchanged | accepted |
| 03 | `max_uniform_probability_error` = 1.0 | accepted |
| 04 | qubits 0 and 2 swapped between components | accepted |
| 05 | fabricated `factored_state_sha256` | accepted |
| 06 | `gates` 56, `qubits` 30 | accepted |
| 07 | `enumerate_millis` removed | accepted |
| 08 | `mode` claims the repository family for 2^34 | accepted |
| 09 | extra `attested_by` claim | accepted |
| 10 | `real_quantum_hardware_used` = true | accepted |
| 11 | `final_active_states` = 1,024 | rejected, but `--brute` then starts a full 2^34-state simulation (killed by a 768 MB cap with `MemoryError`) |
| 12 | duplicate `status` keys (FAIL, then PASS) | accepted: Python keeps the last value |
| 13 | `max_uniform_probability_error` = NaN | accepted: Python's `json` accepts `NaN` |

Cases 01–06 are the six reported by the owner's hostile verification; 07–13 were found while
hardening. Separately, the 0.5.0 `verify.py` crashes under `python -OO` (it reads `__doc__`, which
`-OO` removes).

Results with the hardened verifiers are recorded in `results.json` and enforced by
`tests/test_mobile_proof_verifier.py`.
