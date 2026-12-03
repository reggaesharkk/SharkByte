# Phase 9 decision record: retained SCW3 bytes to original-circuit soundness

Base: draft PR #42 at `acaf39f60f071e059d08901edd85e49e4c568f3f`.
The eight prior phases, 309 recorded formal declarations, thirteen passing
baseline workflows, all archived proof and benchmark evidence, and negative
results are preserved. The Phase 9 files are additive.

## PASS: executable reference checker and composed theorem

Lean 4.35.0 trust-zero rebuilt the reference and accepted
[`byte_to_original_circuit`](../research/clifford-byte-bridge/Scw3Mathematics.lean)
with exactly `propext`, `Classical.choice` and `Quot.sound`. Its premise is
an actual successful result from `acceptBytes raw expected` in the Lean
reference. There is no premise that the producer, a separately provided AST,
or the mathematical claims are correct.

The theorem establishes exact retained-byte re-encoding, external canonical
request equality, literal decoded field agreement, and the original-circuit
pointwise signed-amplitude and exact dyadic marginal equations of Phase 8.
The checked input fields preserve basis, ordered gates/queries, widths, phase,
coordinates, projected rank and values. A semantic normalization changes the
zero-amplitude denominator only; unmeasured separator bits are irrelevant
and checked on the measured projection. Typed proof additions are derived
and checked, not trusted assertions. The byte theorem reaches the **same**
`OriginalSemantics.accepted_original_circuit` as the Phase 8 typed profile.
It does not assume that a digest is unforgeable.

[Exact build, object/source hashes and axiom evidence](../evidence/rust-quantum-phase9/byte-to-original-circuit-lean435-linux-x86_64.json).
The checked SCW3 decoder proves no AST substitution for accepted retained
bytes, not a global equivalence between every possible decoder and the
abstract wire specification. The independent expected request is a byte
authority under the reference canonical serialization rule; no claim is
made about equivalent noncanonical JSON supplied by the caller.

The unchanged Phase 6 SCW3 archive verified through the integrated Lean path,
with its original record and externally retained request hashes. SHA-256 is
a separate check on the emitted canonical body. A correct seal on a false
claim is insufficient to pass.

## PASS: integrated executable controls

The unchanged archive, signed mixed circuit, empty query lists, 9- and
33-wire graph cases, 65- and sparse 1,000-wire signed GHZ cases, and a
legitimate alternate separator were all verified. The same executable
refused 27 controls, including freshly resealed false signs, H directions,
projection ranks and duals, substituted external requests, missing claims,
a state offset above its physical bit-width, and a contraction coordinate
above its live rank. Noncanonical count and integer encodings, stale seals,
incorrect framing and trailing bytes also refused.
[Raw per-case verdicts, identities and timings](../evidence/rust-quantum-phase9/scw3-lean-adversarial-linux-x86_64.json)
record these scoped runs, not an all-size runtime guarantee or portable
performance benchmark.

## Review recommendation

Keep the existing **Python v3 JSON verifier** as the smallest experimental
review candidate. Package the Lean SCW3 implementation, trust-zero replay
manifest and mutation controls as separate proof-reference tooling. Do not
replace the Python implementation or activate SCW3/Rust by default on the
basis of this theorem. No new comparative performance claim.

[Trust-boundary map and reproduction](clifford-byte-mathematics-phase9.md).
Use a fresh build directory by default, or a caller-controlled private
build directory with matching source/object inventory. An archive or a peer
cannot supply a precompiled object cache or choose the compiler. The
recorded hashes support replay and drift detection, not authentication.

## FAIL, OPEN and UNSUPPORTED

- Historical **Gate 4c strict containment FAIL** and **SBQ1 signed-zero
  FAIL** are unchanged. This path calls no native simulator and makes
  no general OS-containment guarantee.
- **OPEN:** refinement of Python/CPython or Rust/wire adapters to the Lean
  reference, compiled Lean behavior, build- and hash-tool correctness,
  complete proof of parser/encoder specification equivalence beyond their
  checked accepted image, formal runtime/RSS bounds, H4 complex binary64
  word/prefix correspondence, and authenticated provenance.
  A reported `VERIFIED_BY_LEAN` result still has `authenticated: false`.
- **UNSUPPORTED:** gates outside the bounded X/Z/CX/H profile; full
  enumeration, sampling proofs, cryptographic proof or authorizations,
  general JSON normalization, public registry/integration activation,
  and any extension of the original limits.

No historical files, private worktrees, defaults, limits, registry, merge or
release changed. No new wire format was added; SCW3 transport acceptance is
distinct from this composed mathematical verdict.
