# Independent SCW3 decoding replay

This offline Phase 8 experiment reads **existing Phase 6 SCW3** unchanged. It
does not introduce an encoding, certificate version, new public limit, default
or registry entry.

`Scw3.lean` parses the archived bytes independently of the Python codec. It
checks fixed framing, canonical minimal counts and integers, strictly ordered
ASCII keys, complete input consumption, and existing admission limits. It also
checks the version, compact state and witness *shapes*, allowed circuit
operands, ordered query/claim binding, and compatibility of projection witness
widths. Request comparison is against a distinct externally provided canonical
v2 JSON file, with one optional terminal LF. It is not sufficient to extract
the expected request from the untrusted certificate.

Lean reconstructs canonical ASCII JSON for the envelope without
`record_sha256`. The small Python runner invokes Lean 4.35.0 with
`--trust=0` and compares the declared digest against the SHA-256 of exactly
that reconstructed body, using standard `hashlib`. The runner never imports a
Python SCW3 parser. In adversarial tests it does implement a separate small
fixture generator to create bad records, not to validate them. This is
executable, bounded decoding evidence, not a kernel theorem that the parser
refines Python or that SHA-256 is secure.

From the repository root, run the archived positive fixture and adversaries:

```sh
python research/clifford-encoding/replay.py --lean /path/to/lean-4.35.0/bin/lean
```

To check separate existing files:

```sh
python research/clifford-encoding/replay.py --lean /path/to/lean-4.35.0/bin/lean \
  --certificate evidence/rust-quantum-phase6/example-witness.scw3 \
  --expected-request evidence/rust-quantum-phase6/example-request.json
```

A certificate that passes has status `FRAMING_SHAPE_BINDING_SEAL_ACCEPTED`,
**not VERIFIED**. A deliberately false signed amplitude with a correctly
recomputed seal passes this transport check, as expected. Circuit replay,
phase and span/rank algebra, probability correctness, implementation
refinement, signature verification, trusted provenance, and cryptographic
proofs are not established by this executable replay.
