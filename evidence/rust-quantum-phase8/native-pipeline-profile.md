# Phase 8: paired native Clifford pipeline profiling

[Raw Linux x86-64 report](native-pipeline-profile-linux-x86_64.json.gz).
All 21 original Phase 5 requests are retained: 19 admitted fixtures and
two expected producer refusals. The driver checks the Phase 5 archive
self-hash, all canonical request identities, legacy output identities,
and ordered signed-amplitude and dyadic-probability claims. Every
admitted mode reaches the existing independent verifier against the
external request; every native output must equal Python v3 byte for
byte in the corresponding wire format. No verifier, resource policy,
wire schema, proof check, or installed backend default is changed by
this benchmark.

Modes: legacy v2 JSON, Python v3 JSON and SCW3, original pinned Rust
producer with JSON and SCW3, and experimental packed Rust producer with
JSON and SCW3. Each of the seven modes has a warm-up and seven primary
timed trials per case in rotating order so each order position occurs
once. The historical Phase 7 native and fanout records are not
overwritten or treated as fresh samples.

## Observed results

All **19 admitted fixtures** verified through every mode. Both
historical out-of-budget controls still refused in all modes:
dense-quadratic-phase 33q (Hadamard cap) and over-width 1,001q.
There were no changes to admitted JSON or SCW3 certificate bytes
between the Python, original Rust and packed Rust producers.

Ratios compare case-wise medians (lower is faster) on this host.
The worker-window row is not a measured Rust CPU-only speedup.

| Compared mode/window | Baseline | Cases with lower median | Median of case ratios [min, max] |
| --- | --- | ---: | ---: |
| Original Rust JSON | Python witness JSON | 11/19 | 0.791 [0.457, 3.859] |
| Packed Rust JSON | Original Rust JSON | 12/19 | 0.986 [0.751, 1.300] |
| Packed Rust JSON | Python witness JSON | 11/19 | 0.776 [0.386, 4.143] |
| Packed Rust JSON | Legacy v2 JSON | 10/19 | 0.851 [0.458, 6.008] |
| Packed Rust SCW3 | Original Rust SCW3 | 7/19 | 1.036 [0.869, 1.353] |
| Packed Rust SCW3 | Python witness SCW3 | 11/19 | 0.844 [0.437, 3.866] |
| Packed Rust worker window (JSON) | Original Rust worker window | 13/19 | 0.860 [0.370, 1.105] |

Representative primary pipeline medians, in milliseconds:

| Fixture | JSON producer (Python / original / packed) | JSON full pipeline (same order) | SCW3 full pipeline (same order) |
| --- | ---: | ---: | ---: |
| cluster-chain 6q | 0.62 / 2.85 / 4.12 | 1.48 / 3.78 / 4.92 | 1.40 / 3.99 / 5.40 |
| cluster-chain 256q | 231.52 / 31.75 / 16.00 | 388.85 / 177.83 / 150.25 | 396.55 / 214.53 / 216.17 |
| dense-quadratic-phase 32q | 50.73 / 15.18 / 12.53 | 78.44 / 45.76 / 42.48 | 97.41 / 60.29 / 55.98 |
| seeded-mixed-clifford 192q | 20.76 / 9.70 / 8.25 | 36.98 / 29.24 / 28.33 | 45.28 / 32.40 / 31.31 |
| long-adjacent-cancellations 128q | 16.20 / 16.40 / 15.69 | 48.13 / 40.63 / 42.19 | 56.23 / 52.48 / 55.57 |
| seeded-inverse-roundtrip 256q | 142.85 / 29.10 / 26.57 | 250.13 / 138.04 / 129.35 | 262.20 / 163.34 / 161.48 |

The next table uses only primary native JSON timings. Paired cells
read original / packed and are medians in milliseconds.

| Fixture | Admit + frame | Pin/stage | Worker window | Host decode/seal | Output encode / parse / full replay (packed) |
| --- | ---: | ---: | ---: | ---: | ---: |
| cluster-chain 6q | 0.17 / 0.10 | 0.76 / 1.49 | 1.56 / 1.71 | 0.23 / 0.22 | 0.03 / 0.24 / 0.29 |
| cluster-chain 256q | 4.51 / 4.06 | 2.01 / 1.26 | 15.92 / 5.91 | 6.81 / 3.99 | 0.52 / 7.18 / 130.13 |
| dense-quadratic-phase 32q | 3.94 / 3.90 | 0.97 / 1.34 | 5.68 / 2.10 | 4.35 / 4.18 | 0.53 / 4.47 / 24.31 |
| seeded-mixed-clifford 192q | 2.39 / 2.35 | 0.72 / 0.80 | 2.60 / 2.09 | 3.02 / 2.81 | 0.36 / 3.02 / 14.18 |
| long-adjacent-cancellations 128q | 5.41 / 5.55 | 0.83 / 0.96 | 2.35 / 2.34 | 7.48 / 7.12 | 0.98 / 8.47 / 14.23 |
| seeded-inverse-roundtrip 256q | 7.45 / 7.78 | 1.09 / 0.94 | 12.60 / 5.89 | 9.12 / 9.05 | 1.08 / 11.20 / 92.72 |

