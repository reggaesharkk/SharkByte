# Bool-vector affine foundations

**PASS for the stated mathematical model.** Lean 4.35.0 replayed
[AffineFoundations.lean](../../research/clifford-contract/AffineFoundations.lean)
with `--trust=0` on Linux x64. The [raw replay](affine-lean-4.35.0-linux-x64.txt)
records the module SHA-256, compiler commit, exit code, and all 59 public
theorem axiom inventories.

| Obligation | Checked statement |
| --- | --- |
| Affine model | The vector operations are pointwise Bool XOR. The linear map preserves XOR; a trivial column kernel implies unique coefficients and injective affine points. |
| Exact normalization and selected amplitudes | All coefficient words are enumerated, without duplicates, in a list of length `2^r`. An independent-column support also enumerates each point once. A selected numerator at a supported point is the recorded sign; off support it is zero. The sum of squared numerators is exactly `2^r`, the squared common amplitude denominator in the intended interpretation. |
| X, Z, CX | Full pointwise selected-numerator identities. X translates the offset and leaves columns/phase unchanged. Z XORs the affine wire value into the phase and leaves support unchanged. CX is a linear involution when its wires differ; applying it to offset and columns preserves independence. |
| Rank-increasing H | If the target basis vector is outside the span, clearing the old target bit preserves independence; appending the target unit gives another independent family. The new phase is the old phase XOR the product of the old target bit and new output bit. The selected numerator agrees with the two-input Hadamard pair action everywhere, including off-support zeros. Its intended amplitude denominator receives the additional factor of `sqrt(2)`. |
| Projection and marginals | Projection commutes with the affine support map. XOR with a witnessed coefficient translates its fiber to the kernel. With supplied independent, correct image and kernel bases, the proof constructs a bijection and derives `r = s + k`; the witnessed fiber has exactly `2^(r-s)` entries and its length times `2^s` equals `2^r`. Every fiber entry contributes one unit of squared integer mass. |

The inventory has 5 theorems with no axioms, 9 with `Quot.sound` alone, 3
with `propext` alone, 21 with `propext` and `Quot.sound`, and 21 with
`propext`, `Classical.choice`, and `Quot.sound`. No theorem depends on
admissions or native-reduction axioms.

Replay from the checkout with Lean 4.35.0:

```sh
lean --version
lean --trust=0 research/clifford-contract/AffineFoundations.lean
```

**Scope:** This module does not prove that the Python bitset solver
produces the supplied bases or the correct outside-span verdict. Its phase is
an abstract Bool-valued function; the proof gives the exact transformed phase
expression but does not refine Python's stored quadratic rows or packed
coordinate operations. Integer numerators and squared denominator powers are
formalized, without a Lean real/complex amplitude interpretation. Hadamard
rank decrease is outside this module. No sampling generator, runtime resource
budget, receipt parser, or whole implementation is certified here.
