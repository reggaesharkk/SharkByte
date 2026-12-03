# Native performance Phase 2 decision report

[Draft PR #42](https://github.com/reggaesharkk/SharkByte/pull/42), public code only.
Preserved [Phase 1](https://github.com/reggaesharkk/SharkByte/commit/02d2cab55eb7022455811c3924233ce7102e33d3),
its [green Rust matrix](https://github.com/reggaesharkk/SharkByte/actions/runs/47122671522),
the prior raw benchmark, and the original SBQ1 signed-zero counterexample.
Python remains the default. No merge, release, registry activation, or
private implementation is part of this change.

## PASS

- **SBB2 bounded batch path:** One staged SHA-256-pinned worker per finite
  batch; strict framed order, exact request echo, bytes, cumulative
  work and shot limits, timeout/refusal, and no unchecked results. Each
  circuit goes through the existing independent matrix reference,
  normalization check and seeded sampling even on the Rust path.
- **Scoped process cleanup:** POSIX dedicated process group and Windows
  Job Object with a gated input pipe. Tests use actual worker descendants,
  including a timeout control. See [the cleanup boundaries](rust-batch-process-cleanup.md).
- **Complex research probe:** Separate SBC1 example, not an activated
  backend. Independent public H4 replay matched **10,108 real/imaginary
  binary64 words at every tested prefix across 18 fixtures** on Linux
  x64. Includes signed zeros, subnormals, cancellation and complex
  initial states. Fifteen malformed/refusal cases were rejected. The
  `Z|0⟩` control reproduced imaginary `8000000000000000` in SBC1 and H4.
- **Performance characterization:** Same source corpus and seeds for
  default Python complex, like-for-like Python real and Rust SBB2.
  Direct stage timing, external end-to-end timing, and observed memory
  are recorded separately. All compared numerical results agreed
  (zero reference error and probability delta on this corpus, exact counts).
- **Legacy and negative checks:** 17 isolated-install acceptance checks
  and 50 legacy tests per optimization mode passed on Linux x64. The batch
  and cleanup tests ran normally and under `-OO`; malformed requests,
  misbound responses and wrong amplitudes were explicitly refused.

## FAIL

- The preserved SBQ1 response has no imaginary word and represents the
  affected zero as imaginary `0000000000000000` in the bridge. It still
  fails full complex-word equality with H4.
- **Single-circuit speedup failed on this corpus:** Rust had the slowest
  median for batch size 1. At size 10 the timing ranges overlapped;
  the small median lead is not evidence of a reliable speedup.
- Historical Gate 4c strict containment remains **FAIL**; neither batch
  process cleanup nor the complex fixture result changes that verdict.

## OPEN

- Universal SBC1 native-vs-H4 correspondence, rounding/environment
  proof, certified error accounting, and authenticated provenance.
- Hostile startup or escaped-descendant containment, hard resource
  enforcement, and cross-platform performance generalization. The
  Windows Job assignment precedes request input, not execution of
  early process initialization.

## UNSUPPORTED

- General sandboxing, long-lived service use, unrestricted native
  circuits, rotations/controlled phase, pruning, renormalization,
  H3/H4 certificate generation by the new protocols, and use of the
  inactive registry or any non-quantum capability.

## Performance and bottlenecks

Six balanced trials per backend and size; one warm-up each. The corpus
uses distinct 6-qubit circuits, 256 X/Z/CX/H gates and 128 shots each.
Columns list medians as **Python complex / Python real / Rust SBB2**.

| Circuits | Complete CLI (ms) | Throughput (circuits/s) | Waited CLI peak RSS (MiB) |
| ---: | ---: | ---: | ---: |
| 1 | 51.29 / 53.08 / 54.98 | 19.50 / 18.84 / 18.19 | 14.57 / 14.57 / 14.57 |
| 10 | 89.83 / 97.59 / 88.16 | 111.32 / 102.47 / 113.44 | 14.82 / 14.82 / 14.82 |
| 100 | 453.88 / 435.72 / 366.42 | 220.32 / 229.51 / 272.91 | 18.99 / 18.99 / 19.25 |
| 1000 | 4189.05 / 4202.47 / 3341.79 | 238.72 / 237.96 / 299.24 | 74.99 / 75.08 / 75.86 |

**End-to-end PASS at 100 and 1,000 on this host.** The Rust trial
ranges did not overlap either Python range at those two sizes. At
1,000 circuits Rust took 3.342 s versus 4.189 s (complex Python)
and 4.202 s (real Python), or about 1.25× throughput versus both.
The 1,000-circuit peak memory metric is comparable, not lower in Rust.

At 1,000, the Rust-path reference stage took 2.420 s at the median
and accounted for 72.3% of Rust wall time at the median of the paired
per-trial fractions. Parsing/preparation was 553 ms and sampling/result
construction 152 ms. Direct Rust-side host measurements: pin/stage
1.05 ms, process launch 0.63 ms, header wait 15.89 ms, frame collection
7.25 ms and amplitude decode 13.22 ms. The Python real and complex
kernel windows were 821 ms and 897 ms respectively. The retained
reference, not process startup, is the dominant batched cost.

See [raw benchmark and complex replay evidence](../evidence/rust-quantum-phase2/)
for source and executable hashes, compiler versions, clocks, samples
and reproduction instructions. The timing experiment is not a
cross-platform benchmark. The complete latency metric includes installable
CLI launch and writes configured for the experiment. Parent-side stage
windows are measured within the same execution; worker activity overlaps
the corresponding pipe waits. Uninstrumented time is not inferred by
subtracting independently measured medians.
