# Experimental exact ideal-state reference

The optional `sharkbyte quantum-batch ... --experimental-exact-reference`
selects a different independent check for the existing bounded batch
path. It does not change SBQ1, SBB2, the simulator, the matrix verifier
used by default, or the native registry. It is real, final-state
verification for at most 6 qubits and 256 X/Z/CX/H gates. The explicit
`exact_state` research API admits any single computational-basis vector;
batch syntax still initializes at basis zero.

## Integer reference and invariant

After `h` Hadamards let the amplitude at index `j` be
`n[j] / (sqrt(2)^h)`, where the `n[j]` are signed integers. Initially
one numerator is 1 and all others are 0, so integer energy is 1.

| Gate | Integer transition | Integer energy |
| --- | --- | --- |
| X | Swap the two numerators in each pair differing on the target wire. | Unchanged |
| Z | Negate the numerator when the target wire is 1. | Unchanged |
| CX | Swap target-wire pairs only where the distinct control wire is 1. | Unchanged |
| H | Replace each ordered pair `(a,b)` by `(a+b,a-b)`; increment the common `h` by 1. | Doubled |

The wire convention is least-significant-bit indexing. X and admitted CX
are disjoint transpositions; Z negates selected coordinates, so their
sums of squares are invariant. For H,
`(a+b)² + (a-b)² = 2(a²+b²)`. The pairs partition the full state.
The denominator of all amplitudes gains a factor √2 in the same
step, producing the ideal Hadamard transform. By induction the state
represents the ideal circuit and `Σⱼ n[j]² = 2^h`, hence its ideal
squared norm is 1. Signs and cancellation are exact, including zero
numerators. The invariant gives `|n[j]| ≤ 2^(h/2)`: in the admitted
scope there are at most 129 magnitude bits per numerator and 257 bits
for the integer energy. Python integers are unbounded in type, not in
the work admitted by this profile. The implementation explicitly
checks final integer energy without Python assertions.

## Rigorous candidate check

Each finite real binary64 result is decoded as an exact dyadic rational
`p/2^r` using [its integer ratio](https://docs.python.org/3/library/stdtypes.html#float.as_integer_ratio). A nonzero imaginary component, wrong
state size, nonfinite result, or invalid circuit is refused. Signed
binary64 zeros have the same **mathematical** value here, not the same
word identity.

- If `h=2k`, the ideal component is exactly `n[j]/2^k`.
- If `h=2k+1`, let `B=128` and `L=isqrt(2^(2B+1))` ([integer square root](https://docs.python.org/3/library/math.html#math.isqrt)).
  The integer-square bounds `L² ≤ 2^(2B+1) < (L+1)²` bracket √2
  by `L/2^B` and `(L+1)/2^B`. Multiplying by
  `n[j]/2^(k+1)` brackets the ideal component, reversing endpoints
  when the numerator is negative. The interval has width
  `|n[j]|/2^(B+k+1) ≤ 2^(-B)/√2`.

Align dyadic denominators by integer shifts. The larger absolute
difference from the exact candidate to either endpoint bounds its
difference from every point in the interval. Accept the component
only if that bound is at most the exact rational `1/10^11`, tested
by integer cross-multiplication. Even-H components use a degenerate
interval. Odd-H checks can conservatively reject a candidate at a
threshold straddle; they do not accept on uncertainty.

Independently sum the squared candidate dyadics with exact integer
alignment and require `|Σⱼ (pⱼ/2^rⱼ)² - 1| ≤ 1/10^10`.
The final maximum component error bound also implies
`‖e‖₂ ≤ √(2^n) × (component bound)`. Acceptance and refusal use
no floating-point tolerances. The exact dyadic bounds are in each
`exact_verification` result; a separate outward display float is not
used for acceptance. Seeded sampling still uses the original binary64
sampling conversion of the unchanged candidate, after verification.

## Claim boundaries

This is an independent calculation of the **ideal mathematical final
state**, not a check that Rust produced a prescribed binary64 word,
or an H4 certificate, execution attestation, or independent replay of
native rounding at every prefix. It is therefore not a drop-in
replacement for H4. The preserved signed-zero counterexample still
distinguishes word comparison from value comparison. H3/H4 error budgets
and historical Gate 4c strict containment FAIL are unchanged. Request
binding and the worker pin are supplied by the unchanged SBB2 transport;
an unkeyed receipt does not authenticate a publisher or an execution.
Alternative reference admission does not assert the exact and matrix
acceptance sets are identical.

See the [Phase 3 decision report](rust-quantum-phase3-report.md) and
the [SBB2 protocol](rust-quantum-batch.md).
