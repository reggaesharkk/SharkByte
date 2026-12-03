# Phase 5: formally checked compact quantum contract research

Public [draft PR #42](https://github.com/reggaesharkk/SharkByte/pull/42),
from [Phase 4](https://github.com/reggaesharkk/SharkByte/commit/cf4e41feed36916f811639723b5c88608e3b3205).
The four prior phases, nine prior green workflows, accepted theorem
inventories, raw benchmarks, signed-zero evidence, v1 checker and
archives, and historical Gate 4c **FAIL** are retained. None of the
new tools is an installed backend or registry activation.

## PASS

- **External request binding:** v2 binds version, policy, ordered
  circuit, initial basis and ordered amplitude/marginal queries. Both
  JSON and binary ultimately require the external expected request
  and the same independent replay. Rehashed incomplete, extra,
  reordered, substituted or duplicate claims are refused, as are
  malformed or noncanonical encodings. The archived v1 certificate
  still replays unchanged.
- **Complete paired format test:** JSON-v2 and SCB2 encode the same
  semantic certificate. Parsing checks structure/seal; neither format
  bypasses arithmetic verification. See the [contract](clifford-contract-v2.md)
  and [binary specification](clifford-binary-v2.md).
- **Scoped formal progress:** Lean 4.35.0 accepted **101 theorems**
  at trust level zero: 59 affine-foundation results and 42 Hadamard
  contraction results. The foundation model derives coordinate
  uniqueness, signed numerator normalization, X/Z/CX and full
  pointwise H growth, and exact projection-rank marginals from
  separately valid image/kernel bases. The H decrease model derives
  the Boolean quadratic derivative, pivot split/inverses, actual
  cancellation, unique surviving sign and explicit reduced
  quadratic phase. It does not assume the cancellation conclusion.
  [Foundation inventory](../evidence/rust-quantum-phase5/affine-lean-4.35.0-linux-x64.txt)
  and [contraction replay](../evidence/rust-quantum-phase5/hadamard-contraction-lean435-linux-x86_64.json)
  retain the exact axiom dependencies and source/toolchain identity.
- **Separate Rust kernel:** Safe packed-word GF(2) factor/solve and
  quadratic sign evaluation agreed with independent Python on all
  448 tested coefficient masks/signs/ranks; malformed inputs were
  refused. It is not used by the producer or verification verdict.

## FAIL

- A global sign cannot be certified from matching terminal
  probabilities alone. Rehashed wrong claims or phase forgeries do
  not verify. Historical Gate 4c strict containment remains **FAIL**;
  Phase 5 does not alter any H4 signed-zero/correspondence result.
- SCB2 used **52.9–87.1% fewer bytes** across the 19 successful cases,
  but its median parsing was slower in **16 of 19**. This is not a
  reliable decode-speed win.
- Faster isolated Rust arithmetic does not establish a faster complete
  workflow. On the smallest measured kernel workload, the full Rust
  process round trip was slower than the in-process Python kernel.

## OPEN

- Concrete Python/Rust implementation refinement to the Lean models,
  full executable certificate correctness, a checked interpretation
  of the symbolic normalized amplitudes into real/complex machine
  behavior, and authenticated provenance,
  and cross-host performance. The kernel check is not formal evidence
  about process transport, packaging, compiler arithmetic or containment.
- Further compact-format and checker optimization, and any future
  private-integration adapter review. No registry is activated.

## UNSUPPORTED

General quantum simulation, complex or out-of-subset operations, large
dense enumeration, H4 certification, general sandboxing, succinct
cryptographic proof claims, and new installed limits or defaults.

## Measurements and refusals

The full matrix attempted **21 workloads**: **19 passed**, two were
explicitly refused (1,089 Hadamards in the 33-qubit complete graph,
and 1,001 qubits), and none failed unexpectedly. Across seven small
cases, all **448 signed amplitudes** matched the Phase 3 integer reference.
Actual Stim 1.15.0 matched all 16 ordered four-wire marginal outcomes on
each admitted case. Both terminal samplers passed support/frequency
controls; different RNG streams were not compared as identical.
No larger global sign claim is inferred from Stim.

| Case | Complete v1 JSON bytes | Complete v2 JSON bytes | Complete SCB2 bytes |
| --- | ---: | ---: | ---: |
| 32-qubit complete graph | 19,519 | 19,793 | 5,876 |
| 256-qubit cluster | 34,167 | 34,515 | 16,245 |
| 256-qubit inverse | 39,312 | 39,814 | 10,795 |

For the 256-qubit cluster, median v2 JSON / SCB2 structure-and-seal
parse time was **2.647 / 2.993 ms**; separate independent replay was
**140.239 / 129.151 ms**. Both decoders yield the same semantic record
and call the same checker. The smaller encoding does not establish
a parsing or replay speed advantage. See [all cases, refusals and
Stim timing boundaries](../evidence/rust-quantum-phase5/benchmark-contract-v2.md).

On the separate full-rank 1,000-qubit kernel fixture (128 ordered
queries), median exact factor/solve/phase was **56.385 ms** in-process
Python, **2.245 ms** inside the Rust worker, and **5.186 ms** for the
whole Rust process round trip on this Linux x64 host. At 10 qubits,
the whole Rust process was slower (**1.265 ms** vs **0.156 ms** Python).
These are matching kernels, not full simulator/checker timings.
The representative profiles identify basis formation and Hadamard
updates as costs worth investigating, but do not imply that replacing
the full checker with the benchmark kernel preserves independence.
See [the kernel boundaries and raw samples](../evidence/rust-quantum-phase5/kernel.md).

See the [raw evidence directory](../evidence/rust-quantum-phase5/) for
complete measurement windows, source and executable/toolchain hashes,
accepted Lean inventories, and reproducible examples. Read the same
output semantics and cost boundaries before comparing timings.
