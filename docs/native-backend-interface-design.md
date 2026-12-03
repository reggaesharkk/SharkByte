# Native backend interface design

**Status: proposed and inactive.** No registry, discovery mechanism, provider
loader, negotiation endpoint, new operation, or default selection is enabled
by this design. The experimental quantum CLI remains opt-in; its existing
`SBQ1` wire format is not replaced. Historical receipts retain their original
meaning. This proposal does not depend on private Gate 6B, LRSC, or
post-quantum work and does not specify their algorithms.

## Capability contracts

Assign each operation a stable ID scoped to SharkByte. Version its request,
response, verifier, and evidence schemas independently. Do not infer protocol
compatibility from a package or executable version. An eventual public registry
would be an explicit host-side allowlist reviewed with the source, never a list
populated from executable self-reporting. A capability entry would specify:

| Field | Host-side requirement |
| --- | --- |
| Capability and operation ID | One operation with a documented input/output contract and honest claim boundary. |
| Wire contract | Framing, field domains, canonical encodings, size limits, and exact supported schema versions. |
| Eligible worker identity | Expected SHA-256 from a trusted configuration or explicit operator pin, target OS/architecture, and supported contract tuple. |
| Resource policy | Maximum accepted input/output, worker file size, operation dimensions, timeout and cleanup policy; explicit refusal semantics. |
| Independent verifier | Exact verifier version, what invariants it checks, quantifiable acceptance bounds, and whether it checks a final outcome or a certificate. |
| Evidence policy | Which digests, parameters and verdicts may be retained; sensitive fields excluded by default. |

Possible IDs, for illustration only:

| Candidate | Candidate operation contract and verification boundary |
| --- | --- |
| `quantum.statevector.real-bounded` | Bounded ordered circuit to a final state. A floating-point reference check is not a certified error ledger. |
| `lrsc.codec.roundtrip` | Named format and parameter set, bounded encoded and decoded byte counts, and independent strict decode and/or round-trip check as appropriate. A round trip alone cannot establish compression performance, format interoperability, or authenticity. |
| `arithmetic.dot.rational` | Canonical rational representations, operand count and numerator/denominator bit limits, and an exact checker specified by the contract. No shared floating-point tolerance. |
| `crypto.public.verify` | Explicit algorithm and parameter-set identifier; bounded public-only inputs and a defined verification outcome. No key generation, signing, decapsulation, secret forwarding, or cryptographic security claim is proposed. |

## Request lifecycle

1. **Select explicitly.** Python remains the default. Native invocation requires
   an explicit capability, operation, worker location, and expected digest, or
   a future explicitly selected reviewed manifest. The host selects one exact
   supported contract tuple before launch. Unknown identifiers, unsupported
   versions, missing pins, or mismatches fail closed. No PATH search,
   auto-download, network discovery, fallback, algorithm downgrade, or implicit
   activation. If reserved for later, version negotiation may only pick an
   intersection of host-allowlisted versions and explicitly requested versions;
   a worker response cannot widen limits, approve a version, or select another
   capability.
2. **Validate and bind the request.** Normalize only as prescribed by that
   capability. Define integer/byte encodings, ordering, bounds and duplicate or
   trailing-data handling. Check total bytes and semantic size before
   allocation or launch (including expanded sizes for decoders). Bind the
   canonical request digest to the operation, request schema, and selected
   parameter/resource policy. Apply conservative redaction; for sensitive or
   low-entropy inputs, even retaining a digest requires a reviewed policy.
3. **Pin and invoke.** Match the approved digest against the bytes actually
   staged for execution, before launch. Use a dedicated worker invocation rather
   than a plugin loaded into Python. Require bounded input and output handling,
   a deadline and explicit direct-child cleanup. Contain or reject descendant
   and inherited-handle behavior before exposing a capability that needs those
   guarantees. Worker trust, dynamic loaders and dependencies, account
   privileges, and platform-specific process-tree containment are separate
   from executable identity. A child process is not a sandbox.
4. **Verify independently.** Parse one bounded complete response using the
   selected schema; reject unknown status, malformed framing, trailing bytes,
   extra output, mismatched request binding, or semantic mismatch. Do not
   authorize or emit an accepted result on a worker's self-reported success.
   The host applies the capability-specific verifier and records refusal,
   verification failure, and policy denial separately. A timeout or refusal
   returns an explicit error, never a silent Python retry.
5. **Emit scoped evidence.** Record the capability, operation, schema versions,
   canonical request/result digests where permitted, worker SHA-256, verifier
   ID/version, full decision and policy ID, and relevant platform/toolchain
   metadata. Performance timing and resource observations are separate
   measurements with units and scope, not proof evidence. A SHA-256 match binds
   bytes to the chosen pin, not publisher identity or authenticated execution.
   Authenticated provenance would require a trust root and a separately
   specified signature/attestation verifier. An independently checked result
   or certificate supports only the theorem or acceptance bounds of the
   corresponding verifier.

## Gates before activation

- Publish canonical vectors and negative cases: wrong digests, versions,
  capabilities, request bindings and values; malformed, oversized or short
  frames; timeouts; unsupported operations; and explicit failure paths under
  Python `-O` and `-OO`.
- Verify the intended target platforms and process cleanup, including the
  descendant and handle cases that the capability claims to cover. Demonstrate
  that normal Python-only installation and default execution still work without
  Cargo or a worker.
- Record numerical, format, or cryptographic limitations in the operation's own
  specification. Require independent verification and reproducible evidence
  appropriate to the operation. Do not reuse quantum tolerances or certification
  arguments to justify a different capability.
- Review input sensitivity and logs before admitting a new operation; no
  secrets or identifying payloads in generic telemetry or receipts.
- Require a separate activation change and review. Keep current integrations
  and archived evidence unchanged unless an explicit, versioned migration is
  approved.
