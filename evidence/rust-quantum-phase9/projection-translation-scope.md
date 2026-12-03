# Physical-to-ordered projection witness translation

**PASS for the typed adapter and checked terminal auxiliary.** The
[replay](projection-translation-lean-4.35.0-linux-x64.txt) rebuilt the
prerequisites and
[ProjectionTranslation.lean](../../research/clifford-refinement/ProjectionTranslation.lean)
with Lean 4.35.0 and `--trust=0` on Linux x64. It records 16 axiom
inventories: nine list `propext` and `Quot.sound`, six add
`Classical.choice`, and one lists only `propext`. No admission or
native-reduction axiom appears.

- `translate` uses the selected indices in source order, consumes
  nonbasis coordinates in ascending original-index complement order,
  and fills the implicit selected-coordinate unit words. It computes
  the missing free index map and checks its two-sided partition equations
  before returning it. No caller-supplied complement is trusted.
- Rank duals are checked for physical width and for no bits outside the
  requested mask. `orderedPacked_bit` identifies each packed tuple bit
  with its exact physical input bit. `rank_dual_roundtrip` proves that
  scattering a masked rank dual back to physical wires recovers the exact
  input bit vector, including an unsorted query order.
- A membership witness uses the full original rank's coordinate bits.
  A physical separation witness is projected into the given tuple order.
  Unmeasured separator bits are discarded because they do not participate
  in the physical masked equations, unlike the explicit no-extra-bits
  condition for rank duals.
- `deriveDuals` deterministically proposes triangular terminal rows.
  `deriveDuals_sound` proves that every returned row set has passed
  `TerminalWitness.independentCheck` and establishes column independence.
  Neither successful elimination nor the candidate builder is a proof
  premise.
- `translatedMarginal_sound` preserves the exact input dyadic claim
  fields and invokes the typed marginal checker theorem for the supplied
  request. It requires actual accepted checks, not a producer verdict.

The executable examples cover reordered wires, omitted complement indices,
out-of-mask rejection for rank duals, discarded unmeasured separator bits,
independent and dependent terminal columns, an accepted translated marginal,
and an empty-width query.

**OPEN for this module:** Universal completeness of the candidate row
search, cost and memory bounds, full Python-to-Lean algorithm equivalence,
SCW3 parser/digest binding, and whole-certificate composition. These are
separate from the local translation and checker soundness results.
