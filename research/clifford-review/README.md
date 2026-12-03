# SharkByte Clifford offline reviewer packet (Phases 1–10)

**Review-only. Nothing installed, registered, merged, or released.** The
minimal proposed artifact is the existing offline Python v3 JSON checker
plus its external v2 request contract and tests. The Phase 9 Lean SCW3
reference and Phase 10 audit are separate independent evidence. The
experimental native/compiled paths are not the release candidate.

Start with the [decision and review boundaries](../../docs/rust-quantum-phase10-report.md)
and the [Phase 9 byte/typed trust map](../../docs/clifford-byte-mathematics-phase9.md).
The [Phase 8 ledger](../../docs/sharkbyte-native-release-readiness-audit.md)
links earlier reports and negative results. The [Phase 10 evidence directory](../../evidence/rust-quantum-phase10/)
contains exact theorem statements and axiom output, per-module object hashes,
adversarial observations, and performance logs.

## Reproduce from an independently trusted checkout

Use a trusted Python 3.12 and the official Lean 4.35.0 Linux x86-64 release.
The reference clean replay separately pins its compiler executable. Check
the official archive and the produced executable with your own tool:

- Archive SHA-256: `7289597a44543246c9227b8cae501767e095ce17f6d448b95fc4a8dc97268f6d`
- `bin/lean` SHA-256: `bf8d54e4714cc4b03d3f6bb34c83b7202b87e49c8bfcbff6895c085bb90ceb38`

```sh
python -B -m tools.freeze_clifford_review check
python -OO -B -m tools.replay_scw3_phase10_clean \
  --lean /path/to/lean --out /tmp/scw3-clean.json
python -OO -B -m tools.verify_clifford_scw3_lean \
  --lean /path/to/lean evidence/rust-quantum-phase6/example-witness.scw3 \
  evidence/rust-quantum-phase6/example-request.json
python -OO -B -m tools.replay_scw3_phase10_adversarial \
  --lean /path/to/lean --build-dir /tmp/owned-scw3-build --output /tmp/scw3-cases.json
```

Build in an empty private directory; do not accept someone's `.olean`
cache or executable as verification evidence. The clean driver checks
the dependency closure and recompiles every local module at trust zero.
The toolchain and its bundled library remain supplied trusted components.
The optional reusable build directory is controlled by the reviewer, not by
the producer. Do not put untrusted object data into it.

To produce the selected deterministic *public* reviewer bundle locally:

```sh
python -B -m tools.freeze_clifford_review pack --out /tmp/scw3-review.tar.gz
```

No published release or signed provenance is implied by this bundle.
Its manifest excludes itself from the file list and seals its own canonical
body. Location-independent SHA-256 and Git blob IDs identify bytes, not
publisher identity or authorization. The bundle is smaller than the full
project and does not purport to run every historic SharkByte workflow
without that workflow's own dependencies. No binary, build cache, or
private worktree is included.

## What to challenge

1. Read the theorem's exact premise. The sufficient condition is success
   of the reference Lean function on the supplied bytes. It is not a
   proof of arbitrary JSON parser equivalence, compiled code correctness,
   cryptographic integrity, or that a resource-limited run will finish.
2. Keep a copy of the independently selected expected request. Replay a
   legit alternative witness, a false sign with a refreshed seal, a wrong
   expected gate or query order, and malformed widths. Report checker
   refusal separately from process errors or a timeout.
3. Compare exact signed and dyadic results rather than probabilities alone
   or approximate binary64 amplitudes. The admitted offline profile is
   basis initialization, real X/Z/CX/H and terminal selected amplitudes and
   marginals under the unchanged v2/v3 caps.
4. Keep the historical **Gate 4c containment FAIL**, signed-zero/H4
   limitations, unauthenticated verdict and OPEN implementation
   refinement visible in any external description.

For the experimental native comparison, see the separate
[compiled Lean checker](../clifford-compiled/README.md). Do not substitute
that executable for the fresh interpreted replay when reviewing the proofs.
