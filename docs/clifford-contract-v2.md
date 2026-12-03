# Offline compact Clifford contract v2

This contract is additive and inactive: it is not an installed SharkByte
backend, native registry entry, authorization rule, or public limit
change. The previous v1 checker, its archives, SBQ1/SBB2, default
verifiers, H4 boundaries, and historical Gate 4c **FAIL** are unchanged.

## Request, policy and claim ordering

The caller independently supplies this JSON object. Do not take the
expected request from a certificate you have not established is the
correct one.

```json
{"amplitude_queries":[0,3],"circuit":{"gates":[["h",[0]],["cx",[0,1]]],"initial_basis":0,"qubits":2},"policy":"sharkbyte-clifford-offline-bounded/v1","probability_queries":[{"outcome":3,"wires":[1,0]}],"schema":"sharkbyte-offline-clifford-request/v2"}
```

The fixed policy allows 1–1,000 qubits, at most 4,096 ordered X/Z/CX/H
gates, at most 1,024 Hadamards, and at most 32 queries of each family.
The original producer and independent checker retain their separately
metered work refusals. The files are limited to 256 KiB for an expected
request and 2 MiB for a certificate. These are shape and algorithmic
limits, not OS-enforced memory or wall-clock limits. Unknown versions
and policy identifiers are refused rather than negotiated or downgraded.

The circuit, initial basis, both query lists, and their precise order
are part of the external request byte binding. An amplitude query is
a basis integer. A probability query contains a distinct ordered wire
list and an outcome integer whose bit i corresponds to the i-th wire.
Permuting wires changes the query identity, even if a particular
circuit gives the same probability. A request may have empty query
sets (state-only verification). Duplicate basis queries and exact
duplicate (ordered wires, outcome) queries are forbidden. The claim
lists must match the expected lists one-for-one, in order. Missing,
additional, substituted, reordered and duplicate claims are refused,
even if a certificate was rehashed after editing.

Only canonical sorted-key compact ASCII JSON is accepted on disk,
with at most one terminal LF. Duplicate JSON keys, extra fields,
noninteger representations, and booleans used as quantum integers
are rejected. The alternative [SCB2 binary encoding](clifford-binary-v2.md)
has the same v2 request, signed values and checksum semantics.

## Producer and independent replay

The producer serializes the exact affine state and signed claims. A
signature or trust assertion is not implied. The verifier checks the
unkeyed integrity seal and internal shape, matches the expected request
from outside the certificate, and invokes the unchanged independent
compact replay implementation on the bound circuit and claims. That
checker does not import the producer or the experimental Rust packed
kernel. Parsing SCB2 or JSON alone is **not** state verification. State
equivalence includes exact stored sign and exact deterministic
coordinates; no quotient by global phase or reparameterization is
silently accepted.

Replaying the archived example from the checkout:

```sh
python -m tools.clifford_contract_v2 verify \
  evidence/rust-quantum-phase5/example-request.json \
  evidence/rust-quantum-phase5/example-certificate.scb2 --format binary
```

The [same request](../evidence/rust-quantum-phase5/example-request.json)
has a [canonical JSON certificate](../evidence/rust-quantum-phase5/example-certificate.json)
and a [binary certificate](../evidence/rust-quantum-phase5/example-certificate.scb2).
The exact verdict is the same. This is a replay certificate, not a
succinct cryptographic proof or an execution attestation.

## Possible future contract interface, inactive

A future adapter could pass a caller-authorized canonical v2 request
and a bounded JSON/SCB2 payload into separate parse, binding and replay
steps. The returned decision can carry the exact policy ID, request
SHA-256, certificate SHA-256, supported capabilities and the
`authenticated: false` status. A shape/binding refusal, resource
refusal, and arithmetic replay refusal must not become dispatch or
authorization success. The SHA-256 seal does not authenticate a caller,
program, host, or result.

This repository neither accesses nor specifies a private interface.
Integration would require separate review of the exact contract,
resource accounting, failure taxonomy and provenance policy. The
experimental Rust support/phase kernel is benchmark-only and cannot
authorize a verdict or replace independent replay. No code discovers,
registers, or selects a new public capability.