Diagnostic hotspots are intentionally **not** the primary median sample.
A few exact observed examples from the instrumented packed JSON path:

| Fixture | Response assembly to seal (ms) | Host seal serialization (ms) | Native-launch observation (ms) | Top checker self-time function |
| --- | ---: | ---: | ---: | --- |
| cluster-chain 6q | 0.048 | 0.147 | 0.283 | `_read_circuit` |
| cluster-chain 256q | 0.905 | 0.514 | 0.363 | `_word` |
| dense-quadratic-phase 32q | 0.595 | 0.535 | 0.285 | `_word` |
| seeded-mixed-clifford 192q | 0.279 | 0.422 | 0.361 | `_word` |
| long-adjacent-cancellations 128q | 0.765 | 1.802 | 0.292 | `_read_circuit` |
| seeded-inverse-roundtrip 256q | 0.622 | 1.000 | 0.254 | `hadamard` |

Artifacts:
- Compressed file SHA-256: `389b983c19a8be3e90e5a8c5f9a6d29bd5b0a1e83efb2f7ac64f9e98400c9cbb`.
- Exact decompressed file SHA-256: `559bbea6619d850068936fac23006f17aafff6075eb8e2483d1aee48d1b33831`.
- Canonical report self-hash: `cb534e1b914b7920aa1484ffb7ac7f9f45a7321db07c5a0b19db831d121c48bf`.
- Original worker SHA-256: `e726a85afd175983c4c6b950c8083a7143e144f5519de4580535b42bd558d421`.
- Packed experimental worker SHA-256: `c5042110beffd8ed41f35693c06d1768bb5c297ab037abea0b783e6ed15c1a5d`.


## What was measured

- **Primary**: directly measured complete in-process parent wall time
  around producer, output encoding, actual parser, and independently
  bound replay. Production adapter's existing direct native timings
  also report admitted request framing, executable pin/copy/staging,
  worker process transport, and host decode/seal. No diagnostic
  monkeypatch or cProfile is active during primary trials. Neither
  process startup of the Python harness nor file interchange is in
  this primary total.
- **Boundary diagnostics**: separately instrumented invocations of the
  original functions on six preselected fixtures. Events record the
  actual request validation/copy/hash boundary, wire frame, pin/hash/
  stage and release, request file, managed process entry/exit, actual
  launch, stdout wait, child exit observation, and host response
  decoding, sealing serialization/hash construction, and structural
  validation. Some events are nested. Host frame assembly up to seal
  serialization is one interval between the two adjacent events
  from the same invocation. No phase attribution comes from subtracting
  independent medians. Process and queue waits include overlapping worker
  computation and I/O; they are not direct Rust CPU timers.
- **Hotspot diagnostics**: separate cProfile runs for certificate
  generation, output encoding, parsing, and independent replay.
  Instrumented wall/cumulative/self times have profiler overhead and are
  not the primary speed measurements. cProfile sees Python work and
  opaque worker waits, not Rust function-level activity.
- **Memory**: a fresh interpreter per case/mode reports Linux process
  `VmHWM` for the parent workload. Its waited-child
  `RUSAGE_CHILDREN.ru_maxrss` is recorded separately, not a concurrent
  process-tree sum, Rust-only allocation measurement, or contractual cap.
  Each larger measurement is an observation on this host, not a bound.
- The worker identity is an independently supplied pin for a trusted
  executable. Measurement and certificate digests are unkeyed; they
  do not attest execution or introduce general sandboxing. No new
  Stim run, fanout comparison, or 2,404-circuit extrapolation is claimed
  by this particular benchmark.

## Reproduction

Use CPython 3.12 and a Rust 1.85.1 toolchain on Linux. Choose fresh output
paths. Run only trusted workers: the pin derived below is from one's
own local locked builds, not from an unknown executable.

```sh
root=$PWD
run=$(mktemp -d)
export CARGO_TARGET_DIR="$run/target" RUSTUP_TOOLCHAIN=1.85.1
cargo build --locked --release \
  --example clifford_witness_native --example clifford_witness_native_packed \
  --manifest-path "$root/native/sharkbyte-rust/Cargo.toml"
original="$run/target/release/examples/clifford_witness_native"
mkdir "$run/candidate"
packed="$run/candidate/clifford_witness_native"
cp "$run/target/release/examples/clifford_witness_native_packed" "$packed"
python3 -I tools/benchmark_clifford_profile.py \
  --worker "$original" --worker-sha256 "$(sha256sum "$original" | cut -d' ' -f1)" \
  --candidate "$packed" --candidate-sha256 "$(sha256sum "$packed" | cut -d' ' -f1)" \
  --candidate-source native/sharkbyte-rust/examples/clifford_witness_native_packed.rs \
  --output "$run/phase8-profile.json.gz"
gzip -dc "$run/phase8-profile.json.gz" > "$run/phase8-profile.json"
```
