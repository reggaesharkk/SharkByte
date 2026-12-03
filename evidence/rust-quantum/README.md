# Rust quantum benchmark evidence

[Raw Linux x86-64 sample record](benchmark-linux-x86_64.json): 31 samples per
phase and case, CPython 3.12.16, Rust 1.85.1 release profile. The installed CLI
executed outside the checkout. Every timed receipt pair matched source
digest, probabilities (within `1e-12`), and seeded counts. The Rust receipts
also carried the expected worker pin. The JSON records raw elapsed
nanoseconds, batch sizes, sample ranges, exact programs, the consulted source
file hashes, and binary hashes. These are unsigned local measurements, not
attestation. The worker SHA-256 identifies that measured build, not all
builds from the same source.

Medians (Python / Rust unless labeled otherwise):

| Circuit | In-process execution (µs) | Reference verification (µs) | No-op process startup (ms) | Direct Rust worker round-trip (ms) | Complete installed CLI (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Bell, 2 qubits / 2 gates | 0.962 / 0.0197 | 3.44 / 3.47 | 9.19 / 1.09 | 1.19 | 44.78 / 50.19 |
| Mixed, 4 qubits / 64 gates | 59.90 / 0.7114 | 154.94 / 154.75 | 8.93 / 1.08 | 1.22 | 44.04 / 49.52 |
| Mixed, 6 qubits / 256 gates | 833.14 / 10.35 | 2,409.63 / 2,329.09 | 9.46 / 1.15 | 1.26 | 52.54 / 55.03 |

The Rust execution phase includes bounded SBQ1 decoding, state allocation,
and gate application with no process startup or file I/O. The Python
execution phase starts from the already parsed circuit. Rust uses real
amplitudes for the admitted gates; Python stores complex amplitudes. The
reference phase uses the same Python independent matrix reference and
tolerance/normalization checks for both precomputed states, without shot
sampling. No-op child startup is a proxy (Python `-S -c pass` and a native
benchmark example with `--noop`), not startup traced inside the CLI. The
direct worker round-trip excludes pinning and staging. The installed CLI
measurement includes those, sampling, and receipt serialization.

The three Rust kernels were faster in isolation on this host. The hardened
Rust CLI median was **slower in all three cases**; the full-path sample
ranges overlapped. Phase medians are not additive or controlled causal
decompositions. No universal CLI speedup, ARM64/Windows performance, or
extrapolation beyond these bounded CPU circuits is established. Live CI
parity on other architectures is a separate test, not a benchmark.

## Reproduce on Linux

Use the public draft branch, a working Rust 1.85.1 toolchain, and CPython
3.12. Run from the checkout, with only trusted locally built executables.
Save the record in a fresh location; the tool will not overwrite it.

```sh
root=$PWD
bench=$(mktemp -d)
python3 -m venv "$bench/venv"
"$bench/venv/bin/python" -m pip install "$root"
export RUSTUP_TOOLCHAIN=1.85.1
export CARGO_TARGET_DIR="$bench/target"
cargo build --locked --release --bins --examples \
  --manifest-path "$root/native/sharkbyte-rust/Cargo.toml"
cd "$bench"
"$bench/venv/bin/python" -I "$root/tools/benchmark_rust_quantum.py" \
  --cli "$bench/venv/bin/sharkbyte" \
  --worker "$bench/target/release/sharkbyte-quantum-worker" \
  --rust-timer "$bench/target/release/examples/benchmark" \
  --samples 31 --seed 7514 --output "$bench/benchmark.json"
```

The timed Rust simulator is shared with, not copied from, the worker. The
timer builds as a Cargo example only; it does not add a worker flag or
enable another backend.
