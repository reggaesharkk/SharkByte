# 0.7.1-alpha phone bundles

Four proof bundles from the owner's motorola edge 60 fusion (Android 17, 8 cores), exported on
2026-12-15 from SharkByte Studio 0.7.1-alpha and kept byte for byte. `benchmarks.json` lists each
upload's SHA-256, record hash and the device's own timings.

| Bundle | Run | Device-reported time |
|---|---|---|
| `sharkbyte-proof-scale-845cf46c` | Scale Lab 2^34 (17,179,869,184 amplitudes), 8 threads | 20.18 s enumeration |
| `sharkbyte-proof-sb-aab68c7d` | Frontier sparse, 40-qubit register | — |
| `sharkbyte-proof-sb-ea4afee0` | Classical SharkVM | 1.91 s wall |
| `sharkbyte-proof-scale-b46905ab` | Scale Lab 2^34, 8 threads | 19.31 s enumeration |

## Checks

- `verify.py` 2.2 (the copy in the app's assets) passes every bundle under `python`, `-O` and `-OO`, with
  Google's live attestation status list (1875 entries, none matching). Verdict for each:
  **HARDWARE-ATTESTED SIGNER (1 of 1 receipts)**: five-certificate chains to Google's Key Attestation
  CA1, a key generated in the phone's TEE for exactly that receipt, app `com.sharkbyte.studio` with the
  SharkByte signing certificate, bootloader locked and boot state Verified.
- The browser verifier in each `report.html` (run with `tools/mobile_report_verify.js`) reports 0 failed.
- For both 2^34 receipts, the enumeration partition matches ScaleEngine's rule for 8 threads and the
  enumeration fingerprint matches the independent product formula (|delta| 6.6e-16).

## Speed

These are the first 2^34 runs of the engine fix measured by the 0.7.1 engine benchmark
([`../engine-benchmark-v0.7.1/`](../engine-benchmark-v0.7.1/)).

| Version | 2^34 enumeration on this phone |
|---|---|
| 0.6.0 | 19.4 s, 20.0 s |
| 0.6.1 | 23.3 s |
| 0.7.0 | 22.8 s |
| 0.7.1 | 20.18 s, 19.31 s |

0.7.1 is back to 0.6.0's range, about 12–15% faster than 0.6.1 and 0.7.0. It is not faster than 0.6.0
on these two runs, and it is about 5–10% slower than the 18.4 s that four times the 2^32 benchmark
median predicted; a single long run that warms the phone is a plausible cause but was not measured.

## Limits

Timings are the phone's own report. The attestation shows which app build and what kind of device
signed each receipt; it does not authenticate the computation or the timings. The 2^34 sizes are a
mobile-only extension of the repository's `support_scaling` family with no desktop receipt.
