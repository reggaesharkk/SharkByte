# Phase 4: offline affine Clifford and Stim benchmark

[Raw Linux x86-64 measurements](benchmark-affine-stim-linux-x86_64.json).
The competitor process ran the actual [Stim 1.15.0 release](https://github.com/quantumlib/Stim/releases/tag/v1.15.0),
with NumPy 2.5.5. The raw record identifies the loaded Stim native
extension by SHA-256. See also [Gidney's Stim paper](https://arxiv.org/abs/2103.02202)
for its tableau and bulk sampling methods.

## Controlled corpus

Two deterministic families were evaluated at **10, 20, 50, 100, and 1,000
qubits**, with one warm-up and six timed rounds per family and size.
Backend order alternated. Each family has computational-basis input zero
and uses only X/Z/CX/H gates:

- **Signed GHZ:** one Hadamard, a nearest-neighbor CNOT chain, and one
  final Z. There are two nonzero basis amplitudes with opposite signs
  and affine support rank 1.
- **Signed product:** one Hadamard per wire and Z on odd-numbered wires.
  The affine support rank is the number of qubits. The footprint of its
  compact representation is not the number of nonzero amplitudes.
  In particular, the 1,000-qubit case has symbolic support size
  `2^1000` but does not materialize it.

Each workload used three selected basis queries, three probabilities on
an intentionally reordered four-wire marginal, and 1,024 terminal
shots on those four wires. Neither backend enumerated dense amplitudes or
support at any test size. The affine signed values were checked against
analytic controls. Stim's full-basis probabilities used stabilizer
`peek_z` and `postselect_z` on tableau copies and agreed with the
analytic squared magnitudes. The queried dyadic marginal probabilities
matched exactly. Sampling passed the analytic support and a conservative
frequency sanity threshold on each trial; counts and RNG streams were
not expected to match. We make no external check of global sign through
Stim.

## Measured results

All ten cases verified. Canonical certificate size includes the expected
circuit binding and six selected query claims; verified replay is an
independent arithmetic replay, not the certificate build timer.

| Qubits | Family | Rank | Affine build (ms) | Stim tableau build (ms) | Certificate bytes | Certificate build / replay (ms) | Peak KiB: affine / Stim / certificate |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 10 | GHZ | 1 | 0.025 | 0.009 | 813 | 0.059 / 0.080 | 14,996 / 31,684 / 15,068 |
| 10 | Product | 10 | 0.036 | 0.008 | 874 | 0.106 / 0.108 | 15,000 / 31,728 / 15,076 |
| 20 | GHZ | 1 | 0.031 | 0.010 | 975 | 0.056 / 0.116 | 14,996 / 31,628 / 15,064 |
| 20 | Product | 20 | 0.064 | 0.009 | 1,129 | 0.124 / 0.189 | 14,996 / 31,732 / 15,076 |
| 50 | GHZ | 1 | 0.060 | 0.013 | 1,443 | 0.078 / 0.134 | 15,012 / 31,816 / 15,084 |
| 50 | Product | 50 | 0.238 | 0.010 | 2,060 | 0.242 / 0.684 | 15,012 / 31,760 / 15,104 |
| 100 | GHZ | 1 | 0.095 | 0.014 | 2,224 | 0.101 / 0.188 | 15,008 / 31,960 / 15,116 |
| 100 | Product | 100 | 0.842 | 0.013 | 4,213 | 0.466 / 2.462 | 15,040 / 31,672 / 15,144 |
| 1,000 | GHZ | 1 | 0.922 | 0.264 | 18,073 | 0.517 / 1.599 | 15,312 / 33,244 / 15,564 |
| 1,000 | Product | 1,000 | 97.903 | 0.198 | 172,990 | 5.178 / 251.647 | 15,640 / 32,908 / 16,256 |

At 1,000 qubits, three-query and shot phase medians were:

| Family | Affine signed amplitude / Stim basis probability (ms) | Affine / Stim selected marginal (ms) | Affine terminal sample (ms) | Stim sampler setup / bulk shots / Python conversion (ms) |
| --- | ---: | ---: | ---: | ---: |
| GHZ | 0.012 / 2.714 | 0.019 / 1.800 | 0.185 | 0.656 / 0.178 / 1.417 |
| Product | 1.276 / 1,539.051 | 2.291 / 7.238 | 1.163 | 1.160 / 0.691 / 1.569 |

The largest absolute observed frequency discrepancies were `0.020508`
(affine) and `0.024414` (Stim). There were no samples
outside analytic support. Raw per-stage trials, warm-ups, rank,
circuit and certificate digests, gate throughput, and precompiled
shot throughput remain in the JSON artifact.

## Timing and memory boundaries

- Compact construction is `clifford_affine.run` including its admission
  and affine work. Stim tableau timing is a fresh `TableauSimulator`
  initialized at the same register width and run on the translated
  circuit. Translation from SharkByte's gate list is timed separately.
- The affine amplitude stage queries **signed** amplitudes; the Stim
  basis-probability stage answers only their **squared magnitude** and
  conditions on all bits. These are different APIs and work profiles,
  so their timings are not a like-for-like ranking. Marginal queries
  compare the same three selected four-wire probabilities.
- The affine sampling phase includes extracting its selected marginal
  and returning Python integers. Stim uses `Circuit.compile_sampler` and
  a real bulk `sample` call, returning a NumPy Boolean array. Measured
  sampler setup, bulk calls, and conversion to Python integers are
  separate. Phase medians should not be summed into an end-to-end win.
- Offline certificate build, canonical encoding, and independent
  **in-memory** verification are separately timed. Verification binds to
  an independently supplied expected circuit; the benchmark does not
  include file loading or claim a corresponding Stim certificate API.
  Digest values are integrity identifiers, not signatures or
  authenticated execution.
- Each peak RSS comes from a separate fresh Linux process's
  [`/proc/self/status` `VmHWM`](https://man7.org/linux/man-pages/man5/proc_pid_status.5.html)
  checkpoint after one workload. The JSON stores both post-import and
  post-workload checkpoints. Peaks include the interpreter/imports and
  retained output, and the certificate workload includes the producer.
  They are approximate kernel-observed high-water marks, not
  process-tree totals or enforced memory bounds.
- This is one host and two structured workloads, not a platform-wide
  speed or scalability claim. No arbitrary-Clifford, noisy-circuit,
  universal-simulation, dense-state, or production-backend claim is
  established by this benchmark.

## Reproduce on Linux

Use CPython 3.12 from the public checkout. The external dependency is
only for this benchmark harness, not SharkByte's installed CLI.

```sh
root=$PWD
bench=$(mktemp -d)
python3 -m venv "$bench/venv"
"$bench/venv/bin/python" -m pip install stim==1.15.0 numpy==2.5.5
"$bench/venv/bin/python" -I "$root/tools/benchmark_clifford_affine.py" \
  --sizes 10 20 50 100 1000 --trials 6 \
  --output "$bench/benchmark-affine-stim.json"
```
