# SharkByte native research: release-readiness audit, phases 1–8

**Decision: keep the installed product unchanged.** The smallest defensible
experimental package for separate review is the existing offline Python
request-bound v3 JSON witness checker, with the historical v2 JSON replay as
a comparison or fallback and the typed Lean checker as a reference audit.
Do not ship a native default, registry entry, or formal byte-level assurance.
Nothing here authorizes a release. The Phase 8 branch work is additive on
draft PR #42 and leaves the six historical limitations below visible.

## Phase ledger

| Phase | Verified scope and evidence | Limitation that still matters |
| --- | --- | --- |
| 1 | [Pinned worker identity, bounded output, explicit checks](rust-quantum-hardening-report.md). Existing opt-in SBQ1, real X/Z/CX/H, 1–6 qubits and 256 gates. Windows and Linux x64/ARM64 regression evidence. | Bounded single-run native CLI slower on the measured setup. Complex signed-zero counterexample remains; not H4 drop-in or sandbox. |
| 2 | [SBB2 batch experiment](rust-quantum-phase2-report.md) and independent exact request response binding; scoped process-tree cleanup. The then-measured 1,000-circuit batch had a throughput benefit versus real/complex Python. | Historical Gate 4c strict containment **FAIL**. Sampled complex-prefix agreement is not numerical equivalence. |
| 3 | [Exact integer verification](rust-quantum-phase3-report.md), comparing dyadic/square-root interval bounds without changing the matrix default. Faster verified batch on the preserved corpus. Lean 4.19 model replay. | Ideal real mathematics is separate from binary64 words, signed zeros, and H4 prefix error budgets. |
| 4 | [Exact small wire/numeric proofs and affine compact research](rust-quantum-phase4-report.md). Scoped small all-amplitude and larger projected comparisons, preserving absolute sign. | Compact representation is not dense enumeration. Stim observations are task-specific, not simulator superiority. |
| 5 | [v2 binds the external ordered request; SCB2 is additive](rust-quantum-phase5-report.md). Lean affine/H-contraction laws and standalone safe packed-kernel timings; 19 admitted fixtures and two refusals. | Abstract properties and kernel timings did not prove production-code correspondence or general verified latency improvement. |
| 6 | [Request-bound v3 witness checker and SCW3](rust-quantum-phase6-report.md). Checked coordinates/separators/rank algebra without elimination inside replay. Bounded Lean terminal signed-amplitude theorem. | On that host witness checker medians improved on 19/19; full pipeline improved on only 2/19 for v3 JSON, 0/19 for SCW3. Witness bytes are not a signature. |
| 7 | [Composed two-wire prefix proof, 1–5-wire typed terminal audit and independent native witness production](rust-quantum-phase7-report.md). Full exact native check over 2,404 circuits locally. | The small proofs used exhaustive exact checks. At 100 recipients v3 JSON beat v2 in 15/19; at 1,000 it beat v2 in 3/7, SCW3 in 0/7. Coverage at 1,000 is a stratified subset, not a universal crossover. |
| 8 | [Scalable typed proof and archived independently checked SCW3](rust-quantum-phase8-report.md). Current runtime remains an opt-in experiment; cross-platform Rust/Python tests are distinct from Linux-hosted Lean evidence. | No theorem connects production bytes, host implementations or machine execution to the typed theorem. Profiling supports selective gains, not blanket optimized-native adoption. |

## Product and contract boundaries

- The installed Python default and historical SBQ1/SBB2/SBC1 research
  boundaries are unchanged. The reviewed compact profile is offline, real,
  basis inputs and X/Z/CX/H only, with signed selected amplitudes and
  terminal dyadic marginals. The existing Python v2/v3 admission caps are
  1–1,000 wires, 4,096 gates, 1,024 H gates, and 32 queries of each kind.
  The profile does not support arbitrary unitary gates, generic exact complex
  simulation, sampling certificates, full state enumeration, or arbitrary
  execution.
- Authority is a separately retained expected request (version and local
  policy, initial basis, ordered gates and query lists); digest/seal only
  provides canonical byte integrity. Producer Python/Rust output and worker
  digest do not authorize anything. The independent checker must return
  its existing unauthenticated verdict after comparing the expected
  request, even when the certificate was just created locally.
- Lean proves the **typed** checked circuit state, rank/phase, signed
  amplitudes and exact marginal equations for the formal profile, without
  a dense checker. It does not use a wire-decoded producer state in its
  proof. The Phase 8 SCW3 reader is independently executable and canonical
  framing tests exercise actual archived bytes. Its shell hashing,
  interpreter, decoder and conversion into mathematical inputs remain
  separate trust boundaries; this is neither a verified decoder nor a
  compiler-correctness result.
- Python/CPython runtime, standard library parsing and hash functionality,
  bitset arithmetic, filesystem/process facilities, wire conversion and
  adapter implementations remain trusted for the historical test-based
  executable checks. Lean kernel replay establishes the stated model
  theorems under their exact recorded standard axiom inventories, not
  executable attribution, complex floating point or a cross-language
  compiler refinement. Hosted test matrices are correctness tests, not
  portable performance evidence.
- Strict containment **FAIL** (Phase 2 Gate 4c), lack of a general sandbox,
  SBQ1's signed imaginary-zero counterexample, unproved H4 word/prefix
  correspondence, and `authenticated: false` are not fixed by SCW3,
  model proofs or the experimental producer. Publisher identity,
  authorization and private SharkByte Certify integration are open.

## Minimal candidate and gates before broader use

For review only: keep the existing v2 request vocabulary and v3 JSON
parser/verifier, reference fixtures, independent replay tests under normal,
`-O`, `-OO`, published checksum identities for reproduction, and **explicit
unauthenticated scope**. Accept only the existing bounded profile, require
a separately supplied expected request, expose refusal without falling back
silently or weakening checks, and keep the matrix/legacy installed paths
unchanged. The typed Lean checker, SCW3 reader, Rust producers, and
worker-IPC shims are independently reviewed experiments, not configuration
flags to turn on with this candidate.

Before stronger claims or default/native integration: prove or independently
refine the existing format-to-typed mapping (including all query order,
width, projection completion, budget and canonicality checks); independently
audit CPython/Rust kernels and launch/timeout behavior; publish thresholds
and negative tests for resource and performance risks; make attribution
and permissions independent of the proof artifact; and run an authorized
review against the actual private contract without assuming its contents.
No phase changed that private work, registry, public limits, merge state,
release state or installed default.
