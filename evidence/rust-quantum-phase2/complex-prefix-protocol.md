# Isolated Rust complex-prefix probe (SBC1/SBT1)

This Cargo example is a local research executable. There is no installed CLI
flag, Studio route, worker registry entry, or default backend change. Build and
run only an executable from a trusted source. The Python research harness's
subprocess timeout and trace format do not make a sandbox.

## Canonical bytes

- Request: ASCII `SBC1`, then one unsigned byte each for qubit width (1–6)
  and gate count (0–64). Exactly `2^width` consecutive dense pairs of real
  then imaginary binary64 words follow, each word little-endian. Every basis
  position is explicit; a positive or negative zero is kept as supplied.
- Each gate is exactly three bytes: opcode (`x`, `z`, `c` for CX, or `h`),
  first wire, and second wire for CX or literal zero for the other gates.
  Wires are zero-based, wire zero is the least significant basis bit, and
  CX wires must be distinct. There are no trailing bytes. The maximum request
  is 1,222 bytes; the example bounds its read to that cap plus one.
- Response: ASCII `SBT1`, width and gate count as above, then the exact initial
  state and each successive post-gate state in the same dense-pair format.
  Response size is `6 + 16 * 2^width * (gate_count + 1)`, at most 66,566 bytes.
  An invalid request or nonfinite arithmetic refuses with nonzero exit and emits
  no protocol bytes, even when the failing gate occurs late.
- X and CX move both words. Z toggles both sign bits. H applies add/subtract,
  then a separate multiply to each component using coefficient word
  `3fe6a09e667f3bcc`; nonfinite prior words, sums/differences, and outputs
  are refused. This uses native Rust binary64, not H4's software rounding.

## Reproduce from the repository root

```sh
cargo test --locked --manifest-path native/sharkbyte-rust/Cargo.toml --example complex_prefix
cargo build --locked --release --manifest-path native/sharkbyte-rust/Cargo.toml --example complex_prefix --bin sharkbyte-quantum-worker
python -B -OO tools/verify_rust_complex_prefix.py \
  --worker native/sharkbyte-rust/target/release/examples/complex_prefix \
  --legacy-worker native/sharkbyte-rust/target/release/sharkbyte-quantum-worker \
  --output complex-prefix-replay.json
```

Use the `.exe` suffix for Windows. Omit the output option for an ephemeral check.
If Cargo uses a nondefault toolchain, use `--rustc` to pass the corresponding
compiler path, e.g. the result of `rustup which --toolchain 1.85.1 rustc`.
Do not overwrite the historical sample [record](complex-prefix-linux-x86_64.json).

## Scope and decision

- **PASS, observed:** the sample runtime executed the independent public H4
  rational ledger verifier and matched both Rust words for every ordered
  coordinate at every tested prefix, with signed-zero, subnormal, cancellation,
  large finite, active complex, and maximum-size controls. This checks the
  native trace against verified H4 words in these examples only.
- **FAIL, legacy full-word overlap:** the original real-only SBQ1 worker sends
  no imaginary word. For one-qubit Z on |0>, its Python conversion produces
  imaginary positive zero at basis 1. The complex example preserves the
  negative-zero word there, matching H4 in the retained control.
- **OPEN:** universal native/soft binary64 equality, runtime floating-mode
  attestation, independently measured behavior outside the recorded executions,
  and H3/H4 receipt, budget, or certificate interoperability. The Rust trace
  does not compute charges, verify any budget, or attest who ran it. The listed
  hashes identify observed bytes against independent copies, not provenance.
- **UNSUPPORTED:** non-X/Z/CX/H operations, deletion, renormalization,
  installed-backend activation, and untrusted-worker containment. Neither this
  experiment nor the legacy Python final-state comparison creates an H3/H4
  certificate.
