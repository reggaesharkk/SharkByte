# Phase 7 offline compact contract convergence

The installed SharkByte behavior is unchanged. The public v2 request, JSON
v1/v2/v3 and SCB2/SCW3 certificates retain their existing meanings and limits.
The research producer is not an enabled backend and cannot verify, authorize
or attest its own output.

## Acceptance and trust

The authority is the caller's independently retained v2 request: version,
policy, initial basis, exact ordered X/Z/CX/H gates, exact ordered amplitude
addresses and exact ordered terminal wire/outcome pairs. An untrusted
producer (Python or Rust) proposes the unchanged v3 certificate: exact
packed affine terminal state, one span witness per H, signed amplitude and
probability claims, and projected-rank dual/spanning witnesses. The
[existing independent v3 checker](clifford-witness-v3.md) checks shape, seal,
request equality, full replay and all mathematical equations. A seal inside
an untrusted artifact cannot authorize a different request or fix bad math.
Physical bit zero remains the least significant bit. Global phase matters
for signed amplitudes; terminal marginal claims are nonnegative dyadics.

The native adapter requires a separately selected executable SHA-256 and
checks staged executable bytes, uses bounded request/response, and applies
the existing scoped process cleanup and an I/O/exit deadline. The pin does
not attest the publisher, dependencies or host. Cleanup is not a general
sandbox, and historical Gate 4c strict containment still **FAILS**.
The adapter's output is a sealed *proposal*, not a verdict. Consuming newly
produced or transported output always requires the independent verifier
against the expected request. Successful verification remains unauthenticated.

Example (once the worker digest has been independently selected):

```sh
python -m tools.produce_clifford_native request.json --worker ./clifford_witness_native \
  --worker-sha256 "$approved_sha256" --format binary --output candidate.scw3
python -m tools.clifford_witness_v3 verify request.json candidate.scw3 --format binary
```

## Private-to-the-experiment transport

SCWR and SCWS are additive worker IPC, separate from persisted SCW3. They
are not a new public contract. Width means the number of bytes needed for
the request's qubit count; little-endian words are padded only with zeros.
Both begin with four magic bytes and the 32-byte canonical expected-request
SHA-256 (the worker echoes it; it cannot attest it). SCWR continues with
four little-endian u16 counts (width in qubits, gates, amplitudes, marginals),
the initial basis, the ordered gate records (u8 operation: H=0, X=1, Z=2, CX=3; then two u16 wires,
unused operand 65535), the amplitude addresses, and each ordered marginal's
u16 wire count, u16 wires and fixed-width outcome. There is no trailing
data. Bounds: 256 KiB, 1–1,000 qubits, 4,096 gates, 1,024 H gates and at most
32 queries of either kind under the already-existing v2 request policy.

The SCWS body starts with u16 rank, u8 global phase, offset, columns,
linear phase and upper-triangular quadratic rows. It then contains
one witness per H gate, one witness plus signed i8 sign and u16 exponent
per requested amplitude, and a u16 count of distinct projected wire masks.
Each projected-rank block in first-use mask order contains a u16 rank,
selected u16 indices, fixed-width duals and dependent coordinates.
Each ordered probability ends with a witness, u8 numerator and u16
denominator exponent. A witness is a u8 kind and fixed-width mask.
The adapter rejects excessive output, invalid counts/width/padding, wrong
binding and trailing data before sealing. The 2 MiB cap and the Rust
16-million logical-work budget are not elapsed-time or RSS guarantees.
The producer retains pivots where ordered columns still apply, appends for
compatible H growth, and invalidates on destructive updates.

## Three distinct formal scopes

1. **Two-wire typed prefix contract**:
   [exact checker, theorem and replay](../research/clifford-convergence/two-wire-audit.md).
   The caller's request is bound, and every supplied compact prefix (including
   initialization and terminal state) is exhaustively checked against an
   independently calculated four-entry exact integer recurrence. This covers
   X/Z/CX/H and rank changes, and returns ordered exact signed amplitudes
   and marginals; wrong intermediate state can be rejected even when the
   final answer is correct. The proof covers a bounded typed contract,
   not the scalable packed update implementation.
2. **Small archived terminal audit**:
   [ArchiveContract](../research/clifford-convergence/ArchiveContract.lean)
   proves `archive_verify_sound` (typed binding, independent compact columns,
   signed full state and ordered claims) and
   `accepted_compact_at_every_basis` (pointwise signed scaled equality of the
   represented state with exact circuit replay). It uses the Phase 6
   `TerminalWitness.verify_sound` for typed packed columns, phase and
   amplitude witness checking. Limits: 1–5 qubits, 64 gates and 32 of
   each claim, distinct from the inactive scalable Python certificate.
   It uses full enumeration, **not** general compact transition proof.
   The [archive replay driver](../tools/replay_clifford_convergence_archives.py)
   reads the unchanged example SCB2/SCW3 and independently supplied v2
   requests, checks them with their historical Python verifiers, and adapts
   those exact records into typed Lean inputs with auxiliary full witnesses.
   Both 3-qubit archives pass actual Lean execution; ten negative controls
   reject. The adapter translates zero numerators to the typed model's
   common denominator without changing their meaning. Python deserialization
   and the translation are **not** formally refined; the Lean execution is
   controlled `--run`, not a machine-code correctness theorem.
3. **Projection witness laws**:
   the separate typed spanning/dual/partition model verifies rank and its
   dyadic fiber semantics. It is not a proof of the current v3 projection
   byte format. The bounded complete proofs above check marginals directly
   via exact finite sums, independently of the producer's rank assertion.

All new theorems must have trust-zero Lean 4.35 replay and exact axiom
inventories; the composed statements do not assume the correctness of
producer-proposed intermediate states, witnesses, or verdicts.

## Integration decision

Candidate for future *review*, not activation: keep the immutable v2 request
interface, explicit unauthenticated independent v3 receipt, and the bounded
Lean checker as a shadow audit. Native Rust can generate proposals for
independent checking. JSON is the current latency candidate for native
generation; keep SCW3 as an optional size/transport experiment. Do not
treat the native pin as identity, the Lean checker as byte/production
refinement, or the shape-checked response as authorization. None of this
touches the private Certify architecture or deploys an integration. H4
complex binary64 word/prefix correspondence, general scalable refinement,
authenticated provenance, and strict containment are not established.
