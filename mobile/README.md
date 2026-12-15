# SharkByte Studio Mobile (Android, alpha)

`android/` is a Kotlin / Jetpack Compose app with four workspaces: Compute (classical SharkVM, dense
1–6 qubit simulation, bounded hybrid loop, sparse Frontier30), Scale Lab, Lucid ODE and Receipts.
Everything runs on the phone's CPU. No quantum hardware is used.

## Build

Requirements: JDK 17+ and the Android SDK (platform 36, build-tools 36).

```bash
cd mobile/android
./gradlew testDebugUnitTest     # engine, verifier-bundle and screenshot tests (Robolectric)
./gradlew assembleRelease       # app/build/outputs/apk/release/app-release.apk
```

To keep one signature across rebuilds (so `adb install -r` upgrades an installed copy), put a
`debug.keystore` in `mobile/android/`. It is git-ignored and must never be committed. Without it the
SDK's default debug key is used.

## Scale Lab scope

Scale Lab runs one circuit family: the repository's
`examples/frontier_sparse_40_131072.sb` plus extra `h` gates. 2^17–2^24 populated amplitudes are the
repository's `support_scaling` family. 2^25–2^34 are a mobile-only extension with no desktop receipt.
The circuit splits into independent components, so each component is simulated as a small dense
statevector and the full state is streamed as their tensor product. A 40-qubit register label does not
mean a dense 2^40 simulation, and this method does not apply to general circuits.

## Receipts and proof bundles

Each run produces a receipt sealed with an unkeyed SHA-256. A proof bundle (Receipts → Download) holds
the receipts, their sources, `verify.py` and an offline `report.html`. Both verifiers recompute the
Scale Lab state from `source.sb` instead of trusting receipt fields. They report four separate verdicts:

- receipt integrity: unkeyed, so it only detects edits made without resealing;
- state correctness: recomputed independently;
- performance claims: self-reported by the device, checked only for consistency;
- execution provenance: never established.

From 0.6.0-alpha, Scale Lab receipts use schema `sharkbyte.scale.v2`, which adds an enumeration
fingerprint over every signed complex amplitude and the work partition. See
[`evidence/mobile-scale-20261215/README.md`](../evidence/mobile-scale-20261215/README.md) for the 2^34
phone receipt and the forgeries the 0.5.0 verifiers accepted, and
[`v0.6.0/`](../evidence/mobile-scale-20261215/v0.6.0/README.md) for five 0.6.0 phone receipts. The
fingerprint catches any single wrong amplitude, but errors can cancel and the value can be computed
without enumerating: it is a consistency check, not proof that the enumeration ran.

```bash
python3 app/src/main/assets/proof/verify.py --bundle PATH/TO/UNZIPPED/BUNDLE [--brute] [--json]
node ../../tools/mobile_report_verify.js PATH/TO/UNZIPPED/BUNDLE/report.html
python -m unittest tests.test_mobile_proof_verifier   # from the repository root
```
