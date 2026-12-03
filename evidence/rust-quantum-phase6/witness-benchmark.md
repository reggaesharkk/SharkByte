# Phase 6: checked Clifford witness benchmark

[Raw Linux x86-64 report (lossless gzip)](witness-benchmark-linux-x86_64.json.gz). This is a
fresh legacy v2 JSON versus witness v3 JSON and SCW3 run on the **same
21 requests** from [the archived Phase 5 benchmark](../rust-quantum-phase5/benchmark-contract-v2-linux-x86_64.json).
The driver verifies the pinned Phase 5 report self-hash, regenerates every
request with the original fixture generator, and matches its canonical
SHA-256. On each admitted request it also requires fresh v2 JSON output
bytes to match the archived v2 output digest and byte length, and compares
the exact ordered signed amplitudes and dyadic probabilities to the
archived control values.

Each request runs one warm-up and six timed trials per mode, using all
six order permutations. Both refusal controls have timing observations
and diagnostics; they do not contribute to admitted-workload ratios.
The driver checks that parsed certificates match their produced semantic
objects. Each successful run then obtains `VERIFIED` from the independent
checker with the separately supplied request. Hashes bind recorded bytes
and identities, not execution authorship or attestation.

## Observed measurements

All 19 admitted fixtures verified in all three modes, and both
expected refusals remained refusals. Every admitted fixture also had
identical canonical compact state bytes and ordered numeric claims
across the three modes.

Lower median replay time than v2 JSON occurred on **19/19**
witness JSON cases and **19/19** SCW3 cases. Lower
median total pipeline time occurred on **2/19** and
**0/19** cases respectively. These are descriptive
counts, not inference or speedup guarantees.

Across one complete artifact per admitted fixture, the total bytes were
**244,984** (v2 JSON), **397,489** (witness JSON), and
**259,121** (SCW3). This is a comparison with legacy **JSON**,
not a new timing or size comparison to the archived SCB2 binary.

Each triplet is **v2 JSON / witness JSON / SCW3**. Timings are medians
in milliseconds. The raw report includes ranges, encoding and parsing
times, matched ratios, per-mode memory, and certificate and request digests.

| Fixture | Producer build (ms) | Checked replay (ms) | Parent total (ms) | Complete certificate (bytes) |
| --- | ---: | ---: | ---: | ---: |
| cluster-chain 6q | 0.35 / 0.38 / 0.41 | 0.36 / 0.26 / 0.27 | 0.90 / 0.96 / 1.36 | 1,179 / 1,436 / 1,153 |
| cluster-chain 64q | 7.28 / 10.85 / 11.56 | 6.99 / 5.71 / 5.92 | 14.78 / 18.03 / 21.09 | 5,374 / 8,029 / 5,409 |
| cluster-chain 256q | 91.20 / 153.71 / 148.31 | 85.68 / 76.31 / 74.02 | 179.21 / 232.25 / 236.33 | 34,515 / 59,552 / 32,806 |
| dense-quadratic-phase 6q | 0.61 / 0.89 / 0.65 | 0.52 / 0.48 / 0.46 | 1.38 / 1.64 / 2.63 | 1,512 / 1,900 / 1,493 |
| dense-quadratic-phase 24q | 13.34 / 19.89 / 22.19 | 10.99 / 10.27 / 9.47 | 26.28 / 33.94 / 41.25 | 11,427 / 16,913 / 12,266 |
| dense-quadratic-phase 32q | 29.05 / 49.38 / 46.00 | 24.80 / 21.66 / 22.30 | 59.06 / 77.17 / 83.91 | 19,793 / 30,653 / 21,760 |
| repeated-expand-contract 6q | 1.36 / 1.63 / 1.67 | 1.51 / 1.51 / 1.42 | 3.38 / 4.29 / 5.90 | 2,904 / 4,264 / 3,240 |
| repeated-expand-contract 64q | 21.73 / 27.32 / 25.70 | 21.70 / 18.14 / 18.86 | 45.27 / 49.69 / 56.89 | 12,239 / 27,803 / 18,737 |
| repeated-expand-contract 128q | 37.87 / 47.82 / 48.23 | 39.40 / 32.85 / 32.94 | 80.12 / 85.29 / 92.98 | 12,708 / 38,197 / 23,039 |
| seeded-mixed-clifford 6q | 1.52 / 1.59 / 1.71 | 1.40 / 1.29 / 1.14 | 3.52 / 3.87 / 5.35 | 3,774 / 4,320 / 3,378 |
| seeded-mixed-clifford 64q | 5.37 / 6.53 / 6.80 | 5.28 / 4.07 / 4.18 | 11.84 / 12.76 / 15.92 | 8,127 / 10,397 / 7,172 |
| seeded-mixed-clifford 192q | 15.19 / 18.19 / 18.75 | 15.22 / 13.29 / 12.63 | 32.92 / 35.70 / 40.71 | 18,825 / 27,278 / 17,102 |
| long-adjacent-cancellations 6q | 0.64 / 0.72 / 0.67 | 0.65 / 0.52 / 0.54 | 1.64 / 1.67 / 2.59 | 2,360 / 2,700 / 2,151 |
| long-adjacent-cancellations 128q | 12.46 / 13.20 / 15.25 | 12.59 / 10.20 / 10.22 | 32.06 / 32.27 / 51.58 | 36,556 / 47,660 / 32,030 |
| nonzero-basis-signed 6q | 0.30 / 0.31 / 0.32 | 0.24 / 0.21 / 0.23 | 0.77 / 0.74 / 1.22 | 1,070 / 1,243 / 1,020 |
| nonzero-basis-signed 120q | 2.29 / 2.14 / 2.13 | 2.82 / 2.58 / 2.68 | 5.96 / 5.87 / 8.10 | 4,180 / 6,069 / 3,755 |
| seeded-inverse-roundtrip 6q | 2.32 / 2.81 / 2.86 | 2.33 / 1.91 / 1.99 | 5.64 / 6.16 / 9.04 | 3,718 / 4,312 / 3,387 |
| seeded-inverse-roundtrip 96q | 29.90 / 41.47 / 40.95 | 29.07 / 22.52 / 24.88 | 63.29 / 70.11 / 91.35 | 24,909 / 35,008 / 23,766 |
| seeded-inverse-roundtrip 256q | 78.52 / 97.96 / 99.28 | 72.02 / 59.61 / 62.24 | 158.29 / 167.70 / 189.52 | 39,814 / 69,755 / 45,457 |

