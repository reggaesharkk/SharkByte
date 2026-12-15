# SharkByte Studio Mobile 0.7.0-alpha: first hardware-attested phone receipts (2026-12-15)

The owner's phone (reported as motorola edge 60 fusion, Android 17, 8 cores) produced three receipts with
0.7.0-alpha, each signed by a fresh key in the phone's TEE under Android Key Attestation. The bundles are
byte for byte as exported; archive digests are in `benchmarks.json`.

| Receipt | Kind | Enumerate (self-reported) | Amplitudes/s (self-reported) |
|---|---|---|---|
| `sb-bb461da5` | Frontier30 `ghz_phase_30` | n/a | n/a |
| `1614c9c0` | Scale Lab 2^20, device cross-check PASS | 4.22 ms | 2.48 × 10^8 |
| `7f8b2e3e` | Scale Lab 2^34 | 22.833 s | 7.52 × 10^8 |

## Execution provenance: hardware-attested signer

For all three, `verify.py` 2.2 (under `python`, `-O` and `-OO`, with Google's revocation list of
2026-12-15) and the `report.html` core 2.2 report **HARDWARE-ATTESTED SIGNER**:

- The chain has 5 certificates: the attested key, the phone's TEE attestation key (a short-lived remotely
  provisioned certificate), Google's Droid CA3 (P-256) and Droid CA2 (P-384), and Google's Key Attestation
  CA1 root (P-384), which is pinned. Every signature was checked by the verifiers' own code.
- The attestation challenge equals each receipt's `record_sha256`. The key was generated inside the TEE
  (origin GENERATED, security level TrustedEnvironment). The attested app is `com.sharkbyte.studio`,
  signed with certificate `a5b8cbdd…5b37`. The bootloader is locked and the verified boot state is
  Verified.
- The key's signature over `receipt.canonical.json` verifies.
- **Independent cross-check:** OpenSSL 3 (`openssl verify` against Google's published roots, and
  `openssl dgst -sha256 -verify` for the receipt signature) accepts all three chains and signatures.
- StrongBox was requested first but was not used; the TEE fallback signed every receipt.

What this establishes: a key generated in this phone's secure hardware, for the SharkByte Studio app
signed with the known certificate, on a locked phone with verified boot, signed these exact receipt
bytes. What it does not establish: that the computation or the timings are honest. They are as
trustworthy as that app build. Anyone holding the app's signing key could build a different app that
attests the same way.

## State correctness and performance

- **State:** both Scale Lab receipts are recomputed exactly (factored digest `b51db40b…` for 2^20 and
  `befb3a40…` for 2^34). `verify.py --brute` replays all 1,048,576 amplitudes of `1614c9c0` over the full
  register (max |Δ| 4.6 × 10^-19). The Frontier30 receipt is seal- and source-checked.
- **Performance (self-reported):** 2^34 took 22.8 s. Here are all the 2^34 runs on this phone:

  | Version | Enumerate (self-reported) |
  |---|---|
  | 0.5.0 | 13.7 s |
  | 0.6.0 | 19.4 s, 20.0 s |
  | 0.6.1 | 23.3 s |
  | 0.7.0 | 22.8 s |

  0.7.0's production loop is the same arithmetic as 0.6.0's, so the spread between the 0.6.x/0.7.0 runs
  is not explained by the code alone. Device conditions, such as temperature, may explain it. These runs
  do not settle that.

The attestation chains include the phone's short-lived TEE attestation certificate. They carry no IMEI,
serial number or other device identifier: the app does not request ID attestation.
