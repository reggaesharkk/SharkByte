# Phase 6 decision record: proof-carrying compact computation

**Draft experiment only.** Base: [Phase 5 `b2b417a8`](https://github.com/reggaesharkk/SharkByte/commit/b2b417a8c387d99ec1aaa57d64ff01f95635f1fa).
All five phase records, their 188 recorded model theorem entries, ten
successful baseline workflows, and all historical sources and failures are
preserved. No default, opt-in production backend, public limits, capability
registry, private contract, merge or release changed.

## PASS

- The [inactive v3 contract](clifford-witness-v3.md) binds the caller's exact
  v2 request and reconstructs the complete ordered X/Z/CX/H gate trace.
  It verifies member coordinates by recomposition, nonmembers by a
  separating linear functional, and projection rank by both independent
  dual pairing and spanning evidence. Full affine/support independence
  follows inductively from basis initialization and the checked transition
  equations; it is not taken from a rank field. Signed phases are
  independently computed. The checker does not eliminate a basis or run
  the producer. No public authentication is provided.
- Additive canonical SCW3 and v3 JSON. Archived JSON v1, JSON v2 and SCB2
  are unchanged. Normal, `-O` and `-OO` reject forged, freshly rehashed
  claims, incorrect ranks/duals and phases, false separation, missing
  transitions, substituted requests and malformed framing. Small exhaustive
  and seeded controls reproduced **9,872 signed amplitudes and 31,252 exact
  marginal probabilities across 2,404 circuits per mode** with the Phase 3
  integer oracle. [Raw exact check](../evidence/rust-quantum-phase6/exact-crosscheck.jsonl).
- **Formal, narrower typed scope:** Lean 4.35.0 accepted a composed
  terminal signed-amplitude checker soundness theorem at trust zero.
  From a caller-supplied typed affine model and ordered queries, accepted
  certificates give exactly the model's signed amplitudes; the checker
  derives column independence from a checked triangular dual and proves
  packed XOR/coordinate correspondence. It does not assume independence
  or the correctness conclusion as input. The new H branch bridges and
  executable Lean example are separate from the Python integration.
  The replay inventories 16 new theorem declarations and 12 executable
  controls. The main theorem uses only `propext`, `Classical.choice`, and
  `Quot.sound`. [Formal sources and replay](../research/clifford-witness/).
- **Measured checker gain, not pipeline gain:** All 19 admitted Phase 5
  cases matched exact final state and requested answers in all three modes;
  both original refusal controls remained refusals. V3 JSON and SCW3 each
  had a lower median checker time than v2 JSON on all 19 cases in this
  Linux x64 measurement. For the 256-qubit cluster, v2 / v3 JSON / SCW3
  checker medians were 85.68 / 76.31 / 74.02 ms.
  [All cases, raw evidence and memory](../evidence/rust-quantum-phase6/witness-benchmark.md).
- **Packed Rust basis reuse, scoped:** Safe isolated incremental elimination
  with identical packed input and independently expected outputs measured
  1.84× faster in the 1,000-wire monotone growth fixture and 1.14× in the
  fixture with two resets. It does not run the certificate path; query work
  was unchanged. [Raw Rust trials, toolchain and hashes](../evidence/rust-quantum-phase6/kernel-incremental.md).

## FAIL / not established by the measured design

- **Broad total-latency reduction:** Measured producer + encode + parse +
  checker wall medians improved only **2/19** for witness JSON and **0/19**
  for SCW3. The 256-qubit cluster totals were 179.21 / 232.25 / 236.33 ms.
  Producer witness construction and encoding costs outweighed the lower
  checker median. Stage medians were not added to infer totals.
- **Smaller than v2 JSON across the corpus:** Total complete artifacts were
  244,984 B v2 JSON, 397,489 B witness JSON, 259,121 B SCW3. SCW3 cut
  witness transport size by 34.8%, but was 5.8% larger than v2 JSON in
  aggregate. This is not a new SCB2 comparison. Rust reuse did not speed
  up the two measured reset transitions themselves.
- **Historical Gate 4c strict containment: FAIL.** Also preserve the
  historical SBQ1 complex signed-zero counterexample. This phase changes
  neither result and makes no general sandbox claim.

## OPEN

- Composed refinement for the **full** v3 Python contract and binary
  decoder, including all prefix transitions, projection marginal
  checker, stored phase substitutions, budget/framing, and any Rust
  implementation. The accepted Lean terminal theorem does not prove
  a specific implementation or automatically derive projections.
- A complete Rust witness producer on the original corpus with an
  independent checker and full pipeline timing; the native experiment
  is a bounded component, and the complete paired run is Python.
  Incremental deletion/column-order change without rebuilding, portable
  performance, and faster rank-proof production remain open.
- Authenticated provenance, authorization and any private Certify
  integration. `authenticated: false` remains explicit.
- H4 correspondence, including complex floating-point signed-zero word
  identity and prefix error accounting. Exact real-state semantics do
  not demonstrate any of those properties.

## UNSUPPORTED

The v3 contract accepts only its existing bounded X/Z/CX/H basis-input
subset and ordered terminal amplitude/marginal claims. Other gates,
full-state enumeration, sampling certificates, general sandboxing and
cryptographic proof status are not features. Phase 5 Stim comparisons are
preserved as separate simulation measurements; Phase 6 does not rerun
Stim or establish simulator-wide superiority.
