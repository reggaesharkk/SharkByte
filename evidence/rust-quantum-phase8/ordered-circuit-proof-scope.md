# Ordered scalable circuit composition

**PASS for the typed symbolic checker.**
[OrderedTerminal.lean](../../research/clifford-scalable/OrderedTerminal.lean)
and [ScalableCircuit.lean](../../research/clifford-scalable/ScalableCircuit.lean)
replay under Lean 4.35.0 with `--trust=0`. The
[raw record](ordered-circuit-lean-4.35.0-linux-x64.txt) lists source hashes,
the clean prerequisite rebuild order, and nine inventories. All nine
theorems use only `propext`, `Classical.choice`, and `Quot.sound`.

- `initial_numerator` ties rank-zero initialization to the exact requested
  basis point: numerator +1 at that point and 0 elsewhere.
- `runStep_sound` checks each witness against the actual current rank and
  requested gate. H-contraction payloads are range-checked before conversion
  to the typed direction and pivot. It invokes the executable transition's
  soundness theorem, not a trusted success flag or an assumed transition.
  The accepted successor is normalized into canonical phase terms and
  materialized columns before proceeding. `normalize_action` proves that
  this change preserves the checked pointwise gate relation.
- `replay_sound` requires exactly one hint per gate, preserves validity,
  and composes the pointwise actions over the exact input gate list. Missing
  and extra hints are rejected, and the transcript cannot substitute its
  own sequence. Gates and Hadamards are capped by the outer checker.
- `terminalCheck_sound` checks both query families on one packed state.
  Marginal proofs are indexed by the exact ordered request list, including
  wire order and outcome; amplitude claims pair positionally with the exact
  ordered point list. The model theorems transport both families' results
  through the proved pack/phase correspondences.
- `circuitCheck_sound` computes the final model from the supplied basis
  and ordered gates, constructs its terminal packed representation without
  accepting a second claimed state, and proves that both query families
  concern that same final model.

The executable checker uses affine columns, bit-vector witnesses and
Boolean-quadratic terms, not dense state-vector expansion. The statements
use a noncomputable selected-numerator function as the mathematical meaning
of a model; it is not called by the executable checker.

**OPEN for this module:** untrusted bytes or JSON to typed inputs, packed
Python interpreter refinement, certificate compatibility, and concrete
bit-operation, memory, or wall-clock bounds. Typed admission caps and
per-step canonicalization do not by themselves establish those bounds.
