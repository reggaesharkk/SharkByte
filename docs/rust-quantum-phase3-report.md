# Native performance Phase 3: exact mathematical verifier

Public [draft PR #42](https://github.com/reggaesharkk/SharkByte/pull/42),
from [Phase 2](https://github.com/reggaesharkk/SharkByte/commit/ebc9858e406bb3ef5a6368b7e040695fceb2324b).
The seven prior green workflows, both prior raw benchmark sets, signed-zero
control, and Gate 4c strict containment **FAIL** are preserved. No private
worktree, registry activation, merge, or release is part of this phase.

## PASS

- **Exact ideal reference:** In the admitted real basis-state subset,
  numerators use one common power of √2. X/Z/CX preserve integer energy,
  H doubles it, and final `Σ n[j]² = 2^h` is checked. Odd-H comparison
  uses a 128-bit outward dyadic bracket; for even H the ideal dyadics
  are exact. Binary64 candidate values and candidate squared norm are
  compared using integer arithmetic, with exact rational thresholds.
  See the [transition proof and bound](quantum-exact-reference.md).
- **Default preserved:** The matrix verifier remains the default.
  The new exact choice is explicitly experimental and opt-in, with
  separate receipt evidence. SBQ1 and SBB2 bytes, request binding and
  executable pinning are unchanged. The checked candidate and seeded
  sampler are the same, not an ideal-state replacement.
- **Adversarial controls:** Explicit refusal under normal Python, `-O`,
  and `-OO` for wrong phase/sign with unchanged probabilities, forged
  states and request echoes, malformed gates, and out-of-tolerance
  candidates. Both odd/even H tolerance boundaries and independent
  candidate normalization boundaries are tested; long H schedules,
  signed zeros as values, cancellation, and subnormals are covered.
- **Separate larger research profile:** 13 offline ideal-reference
  cases at 7–10 qubits matched a distinct exact gather evaluator.
  Nine preflight refusals passed. This is not a change to the 6-qubit
  public limits or a larger Rust validation or speedup.
- **Formal model only:** Standalone Lean kernel replay accepted 22
  theorems (5 axiom-free, 10 depending only on `propext`, 7 depending
  on `propext` and `Quot.sound`), with exact per-theorem inventory.
  This models integer layers and normalization on legal layouts;
  it proves no implementation refinement.

## FAIL

- **Universal end-to-end speedup:** The single-circuit Rust median was
  54.74 ms with exact verification versus 52.59 ms with the matrix
  verifier. The batched advantage does not establish a single-call win.
- **Drop-in H4 equivalence:** The final-value verifier does not verify
  signed-zero word identity or H4 per-prefix arithmetic. The previous
  SBQ1 signed-zero control and historical Gate 4c strict containment
  failure remain unchanged.

## OPEN

- Formal refinement of the Python and Rust programs to the abstract
  model; formal correspondence of the concrete wire indexing, dyadic
  comparison implementation and native floating-point execution.
- Generalization of performance to other hosts, circuits, or larger
  qubit counts; identity or provenance of the execution environment.

## UNSUPPORTED

- Complex candidates beyond mathematical zero imaginary part, arbitrary
  initial superpositions, rotations, measurement feedback, pruning,
  renormalization, H4 certification, general sandboxing, and native
  registry activation.

## Performance on the pinned Phase 2 corpus

**PASS at 1,000 circuits on the measured Linux x64 host.** Six balanced
trials per variant and size reused exactly the archived Phase 2
manifest and request fingerprints at 1, 10, 100, and 1,000. All tested
probabilities and seeded counts agreed. These are medians for the
1,000-circuit batch, listed as **matrix / exact**.

| Backend | Verification stage (s) | Full installed CLI (s) | Throughput (circuits/s) | Observed peak RSS (KiB) |
| --- | ---: | ---: | ---: | ---: |
| Python complex | 2.336 / 0.548 | 4.056 / 2.239 | 246.57 / 446.55 | 76,852 / 79,098 |
| Python real | 2.260 / 0.563 | 3.928 / 2.243 | 254.60 / 445.87 | 76,872 / 79,056 |
| Rust batch | 2.339 / 0.515 | 3.302 / 1.412 | 302.87 / 708.33 | 77,700 / 79,900 |

The Rust path's exact verifier was about 4.5× faster in the measured
reference stage, and the whole Rust CLI delivered 2.34× the throughput
of the same Rust path with matrix verification. Its exact CLI trial
range (1.389–1.692 s) was below the matrix range (3.103–3.537 s).
Exact-mode Rust also had higher throughput than either exact-mode
Python baseline in this measured batch. The Rust path's exact receipt
does not lower the observed RSS median; the reported Linux wait4 metric
is for the waited invocation, not a simultaneous process-tree sum or
hard memory bound. See the [full measurements and reproduction](../evidence/rust-quantum-phase3/benchmark-exact.md)
for all sizes, counts, matched-pair metrics, and variability.

[Phase 3 evidence](../evidence/rust-quantum-phase3/) includes raw timing,
throughput, observed RSS, circuit and source hashes, compiler/worker
identity, bounded larger-profile evidence, and native kernel replay.
Verification metrics are measured within the actual installed command;
outer latency includes process launch and configured output/profile
writes. No attribution is made by subtracting unrelated medians.
