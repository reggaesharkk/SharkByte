# Standalone Hadamard contraction model

**PASS (abstract rank-decreasing branch).** Lean 4.35.0 accepted 42 new
theorems at trust level zero. These are not a refinement proof for the
Python or Rust code, and do not affect any release or backend.

The old coefficient coordinates are Boolean functions `x`. The basis
embedding `E` obeys the affine law `E(x+r) = E(x) + E(r) + E(0)` and is
injective. For this branch the structural witness satisfies
`E(r) + E(0) = e_w` for target wire `w`; the selected coordinate `p`
satisfies `r_p = 1`. This is the span-membership/rank-decrease case, not
an assumption that the output contracts. Addition in these formulas is XOR.

- **Reparameterization.** `join_after_split` and `split_after_join`
  exhibit inverse maps between old coordinates and pairs of a free
  coordinate and one Boolean `z`. The free coordinate omits `p`;
  zero-extension and XOR by `z r` give the two original coordinates.
- **Actual phase differentiation.** `xor_square_delta` expands
  `(a + u)(b + v) + ab = uv + av + ub` over F₂.
  `term_delta` and `quadratic_derivative` lift it to an arbitrary
  finite XOR list of constant, linear and quadratic monomials. They
  construct the constant and variable list, rather than assuming an
  affine derivative. The constant is `q(r) + q(0)`.
- **Cancellation and phase.** `hadamard_cancellation` checks the exact
  two signed contributions for both input-wire orientations. Only the
  selected bit `y = q(x + r) + q(x)` survives. The surviving unnormalized
  coefficient is `2(-1)^(q(x) + E(x)_w y)`.
  `contracted_phase_quadratic` constructs a quadratic expression: the
  old phase restricted to `p = 0`, plus the product of the input-wire
  affine form and the derived selector affine form. The model takes
  the actual input-wire row as an affine-form witness; it does not
  extract that row from a packed matrix.
- **Support.** `affine_implies_wire_flip` derives the partner relation
  from the structural span witness. `support_exactly_reduced_image`,
  `surviving_coordinates_injective`, and `reduced_embedding_affine`
  show the nonzero output is exactly an injective affine image of the
  remaining coordinates. Each surviving basis has one free-coordinate
  preimage. Thus one Boolean parameter is removed without collapsing
  distinct free coordinates.

As a mathematical interpretation for a finite register of `k` independent
Boolean coordinates, the domain drops from `2^k` to `2^(k-1)` and
`2(1/√2)^(k+1) = (1/√2)^(k-1)` yields the new normalized
amplitude. The Lean file proves the parametric bijection and exact signed
integer factor, **not** a separate finite-cardinality theorem or a theorem
over a real-number implementation.

## Reproduce

From the repo root, using [Lean 4.35.0](https://github.com/leanprover/lean4/releases/tag/v4.35.0):

```sh
python -B -OO research/clifford-contract/replay_hadamard.py \
  --lean /path/to/lean-4.35.0/bin/lean
```

Optionally add `--linux-archive /path/to/lean-4.35.0-linux.tar.zst` to
verify the observed official archive SHA-256, or `--output /path/new.json`
for a new record. The driver builds a temporary `.olean`, checks the
exact inventory from `#print axioms`, rejects non-inventory diagnostics,
and checks the pinned native compiler version and commit. The
[archived Linux x86-64 replay](../../evidence/rust-quantum-phase5/hadamard-contraction-lean435-linux-x86_64.json)
includes compiler, source, archive, and `.olean` hashes and every raw
axiom line. Eight theorems have no axioms, one uses `Quot.sound`, 14 use
`propext`, and 19 use both. None uses `sorryAx`, `Classical.choice`, or
custom axioms.

**OPEN:** correspondence to the actual Gaussian solver/pivot choice,
packed bit and coefficient layout, upper-triangular normalization,
source/receipt decoders and executable verification, and runtime
provenance. The rank-increase branch, general Clifford phases including
imaginary amplitudes, and non-Clifford gates are not addressed here.
