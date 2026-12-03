# Packed native Clifford producer experiment

`clifford_witness_native_packed` is a new, offline Rust example. The
historical `clifford_witness_native` source and SCWR/SCWS wire formats are
unchanged. It uses the existing request-bound wrapper, v3 independent
verification and SCW3 encoding. Neither executable is a verifier or
registered native backend.

## Additive changes

- The smallest adequate packed width from 1, 2, 4, 8 or 16 u64 words
  is selected from the framed qubit count. Full input checks remain
  inside that variant. The new example keeps one source implementation
  for all five widths. Building multiple specialized variants can
  increase executable size and pinning or staging cost.
- A wire-to-slot array indexes occupied pivots without zero-initializing
  a pair of wide vectors per wire when starting each factorization.
- The producer records the earliest changed original column after CX or
  Hadamard projection and contraction. Before the next membership query,
  it retains the exact ordered prefix and rebuilds only the suffix.
  Earlier pivot rows are solely derived from those same original
  columns; their coefficient indexing remains unchanged. A mutation
  at column 0 is a complete refactor. Membership and separator choices
  still use the same highest-wire reduction and ascending dual solve.
- Projection rank proofs do not allocate an original-to-selected
  coordinate map if every dependent vector has the all-zero witness.
  Nonzero dependents retain the prior mapping and proof semantics.

Both producers retain the same 1–1000 wire, 4096 gate, 1024 H and
32-per-kind query limits, 256 KiB input and 2 MiB output bounds, and
explicit bitset-work charging with a 16-million-unit ceiling. The new
producer charges repair and elimination as performed, so it does not
claim the same native work units or identical refusal boundaries for
all possible inputs. The independent v3 admission and verification
bounds remain unchanged. No untrusted-code process sandbox is claimed.

## Validation

The Linux x64 release build under Rust 1.85.1 passed all ten Rust
tests. A direct raw SCWS comparison matched the original worker on all
19 admitted Phase 5 fixtures before independent verification, with the
two original external request refusals preserved. A second comparison
covered 180 seeded circuits spanning all width dispatch boundaries;
the response bytes, canonical Python v3 certificates, and independent
verification agreed. These are sampled implementation results, not a
formal Rust equivalence proof.

```sh
cargo test --locked --manifest-path native/sharkbyte-rust/Cargo.toml --example clifford_witness_native_packed
cargo build --locked --release --manifest-path native/sharkbyte-rust/Cargo.toml \
  --example clifford_witness_native --example clifford_witness_native_packed
```

For the existing wrapper, explicitly pin the approved optimized bytes and
copy them into a separate staging directory with the policy basename
`clifford_witness_native` (`.exe` on Windows). Do not replace the
historical binary or auto-select either example. The wrapper and
independent verifier remain required for an admitted result.
