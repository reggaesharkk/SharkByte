# Typed terminal amplitude witness checker

This Lean 4.35.0 executable is a narrow **mathematical** sub-contract, not the
Phase 6 Python circuit checker. Its caller fixes the final affine state
(including the signed quadratic phase) and the ordered array of basis
queries. The producer supplies candidate numerators, denominator powers,
coordinates or dual separators, and triangular independence rows.
The verifier derives, rather than assumes, independence. A coordinate must
recompose the queried point. A dual separator must pair to zero against every
column and to one against the offset-difference of the query. Every claim must
pass in order; missing and extra claims fail. The result uses the mathematical
denominator `(sqrt(2))^rank`, represented by its exponent, including for zero.

`verify_sound` connects the actual Boolean checker to the old affine
foundations' `selected` numerator at every ordered position. It checks qubit
width 1–1000, rank no larger than the width and at most 32 requested positions.
Its theorem does not assume independent columns or valid witnesses. The
representation is `BitVec` with least-significant-bit wire ordering, packed
XOR for recomposition, and upper-triangular Boolean phase evaluation;
`packedLinear_refines` proves XOR recomposition realizes the old linear
combination. Bit-vector width is part of the typed model, not a byte-parser
claim. The model permits repeated positions; the external v2 request validator
has its own stricter duplicate policy.

Separate bridges use Phase 5 theorems: a separating witness discharges the
span condition in the full rank-growing H law; a checked membership witness
finds the physical paired points for the rank-decreasing signed cancellation
law; a checked least-set pivot justifies the old split/join inverse. The
proof does not connect rewritten phase rows to the contracted phase in every
state, or compose a whole circuit trace. Projection rank and marginal
composition, serializer/parser correctness, and correspondence to the Python
and Rust implementations are not established by this model. It supplies no
authenticated provenance, H4 floating-point correspondence, or containment.

Replay from the repository root with the official Lean 4.35.0 executable:

```sh
python3 research/clifford-witness/replay.py --lean /path/to/lean
```

The driver recompiles the unmodified affine and contraction model sources
at trust 0, then compiles the checker at trust 0 and runs the executable
positive/adversarial fixtures. The evidence JSON records the exact axiom list
for each new theorem, not just the union. `verify_sound` uses `propext`,
`Classical.choice` and `Quot.sound`; there are no admitted or custom axioms.
