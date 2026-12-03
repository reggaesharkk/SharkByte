# Packed phase correspondence

`PackedPhase.lean` links the stored `TerminalWitness.State` bit masks and
strict-upper-triangular quadratic rows to the previously checked monomial
semantics. The correspondence covers the constant bit (global amplitude
sign), the linear mask and every off-diagonal coefficient. Compilation XORs
duplicate monomials, maps a diagonal product to a linear term, and stores an
unordered off-diagonal product only at its canonical upper-triangular slot.
`compile_canonical` proves every other row bit is zero. `toTerms_phase`
reads the old representation; `compile_phase` checks the reverse semantic
direction, without asserting a roundtrip for arbitrary noncanonical padding.

`contractPacked` executes the existing symbolic H contraction on this
representation: restrict the old polynomial to pivot zero, compute and
multiply the two affine forms, reindex surviving coordinates, and compile the
result into concrete bit-vector rows. The resulting evaluation is the old
`contractedPhase` by `contractPacked_phase`. The caller provides the free
coordinate map and input-target form; checking physical membership and the
least-set pivot, and deriving that form from the physical map, are obligations
of the transition layer. The generic theorem does not assume the truth of
the producer's output phase. The three-coordinate executable middle-pivot
control has nonzero global, linear, and quadratic bits, and includes
diagonal absorption and duplicate cancellation.

These functions work over explicit coordinate and coefficient lists and do
not enumerate computational basis states. They are a polynomial-size Lean
reference, not a performance claim: the simple compiler can rescan terms
for each coefficient and the intermediate product can contain quadratic
many terms. This is not a refinement theorem for the optimized Rust or
Python algorithms, for decoding certificate bytes, or for compiled binaries.
The kernel accepts the exact source with Lean 4.35.0 at trust zero.
