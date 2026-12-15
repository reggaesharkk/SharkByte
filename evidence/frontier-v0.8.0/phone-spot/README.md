# 0.8.0-alpha phone spot checks (not the full benchmark)

Three receipts exported one at a time from SharkByte Studio 0.8.0-alpha on a motorola edge 60 fusion
(Android 17, 8 cores) on 2026-12-15. They are **not** the 27-workload benchmark result: the owner ran
"Run all 27 on this phone", but exported only the last receipt of that suite, plus one Frontier Lab preset and
one Scale Lab run. The full suite belongs in `../benchmark/phone.*` once the Evidence → Download all bundle
arrives; nothing here is written there.

| Folder | Run | Outcome | Phone report |
|---|---|---|---|
| `sharkbyte-proof-mps-ed7f3166` | Frontier Lab preset `ghz_100` (100 qubits, 100 gates, depth 100) | `NUMERICAL`, bond 2, 792 stored complex numbers (state space 2^100) | 1.15 ms, 21,706 complex multiply-adds, 13,472 accounted bytes |
| `sharkbyte-proof-mps-fc7e8665` | Benchmark 27/27 `adversarial_40` (40 qubits, 600 gates, 400 non-Clifford) | `BUDGET_EXHAUSTED` after 111 of 600 gates (needs bond 256 > 128); no amplitudes claimed | 425 ms, 2.89e8 multiply-adds, 7.76 MB accounted |
| `sharkbyte-proof-scale-8008cc12` | Scale Lab 2^34 (factored workload, not connected) | `PASS`, 17,179,869,184 amplitudes | 21.74 s on 8 threads (7.90e8 amplitudes/s) |

Container comparison for the same workloads (`../benchmark/container.md`, 4 cloud cores, not a phone):
`ghz_100` 1.6 ms, `adversarial_40` 167 ms. The phone was faster on the tiny GHZ run and about 2.5× slower on
the adversarial run; single runs, so no conclusion beyond that. The 2^34 time sits between the 0.7.1 phone runs
(19.31 s, 20.18 s) and the 0.7.0 run (22.8 s); one run cannot say whether 0.8.0 changed Scale Lab speed.

## Verification (done here, 2026-12-15)

- `sha256sum -c MANIFEST.sha256` passes in every bundle.
- The bundled `verify.py` is byte-identical to `mobile/android/app/src/main/assets/proof/verify.py` (2.3).
- `python3 verify.py --bundle <dir> --mps-bond 256` under `python`, `-O` and `-OO`: **NO CHECK FAILED** for all
  three. Each is a **HARDWARE-ATTESTED SIGNER**: a 5-certificate chain to Google Key Attestation CA1, a TEE key
  generated for that exact receipt, app `com.sharkbyte.studio` with signing certificate `a5b8cbdd30ce009b…`,
  bootloader locked and verified boot. Revocation was not checked offline.
- `ghz_100`: every queried amplitude matches its closed form (max |difference| 1.1e-16), and verify.py's own MPS
  replay agrees (difference 0).
- `adversarial_40`: routing replayed (367 SWAPs, 803 two-site updates, same final order); the stop reason itself
  is self-reported and not replayed (documented as undetectable case u01 in `../hostile/`).
- Scale 2^34: components, state digest, uniform distribution and enumeration fingerprint (|delta| 6.6e-16)
  recomputed independently.
- `tools/mobile_report_verify.js` (the browser `report.html` core): 0 failures on all three.

## Duplicates

The owner uploaded five zips. Three hold the same `fc7e8665` receipt, exported at 14:48:26, 14:48:30 and
14:48:36 UTC; their `receipts/` folders are byte-identical, only the export time and `report.html` differ. The
first export is kept here.

| Upload SHA-256 | File |
|---|---|
| `a19e37cfd4b01ca0e3401b55c6fec008dc6666ee3113019992a436e7589806f2` | `sharkbyte-proof-mps-fc7e8665.zip` (kept) |
| `3f7b7de780efa63024929841c009138c9bebec1f765214822eaf6f303398f7f6` | `sharkbyte-proof-mps-fc7e8665_1.zip` (duplicate) |
| `0e3e0195e9d498e62f41c8b4a67f21dcff50de0a55af60a5822fd002b47a27e5` | `sharkbyte-proof-mps-fc7e8665_2.zip` (duplicate) |
| `c6fc4f2632ba8345cb30897642bf9e3d0950b24b560d1a0b2260ce3cf53128a4` | `sharkbyte-proof-mps-ed7f3166.zip` |
| `8dad596a6a45bfd03a11589eafe7ead1508c14adfcd5195876fc00ef60dbcc07` | `sharkbyte-proof-scale-8008cc12.zip` |

## What these receipts do not show

Timings and resource figures are the phone's own report. The attestation shows which app on what kind of device
signed each receipt, not that the computation ran or how long it took. Floating-point error is not rigorously
bounded (see the report's limitations).

## Bundle README wording

The `README.txt` inside these bundles says `report.html` "re-simulates the quantum circuits from their source".
For connected (MPS) circuits above 12 qubits it does not: only `verify.py` replays them. The template was
corrected in `ProofBundle.kt` after 0.8.0-alpha was built; bundles from this APK still carry the old sentence.
