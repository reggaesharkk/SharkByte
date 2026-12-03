# Phase 10 hostile review: SCW3 bytes to exact signed circuit claims

Reviewed baseline: `a8bb98ef26f96c5e2eb22a964dc5f1c2c6936d3c`.

## Decision

**PASS, bounded conditional mathematical soundness.** The Lean chain proves
claims about the typed real-Clifford model when the existing SCW3 guard accepts
the retained certificate and the independently supplied expected request.
No premise assumes that a producer's phase, state, rank, marginal or amplitude
is correct. The Phase 9 model is not a proof about the Python or Rust runtimes.

**OPEN, formal interface strengthening.** The top statement exports canonical
expected-request equality and equality for independently extracted fields.
The proof-bearing accepted object separately retains the identity of the
embedded request AST and the `Scw3.validate` success equation. Extraction of
the expected request's individual ordered query coordinates, and their
equalities with the claimed query positions, are executable and checked, but
there is no separately stated general inversion theorem for validation or
for query conversion from bytes. This qualification is not a detected
runtime rebinding bug.

**OPEN, implementation and trust boundaries.** This audit does not establish
parser completeness, equivalence with every Python-admitted byte sequence,
C toolchain or runtime refinement, guaranteed resource consumption or OS
containment on all inputs, authenticated provenance, or H4 binary64 and
signed-zero correspondence. Historical Gate 4c FAIL is unchanged. The modeled
gate set is X/Z/CX/H with basis initialization, not arbitrary quantum programs
or a succinct cryptographic proof.

## Where we tried to break the chain

| Checkpoint | Hostile question | Finding |
| --- | --- | --- |
| Authoritative request | Could replacing the certificate and its seal also replace what the caller requested? | The byte adapter receives the expected request separately and matches its bytes against canonical serialization of the embedded request (the existing single trailing LF rule is applied). SCW3 validation checks schema/policy, bounded request shape, duplicate queries, and position-wise claimed coordinates. The Lean theorem does not authenticate the origin of those external bytes. |
| Retained bytes | Is “decoded” merely assumed, or could a different binary object stand for the same accepted AST? | `Scw3Correspondence.checked_parser_encoder` ties the original byte array to successful parsing and exact independent re-encoding of the AST. In particular, two accepted byte lists for the same AST must equal that one encoder output. This is an accepted-output property, not a full proof of parser completeness or a model of every tag-and-offset transition. |
| Noncircularity | Does the theorem accept a premise equivalent to valid output? | `byte_to_original_circuit` takes an `AcceptedBytes` result. Its `_ok` return equation is unused because the record's proof fields already supply actual parser/encoder, external byte equality, source extraction, and Boolean checker equalities. Those are statements about concrete executable computations, not assumptions of valid quantum results. The archived accepted controls below exercise the antecedent. |
| Literal-to-typed fields | Can the translator fabricate a coherent circuit, state or output? | `extractOriginal` reads a literal record; `CheckedBridge.FieldsAgree` independently compares typed erasure against widths, basis, ordered gates, signed outputs, query coordinates, Hadamard and query witness fields, and consistent first-occurrence projection evidence. Replay's packed final state is checked against all literal state fields. Zero amplitude is the intentional amplitude-exponent exception (raw exponent 0 versus typed common rank). Marginal nonmembership masks ignore only unmeasured physical bits, matching the projected calculation; selected projection dual rows must erase exactly. |
| Hadamard rank growth | Could wrong nonmembership select the growth branch? | The separator pairs to zero with every current column and to one with the target unit. The checker calculates both equations. Thus the unit is outside the span; the separate grow law proves independence and the pointwise raw Hadamard numerator. |
| Hadamard contraction | Could a forged direction, arbitrary pivot, wrong phase, or off-support point survive? | Membership is recomputed against the physical target unit; the pivot is checked to be the least set coordinate of the supplied direction. The reduced affine map is reconstructed using zero and unit coordinates, with an independence proof. The actual two-term contribution proves cancellation off the surviving image and the factor-of-two signed numerator on it; pivot substitution retains the restricted quadratic phase plus the specified product of affine forms. |
| Canonicalization/normalization | Could materialization change sign, coordinate order, or norm? | `NormalizeModel` and `PackedPhase` prove that finite materialization preserves offset and columns and that canonical packed quadratic coefficients evaluate to the same Boolean phase. This is separate from amplitude normalization: independent rank-`r` columns give `2^r` support points with unit signed numerators and common denominator `sqrt(2)^r`. The `ExactScale.Matches` invariant accounts for the original H-count denominator via a positive integer power of two, including contraction. |
| Signed amplitudes | Is this a probability-only test that misses sign changes? | An in-support coordinate recomposes the exact queried bitset; a dual separator proves zero outside. The phase determines the signed numerator, not its magnitude alone. The original-model output theorem keeps the negativity predicate as well as cross-multiplied squared magnitude; for a zero claim, the squared equation forces zero. |
| Projected marginals | Is a reported rank trusted; are wires sorted or available only as a set? | Typed rank checking verifies selected columns, dual identity, and recompositions; the checked partition derives the kernel and its exact fiber. Tuple position selects a specific physical wire in order, and the outcome is LSB-first in the tuple. The probability theorem sums original exact signed-square energy on the fiber; the original-model theorem separately gives zero outside the compact support. The fiber is an existential list in the mathematical statement, not a dense state enumeration in the executable checker. |
| Seal and deployment | Does a matching digest authenticate the sender or prove that the compiled process executed the source correctly? | No. The existing runner's external SHA-256 comparison protects the claimed canonical body against accidental mismatch; resealing cannot bypass the independent mathematical checks. The byte theorem concerns the Lean checker equations; compiler/runtime behavior and OS controls are separate evidence. |

