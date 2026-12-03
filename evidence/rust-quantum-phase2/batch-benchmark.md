# Phase 2: bounded quantum batch measurements

[Raw Linux x86-64 record](batch-benchmark-linux-x86_64.json). Three backends
processed identical prefixes of a deterministic corpus of 1,000 distinct
circuits: 6 qubits, 256 X/Z/CX/H gates, 128 seeded shots per circuit. Each
circuit starts with six Hadamard gates and then a seeded mixed schedule.
No batching backend bypassed SharkByte's Python independent matrix
reference, amplitude comparison, normalization checks, or shot sampling.
The 1,000-circuit group reaches the configured cumulative state-visit
limit exactly (16,384,000) and uses 8,192,000 shot slots by the budget's
state-count proxy.

Each backend/size had one warm-up and six measured trials, one per
permutation of the three backends. All measured calls used an installed
CLI outside the checkout, requested a written receipt and profile, and
were executed sequentially; receipt validation by the benchmark harness
was not timed. The harness checked the receipt self-hash, the manifest,
source and canonical-request identities, Rust pin/protocol, independent
reference errors, probabilities, and exact seeded counts on every row.

## Results

Complete CLI milliseconds: median [minimum, maximum]. The rightmost
column divides batch size by the Rust median wall time.

| Circuits | Python complex | Python real | Rust batch | Rust circuits/s |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 51.29 [47.53, 63.65] | 53.08 [47.56, 61.91] | 54.98 [53.05, 61.11] | 18.19 |
| 10 | 89.83 [84.18, 117.96] | 97.59 [85.38, 115.58] | 88.16 [83.51, 103.86] | 113.44 |
| 100 | 453.88 [436.44, 541.17] | 435.72 [421.88, 493.73] | 366.42 [343.19, 386.41] | 272.91 |
| 1,000 | 4,189.05 [3,998.64, 4,570.08] | 4,202.47 [3,990.39, 4,253.93] | 3,341.79 [3,178.40, 3,934.04] | 299.24 |

Rust's median was slower for one circuit. At 10 it was lower than both
Python medians, but the sample ranges overlapped. At 100 and 1,000, the
Rust samples were below both Python sample ranges on this host. This
does not locate an exact crossover.

At 1,000 circuits Rust delivered **299.24 circuits/s** versus **238.72**
for complex Python and **237.96** for real Python, or approximately
**1.25× throughput** versus both. Median wait4 peak RSS was **76,788 /
76,880 / 77,684 KiB** for complex Python / real Python / Rust, with sample
maxima of **76,848 / 76,884 / 77,724 KiB** respectively.

The 1,000-circuit median reference-verification stage stayed at
**2.390 / 2.467 / 2.420 seconds** across those same paths. The Python
complex and real execution stages were **896.92 / 820.55 ms**; the Rust
path's direct timers were **1.05 ms** pin and staging, **0.63 ms** process
launch, **15.89 ms** header wait, **7.25 ms** frame wait, and **13.22 ms**
amplitude decode. Raw metrics also include manifest processing, worker
request write/finish, sampling, receipt sealing, JSON, and output.

Maximum observed probability delta versus the complex path and maximum
reported independent reference error were both **0** on this corpus.
Seeded counts matched exactly. This is observed parity, not a theorem.

## What is and is not timed

- **Complete CLI** is outer monotonic time from starting the CLI process to
  its exit, including CLI startup, manifest processing, worker pin/staging
  where applicable, the shared Python reference and sampling, JSON
  serialization, and receipt/profile writes. This is the profiled CLI, not
  a no-profile measurement; writes are not an fsync guarantee.
- **Stages** are directly instrumented within these invocations. Process
  launch excludes Python CLI startup and worker-header waiting. Header and
  frame waiting include concurrent worker work, pipe transport, and host
  frame handling; they are not Rust kernel-only timings. Python real
  execution includes conversion to the complex state consumed by the
  common verifier; Rust decode likewise converts returned real words.
  Stage medians are not an additive causal decomposition.
- **Memory** is Linux's per-invocation `wait4` `ru_maxrss` in KiB. It is
  not a separate Rust worker memory measurement or the concurrent sum of
  a process tree. See [Linux wait4](https://man7.org/linux/man-pages/man2/wait4.2.html)
  and [getrusage](https://man7.org/linux/man-pages/man2/getrusage.2.html).
- The report contains raw timed trials including stage profiles, all
  trial orders, the build/toolchain and worker digest, and hashes of the
  measured production source files. Each report and receipt uses an
  unkeyed hash; none authenticates the executor or timings.
- This is one hosted Linux host, with warm filesystem caches and no isolation
  from scheduler or residual load. No general CLI speedup, exact
  crossover outside the tested grid, behavior on other operating systems,
  or higher-qubit scalability follows from this record.

## Reproduction on Linux

From the source checkout, use CPython 3.12 and Rust 1.85.1. Only pass a
trusted worker. The digest below is computed from your own build output;
in normal use obtain the expected pin from a trusted source independently
of an untrusted executable.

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
"$bench/venv/bin/python" -I "$root/tools/benchmark_rust_quantum_batch.py" \
  --cli "$bench/venv/bin/sharkbyte" --worker "$worker" --worker-sha256 "$pin" \
  --sizes 1 10 100 1000 --trials 6 --gates 256 --seed 7514 \
  --output "$bench/batch-benchmark.json"
```
