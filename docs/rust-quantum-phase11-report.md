# Phase 11 terminal decision: external request closure and review freeze

Phase 11 adds a research interface, proofs, diagnostic measurements, and
an offline review index. It starts at
[`697cf77a8ab744303866237ff5334cb7ddedfc54`](https://github.com/reggaesharkk/SharkByte/commit/697cf77a8ab744303866237ff5334cb7ddedfc54)
in draft [PR #42](https://github.com/reggaesharkk/SharkByte/pull/42).
All historical sources and results are unchanged. The ten-phase baseline
retains 343 recorded declarations, 15 green workflows, 19 reproduced
Lean objects, 242 matching printed axiom entries, and the 264-file
review packet. The practical candidate remains the **existing Python
v3 JSON offline verifier**. Review the Lean SCW3 verifier separately.

## Terminal decisions

| Decision | Exact boundary |
|---|---|
| **PASS: checked external interface** | Acceptance by the additive Lean `acceptExternal` yields canonical expected-byte identity, reconstructed literal fields, policy admission, exact typed projection and ordered results, and original-circuit semantics tied to the one literal terminal state. |
| **PASS: isolated checker refinements** | Whole-word equality preserves the frozen single-amplitude checker Boolean on all inputs. Reusing the typed, independently computed replay value preserves the entire frozen checked bridge Boolean and does not trust an advertised state or omit terminal checks. Both are inactive. |
| **PASS: reproducibility** | Lean 4.35.0 at trust zero; fresh objects, exact theorem/axiom output, unchanged archive, and fixed acceptance/refusal controls. The Phase 11 packet extends rather than replaces the Phase 10 manifest. |
| **FAIL: broad practical Lean performance** | Phase 10 timeouts remain valid negative evidence, not mathematical rejections. Phase 11 directly identifies first-replay timeouts before terminal witness preparation on difficult admitted cases. The tiny kernel measurement does not reverse the end-to-end result. |
| **FAIL: historical Gate 4c containment** | Strict OS containment was not established. No Phase 11 change claims otherwise. |
| **OPEN** | Completeness of the additive checked interface relative to all inputs accepted by historical checkers; universal parser specification/refinement; independent whole-executable CPython, Rust, and Lean compiler/runtime correspondence; end-to-end optimization and performance/resource bounds; authored or authenticated provenance; H4 word/prefix correspondence. |
| **UNSUPPORTED** | General quantum circuits, new gates or formats, mid-circuit measurements, dense state enumeration at the compact qubit limit, floating-point bit equivalence, cryptographic proof or attestation, runtime sandboxing, and integration authorization. |

## Theorem: the precise interface closure

The exported Lean theorem is
`SharkByte.ExternalSoundness.external_request_original_circuit`, in
[ExternalSoundness.lean](../research/clifford-interface/ExternalSoundness.lean).
Its statement is:

```lean
theorem external_request_original_circuit {raw expected : ByteArray}
    {a : ExternallyAccepted raw expected}
    (_ok : acceptExternal raw expected = .ok a) :
    ExternalConclusions a
```

The accepted record contains the real historical `acceptBytes` and new
`ExternalRequest.bind` success equations. It has no assumed mathematically
correct circuit, checked producer verdict, valid unexamined witness, or
assumed decoder correspondence. The equation in the statement describes
the entry point; the proof reads its proof-bearing accepted record.
`acceptExternal` calls the unchanged reference first and adds a deterministic
field/validator cross-check. It is not substituted into any existing
runner. Inversion here is **checked inversion**: it certifies exactly what
was accepted by that new entry point, not completeness for an arbitrary
legacy decoder or JSON parser.

- **External bytes → literal and policy:** the decoded embedded request
  equals the exact reconstructed request record. Its canonical serialization
  equals the independently supplied expected bytes after the existing optional
  one-LF rule. The original transport and request-shape checks still succeed.
  Policy and schema are exact strings. A separate checked inversion exposes
  width, basis range, gate/H and query caps, admitted gate names/arity,
  distinct/bounded wire operands, unique ordered requests, amplitude bounds,
  and outcome width.
- **Literal → typed fields and results:** the register width, basis word,
  all ordered gate operands, every amplitude position, and each marginal
  tuple and outcome agree with the typed values. Optional list indexing
  covers out-of-range positions; wire extraction is also pointwise inside
  each marginal. Ordered emitted claim keys equal the external lists.
  `FieldsAgree` and the original-state theorems relate the emitted signed
  numerators and exponents and the dyadic claims to the exact circuit.
- **Same terminal state:** `byte_to_original_circuit` supplies the
  original exact gate semantics, including signed amplitudes and marginal
  results; `CheckedBridge.accepted_original_circuit` supplies literal
  terminal-state equality, bounds and packed-state reconstruction. The
  Phase 11 theorem equates the two dependent endpoints by determinism of
  the actual `replay`. In particular it does not simply join theorems that
  each produce a potentially unrelated end state.
- **Outside the theorem:** mathematical soundness is not a SHA-256
  implementation theorem, parser completeness, OS enforcement, compiler
  correctness, resolver policy, or provenance. The host compares the seal
  with the canonical record; a producer can always reseal a false record,
  which still must pass mathematical checking. No verifier claims
  `authenticated:true`.

The [fresh kernel report](../evidence/rust-quantum-phase11/clean-interface-lean435-linux-x86_64.json)
has executable commands, theorem statements, compiler/source/object hashes,
axiom inventory, per-process timing/RSS and the finite replay logs. That
fresh run printed 15 Phase 11 axiom inventories in addition to the 242
historical entries, took 24.97 s overall, and saw a maximum waited-child
RSS of 1,666,220 KiB (an observation, not a bound).
The consolidated theorem's exact axiom inventory is `propext`,
`Classical.choice`, `Quot.sound`. No custom axiom or admission is used.
The separate Phase 11 kernel/refinement statements and inventories are
also printed there.

## Reproducibility and finite controls

The published Phase 9 objects are not reused. The clean driver recreates
the imported modules in a fresh private temporary build and compares 19
historical objects and 242 historical axiom entries exactly. The unchanged
archive reproduces its record and certificate identities. The Phase 11
runner checks the explicit archive field projection and 37 finite cases:
4 accepted, 32 refused by Lean, and 1 stale-seal refusal at the host
integrity check. It extends the historical fixed corpus with controlled
register, basis, gate-order, marginal-list, wire-tuple, marginal-outcome
and policy substitutions, plus the positive no-LF control. The stale-seal
split is intentional: it demonstrates that the mathematical result and
the host's seal check are different contracts. These are bounded offline
tests, not a proof of absence of defects or a containment exercise.

The existing Python v3 JSON CLI alone replays the same archived request and
JSON certificate under normal Python, `-O`, and `-OO`, with the same
exact digest and `authenticated:false`. The existing Python local
Clifford/SCW3 unittest patterns ran 50 tests under `-OO`: 45 passed,
five optional native integration tests skipped. Prior four-platform observations
are not replaced by an assertion of new cross-platform Lean validation.
The local formal evidence is Linux x86-64.

## Performance and safe reuse

The [packed comparison note](../research/clifford-interface/PACKED_KERNEL.md)
reports 63 equal-output paired samples. In one compiled Linux x86-64
kernel microbenchmark, the median per-comparison time for equal 1,000-bit
words was 288,355 ns for the frozen per-bit scan and 53 ns for the
whole-word candidate. Both sides check output and share loop/call
overhead. This is not a ranking of verifiers, a CPython or Rust
refinement, or a claim that equality dominates Lean's full cost.

The [stage profile](../evidence/rust-quantum-phase11/profile-lean-stages-linux-x86_64.json.gz)
measures eleven selected cases, not another full-corpus throughput
benchmark. Four valid cases completed, both historical refusal controls
were refused by producer admission, and five valid cases timed out in
the *first* transition replay under an 18-second diagnostic deadline
(chain64, dense24, contraction64, mixed192, signed120).
The separate sparse signed 1,000-qubit GHZ completed: first transition
replay 2,479.6 ms, final bridge 3,010.2 ms (includes another transition
replay and terminal checks), terminal dual derivation 65.3 ms, projection
and marginal preparation 5.2 ms, packing and state binding 0.8 ms.
The final bridge time is a direct observation rather than an inferred
replay split. A second full reference evaluation is an untimed-by-section
parity guard (logged separately); it is not part of the per-stage
breakdown. First-replay timeouts cannot be fixed merely by removing the
second replay or reusing terminal projection information.

The frozen preparation and final bridge each call the same transition
replay with identical typed inputs. The inactive
[ReplayReuse.lean](../research/clifford-interface/ReplayReuse.lean) factors
only that call behind a subtype indexed by the exact basis, ordered gates
and ordered hints. Its proof is equality to the independently computed
replay, not a producer-supplied state hash. The actual width, FieldsAgree,
state and terminal checks remain identical. It is a source-level
correspondence, not a new byte entry point or a measured end-to-end
optimization. Whole-checker integration and a directly measured complete
performance comparison remain open.

See the [reviewer README and abstract](../research/clifford-interface/README.md)
for reproduction commands, [prior evidence ledger](sharkbyte-native-release-readiness-audit.md)
and [Phase 10 report](rust-quantum-phase10-report.md) for earlier negatives,
and the [review deltas](../evidence/rust-quantum-phase11/review-delta.json)
for the exact additional source and artifact hashes. No independent
external peer review is implied. No default, limit, registry, historical
source, draft status or release state changed. This is the terminal
checkpoint for independent review, not an integration recommendation.
