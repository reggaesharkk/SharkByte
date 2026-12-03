# Native producer full-path benchmark

[Raw compressed samples](native-full-linux-x86_64.json.gz) retain all five
paired paths, one warm-up + five cyclic-order trials per mode and case,
including the two expected refusals. The original 19 admitted requests and
2 refusal requests are regenerated and checked against the pinned Phase 5
archive. Output signed claims and compact final states match the archive.
Native v3 JSON and SCW3 were each byte-for-byte equal to their Python
producer counterparts on all 19 admitted cases. No independent check was
removed. The native example does not authorize results.

Linux x86-64, CPython 3.12.16, Rust 1.85.1. Main benchmark pinned to logical
CPU 8, with other research jobs potentially running on different logical
CPUs. Pinning is not an exclusive-host guarantee. Native build timings
include request framing, identity check and staging, actual worker process,
response decode and v3 seal validation. All paths time certificate encode,
parse, and independent verify separately. Totals are directly measured
around those complete stages, not sums/differences of medians. No
filesystem certificate transport or outer Python interpreter startup is
charged to those stage totals. Worker startup and staging are included.

| Case | v2 JSON | Python v3 JSON | Native v3 JSON | Python SCW3 | Native SCW3 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 256-wire cluster total, ms | 177.11 | 229.83 | **99.55** | 242.07 | 110.20 |
| 32-wire dense total, ms | 56.33 | 80.03 | **39.86** | 84.27 | 49.72 |
| 192-wire mixed total, ms | 33.90 | 36.76 | **25.66** | 41.35 | 33.43 |

Native JSON had lower full-path median than both comparable Python v3
JSON and legacy v2 JSON in **10/19** cases against each baseline (the sets
need not be identical). Median of per-case full-path ratios: **0.909**
(native/Python v3 JSON) and **0.898** (native/legacy v2 JSON). Native SCW3
beat Python SCW3 in **11/19** cases and legacy v2 JSON in **7/19**.
There is no universal speedup and no new Stim measurement. Across the
corpus the unchanged formats totaled 244,984 B (v2 JSON), 397,489 B
(v3 JSON), 259,121 B (SCW3).

Memory observations are fresh process high-water marks per variant and
case. Example 256-wire cluster Python-parent VmHWM in KiB:
16,384 / 16,568 / 16,908 / 16,588 / 16,928 in the table order.
The waited-on child high-water mark was 16,256 KiB for both native modes,
using Linux `RUSAGE_CHILDREN`; it is not isolated Rust heap usage
and can include pre-exec inherited footprint. Neither should be added or
interpreted as simultaneous family peak or worst-case memory. Stage timing
uses `-OO`; fresh memory subprocesses use the ordinary interpreter mode.

Archived full native correctness on this exact pinned worker:
[2,404 exact circuits under Python -OO](native-exact-linux-x86_64.json),
9,872 signed amplitudes, 31,252 terminal marginals, original stream hash.
The platform workflow additionally replays the unchanged Python corpus
and a stratified native exact sample across Linux/Windows x64/ARM64.

Uncompressed file SHA-256:
`bf0a7d185fdc29650f250e05b1930f6c816aec2fbd1bd4d70f74f104c0254112`.
Compressed file:
`6b04eb4f71a61ee06e60c007222adb72bad74ab3394540d906ad7a7bb98a2996`.
The record contains compiler version, source hashes, worker SHA-256, all
samples and the self-hash `b8560fcffb26123b3ed5d20e010dd8c7e6703163e616266594cae14e7bbaf5c4`.

```sh
cargo build --locked --release --manifest-path native/sharkbyte-rust/Cargo.toml --example clifford_witness_native
worker=native/sharkbyte-rust/target/release/examples/clifford_witness_native
# Pin to a suitable local CPU if repeating the reported affinity-controlled run.
python -OO -I tools/benchmark_clifford_native.py --worker "$worker" \
  --worker-sha256 "$(sha256sum "$worker" | cut -d' ' -f1)" \
  --compiler "$(rustc -vV)" --output /tmp/sharkbyte-native-full.json
```
