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
the receipt, its source, `verify.py` and an offline `report.html`. See
`evidence/mobile-scale-20261215/README.md` for what these verifiers do and do not establish.