Selected whole-process high-water observations (KiB, same order):

- cluster-chain 256q: 16,760 / 16,940 / 16,964.
- dense-quadratic-phase 32q: 16,992 / 17,240 / 17,260.
- long-adjacent-cancellations 128q: 17,556 / 17,724 / 17,740.
- seeded-inverse-roundtrip 256q: 17,620 / 17,856 / 17,864.

Refusal controls:
- dense-quadratic-phase 33q: all three modes refused during producer admission (`Hadamard replay limit exceeded`).
- over-width-control 1001q: all three modes refused during producer admission (`qubits must be a plain integer in the allowed range`).

## Comparability

- **Producer build** starts from the same request object and includes the
  mode's complete certificate generation. **Wire encode** is canonical
  JSON serialization or SCW3 encoding. **Wire parse** is the actual
  format's parser plus structural validation; parsing alone never gives
  a verification verdict. **Replay** is separately timed independent
  verification.
- **Parent total** is a directly measured wall interval in the benchmark
  process around the four stages together. It excludes subprocess
  startup, filesystem I/O, fixture generation, and the benchmark's
  post-timing comparisons. Stage medians are not subtracted or summed
  to obtain this figure.
- A fresh Linux process per workload/mode measures its approximate peak
  resident memory with [`/proc/self/status` `VmHWM`](https://man7.org/linux/man-pages/man5/proc_pid_status.5.html).
  The recorded absolute peak includes the interpreter, imported modules,
  fixture, and retained outputs. It is one observed checkpoint, neither
  a hard bound nor a worker-only metric. These isolated processes also
  record outer spawn-to-exit wall time separately; that measurement is
  not presented as stage latency.
- This measurement intentionally does **not** run Stim again. The Phase 5
  Stim marginal and terminal-sampling observations stay archived. Stim
  has no counterpart to these certificate-transport and witness-checking
  phases. In particular no new Stim timings, cross-tool speed ranking,
  or change to the historical global-phase boundary is inferred.
- All timing and memory observations are specific to this host, exact
  fixture, and checked-in implementation. Wire digests and byte sizes
  refer to complete canonical certificate encodings without an optional
  JSON file newline.

## Reproduce

With CPython 3.12 on Linux, from the public checkout:

```sh
python3 -I tools/benchmark_clifford_witness.py --trials 6 \
  --output /tmp/sharkbyte-witness-benchmark.json
```

Use a new output path. This fixture does not require Stim or add a
dependency to SharkByte's installed CLI.

The compressed record retains every byte of the original JSON. Run:

```sh
gzip -dc evidence/rust-quantum-phase6/witness-benchmark-linux-x86_64.json.gz > raw-witness-benchmark.json
sha256sum raw-witness-benchmark.json
```

Expected uncompressed file SHA-256: `092173692d17561dc582978dd5dae7ed9f8937ff2128774ecd1a04edffb39414`.
