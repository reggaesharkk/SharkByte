# Phase 8 decision record: scalable typed compact soundness

Base: draft PR #42 at `df2ca4d5abe225d3beb10cb116105c1129e8d2cb`.
All seven phases, 238 recorded theorem declarations, twelve green baseline
workflows, rejected controls and historical evidence are preserved. See
[release-readiness audit](sharkbyte-native-release-readiness-audit.md).

## PASS: original-circuit soundness for the typed checker

Lean 4.35.0 trust-zero replay accepts
[`accepted_original_circuit`](../research/clifford-scalable/OriginalSemantics.lean).
Its premise is actual checker acceptance for a caller-supplied basis,
ordered gate list and ordered typed queries; it does not assume correct
producer states, valid span witnesses, correct ranks or true probabilities.
The following chain is connected:

1. Exact rank-zero computational-basis initialization. Each hint is consumed
   by the corresponding gate, with missing or extra hints refused.
2. [Checked X/Z/CX/H](../research/clifford-scalable/ScalableTransition.lean)
   preserves independent columns. H decides growth by a verified separating
   row or contraction by recomposition and a verified least set pivot.
   A rank-decreasing H evaluates its new affine embedding on zero and its
   coordinate unit directions only. The signed pointwise result includes
   both the survivor factor of two and zero off support.
3. [Packed phase compiler](../research/clifford-scalable/PackedPhase.lean)
   proves bounded LSB coefficient storage, strict upper-triangular phase,
   and the pivot-restriction plus affine-product phase substitution,
   including the global sign. Each successful reference transition
   re-packs and materializes its state; it doesn't keep a state-vector
   or an unbounded symbolic history of phase expressions.
4. [Ordered circuit induction](../research/clifford-scalable/ScalableCircuit.lean)
   ties both terminal query families to the **same** recomputed final
   model; marginal query proofs have a dependent spine with exact dimensions
   and order. Rank witnesses use checked dual/recomposition/partition data.
5. The physical, mathematical exact denominator grows once per H. The
   compact rank and numerator are connected by an integer scale
   $2^d$, where $h=r+2d$; growth keeps $d$, contraction increments it.
   [Original semantics](../research/clifford-scalable/OriginalSemantics.lean)
   proves signed equality via sign and square scaling, exact terminal
   dyadic sums on the requested fibers, and zero outside support.
   Pointwise basis functions and fiber lists in the **proof statement**
   are semantic objects, not dense enumeration by the checker.

[Exact kernel inventories and executable controls](../evidence/rust-quantum-phase8/scalable-original-lean435-linux-x86_64.json).
The main theorem uses only `propext`, `Classical.choice` and `Quot.sound`.
Executable controls include an 80-wire case, a typed rendering of the
archived Phase 6 SCW3 request and witnesses with checked auxiliary proof data,
and rejections for wrong binding, H branch, rank witness, phase and claim.

## PASS: existing wire and native research, separate scopes

- [Independent Lean SCW3 replay](../research/clifford-encoding/README.md)
  accepts the actual unchanged archived Phase 6 bytes against the separately
  supplied archived request. Sixteen mutations reject; resealed bad math
  can pass **transport** checking, as intended. The typed mathematical
  fixture is a separate rendering with extra independently checked proof
  fields. Neither operation proves the bytes-to-typed mapping or SHA-256
  implementation; no new wire format was added.
- [Packed producer experiment](rust-clifford-packed-experiment.md) keeps the
  original producer, frame, request pin and independent checker. All 19
  admitted corpus cases still match exact native/Python certificates; both
  original resource refusals hold. Additional seeded width-boundary controls
  matched, and the optimized build passed the full 2,404-circuit exact oracle
  locally under `-OO` ([raw control evidence](../evidence/rust-quantum-phase8/optimized-exact-linux-x86_64.json)).
- [Complete profiling and raw samples](../evidence/rust-quantum-phase8/native-pipeline-profile.md):
  seven modes and seven balanced trials; no timed stage or independent check
  removed. Packed versus original native complete medians improved on 12/19
  JSON cases and 7/19 SCW3 cases; median case ratios 0.986 and 1.036. The
  256-wire chain JSON pipeline measured 177.83 → 150.25 ms; independent
  replay still took 130.13 ms in the packed path. These are single-host
  observations, not guarantees. The larger worker binary can cost more
  to stage; isolated process windows are not Rust CPU time.

## FAIL / negative results

No broad end-to-end native optimization win. Compact typed proof acceptance
does not establish OS containment or restore historical numerical failures.
Gate 4c strict containment remains **FAIL**; the historical SBQ1 signed-zero
counterexample remains on record. There is no new Stim speed claim.

## OPEN / UNSUPPORTED

No formal connection from the existing wire decoder, adapter, runtime budgets
or Python/Rust production implementations to the Lean theorem. The typed
reference checks coefficient slots instead of amplitudes; no formal time
or memory complexity bound, or cross-platform proof runtime measurement,
is claimed. H4 word/prefix correspondence, authenticated provenance,
compiled-executable refinement and private Certify integration remain open.
Unsupported: full vector expansion as a feature, non-X/Z/CX/H gates,
sampling certificates, general sandboxing and cryptographic proof status.

**No change to defaults, public limits, registry, merge, release, or private
worktrees.** The review candidate is the unchanged offline Python v3 JSON
path with conservative scope, not the optimized experiment as a new default.
