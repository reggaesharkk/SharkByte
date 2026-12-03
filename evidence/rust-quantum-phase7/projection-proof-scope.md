# Checked rank and ordered projected marginals

**PASS for the typed Lean contract.** The
[raw replay](projection-lean-4.35.0-linux-x64.txt) records a zero exit with
Lean 4.35.0 and `--trust=0` on Linux x64, source hashes, and the 20 theorem
axiom inventories for
[ProjectionWitness.lean](../../research/clifford-convergence/ProjectionWitness.lean).
The inventories report 13 theorems with `propext` and `Quot.sound`, one
also with `Classical.choice`, and six with only `propext`. No admitted or
native-reduction axiom is used.

- `rankCheck_sound`: dimension, source-order index, GF(2) dual identity and
  per-column recomposition checks establish an independent image basis
  spanning exactly the original projected columns. The proof does not trust
  the producer's claimed rank or rerun elimination.
- `derived_kernel_exact`: the finite checker also verifies a selected/free
  partition with two-sided inverse tests. For each free index, its unit
  coefficient plus its verified correction on selected indices is a kernel
  generator. Projection onto the free indices proves independence, and
  removing the corresponding kernel combination from any kernel vector
  proves spanning. Neither kernel property is assumed.
- `checkMarginal_sound`: a bounded accepted typed state and query have
  a duplicate-free list containing exactly the coefficients that project
  onto the supplied outcome **in the supplied wire order**. The checked
  numerator and denominator power equal its squared integer mass divided
  by `2^r`, as an exact cross-multiplied identity. A positive witness uses
  the derived rank and rank-nullity; a separator proves the list empty.
- Six concrete theorem replays exercise reordered wires, zero outcome,
  a rebound claim, a false dual, a nontrivial projection kernel, and a
  forged free-index complement.

Replay from the repository root with Lean 4.35.0:

```sh
dir="$(mktemp -d)"
export LEAN_PATH="$dir"
lean --trust=0 -o "$dir/AffineFoundations.olean" research/clifford-contract/AffineFoundations.lean
lean --trust=0 -o "$dir/HadamardContraction.olean" research/clifford-contract/HadamardContraction.lean
lean --trust=0 -o "$dir/TerminalWitness.olean" research/clifford-witness/TerminalWitness.lean
lean --trust=0 research/clifford-convergence/ProjectionWitness.lean
```

**OPEN:** Byte decoding, correspondence to Python's physical-mask packing,
compact implicit selected coordinates and complement scanning, cache identity
and reuse, runtime bounds, and composition with the production checker. The
Lean checker consumes an explicit typed completion of the compact witness; a
source-to-typed encoding refinement is not part of this proof. This module
accepts a checked terminal state, not a circuit trace.
