# Phase 7 decision record: bounded soundness and native convergence

Base: draft PR #42 at `e7d6c2ac6198fe40cfaa1df818eac98a113f6d1e`.
The prior six phases, 204 recorded theorem declarations, eleven passing
baseline workflows, archived certificates, raw evidence and negative results
are unchanged. The work here is additive, offline research.

## PASS

- **Complete typed two-wire contract.** An accepted independently supplied
  two-wire basis-input X/Z/CX/H request and typed certificate bind the
  exact gate/query sequences and check every compact prefix, starting from
  exact initialization. Ordered signed amplitudes and dyadic marginals
  follow from the exact four-entry arithmetic trace. The checker detects a
  false intermediate phase even with the correct endpoint, and neither
  assumes valid witnesses nor imports producer verdicts. Lean 4.35.0
  accepted [the composed theorem](../research/clifford-convergence/two-wire-audit.md)
  and six supporting theorem declarations at trust zero; 13 executable
  controls passed. The proof checks each compact prefix exhaustively;
  it does not verify scalable packed update arithmetic.
- **Typed terminal reference, 1–5 wires.** Independent bounded integer
  replay plus the existing TerminalWitness theorem proves agreement of
  the represented compact state at every basis address and both ordered
  claim lists. [Kernel evidence and actual archive replays](../evidence/rust-quantum-phase7/archived-typed-lean435-linux-x86_64.json)
  cover the original 3-wire Phase 5 SCB2 and Phase 6 SCW3 archives and ten
  negative adaptations. Seven new declarations were accepted. The typed
  Lean proof starts after unproved translation, separately controlled
  by the historical decoders/checkers.
- **Projection witness mathematics.** The
  [typed projection checker](../research/clifford-convergence/ProjectionWitness.lean)
  derives independence, exact image and kernel from checked duals,
  recompositions and a checked free-coordinate partition. The accepted
  marginal theorem relates an exact coefficient fiber and squared
  amplitude mass to the claimed dyadic, including unreachable outcomes.
  It does not assume a correct rank or the derived kernel. The
  [20-declaration axiom inventory](../evidence/rust-quantum-phase7/projection-lean-4.35.0-linux-x64.txt)
  is independent of the current wire encoding. The small composed
  circuit proofs check exact finite marginal sums directly.
- **Native witness production under independent checking.** The safe,
  pinned Rust example produced v3 witnesses, never a verdict. The
  unchanged independent Python checker accepted all 19 admitted
  benchmark requests; both policy refusals held. The unchanged exact
  2,404-circuit corpus also passed the native worker plus independent
  checks locally under `-OO`: 9,872 signed amplitudes and 31,252
  marginals. Normal/`-O`/`-OO` adversaries include rehashed false
  witnesses, phase/rank/projection edits, substituted requests and
  malformed IPC. Native v3 JSON/SCW3 artifacts matched the corresponding
  Python artifacts byte for byte on the benchmark corpus.
- **Native performance, workload-dependent.** Native JSON beat each
  Python JSON baseline on 10 of 19 cases over complete stages including
  executable staging, worker startup, encoding, parsing and independent
  checking. For the 256-wire cluster the measured medians were
  177.11 ms v2 JSON, 229.83 ms Python v3 JSON, and 99.55 ms native v3
  JSON. [Raw measurements and memory notes](../evidence/rust-quantum-phase7/native-full-benchmark.md).

- **One-to-many gains on some workloads.** The [fanout report](../evidence/rust-quantum-phase7/fanout-benchmark.md)
  retains all 81,981 actual parse/replay calls, and 18 repeated expected
  refusals. Python witness JSON had lower direct total medians than v2
  JSON on 7/19, 13/19 and 15/19 cases at 1, 10 and 100 verifiers,
  respectively. At 1,000 it won 3/7 on a predeclared, family-stratified
  subset; the other 12 cases were not timed at 1,000. For the 24-wire
  dense case, 1,000 totals were 26.733 s v2 JSON, 24.751 s witness JSON,
  30.459 s SCW3. Each recipient reparses and independently verifies the
  complete certificate. This is serial in-process fanout computation,
  not end-to-end network latency or a scheduling throughput claim.

## FAIL

- Historical **Gate 4c strict containment FAIL** and SBQ1's complex
  imaginary signed-zero counterexample are preserved. No new sandbox,
  floating-point equality or H4 equivalence claim.
- **SCW3 fanout advantage not established.** It beat v2 JSON on 0/7
  cases at 1,000 verifications and each of those cases had higher
  per-recipient parse/replay cost. Size can still matter for transport;
  this benchmark counted full-copy bytes but did not time networks.
- A universal native speedup did not materialize. Seven of nineteen native
  SCW3 cases beat v2 JSON on total median; the gain on selected larger
  fixtures cannot be generalized to small requests, other hosts or formats.

## OPEN

- A formal scalable compact gate-by-gate trace checker that derives the
  exact packed transition and quadratic storage updates (particularly H
  contraction) without enumerating states. Neither complete *small*
  checker proves the full production-sized Python v3 path.
- Correspondence for request/certificate bytes, validation/budget
  semantics, adapters, CPython or Rust implementation, compiled Lean
  machine behavior and H4's complex binary64 word/prefix arithmetic.
- Authenticated provenance, authorization, portable performance and any
  integration with the private Certify architecture. Verified remains
  `authenticated: false`. Nothing was deployed or registered.

## UNSUPPORTED

This is not a general simulator, proof of sampling, new registry entry,
cryptographic proof, or authentication mechanism. No gates beyond the
existing bounded real Clifford subset, new limits, defaults, merge or
release. Prior Stim comparisons are preserved; no new Stim benchmark.

## Recommended path

[Contract and trust boundaries](clifford-convergence-phase7.md).
Keep v2 request binding and the v3 independent checker as stable review
points. Use the Lean checker as a bounded audit, not as a scalability claim.
The Rust JSON path is a measured candidate for larger offline work, not
a default or an authorization surface. Preserve SCW3 as an optional wire
experiment and measure real recipient/transport budgets before preferring it.
