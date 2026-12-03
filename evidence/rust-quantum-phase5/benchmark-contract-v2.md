# Phase 5: controlled Clifford workloads and complete V2 encodings

[Raw Linux x86-64 measurements](benchmark-contract-v2-linux-x86_64.json).
The external path uses the actual [Stim 1.15.0 release](https://github.com/quantumlib/Stim/releases/tag/v1.15.0)
and NumPy 2.5.5; the raw report binds the loaded native Stim extension
by SHA-256. See the [Stim paper](https://arxiv.org/abs/2103.02202) for
tableaux and its compiled sampling approach.

## Corpus and verification method

The deterministic corpus has seven controlled workload families:
chain cluster states and dense quadratic-phase graph states (each CZ
is H–CX–H), repeated rank expansion/contraction, seeded mixed real
Cliffords, long adjacent cancellation schedules, signed nonzero-basis
inputs, and seeded circuits followed by their reverse-order inverse.
One out-of-width control is also attempted. The small versions use six
qubits and at most 256 gates so every signed amplitude can be compared
against the separate Phase 3 integer evolution. That check uses integer
sign and squared-magnitude equality, not binary64 tolerance. The mixed
and inverse schedules use a fixed per-case seed, and gate budgets and
source digests are retained.

The admitted larger workloads include a 256-qubit cluster, a 32-qubit
complete graph exactly at 1,024 Hadamards, a 192-qubit mixed case, and a
256-qubit inverse round trip. The 33-qubit complete graph intentionally
submits 1,089 Hadamards; the width control intentionally submits 1,001
qubits. Both the producer and V2 contract attempts are measured and
reported as explicit refusals, not omitted from the corpus or counted as
successful execution. The affine checker does not emit dense states for
any larger case.

Each successful case uses one warm-up and six alternating trials. Stim
runs the same gates and initial basis, conditions a fresh tableau copy
using `peek_z`/`postselect_z`, and compares the four-wire marginal in
the specified nonascending wire order. All 16 marginal outcomes are
cross-checked outside timing; three selected marginals are timed in each
engine. Each terminal sampler uses 1,024 selected-wire shots. Seeded
histograms are checked for exact support and a conservative frequency
tolerance, not equality of independent RNG streams. Stim does not
cross-check signed amplitudes or global sign.

## Encoding and profiling boundaries

- V1 records are reconstructed with the same input and selected claims,
  independently replayed by the legacy checker, and inventoried as
  complete canonical JSON byte sizes. V1 and V2 are different contracts.
- The **same semantic V2 certificate** is serialized as canonical JSON
  and as transcodable binary. Sizes cover the **complete encodings**,
  including all required bindings and digests. The production
  `parse_certificate` and binary `decode` independently parse and
  validate structure and integrity without arithmetic replay. Each
  decoded object then separately reaches **VERIFIED** against the
  original expected request. Parsing does not imply verification.
- Constructing the affine state, selected amplitudes and marginals,
  certificate construction, JSON serialization, binary encoding, parsing,
  and replay are directly timed. For Stim, circuit translation, tableau
  construction/execution, sampler compilation, bulk shot generation,
  and NumPy-to-Python shot conversion are separate timings. Do not add
  medians or treat mismatched interface costs as an engine-wide ranking.
- Representative producer and independent verifier calls were profiled
  separately with Python `cProfile`. The record retains primitive and
  total calls, self and cumulative costs, and the top function records.
  Profile instrumentation is not included in ordinary timing medians.
- Parse refusals retain diagnostics for duplicate/noncanonical JSON and
  truncated/trailing-byte binary. Expected resource refusals retain
  diagnostics and measured elapsed time for each attempted path.
- This is an offline research benchmark, not an installed production
  backend, timing attestation, authenticated execution, or coverage of
  every Clifford family, host, or schedule.

## Measured results

**19 of 21 cases passed**, and the two out-of-budget requests
produced expected refusals. There were no unexpected stops.
All **448** small-case signed amplitude comparisons and all per-case
sixteen-outcome Stim marginal checks agreed. Maximum sample frequency
deviations were 0.024414 (affine) and
0.027344 (Stim); neither sampler emitted outside support.

Complete certificate size in bytes. Parse and replay are separate median
milliseconds; each timing cell reads **JSON V2 / binary V2**.

| Family | Qubits | Gates | Rank | JSON V1 | JSON V2 | Binary V2 | V2 parse/validate (ms) | V2 replay (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| cluster-chain | 6 | 21 | 6 | 919 | 1,179 | 186 | 0.170 / 0.178 | 0.328 / 0.297 |
| cluster-chain | 64 | 253 | 64 | 5,090 | 5,374 | 1,821 | 0.662 / 0.706 | 6.980 / 7.525 |
| cluster-chain | 256 | 1,021 | 256 | 34,167 | 34,515 | 16,245 | 2.647 / 2.993 | 140.239 / 129.151 |
| dense-quadratic-phase | 6 | 51 | 6 | 1,252 | 1,512 | 296 | 0.301 / 0.259 | 0.575 / 0.843 |
| dense-quadratic-phase | 24 | 852 | 24 | 11,155 | 11,427 | 3,339 | 1.725 / 2.706 | 13.121 / 13.253 |
| dense-quadratic-phase | 32 | 1,520 | 32 | 19,519 | 19,793 | 5,876 | 2.766 / 3.872 | 32.563 / 31.206 |
| repeated-expand-contract | 6 | 192 | 0 | 2,640 | 2,904 | 681 | 0.473 / 0.447 | 1.537 / 1.361 |
| repeated-expand-contract | 64 | 1,024 | 0 | 11,917 | 12,239 | 3,219 | 1.903 / 2.471 | 23.352 / 25.664 |
| repeated-expand-contract | 128 | 1,024 | 0 | 12,324 | 12,708 | 3,267 | 2.511 / 2.523 | 42.476 / 43.922 |
| seeded-mixed-clifford | 6 | 256 | 5 | 3,512 | 3,774 | 1,023 | 0.529 / 0.611 | 1.316 / 1.325 |
| seeded-mixed-clifford | 64 | 512 | 47 | 7,805 | 8,127 | 2,495 | 1.712 / 2.143 | 7.850 / 7.958 |
| seeded-mixed-clifford | 192 | 1,024 | 105 | 18,384 | 18,825 | 7,085 | 3.418 / 3.877 | 22.944 / 24.335 |
| long-adjacent-cancellations | 6 | 128 | 0 | 2,096 | 2,360 | 553 | 0.430 / 0.545 | 0.885 / 0.878 |
| long-adjacent-cancellations | 128 | 2,900 | 0 | 36,172 | 36,556 | 10,343 | 6.882 / 8.334 | 14.526 / 16.310 |
| nonzero-basis-signed | 6 | 7 | 3 | 808 | 1,070 | 138 | 0.114 / 0.092 | 0.257 / 0.149 |
| nonzero-basis-signed | 120 | 121 | 60 | 3,804 | 4,180 | 1,828 | 0.402 / 0.463 | 1.869 / 1.743 |
| seeded-inverse-roundtrip | 6 | 256 | 0 | 3,454 | 3,718 | 989 | 0.574 / 0.622 | 1.454 / 1.481 |
| seeded-inverse-roundtrip | 96 | 2,000 | 0 | 24,558 | 24,909 | 7,147 | 3.960 / 4.559 | 30.177 / 32.665 |
| seeded-inverse-roundtrip | 256 | 3,000 | 0 | 39,312 | 39,814 | 10,795 | 5.302 / 6.648 | 73.885 / 80.794 |

Binary V2 took **52.9% to 87.1% fewer bytes**
than complete JSON V2 in these cases, but binary parsing was slower in
**16/19** case medians. The median of per-case binary/JSON
parse-median ratios was **1.15×**. Compactness does not imply faster
decoding or arithmetic replay.

### Representative actual pipeline phases

| Case | Affine build / Stim tableau (ms) | Stim translate (ms) | Affine shots / Stim bulk (ms) | Stim sampler setup / output conversion (ms) |
| --- | ---: | ---: | ---: | ---: |
| cluster-chain 256q | 111.995 / 0.074 | 21.822 | 0.525 / 0.089 | 0.181 / 1.772 |
| dense-quadratic-phase 32q | 31.920 / 0.083 | 47.338 | 0.373 / 0.117 | 0.174 / 1.765 |
| seeded-mixed-clifford 192q | 17.434 / 0.090 | 25.478 | 0.646 / 0.105 | 0.197 / 1.793 |
| seeded-inverse-roundtrip 256q | 85.419 / 0.443 | 60.404 | 0.179 / 0.179 | 0.582 / 1.732 |

### Profiled hotspots

The separate cProfile records retain exact function names and line
numbers. Representative self times below **include profiler overhead**.

| Case | Producer hotspot (calls, self ms) | Independent checker hotspot (calls, self ms) |
| --- | --- | --- |
| cluster-chain 256q | _linear_basis (510, 79.27) | _Span.__init__ (768, 83.76) |
| dense-quadratic-phase 32q | _linear_basis (992, 23.14) | _hadamard (1,024, 10.94) |
| long-adjacent-cancellations 128q | _preflight (1, 3.84) | _read_circuit (4, 12.42) |
| seeded-inverse-roundtrip 256q | _linear_basis (489, 32.38) | _Span.__init__ (774, 37.91) |

Repeated elimination in the producer and independent checker is a
target for further bounded work. Long cancellations also expose
circuit-reading and canonical-validation overhead despite final rank zero.
No profiling evidence supports an end-to-end Rust simulator speedup.

### Retained refusals

| Case | Attempted limits | Producer diagnostic | V2 contract diagnostic |
| --- | --- | --- | --- |
| dense-quadratic-phase 33q | 1,089 H, 1,617 gates | outside affine Hadamard-count limit | Hadamard replay limit exceeded |
| over-width-control 1,001q | 0 H, 0 gates | outside affine qubit limit | qubits must be a plain integer in the allowed range |

All four parse controls refused in the smoke case:
- binary_trailing_byte: trailing SCB2 bytes
- binary_truncated: truncated SCB2 certificate
- json_duplicate_member: duplicate JSON member
- json_noncanonical_suffix: noncanonical Clifford contract JSON

## Reproduce

Run with CPython 3.12 from the public checkout. Only this research
benchmark uses the external package.

```sh
root=$PWD
bench=$(mktemp -d)
python3 -m venv "$bench/venv"
"$bench/venv/bin/python" -m pip install stim==1.15.0 numpy==2.5.5
"$bench/venv/bin/python" -I "$root/tools/benchmark_clifford_contract_v2.py" \
  --trials 6 --output "$bench/benchmark-contract-v2.json"
```
