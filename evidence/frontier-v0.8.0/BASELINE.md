# Frozen baseline before v0.8.0 (Project FRONTIER)

Recorded 2026-12-15 in the development container, before any v0.8.0 change.

## Source

- Branch `claude/determined-hopper-dk5avs`, HEAD `ec80501f1a95ce1829cc4324efcf5451787e35d4`
  ("Preserve four hardware-attested 0.7.1 phone receipts"), equal to `origin`. Working tree clean.
- App identity: `com.sharkbyte.studio`, versionCode 8, versionName `0.7.1-alpha`, minSdk 24,
  targetSdk/compileSdk 36, release build minified (R8) and signed with the certificate whose SHA-256
  is `a5b8cbdd30ce009befaf2b9538a7e4caacd6f2c4d0b113a29e2020b19d2f5b37` (pinned by both verifiers).
- Hardware-attestation trust policy: verifier 2.2; Google roots pinned by SPKI SHA-256
  (`tests/fixtures/android-attestation-roots/`); package `com.sharkbyte.studio` and the signing digest
  above; TEE or StrongBox; key origin GENERATED; challenge = `record_sha256`.

## Toolchain (development container, not a phone)

| Component | Version |
|---|---|
| OS | Linux 6.18 (container), x86-64, 4 cores |
| JDK | OpenJDK 21.0.13.1 |
| Gradle | 9.3.1 (wrapper) |
| Android Gradle Plugin | 9.1.1 |
| Kotlin | 2.4.21 |
| Compose BOM | 2025.03.00 |
| Robolectric | 4.18.1 |
| Android SDK | platform android-36, build-tools 36.0.0 |
| Python | 3.13.18 (NumPy 2.5.3; no SciPy, Qiskit or Cirq installed) |
| Node.js | 22.23.5 |

## Replayed suites

| Suite | Command | Result |
|---|---|---|
| Repository Python | `python3 -m unittest discover -s tests` | 262 tests, OK, 14 skipped |
| Android unit + Robolectric | `./gradlew testDebugUnitTest` (in `mobile/android`) | 26 tests, 0 failed |

Skips: 9 need the Lucid numerical extra (NumPy + SciPy), 5 need a Win32 Job Object. No baseline test
failed. The mobile verifier tests inside the Python suite run each verifier under `python`, `-O` and `-OO`.

## Historical evidence preserved unchanged

`evidence/mobile-scale-20261215/`: `original/`, `v0.6.0/`, `hostile/`, `hostile-v0.6.0/`, `v0.6.1/`,
`v0.7.0/`, `engine-benchmark-v0.7.1/`, `v0.7.1/` (the v0.5.0 receipt lives in `original/`). v0.8.0 adds a
new receipt schema and does not change how these receipts verify.
