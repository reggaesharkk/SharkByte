# Exact interval arithmetic: formal evidence and limits

**PASS: integer and rational-cross-product arithmetic.** The
[Lean source](../../research/clifford-formal/ExactIntervals.lean)
replayed with kernel trust level zero on Linux x64 using
[Lean 4.19.0](interval-lean-4.19.0-linux-x64.txt) and
[Lean 4.35.0](interval-lean-4.35.0-linux-x64.txt). Both versions exited 0
and printed identical per-theorem axiom inventories.

| Obligation | Checked statement |
| --- | --- |
| Integer square-root floor | `FloorSqrt` is the exact predicate `lo² ≤ m < (lo+1)²`, and any two witnesses are equal. The concrete 128-bit witness for `m = 2 × 2^256` is proved by kernel reduction, not by calling Python or trusting a compiled evaluation. |
| Square-root enclosure | For scale `S = 2^bits`, the adjacent dyadic endpoints satisfy the exact comparisons `lo² ≤ radicand × S² < hi²`. Rational probes beyond the endpoints lie on the corresponding strict side of the nonnegative square-root cut, proved by multiplying through positive denominators. |
| Signed multiplication | Multiplying by a nonnegative numerator preserves endpoint order, and multiplying by a nonpositive numerator reverses it. The min/max statement covers both signs and cross-multiplied rational probes. |
| Dyadic alignment | Aligning to a finer scale preserves exact value by cross multiplication, composes across scales, and preserves order and addition at a common scale. Squaring a numerator doubles its dyadic exponent. |
| Component error | The maximum of the two endpoint distances is unchanged if endpoints are reversed. Both the full interval and rational comparison points at any positive denominator inherit the distance bound. |
| Squared normalization | A step at the larger exponent preserves the exact sum of the prior norm and the new squared component. The finite fold agrees with summing aligned integer squares on any common finer grid. |
| Acceptance | An enclosing bound that satisfies `bound × toleranceDenominator ≤ 2^scale` transfers to covered errors without a floating-point conversion. The aligned squared-normalization acceptance inequality is preserved under finer dyadic scaling. |

Axiom inventory over the 26 printed theorems: 3 use no axioms, 8 use only
`propext`, 10 use `propext` and `Quot.sound`, and 5 use `propext`,
`Classical.choice`, and `Quot.sound`. No result uses `sorryAx` or a
native-reduction axiom. Private helper dependencies are included transitively
in these inventories.

Replay from the repository root with a pinned Lean toolchain:

```sh
lean --version
lean --trust=0 research/clifford-formal/ExactIntervals.lean
```

**OPEN: implementation refinement.** The module formalizes arithmetic over
Lean integers and rationals represented by positive denominators and
cross-products. It does not construct a real-number interpretation of the
irrational ideal state, prove CPython's `math.isqrt` or
`float.as_integer_ratio`, or connect Python shifts, loop state, tolerance
constants, maximum-bound bookkeeping, receipt serialization and actual
interpreter behavior to these Lean definitions. It does not certify Rust
arithmetic, H3/H4 correspondence or any executed binary. The proof checks
stated arithmetic lemmas and the concrete square-root witness, not a formal
end-to-end claim.
