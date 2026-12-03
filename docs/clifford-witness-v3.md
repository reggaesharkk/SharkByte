# Offline Clifford witness certificate v3 (inactive)

This certificate replaces independent repeated factorization with checked linear
identities, **not** replay itself. Its checker deterministically reconstructs
every prefix from the caller's initial basis and compares the final packed
affine-quadratic state, including absolute sign. It does not import or launch
the producer in verification. It is not a succinct cryptographic proof, a
signature, attestation, worker identity, or sandbox.

## Contract and encoding

The caller supplies the unchanged v2 request independently, including its
schema, policy, initial basis, ordered gates, ordered amplitude queries and
ordered marginal queries. The certificate schema is
`sharkbyte-offline-clifford-witness-certificate/v3`; an integration must opt
into that format explicitly and check the verdict's schema. Ordered claim
binding and the request's existing query-duplicate rules still apply. The
new certificate is additive; JSON v1, JSON v2 and SCB2 are unchanged.

The envelope includes `request`, `state`, `amplitudes`, `probabilities`,
`hadamards`, `amplitude_witnesses`, `projections`,
`probability_witnesses`, `schema`, and `record_sha256`. The digest hashes the
canonical ASCII JSON object without the digest field. A recomputed digest
never substitutes for external request binding or the mathematical checks.
The witness lists align with H gates and queries in their original order;
missing and surplus entries are refused. Projection proofs occur once for
each distinct physical wire mask in first query order. Two permutations of
the same wires use the same image rank but decode outcomes in their own order.
Empty wire lists have rank zero and the sole outcome has probability one.
Plain integers are required; Python booleans are not integers here. No
cryptographic uniqueness of witness values is required: a different genuine
witness can also verify. Canonical transport gives a unique byte form **for a
given witness record**, not a preferred proof of the same fact.

Example, from the repository root:

```sh
python -m tools.clifford_witness_v3 produce independently-chosen-request.json --output answer.scw3 --format binary
python -m tools.clifford_witness_v3 verify independently-chosen-request.json answer.scw3 --format binary
```

JSON is the CLI default, and accepts the canonical bytes with at most one
terminal line feed. Files must be regular and within their byte cap; the
new certificate caps itself at 2 MiB, and the expected-request cap is 256 KiB.
The old v2 requests still admit only 1–1,000 qubits, at most 4,096 gates,
1,024 H operations, and 32 queries of each kind. A separate bounded logical
work meter caps replay and witness checks; the experimental producer may
also refuse on its own budget. Neither counters nor byte limits attest
wall clock, RSS, process containment or untrusted-code execution.

## Linear witnesses

Write $B$ for the column map over GF(2), `<d,v>` for binary dot product,
and `v` for an offset-relative target. `[1,c]` is accepted only if $Bc=v$,
via XOR of selected columns. `[0,d]` is accepted only if the checker finds
`<d,B_i>=0` for every column and `<d,v>=1`. Linearity makes both outcomes
mutually exclusive. A separator exists for every nonmember: extend a basis
of the span by the target, extend that independent list to a basis of the
whole ambient space, and give the functional value one on the target and
zero on all other basis vectors. Coordinates are unique when columns are
independent; projection coordinates need not be unique.

A projection rank proof is `[indices,duals,others]`: a strictly increasing
list of original projected column indices, one dual per selected column, and
coordinates expressing each remaining column against the selected list in
original order. The checker checks the entire dual/selected-column dot
matrix is identity, giving independence, and every recomposition, giving
spanning. Thus its dimension is exactly the list length, not a rank reported
by the producer. The physical projection sets unmeasured bits to zero.
An unreachable projected target has probability zero. For any reachable
target and projection rank $k$ from support rank $r$, each such fiber is
a translate of the projection kernel, contains $2^{r-k}$ points, and
each contributes $2^{-r}$. The probability is $2^{-k}$; phase cancels
in these terminal probabilities but not in amplitude queries.

## Replay, exact phase and inductive independence

Offset $s$, ordered independent columns $B_i$, upper-triangular quadratic
rows, a linear mask and one constant bit represent
$(-1)^{q(u)}/(\sqrt{2})^r$ at $s+Bu$. Wire zero is the least-significant
physical bit; coordinate zero is the first packed column. X toggles an
offset bit; CX applies the same invertible linear map to offset and columns;
Z XORs the selected affine wire function into phase. Those gates do not
need witnesses or change independence.

For H on unit vector $e$, the checked witness decides whether $e$ is in
the span. If not, clearing the target bit is injective on the span; append
$e$ as a new independent column. The former input target value $a(u)$
and new output coordinate $t$ contribute the phase term $a(u)t$.
If $Bc=e$, the rank is positive, and the checker chooses the least set
coordinate of $c$ as pivot. With that coordinate of $u$ zero, each
input parameter is uniquely $u+zc$. The two H terms cancel except when
the output bit is $t=q(c)+q(0)+L_c(u)$, where
$L_c(u)=q(c+u)+q(c)+q(u)+q(0)$ is linear and is computed by the checker.
At the surviving bit the sign is $q(u)+a(u)t$. Clearing the old physical
target on the pivot-complement subspace preserves independence: a nonzero
kernel vector would have to map to $e$ and therefore equal $c$, whose
pivot is set. Replacing the cleared target with the computed affine $t$
cannot introduce a new dependency. Thus no advertised intermediate rank,
phase polynomial or producer verdict is trusted. Only checked witness
relations, not byte seals, justify the phase transformations.

Python uses bounded logical widths but relies on Python arbitrary-precision
integer operations, validation/framing and the checked gate equations.
Previous Lean model theorems justify separate abstractions; any narrower
new Lean contract scope is recorded in Phase 6 evidence, not generalized
to this executable parser, all gate traces, or Rust. The historical H4
signed-zero and correspondence boundaries and Gate 4c containment FAIL
remain; this is exact real amplitude arithmetic, not complex binary64 replay.

## Inactive integration surface

A future adapter can accept (expected request bytes, explicit certificate
format, certificate bytes, local limits), parse independently, return the
scope/exact digest/verification receipt, and refuse on any validation or
resource error. Format dispatch is outside the certificate's authority; let
the caller choose. `authenticated: false` is invariant in this release of
the experiment, and must not cross an authentication boundary as an
authorization. No registry entry, native production path or commercial
trust policy is installed.
