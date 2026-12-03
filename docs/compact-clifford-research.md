# Offline compact Clifford computation

This is a public research experiment, not an installed SharkByte backend,
new public limit, or native capability. It admits only real X, Z, CX, and H
unitaries from a computational-basis state. The simulator and checker are
separate implementations. Existing SBQ1, SBB2, matrix/exact verifiers,
H3/H4 evidence, and the historical Gate 4c strict-containment **FAIL** are
unchanged.

## Established setting

Gottesman–Knill explains why stabilizer circuits, including this subset, can
be simulated without listing a dense state. This experiment uses the affine
support and quadratic phase form for a **real** stabilizer state, not a new
stabilizer theorem. For context see [Gottesman's stabilizer formalism](https://arxiv.org/abs/quant-ph/9807006),
[Aaronson–Gottesman's tableau algorithms](https://arxiv.org/abs/quant-ph/0406196),
[Dehaene and De Moor's quadratic-form representation](https://arxiv.org/abs/quant-ph/0304125)
and [Gidney's Stim simulator](https://doi.org/10.22331/q-2021-07-06-497).
The Stim timings compare equivalent supported tasks, not independent
certificate verification or absolute phase recovery by Stim.

## State and transitions

An n-wire state is specified by an offset `v`, k independent binary
columns `B`, and a quadratic Boolean form `q` with its **constant**
term. Its amplitude at `v ⊕ Bu` is `(-1)^q(u)/(√2)^k`; all other
amplitudes vanish. An X xors an offset bit. CX applies its binary linear
map to the offset and each column. Z xors the corresponding affine wire
form into the phase. Global sign can affect exact amplitude equality
while leaving every terminal probability unchanged.

For H on wire t, let `s(u)` be the old target bit. Its contribution to
new output bit `b` multiplies phase by `(-1)^(s(u)b)` and amplitude
by `1/√2`. Clear the old target wire in the support and ask whether
the old basis span contains `e_t`:

- If not, target-clearing is injective on parameters. Append free bit
  `b` and its column, add phase `s(u)b`, and increment rank.
- If `Br=e_t`, the relation `r` is unique. Choose the least set
  coefficient of `r` as pivot, and write the old parameters as
  `u=y⊕zr` with the pivot of `y` zero. Then
  `q(y⊕zr)=q(y)⊕z(α⊕λ(y))` where
  `α=q(r)⊕q(0)` and `λ` is the polar form against `r`.
  Also `s(y⊕zr)=s(y)⊕z`. Summing `z=0,1` cancels
  unless `b=α⊕λ(y)`; there the contributions add. Substitute that
  affine output bit and use phase `q(y)⊕s(y)b`.
  The multiplicative factor `2/√2=√2` corresponds to a rank decrease
  by one. Projected nonpivot columns remain independent by uniqueness
  of the kernel relation.

All these transitions use bits and signed integer/dyadic expressions.
No binary64 approximation participates. This derivation does not prove
that either implementation refines a Lean model at the code level.

## Separate operations and limits

| Operation | Compact method and admission |
| --- | --- |
| State build | 1–1,000 wires, at most 4,096 gates and 1,024 Hadamards, plus explicit producer/checker work budgets. Store at most n n-bit columns and an upper-triangular quadratic phase. Some dense-work cases inside the shape maxima can still be refused. |
| Selected signed amplitude | Solve `Bu=a⊕v`. Absent basis gives 0; otherwise evaluate the sign and report the common denominator exponent. No dense state. |
| Selected terminal Z probability | Project the offset and basis onto ordered queried wires. Inconsistent outcomes have probability 0; otherwise each projected outcome has `1/2^r` for projection rank r, since all solution fibers have the same size. Phase is irrelevant for this particular measurement. |
| Terminal Z sampling | Choose uniform bits for a basis of the projected support using a seeded Python PRNG. At most 1,024 shots. Samples are not themselves proof of probability or randomness; no mid-circuit collapse, feedback, or authenticated RNG is claimed. |
| Explicit enumeration | Sparse support requires rank ≤10; dense state requires n ≤10. A rank-1 state on 1,000 wires has two support entries, but a rank-1,000 state has `2^1000` support entries. The compact representation never enumerates the latter. |

The producer charges up to 16,000,000 coarse construction units and
3,000,000 per query, including explicit basis-elimination work and
projection/sampling counts. These are not hard seconds, memory, CPU,
or process-isolation guarantees. Unsupported operations or exhausted
budgets are explicit refusals.

## Certificate and independent checker

The offline version-one JSON contract contains the normalized ordered
circuit, initial basis, exact signed affine state, and up to 32 selected
amplitude and 32 selected probability claims. Bits are nonnegative
integers, rows contain only strict upper-triangular phase terms, and
query outcome bit i refers to the i-th selected wire. The unkeyed
SHA-256 covers compact sorted-key ASCII JSON without the digest field.
Request bytes are admitted separately from a caller-selected expected
circuit; a rehashed altered certificate cannot authorize a different
circuit. The checker validates key/type/shape/work limits, rebuilds the
state through compact transitions using its own GF(2) operations, and
recomputes the exact queries without enumerating the state. It requires
the specified deterministic coordinates and global sign, not merely
equal probabilities or an equivalent reparameterization. It is
independent replay of compact state, not a succinct proof of execution,
a signature, or an H4/Lean refinement certificate.

From the checkout, a Bell example:

```sh
printf '%s\n' '{"qubits":2,"initial_basis":0,"gates":[["h",[0]],["cx",[0,1]]]}' > bell-request.json
python -m tools.clifford_research produce bell-request.json --amplitude 0 --amplitude 3 --probability 0,1:3 --output bell-cert.json
python -m tools.clifford_research verify bell-request.json bell-cert.json
python -m tools.clifford_research sample bell-request.json --wires 0,1 --shots 8 --seed 42
```

See the [Phase 4 decision report](rust-quantum-phase4-report.md).
