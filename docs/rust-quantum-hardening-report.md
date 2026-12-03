# SharkByte Rust hardening: decision report

**Scope:** Public draft [PR #42](https://github.com/reggaesharkk/SharkByte/pull/42),
not a release. Python remains the default. The preserved pre-hardening
commit is [`8377ac0a5490c2c8ee623fe2e37a79d4e490425f`](https://github.com/reggaesharkk/SharkByte/commit/8377ac0a5490c2c8ee623fe2e37a79d4e490425f);
its [four-platform Rust run](https://github.com/reggaesharkk/SharkByte/actions/runs/47118143954)
remains separate evidence. No historical artifact, private worktree, or private
capability is part of this change.

| Decision | Result and boundary |
| --- | --- |
| **PASS: Executable identity** | An operator-supplied SHA-256 is mandatory; mismatch is refused before launch. The hashed snapshot is the path executed. The receipt records that digest and `SBQ1`; optional `verify-run` pin comparison checks the claimed digest, not provenance. |
| **PASS: Bounded host I/O and direct-child cleanup** | At most 773 request bytes and at most 513 stdout bytes read (512 legal + one excess marker). Stderr is discarded. Live controls cover oversized/short responses, nonzero exit, silent hang, an exact-size response without EOF, and direct-child reaping. Pinning I/O and uninterruptible OS startup are not wall-clock bounded by the response timeout. |
| **OPEN: Process trees and hostile runtime** | No descendant management, OS resource sandbox, loader/dependency pinning, same-account adversary containment, or authenticated execution guarantee. |
| **PASS: Explicit verification and negative cases** | Normal, `-O`, and `-OO` exercise explicit checks. Local Linux x64: 11 bridge/transport unit tests and an installed-CLI suite of 49 circuits and 12 malformed wire requests in each mode. Covers changed worker bytes, malformed pins, invalid paths, wrong phase with unchanged probabilities, nonfinite and exaggerated amplitudes, output framing, timeouts and unsupported gates. Two Rust unit tests passed. The existing isolated-install acceptance harness passed all 17 checks, including the legacy native-VM refusals. |
| **PASS: Bounded performance characterization** | Raw samples separate in-process execution, process startup, worker IPC, independent reference verification and complete CLI. See below. |
| **FAIL: General CLI speedup claim** | The kernel result does not imply an end-to-end or cross-platform win. Python still verifies and samples, and the Rust path also pays for pinning, staging and IPC. |
| **PASS: Sampled H4 real-word overlap** | On the pinned tested Linux build, 18/18 prefixes across four real basis-zero X/Z/CX/H fixtures matched the real binary64 words of independently replayed H4 ledgers. See the [prefix record](../evidence/rust-quantum/h4-real-prefix-linux-x64.json). |
| **FAIL: H3/H4 drop-in certificate compatibility** | SBQ1 emits only final real words. It does not emit complex prefixes, rational per-step charges, or budget decisions. A single Z on one-qubit basis zero produces an imaginary negative zero at coordinate 1 in H4; SBQ1 has no imaginary word and its Python bridge reconstructs positive zero. |
| **OPEN: Formal numerical equivalence** | H3/H4 overlap is restricted to 1–6 qubits, at most 64 gates for H4 candidate v1, real basis-zero initialization, and no pruning or renormalization. Both use least-significant-bit wire indexing and the same stored binary64 H coefficient, `0x3fe6a09e667f3bcc`, with add/subtract before multiply. Separately proving the relevant native rounding assumptions would allow applying the existing H3 composition inequality without deletion charges. Rust does not compute those charges. No theorem covers all compiled worker executions, complex input, or the 65–256-gate Rust range under H4 v1. |
| **PASS: Future interface designed, not activated** | [Inactive proposal](native-backend-interface-design.md) defines allowlisted versioned capabilities, independent verification, resource admission, and evidence policy. No LRSC, exact-arithmetic, or cryptographic backend is implemented or activated. |

The final-state verifier uses a numerical tolerance. It can reject a wrong
phase even when counts agree, but agreement within tolerance is not proof of
exact amplitudes or an H3/H4 enclosure. See [H3 composition](h3-cumulative-hadamard.md),
[H4 binary64 rules](h4-software-binary64.md) and
[H4 compatibility scope](h4-gate4b-compatibility.md).

## Performance

Median time per operation, 31 samples per case. Each row uses the same circuit
and seeded 256-shot run for both complete CLI variants.

| Circuit | Execution Python / Rust (µs) | No-op startup Python / Rust (ms) | Raw Rust worker round trip (ms) | Reference check Python / Rust (µs) | Complete CLI Python / Rust (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| bell-2q-2g | 0.962 / 0.020 | 9.191 / 1.087 | 1.193 | 3.443 / 3.467 | 44.782 / 50.189 |
| mixed-4q-64g | 59.900 / 0.711 | 8.932 / 1.079 | 1.220 | 154.944 / 154.747 | 44.037 / 49.522 |
| mixed-6q-256g | 833.143 / 10.348 | 9.459 / 1.146 | 1.264 | 2409.626 / 2329.086 | 52.539 / 55.035 |

The isolated Rust kernel was about 49–84× faster in these cases. Its complete
CLI median was about 5–12% slower in every measured case. The Rust execution
uses real amplitudes and includes binary request decoding; the Python execution
uses complex amplitudes on an already parsed circuit. The no-op rows are process
startup proxies, not time subtracted from the measured totals.

Source, parameters, SHA-256s, raw samples and reproduction steps are in
[the benchmark evidence](../evidence/rust-quantum/). These are measurements
on one Linux x64 host, not release or deployment guarantees. Do not sum phase
medians: they are measured in separate experiments.
