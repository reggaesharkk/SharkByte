# SharkByte Studio Mobile 0.6.0-alpha: five phone receipts (2026-12-15)

The owner installed 0.6.0-alpha on the same phone and exported five Scale Lab proof bundles. Each
`sharkbyte-proof-scale-*/` folder is the unzipped bundle, byte for byte. Every `MANIFEST.sha256` matches
(`cd <folder> && sha256sum -c MANIFEST.sha256`). The uploaded archives were not committed; their SHA-256
digests are in `benchmarks.json`.

Device as reported by Android in each `bundle.json`: motorola edge 60 fusion, Android 17, 8 cores.
All five receipts use schema `sharkbyte.scale.v2` with producer `SharkByte Studio Mobile 0.6.0-alpha`.

| Receipt | Amplitudes | Enumerate (self-reported) | Amplitudes/s (self-reported) | Device cross-check |
|---|---|---|---|---|
| `19a32c74` | 2^20 = 1,048,576 | 3.13 ms | 3.35 × 10^8 | PASS, as reported by the device |
| `549e6cc6` | 2^20 | 10.76 ms | 9.75 × 10^7 | not requested |
| `d57edfd7` | 2^34 = 17,179,869,184 | 20.004 s | 8.588 × 10^8 | not requested |
| `eb143666` | 2^32 = 4,294,967,296 | 5.052 s | 8.501 × 10^8 | not requested |
| `ecc8c2b5` | 2^34 | 19.397 s | 8.857 × 10^8 | skipped above 2^20 (no claim) |

All run on 8 threads in 256 chunks. 0.5.0-alpha's 2^34 receipt reported 13.68 s (1.256 × 10^9/s) on the
same phone. 0.6.0 also accumulates the enumeration fingerprint for every amplitude, so its runs are
slower. The 2^20 runs are too short for a meaningful rate.

## What the verifiers establish for these receipts

- **State correctness (recomputed):** `verify.py` 2.1 and the `report.html` core 2.1 pass all five under
  `python`, `-O` and `-OO`. They recompute the source identity, the components, N, the factored-state
  digest (bit for bit) and the exact probability sum and error (rational arithmetic). They also
  recompute the work partition from ScaleEngine's rule and the 8 reported threads, and check the
  fingerprint against the independent product formula: |Δ| ≤ 4 × 10^-16 in all five. For `19a32c74`,
  `verify.py --brute` simulates all 1,048,576 amplitudes over the full 40-qubit register without
  factoring, and every signed complex amplitude agrees (max |Δ| about 4 × 10^-19).
- **Performance (self-reported):** timings, throughput and thread counts come from the device. They are
  checked for arithmetic consistency only.
- **Receipt integrity (unkeyed):** seals and manifests match. Anyone could reseal an edited receipt (see
  [`../hostile-v0.6.0/`](../hostile-v0.6.0/)).
- **Execution provenance (not established):** no signature, attestation or trusted clock. The
  fingerprint's correct value can be computed without enumerating anything, so it does not prove the
  phone ran the enumeration.
