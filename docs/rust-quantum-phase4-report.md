# Phase 4: scalable, checked Clifford computation

Public [draft PR #42](https://github.com/reggaesharkk/SharkByte/pull/42) from
[Phase 3](https://github.com/reggaesharkk/SharkByte/commit/25d0056f83b1dae475aa25b2b726d59151f72e1d).
All three earlier phases, their accepted theorem inventories and raw
benchmarks, signed-zero counterexamples and historical Gate 4c **FAIL**
are preserved. No installed backend, public limit or verifier default
changes. No registry, private implementation, merge, or release.

## PASS

- **Concrete wire pairing (39 theorems):** Lean checks LSB target masks, fixed-point-free
  XOR pairing, width, complete/disjoint low/high pairs, preservation of the
  other bits used by CX control, and how indexed X/Z/CX/H actions map to
  the historical integer pair model and its energy identities.
- **Interval arithmetic (26 theorems):** Lean checks the scaled floor-square bracket
  including the concrete 128-bit √2 bounds, sign-sensitive interval
  multiplication, dyadic alignment, endpoint comparison and exact
  sums of squared candidates. Checks apply to the mathematical model,
  not to compiled Python or Rust.
- **Toolchain compatibility:** New scoped checks replay on Lean 4.19.0
  and 4.35.0. The unmodified historical source also replays with the
  separately recorded 4.35 command with the same 22 historical theorem
  inventories. The old version-pinned runner and accepted records were
  not edited or relabeled. For the 39 new pairing theorems, two bound
  lemmas additionally depend on `Quot.sound` under 4.35.0; the 26
  interval inventories match across versions. Raw inventories retain
  these distinctions rather than treating compiler versions as interchangeable.
  See the [wire replay record](../evidence/rust-quantum-phase4/wire-kernel-linux-x86_64.json)
  and [interval proof scope](../evidence/rust-quantum-phase4/interval-proof-scope.md).
- **Compact, signed Cliffords:** A real affine-support producer and
  a separate checker track exact global phase, replay X/Z/CX/H, and
  check the exact final compact state, selected signed amplitudes and
  dyadic terminal Z probabilities. The checker binds a separately
  supplied expected circuit, including the initial basis, and rejects
  rehashed forgeries. Neither checker nor producer needs a dense state
  for these checks. See [the representation, contract and limits](compact-clifford-research.md).
- **Scoped cross-checks:** Full signed states and terminal marginals
  matched the Phase 3 exact reference on deterministic small circuits.
  Large tests compare analytic or Stim outputs on equivalent tasks,
  not global phase claims from Stim.

## FAIL

- An equivalent probability distribution is not evidence of exact
  signed amplitudes. Sign-only forgeries with unchanged probabilities
  are rejected. The historical SBQ1/H4 imaginary signed-zero
  counterexample and Gate 4c strict containment **FAIL** remain unchanged.
- **Not a general Stim speed advantage:** At 1,000 wires, Stim
  built both tableaus faster after translation and had faster precompiled
  terminal sampling medians. No simulator-wide ranking is supported.
- A legacy, command-line-pinned 4.19 replay is **not** a drop-in 4.35
  command. Use the separate compatibility replay; no older evidence
  is overwritten.

## OPEN

- Formal refinement of the concrete Python pairing/interval code,
  compact affine producer and checker, an authenticated or succinct
  certificate protocol, and any H4 rounding or per-prefix equivalence.
- Performance outside the measured structured workloads and host,
  and denser workloads that can exceed the offline work budgets.

## UNSUPPORTED

General quantum simulation, general sandboxing, arbitrary complex
states or gates, mid-circuit feedback, complete large state
enumeration, guaranteed benchmarking dominance over Stim, and H4 or
native-registry certification by this experiment. Terminal sampling is
unverified seeded simulation; certificates cover selected probabilities,
not the sampler's random bits.

## Scaling and evidence

Ten cases: signed GHZ and signed full-support products at 10, 20, 50, 100,
and 1,000 wires. Each used six timed trials after warm-up, three selected
amplitudes, three ordered four-wire probabilities, and 1,024 terminal
shots. All analytic and Stim probability controls agreed. Here are the
1,000-wire medians (milliseconds) and certificate sizes:

| Control | Support rank | Affine / Stim compact build | Affine / Stim terminal sampling | Independent replay | Certificate bytes |
| --- | ---: | ---: | ---: | ---: | ---: |
| signed-ghz | 1 | 0.922 / 0.264 | 0.185 / 0.178 | 1.599 | 18,073 |
| signed-full-support-product | 1000 | 97.903 / 0.198 | 1.163 / 0.691 | 251.647 | 172,990 |

Stim build excludes translation; bulk sampling excludes measured sampler
compilation and output conversion. Affine sampling includes marginal
extraction. The sample APIs return different data formats and RNG
sequences. Stim probabilities are squared magnitudes, not signed
amplitudes or a corresponding verified certificate. See the [benchmark methods and all sizes](../evidence/rust-quantum-phase4/benchmark-affine-stim.md).

The two requests and exact certificates are archived separately as
[GHZ request](../evidence/rust-quantum-phase4/example-1000q-ghz-request.json) / [certificate](../evidence/rust-quantum-phase4/example-1000q-ghz-certificate.json)
and [product request](../evidence/rust-quantum-phase4/example-1000q-product-request.json) / [certificate](../evidence/rust-quantum-phase4/example-1000q-product-certificate.json).
Canonical sizes shown above exclude the terminal LF in the archived files.


[Phase 4 raw evidence](../evidence/rust-quantum-phase4/) includes accepted
formal replay inventories, platform and toolchain identities, timing
samples, memory observations, and canonical certificate sizes. Timings
separate construction, selected probability/amplitude queries, sampling
setup and execution, and independent replay. Memory observations are
not hard resource limits. The measured state at 1,000 qubits is compact
even where its support has size `2^1000`; it was never enumerated.
