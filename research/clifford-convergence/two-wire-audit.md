# Bounded two-wire exact prefix audit

`TwoWireAudit.lean` defines a typed offline checker for exactly two wires,
basis initialization, X, Z, CX (with distinct operands) and H. An admitted
request has at most 64 gates and at most 32 entries per query list. Positions
in each list are significant; repeated positions are allowed in this typed
profile. Marginals are ordered as queries, not as wire permutations: each
query uses a two-bit measurement mask and a two-bit outcome with no bits
outside that mask. A zero mask queries the total probability. These are
the rules of this model, not changes to v2 or v3 request semantics.

The checker uses an independent four-entry signed integer state. The common
denominator is `(sqrt(2))^h` after `h` Hadamards. For H the output at an
index whose target bit is zero adds the two paired input numerators; when it
is one the output subtracts the numerator of the one member from that of
the zero member. It increments `h` for either output. X permutes by the
target mask, Z changes sign on that mask, and CX inverts the target only on
the controlled branch. Nonzero denominator and integer arithmetic avoid
floating-point tolerances. The certificate contains one compact state witness
per post-gate prefix and a terminal witness (this is also required for a
zero-gate request). A witness is independently checked at all four basis
indices using the Phase 6 `TerminalWitness.verify` model. The dense and
compact amplitudes agree if they have the same sign and their squared
magnitudes agree after integer cross-multiplication; positive denominator
and the checked sign distinguish negative from positive equal-magnitude
values. Exact marginals sum the selected squared dense numerators and keep
denominator `2^h`. Ordered answer lists must equal these recomputed lists,
including their denominator powers, regardless of whether another fraction
would describe the same number.

With Lean 4.35.0, `verify_sound` combines structural external request
binding, profile admission, a complete inductive `CertifiedChain` over the
exact gate actions and ordered witnesses, fully checked signed compact
agreement at every prefix and the terminal state, and correct requested
amplitude and probability answers. The checker does not trust a
producer-supplied rank, phase or result. The independent dense chain does
not establish the correctness of incrementally updating compact states,
or the byte/Python/Rust implementations of any public certificate. The
result is intentionally not scalable: it visits all four basis indices
per prefix, not a proof of a general compact verification algorithm.
This typed model has no JSON/binary decoder, network authentication, H4
float correspondence, or host containment claim.

Replay at the root with official Lean 4.35.0:

```sh
python3 research/clifford-convergence/replay_two_wire.py --lean /path/to/lean
```

The runner rebuilds the prior preserved model sources at trust 0, checks all
seven new axiom inventories with the standard-axiom allowlist, and runs the
13 executable fixtures without invoking untrusted code in proofs. The
soundness theorem's exact dependencies are `propext`, `Classical.choice`,
and `Quot.sound`; no custom axioms or admissions are accepted.
