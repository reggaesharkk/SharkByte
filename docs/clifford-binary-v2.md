# SCB2: offline Clifford certificate transport

**Research only.** SCB2 is an additive, canonical binary encoding of one v2
request-bound certificate. It neither replaces v1 JSON nor changes runtime
defaults. It is compact replay input, not a succinct cryptographic proof.

All multibyte integers are little-endian. A bit vector of width *b* occupies
exactly ceil(*b*/8) bytes, with unused high bits zero; width zero emits no
bytes. The representation preserves the producer's coordinate order and exact
signed state, not just probabilities or an equivalence class up to global
phase.

| Order | Payload |
| --- | --- |
| Header | ASCII `SCB2`; qubits, affine rank, gate count (u16 each), amplitude count and marginal count (u8 each). This magic implies the only supported v2 contract and its bounded v1 resource policy. |
| Circuit | Initial basis (qubit width); ordered gates (u8 tag: X 0, Z 1, CX 2, H 3; one u16 target, or u16 control then u16 target for CX). |
| State | Affine offset (qubit width); global phase (u8, 0 or 1); linear mask (rank width); ordered columns (qubit width each); strictly upper-triangular rows (row i stores j > i at bit j − i − 1, width rank − i − 1). |
| Amplitude claims | Each ordered basis query (qubit width), signed i8 sign in −1/0/+1, u16 square-root denominator exponent. Zero uses exponent 0; nonzero uses the affine rank. |
| Marginal claims | Each ordered u16 wire count, list of u16 wires, outcome (wire-count width in ordered little-endian coordinates), u8 numerator and u16 denominator exponent. Zero uses exponent 0; otherwise the normalized numerator is 1 and the exponent is at most the rank and queried width. |
| Seal | 32 raw bytes of the v2 SHA-256 over the canonical JSON envelope excluding `record_sha256`; no trailing bytes. |

The exact query descriptors are stored once and reconstructed into both request
and claim lists. This makes redundant or conflicting encodings unrepresentable;
duplicate queries are still refused by v2 validation. Distinct ordered wire
lists remain distinct. The byte decoder rejects unknown magic/opcodes, truncation,
trailing bytes, excessive lengths, nonzero padding and noncanonical numeric forms.
It uses the existing shape caps (1–1000 wires, at most 4096 gates and 1024 H
gates, 32 claims of each type, 2 MiB transport). The final v2 structural check
also enforces its canonical JSON byte and policy bounds.

`tools.clifford_binary_v2.encode(cert)` and `decode(bytes)` validate the
structure and seal, but **do not** perform independent mathematical replay or
authenticate the origin. Call `tools.clifford_contract_v2.verify(decode(blob),
expected_request)` with a separately supplied request to verify the result.
A coordinated forgery can recompute the unkeyed seal; only replay and external
request binding reject such a forgery as a computation claim. For fair cost
comparisons, measure JSON parsing plus structural validation versus binary
decoding (which does both), and time independent replay separately.