The model source points in this review are
[`Scw3Mathematics`](../research/clifford-byte-bridge/Scw3Mathematics.lean),
[`CheckedBridge`](../research/clifford-byte-bridge/CheckedBridge.lean),
[`Scw3Correspondence`](../research/clifford-encoding/Scw3Correspondence.lean),
[`ScalableTransition`](../research/clifford-scalable/ScalableTransition.lean),
[`ContractionPointwise`](../research/clifford-scalable/ContractionPointwise.lean),
[`NormalizeModel`](../research/clifford-scalable/NormalizeModel.lean),
[`ProjectionWitness`](../research/clifford-convergence/ProjectionWitness.lean), and
[`OriginalSemantics`](../research/clifford-scalable/OriginalSemantics.lean).

## Independent exact two-wire control

`tools/phase10_exact_orbit_control.py` is a separate, intentionally dense
four-entry oracle. Its integer pair butterflies and gate scatter operations
do not call the compact producer or verifier to obtain an expected value.
The oracle checks the exact squared norm at every explored edge, and divides
all numerators by 2 only together with a decrease of two in the common
sqrt(2) exponent. In particular it does not merge opposite global signs.

Starting with all four basis states and closing under all eight admitted
two-wire gate instances reached **48 signed states and 384 directed
edges**, with maximum shortest witness path of five gates. The Lean byte
entry was exercised on a shortest path to each state and on a shortest
prefix followed by **every rank-decreasing Hadamard edge** (48 more records). The signed dense
state, the full compact-state expansion, four amplitude claims and all
13 ordered marginals (both complete wire orders, one-wire outcomes, and the
empty tuple) are compared without floating-point arithmetic. The existing
producer supplies inputs only; the historical Lean checker verifies the
resulting SCW3 snapshots and the historical wrapper checks the seal.
This is nonvacuity, regression and differential evidence for the two-wire
orbit, not a general theorem about Python witness production or every
ordering of gates into paths.

Raw evidence: [per-record exact rows and input hashes](../evidence/rust-quantum-phase10/independent-two-wire-orbit.json).

```sh
python3 -m tools.phase10_exact_orbit_control --lean /path/to/lean \
  --output /path/to/independent-two-wire-orbit.json
```
