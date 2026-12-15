# SharkByte Studio Mobile: 2^34 Scale Lab receipt and hostile verification (2026-12-15)

The owner ran Scale Lab's largest workload in SharkByte Studio Mobile 0.5.0-alpha and exported a proof
bundle. Hostile testing then showed that the verifiers shipped in that bundle accepted forged receipts.
This folder keeps the original bundle unchanged, the forgeries, and the results of the hardened
verifiers. The four kinds of claim below are separate: passing one says nothing about the others.

| Folder | Contents |
|---|---|
| [`original/`](original/) | the exported bundle, byte for byte (`original/bundle/`), and its [provenance note](original/PROVENANCE.md) |
| [`hostile/`](hostile/) | 13 resealed forgeries, what each verifier did with them, and [`results.json`](hostile/results.json) |
| [`v0.6.0/`](v0.6.0/) | five later 0.6.0-alpha phone bundles (2^20, 2^20, 2^32, 2^34, 2^34), byte for byte, and [`benchmarks.json`](v0.6.0/benchmarks.json) |
| [`v0.6.1/`](v0.6.1/) | two 0.6.1-alpha phone bundles (2^20 with cross-check, 2^34) and [`benchmarks.json`](v0.6.1/benchmarks.json) |
| [`v0.7.0/`](v0.7.0/) | three 0.7.0-alpha bundles with real Android Key Attestation (hardware-attested signer) |
| [`v0.7.1/`](v0.7.1/) | four 0.7.1-alpha bundles, all hardware-attested; two 2^34 runs at 20.18 s and 19.31 s after the engine fix |
| [`engine-benchmark-v0.7.1/`](engine-benchmark-v0.7.1/) | on-device A/B/C engine benchmark at 2^32: the 0.7.0 engine was 15% slower than 0.6.0; the current engine recovers it (self-reported, unsigned) |
| [`hostile-v0.6.0/`](hostile-v0.6.0/) | seven forgeries from the owner's audit of 0.6.0: five now rejected, two documented as undetectable |

## The run

- Receipt `285bdb45abc24353ba0ab150ae53e180d9194114b27a279a2138964778a699fd`, schema `sharkbyte.scale.v1`
- Circuit: the repository's `examples/frontier_sparse_40_131072.sb` plus 17 `h` gates; 40 qubits, 66 gates
- 17,179,869,184 = 2^34 populated amplitudes (`support_scaling_mobile_extension`: no desktop receipt exists
  for this size)
- Device as reported by Android in the bundle: motorola edge 60 fusion, Android 17, 8 cores

## 1. State correctness: established by independent recomputation

`verify.py` 2.0 and the `report.html` verifier core each rebuild the circuit from `source.sb` and check
that it is the repository circuit plus exactly the listed `h` lines. They factor it into its 8
independent components, simulate each one twice with different code, and recompute:

- component membership and supports, 64 × 64 × 64 × 32 × 8 × 8 × 8 × 4 = 2^34;
- every component amplitude, hashed in the app's exact format. Both verifiers reproduce the receipt's
  `factored_state_sha256` (`befb3a40…`) bit for bit: Python on Linux and V8 (Node). Other platforms'
  math libraries could differ in the last bit of `cos`/`sin` for the four `cp` angles. This has not
  been tested on Windows;
- the uniform distribution: every amplitude has probability exactly 1/N within 1e-9 relative error.

This establishes that the recorded *state* is the correct state of the recorded circuit. It does not
establish that the phone enumerated all 2^34 amplitudes: a v1 receipt has no per-amplitude evidence.
Receipts from 0.6.0-alpha (schema `sharkbyte.scale.v2`) add an enumeration fingerprint. It is a
phase-weighted sum over every enumerated (index, signed complex amplitude) pair, which a verifier
recomputes as a product over components. One omitted, duplicated, misplaced or sign-flipped amplitude
moves it by at least 1/√N, far above the 1e-9 tolerance. It is one linear functional, though: several
errors can cancel exactly, and its correct value can be computed without enumerating. It shows that a
reported enumeration is consistent with the exact state, not that one ran (see
[`hostile-v0.6.0/`](hostile-v0.6.0/), cases 19–20).

Verifiers 2.1 also recompute the work partition from ScaleEngine's rule for the recomputed components
and the reported thread count, and require the receipt's partition to match exactly. The device's own
probability sum and maximum error are labelled self-reported threshold compliance. The verifiers report
their own exact values (rational arithmetic) beside them.

## 2. Observed performance: self-reported, consistent

The receipt reports 13.680618078 s of enumeration on 8 threads, i.e. 1.255781653 × 10^9 amplitudes/s.
The verifiers check only that these numbers are arithmetically consistent
(`states_per_second` = N / `enumerate_millis`, `total_millis` ≥ `enumerate_millis`, threads in range).
Nothing here measures or authenticates them, and nothing in this folder re-runs the workload on a phone.
The 0.6.0 loop also accumulates the fingerprint for every amplitude. In the development container
(4 cores, JVM), 2^32 went from about 2.0 s to 3.0 s, so v2 phone timings are expected to be slower than
this v1 receipt.

## 3. Receipt integrity: unkeyed

`record_sha256` is the SHA-256 of the canonical receipt bytes, and `MANIFEST.sha256` lists every file.
Both match (`cd original/bundle && sha256sum -c MANIFEST.sha256`). Because no key is involved, anyone can
edit a receipt and compute a new seal and manifest. All 13 forgeries in `hostile/` carry valid seals.
Integrity only shows that a file was not edited *without* resealing.

## 4. Execution provenance: not established

None of the receipts in this folder has a signature, a hardware attestation or a trusted clock. A receipt
computed off the phone, with any device name in `bundle.json`, passes every check above. SHA-256 is not
proof of execution. From 0.7.0-alpha, receipts can carry an Android Key Attestation; see
[`mobile/README.md`](../../mobile/README.md) for what that does and does not establish.

## The verifiers

| Verifier | Where | Status |
|---|---|---|
| `verify.py` 2.2 | `mobile/android/app/src/main/assets/proof/verify.py` | rejects all 13 forgeries and cases 14–18; runs under `python`, `-O`, `-OO` |
| `report.html` core 2.2 | `<script id="sharkbyte-verifier-core">` in `mobile/android/app/src/main/assets/proof/report.html` | rejects the same cases; run it headless with `node tools/mobile_report_verify.js PAGE.html` |
| 2.0 (shipped in 0.6.0 bundles) | `v0.6.0/*/` | accepts cases 14–20 (see `hostile-v0.6.0/README.md`) |
| 0.5.0 `verify.py` / `report.html` | `original/bundle/` | kept for the record only: they accept forgeries (see `hostile/README.md`) |

Brute-force full-register simulation is admitted only from the support recomputed from the source
(default 2^20, hard limit 2^22), never from a count written in the receipt.

```bash
python3 mobile/android/app/src/main/assets/proof/verify.py --bundle evidence/mobile-scale-20261215/original/bundle
python3 -OO mobile/android/app/src/main/assets/proof/verify.py --bundle evidence/mobile-scale-20261215/original/bundle --json
python3 -m unittest tests.test_mobile_proof_verifier -v
```
