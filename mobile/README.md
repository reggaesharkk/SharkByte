# SharkByte Studio Mobile (Android, alpha)

`android/` is a Kotlin / Jetpack Compose app with four workspaces: Compute (classical SharkVM, dense
1–6 qubit simulation, bounded hybrid loop, sparse Frontier30), Frontier Lab (connected circuits on a
matrix-product-state engine, with the factored Scale Lab workload beside it), Certify (what a receipt does and
does not establish) and Evidence (receipts and proof bundles). Everything runs on the phone's CPU. No quantum
hardware is used.

From 0.8.0-alpha Lucid ODE is no longer in the mobile navigation and no longer runs at startup. Its engine,
its desktop Studio integration, historical Lucid receipts and their verification are unchanged.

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

## Hardware-attested receipts (0.7.0-alpha)

After each run the app generates a fresh P-256 key inside the phone's secure hardware (StrongBox when
available, otherwise the TEE). The key's attestation challenge is the receipt's `record_sha256`, and it signs
`receipt.canonical.json`. The key is then deleted. The bundle keeps the signature and the certificate chain in
`receipts/<id>/attestation.json`. Phones that cannot attest simply produce unsigned receipts.

Both verifiers check the chain with their own code (DER, X.509, ECDSA P-256/P-384, RSA, no platform crypto)
up to one of Google's attestation roots, pinned by public-key hash. They also check:

- the challenge, which ties the key to this exact receipt;
- the signature over the canonical bytes;
- that the security level is TEE or StrongBox, and that the key was generated on the device, not imported;
- the attested app package and signing certificate;
- the verified-boot state.

`verify.py --attestation-status FILE` also checks Google's revocation list.

What a valid attestation shows: a key generated in secure hardware, for `com.sharkbyte.studio` signed with
the known certificate, on a device whose attestation chains to Google's root, signed these exact bytes.

What it does not show:
- that the computation or its timings are honest; they are as trustworthy as that app build;
- anything at all if the app's signing key leaks;
- anything beyond the app's own report of the app identity on an unlocked device (reported as a warning).

The synthetic chains in `tools/mobile_attestation_fixture.py` use a TEST root and only exercise the
verifiers. Real attestations from the owner's phone (TEE, chained to Google's Key Attestation CA1 root and
cross-checked with OpenSSL) are in
[`evidence/mobile-scale-20261215/v0.7.0/`](../evidence/mobile-scale-20261215/v0.7.0/README.md).

## Frontier Lab: connected circuits (0.8.0-alpha)

Connected circuits do not factor, so Scale Lab's method does not apply to them. Frontier Lab runs them on a
1D matrix-product-state engine under a declared budget (bond dimension, memory, work, wall time, truncation
policy and tolerance) and answers selected amplitudes and Pauli expectations; it never enumerates the state.
Every run ends in one named outcome. `NUMERICAL` means floating point with no truncation beyond a counted
1e-12 floor, not an exact result; truncated runs report a bound that holds in exact arithmetic only; a run
that would exceed its budget or tolerance stops with no answer. Every outcome, stops included, gets a receipt
(`sharkbyte.frontier_mps.v1`).

GHZ and cluster states are controls with closed forms, not evidence of general simulation. Cost follows
entanglement: 100-qubit shallow circuits are cheap, 30-qubit brickwork reaches bond 64 at depth 12, and random
long-range circuits exhaust the budget. **Run all** executes the 27-workload benchmark suite on the phone; from 0.8.1-alpha a **Download all 27** button
under it exports exactly that run as one proof bundle.
Mathematics, cross-check, hostile cases and container benchmark: [`docs/frontier-mps-mobile.md`](../docs/frontier-mps-mobile.md)
and [`evidence/frontier-v0.8.0/`](../evidence/frontier-v0.8.0/README.md).

## Scale Lab scope

Scale Lab runs one circuit family: the repository's
`examples/frontier_sparse_40_131072.sb` plus extra `h` gates. 2^17–2^24 populated amplitudes are the
repository's `support_scaling` family. 2^25–2^34 are a mobile-only extension with no desktop receipt.
The circuit splits into independent components, so each component is simulated as a small dense
statevector and the full state is streamed as their tensor product. A 40-qubit register label does not
mean a dense 2^40 simulation, and this method does not apply to general circuits.

### Engine benchmark (0.7.1-alpha)

Phone timings for 2^34 rose from about 19–20 s (0.6.0) to about 23 s (0.6.1 and 0.7.0), one run each, so
code and device conditions cannot be told apart. Scale Lab's **Engine benchmark** card runs three engines
back to back at 2^32 in rotating order: A, a frozen copy of the 0.6.0 engine; B, a frozen copy of the
0.7.0 engine; and C, the current engine, whose hook-free loop now sits in its own method. It records the
battery temperature and thermal status around every run and checks that all runs give bit-identical
probability sums and fingerprints. Its timings are self-reported, make no receipt, and are not a claim
until phone results are recorded in `evidence/`.

First result (motorola edge 60 fusion, 2^32 medians): A 4.78 s, B 5.50 s, C 4.60 s, with no heating. The
slowdown came from the 0.6.1/0.7.0 code, and the current engine recovers it. See
`evidence/mobile-scale-20261215/engine-benchmark-v0.7.1/`. Two hardware-attested 2^34 runs on 0.7.1 then took
20.18 s and 19.31 s, against 22.8 s on 0.7.0 (`evidence/mobile-scale-20261215/v0.7.1/`).

## Receipts and proof bundles

Each run produces a receipt sealed with an unkeyed SHA-256. A proof bundle (Receipts → Download) holds
the receipts, their sources, `verify.py` and an offline `report.html`. Both verifiers recompute the
Scale Lab state from `source.sb` instead of trusting receipt fields. From verifier 2.3 they report:

- receipt integrity: unkeyed, so it only detects edits made without resealing;
- state correctness: recomputed independently; **PARTIAL** when a connected-circuit receipt is beyond the
  verifier's replay;
- numerical assurance: error accounting and contraction record of connected-circuit receipts;
- performance claims: self-reported by the device, checked only for consistency;
- signer identity: "who signed", only for receipts with a valid hardware attestation (see below);
- execution provenance: never observed. The JSON key `execution_provenance` keeps its pre-2.3 meaning
  (the signer result) for compatibility.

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
