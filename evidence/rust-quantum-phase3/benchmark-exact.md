# Phase 3: matrix versus experimental exact verification

[Raw Linux x86-64 record](benchmark-exact-linux-x86_64.json).
The harness reuses the [Phase 2 corpus generator](../../tools/benchmark_rust_quantum_batch.py)
and verifies the archived record self-hash, all measured prefix manifest
SHA-256 values, and every measured prefix's ordered request digest against
the [archived Phase 2 record](../rust-quantum-phase2/batch-benchmark-linux-x86_64.json).
The corpus is the same seeded mix of 6-qubit, 256-gate X/Z/CX/H programs
with 128 shots in the 1, 10, 100, and 1,000-circuit groups. This is a fresh
head-to-head run on the same corpus, not an assertion that separate hosts'
absolute timing measurements are comparable.

The six measured variants are each of Python complex, Python real and
Rust batch with either the default matrix verifier or opt-in
`--experimental-exact-reference`. For each size the harness ran one
warm-up per variant, then six sequential measured trials per variant
outside the checkout. Matrix/exact invocations were adjacent within
each backend pair. Across six permutations each backend occupied each
pair position twice and each verifier went first once at each position.
The raw record includes every ordering and matched pair.

The harness validates the output receipt, manifest, input/worker pins,
mode identity and row evidence, including exact dyadic acceptance
inequalities and each circuit's Hadamard count. It checks probabilities
against the complex-Python matrix path and requires identical seeded
counts. It also verifies repeated receipt hashes; per-row verification
error values from warm-up are retained once because the corresponding
receipt is reproducible across measured repetitions.

## Measured results

Each paired table cell reads **matrix / exact**. Times and RSS are
sample medians. Throughput is circuits divided by the median batch wall time.

| Circuits | Backend | Reference stage (ms) | Full CLI (ms) | Throughput (circuits/s) | Wait4 peak RSS (KiB) |
| ---: | --- | ---: | ---: | ---: | ---: |
| 1 | Python complex | 2.42 / 0.73 | 49.79 / 46.21 | 20.09 / 21.64 | 14,992 / 14,992 |
| 1 | Python real | 2.41 / 0.77 | 50.51 / 49.89 | 19.80 / 20.04 | 14,992 / 14,992 |
| 1 | Rust batch | 2.40 / 0.68 | 52.59 / 54.74 | 19.02 / 18.27 | 14,992 / 14,992 |
| 10 | Python complex | 28.32 / 5.52 | 105.78 / 74.78 | 94.53 / 133.73 | 15,632 / 15,632 |
| 10 | Python real | 24.29 / 6.18 | 91.30 / 75.46 | 109.53 / 132.51 | 15,632 / 15,632 |
| 10 | Rust batch | 24.96 / 5.76 | 90.59 / 70.00 | 110.39 / 142.86 | 15,632 / 15,632 |
| 100 | Python complex | 241.96 / 54.11 | 459.62 / 261.86 | 217.57 / 381.88 | 19,436 / 19,856 |
| 100 | Python real | 231.97 / 52.66 | 448.06 / 256.89 | 223.19 / 389.27 | 19,408 / 19,904 |
| 100 | Rust batch | 231.54 / 53.13 | 378.49 / 190.49 | 264.21 / 524.95 | 19,692 / 20,180 |
| 1,000 | Python complex | 2,336.35 / 547.91 | 4,055.61 / 2,239.37 | 246.57 / 446.55 | 76,852 / 79,098 |
| 1,000 | Python real | 2,259.77 / 562.76 | 3,927.79 / 2,242.83 | 254.60 / 445.87 | 76,872 / 79,056 |
| 1,000 | Rust batch | 2,339.40 / 515.26 | 3,301.80 / 1,411.78 | 302.87 / 708.33 | 77,700 / 79,900 |

At 1,000 circuits, the elapsed sample ranges and matched
per-round exact/matrix timing ratios were:

| Backend | Matrix CLI range (ms) | Exact CLI range (ms) | Median matched exact/matrix reference ratio | Median matched exact/matrix CLI ratio |
| --- | ---: | ---: | ---: | ---: |
| Python complex | 3,970.03–4,129.00 | 2,173.92–2,383.14 | 0.234 | 0.557 |
| Python real | 3,889.66–4,122.57 | 2,096.13–2,338.28 | 0.243 | 0.568 |
| Rust batch | 3,102.79–3,536.77 | 1,388.89–1,692.11 | 0.227 | 0.433 |

The maximum observed probability delta across all variants was `0`;
seeded counts matched exactly on all rows. The largest reported
matrix discrepancy was `0` and the largest exact-mode displayed
component upper bound was `3.948e-15`. Those values measure different
things, as noted below.

## What was measured

- **Verification-only** is the production profile's direct
  `reference_verification_ns` stage, summed over the batch. It includes
  that path's reference construction, comparison, normalization
  acceptance, and sampling normalization preparation, not actual shot
  sampling. The same timer boundaries are used for both paths. It is not
  estimated by subtracting independent medians.
- **Complete batch** is installed-CLI monotonic wall time, from process
  start through exit. Both paths request profile and receipt files. This
  includes those writes, the backend's execution, the common sampler,
  and serialization. It is not a measure of one floating-point kernel,
  unprofiled CLI time, or durable disk I/O.
- **RSS** is Linux kernel accounting for the waited invocation through
  `wait4` `ru_maxrss` (KiB), not simultaneous summed process-tree RSS or a
  worker-only bound. The record preserves per-trial RSS and maxima.
- Exact-mode error values are outward displays of conservative **real
  component** bounds to the ideal state; matrix values are observed
  **complex-modulus** differences to a floating-point reference. A
  difference between these fields does not by itself establish a
  regression or equivalence. No extra guarantee about signed zero,
  platform floating-point details, or H3/H4 provenance is inferred.
- Samples are from one Linux host with warm filesystem caches and no
  scheduler isolation. The receipt and report use unkeyed hashes:
  they identify recorded bytes and the pinned executable, not the
  timing's author, the operator, or formal attestation.

## Reproduction on Linux

Use CPython 3.12 and a Rust 1.85.1 toolchain from the public checkout.
Pass only a trusted worker. The recipe hashes its own local build, not
an executable obtained from an untrusted party.

```sh
root=$PWD
bench=$(mktemp -d)
python3 -m venv "$bench/venv"
"$bench/venv/bin/python" -m pip install "$root"
export RUSTUP_TOOLCHAIN=1.85.1
export CARGO_TARGET_DIR="$bench/target"
cargo build --locked --release --bin sharkbyte-quantum-batch-worker \
  --manifest-path "$root/native/sharkbyte-rust/Cargo.toml"
worker="$bench/target/release/sharkbyte-quantum-batch-worker"
pin=$(sha256sum "$worker" | cut -d' ' -f1)
cd "$bench"
"$bench/venv/bin/python" -I "$root/tools/benchmark_quantum_exact.py" \
  --cli "$bench/venv/bin/sharkbyte" --worker "$worker" --worker-sha256 "$pin" \
  --sizes 1 10 100 1000 --trials 6 --output "$bench/benchmark-exact.json"
```
