# Phase 10 mathematical dependency audit

**PASS for the accepted Lean reference model.** I traced the retained
SCW3 witness through ordered projection, H contraction, packed phase
normalization and the original-H-count recurrence. I found no accepted-path
mathematical counterexample in those components. The result applies to
computational-basis inputs, ordered X/Z/CX/H gates and the checked terminal
amplitude and exact dyadic marginal queries. It is not a verdict about
arbitrary quantum circuits, any other implementation, or producer completeness.

## Projection, rank and wire order

[ProjectionWitness](../research/clifford-convergence/ProjectionWitness.lean#L99)
checks dual identity pairing against the actual selected columns and checks
each original projected column's recomposition. This proves independence
and exact image spanning; there is no assumption that a reported exponent is
the rank. The [derived kernel](../research/clifford-convergence/ProjectionWitness.lean#L294)
uses the checked selected/free partition: each free coordinate is corrected
by selected columns, projection onto the free positions proves independence,
and removing those free coordinates from an arbitrary kernel vector proves
spanning. For support rank `r` and image rank `p`, an attainable result has
`2^(r-p)` coefficient preimages. A separator proves that an unattainable
result has none. The [marginal theorem](../research/clifford-convergence/ProjectionWitness.lean#L404)
uses that exact fiber and the checked unit squared numerator mass per
supported coefficient, yielding `1/2^p` or `0`.

[ProjectionTranslation](../research/clifford-refinement/ProjectionTranslation.lean#L90)
takes physical dual masks and maps tuple position `i` to physical wire
`wires[i]`; the physical-rank dual round trip requires the dual vanish off the
measured set. The unmeasured bits of an outcome separator are deliberately
discarded, since the masked equations cannot see them. This exception does
not apply to original-rank coordinate witnesses. The omitted complement is
constructed and checked, not trusted. Candidate independence rows are also
regenerated and then checked; the proof does not assume that the solver
succeeds for every valid state.

A physical set can share one projection proof across opposite tuple orders.
[CheckedBridge](../research/clifford-byte-bridge/CheckedBridge.lean#L89)
compares the erased physical proof in first-occurrence order and requires
identical erasures on reuse; the ordered wire tuple and original outcome
are still checked separately for every query. A reused rank proof does not
allow a result to be rebound to a different tuple.

## Hadamard rank decrease and signed phase

[ScalableTransition](../research/clifford-scalable/ScalableTransition.lean#L303)
checks that the supplied direction really recomposes to the target unit
vector in the current ordered columns, the pivot bit is set, and all
lower coordinates are unset. The rank argument preserves independent
columns. Translation by the direction then flips just the physical target.
[ContractionPointwise](../research/clifford-scalable/ContractionPointwise.lean#L75)
proves the surviving sign and factor of two, and its off-support theorem
handles both a cancelled fiber and a physical fiber with neither old
support point. This is a pointwise theorem, not just a test of the two
signs at one representative. The rank-increase branch instead checks a
separator, retains the raw pair numerator, and adds one free coordinate.

[PackedPhase](../research/clifford-scalable/PackedPhase.lean#L101) treats
equal quadratic indices as a linear term, sorts unequal indices into upper
triangular slots and combines repeated slots by XOR. The compile and
unpack-to-terms theorems preserve phase on every coefficient, including the
global constant. [NormalizeModel](../research/clifford-scalable/NormalizeModel.lean#L20)
materializes ordered physical columns and round-trips through this
canonical phase form. It proves exact offset, column and phase agreement,
validity preservation and numerator preservation. The
[ordered replay](../research/clifford-scalable/ScalableCircuit.lean#L39)
normalizes every accepted successor and binds both terminal query families
to the same computed endpoint. These theorems are not a proof of
representation equality up to arbitrary affine reparameterization, or
of a concrete runtime/RSS bound.

## Exact scale and the claimed endpoint

[ExactScale](../research/clifford-scalable/ExactScale.lean#L9) and
[CircuitDenominator](../research/clifford-scalable/CircuitDenominator.lean#L50)
bridge exact integer numerators `F` at the original H-count exponent `h`
and the compact numerator `a` at support rank `r`. They prove a shared
nonnegative `d` with `h = r + 2d` and `F(x) = 2^d a(x)` for every physical
address. Growth leaves `d` unchanged; contraction increments it. This yields
the sign and squared-magnitude identity `F(x)^2 2^r = a(x)^2 2^h` and
[the exact marginal mass identity](../research/clifford-scalable/OriginalSemantics.lean#L59),
without evaluating a rounded square root or enumerating a dense vector in
the compact checker. Original-state zeros off the compact support are
proved separately. A canonical on-disk zero amplitude uses exponent zero;
lifting it to the typed rank denominator does not change the number.

The headline
[byte theorem](../research/clifford-byte-bridge/Scw3Mathematics.lean#L274)
has retained-byte, request, field and mathematical conclusions. Do not
attribute the advertised-state equality conjunct to that lemma alone.
[CheckedBridge.accepted_original_circuit](../research/clifford-byte-bridge/CheckedBridge.lean#L160)
proves literal raw-state equality, admitted width and exact reconstruction
for the same deterministic replay endpoint. The typed checks do not accept
a second claimed final state. The composed checker reaches those statements
without relying on a producer success flag or exponent claim.

## Independent, finite control

I ran the unchanged Python v3 producer and independent v3 checker against a
separate out-of-place integer recurrence in normal source with
`python -B -OO`. The three-wire ordered gate word was:

```text
H 2; H 0; CX 0 1; H 1; CX 0 1; H 0;
Z 2; H 2; X 1; H 1; CX 2 0; Z 0
```

The oracle starts with a unit basis vector and uses the H numerator row
`a + (-1)^output_bit b`; X/CX gather the mapped input and Z applies the
physical sign. For all eight initial basis indices and all 13 prefixes,
I compared all eight amplitudes by integer sign and cross-multiplied
squares, and all outcomes for `[]`, `[2,0]`, `[0,2]`, `[1]` and
`[2,1,0]` by integer squared-mass sums. I also checked the exact raw
squared norm, `h-r` nonnegative and even, and four first-occurrence
projection proofs for the five wire tuples.

Result: 104 accepted prefix certificates; 832 amplitudes (164 negative,
424 zero), 1,976 marginals, eight ordinary contraction witnesses
`(mask=1,pivot=0)`, and eight multi-coordinate contractions
`(mask=6,pivot=1)` at prefix 6. No mismatch. This is an independent
example-level check of the Python path. It is not a Lean kernel replay,
an exhaustive circuit test, or proof of Python refinement.

**OPEN:** formal refinement of Python, Rust, compiled Lean and platform I/O
to the checked model; formal resource bounds; coverage or completeness of
all certificate producers; and authenticated provenance. No H4 binary64,
containment, sampling, or broader gate claim follows from this audit.
