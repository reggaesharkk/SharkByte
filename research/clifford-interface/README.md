# SharkByte offline Clifford verification: external review candidate

**Review only.** Use the frozen Python v3 JSON verifier as the behavioral
candidate. Review the Lean SCW3 reference and its Phase 11 interface proof
separately. Neither is a new backend, replacement for a default verifier,
trusted executor, authorization mechanism, or published release.

## Research abstract

We present an offline deterministic verifier for certificate records of
bounded real Clifford circuits. It checks a computational-basis initial
state and an ordered X/Z/CX/H circuit against an externally fixed request.
It uses affine support with independent binary columns and a quadratic
Boolean phase rather than enumerating the dense state. The checker
retains the absolute sign of amplitudes and verifies exact dyadic marginal
probabilities from checked projection evidence. A Lean reference theorem
relates acceptance of SCW3 bytes and the supplied canonical request to
validation of the request's fields and order, correctness of the exact
claims for that circuit, and equality of the certificate's literal packed
terminal state to the replay endpoint. A separate Lean lemma establishes
equivalence of whole-word equality and the reference bitwise comparison
inside one amplitude checker. Clean replays and bounded controls are
archived. The scope excludes whole-executable refinement, resource
containment, executable provenance, and correspondence to complex
binary64 H4 results. The Python JSON candidate and Lean reference are
separate review targets; this is not a claim of external peer review.

## What the request means

Supply the expected request **independently** of the certificate producer.
Use existing canonical compact sorted-key ASCII JSON (optional one
terminal LF). A v2 request names the fixed
`sharkbyte-clifford-offline-bounded/v1` policy, 1–1,000 qubits,
basis integer in `[0, 2^n)`, at most 4,096 ordered X/Z/CX/H gates
(including at most 1,024 H), and at most 32 amplitude and 32 terminal
marginal queries. All physical wire indices are zero-based. X, Z and H
require exactly one wire; CX requires an ordered control and a distinct
target. Marginal outcome bit `j` refers to position `j` in its ordered
tuple, not to physical wire `j`. Gate order, amplitude order and
both levels of marginal order are significant. The offline interfaces
have independent byte, shape and logical work checks. These checks
do not guarantee wall time, RSS, or OS containment. A compact
1,000-qubit state is not a dense list of its amplitudes.

A canonical amplitude has sign -1, 0 or +1 and denominator
`(sqrt(2))^r`, where `r` is the terminal rank (wire-level zero is
canonically emitted with exponent zero). For a reachable projection
outcome of exact rank `k`, the marginal is `1/2^k`; otherwise it is zero.
The result is not a normalization-only or global-phase-equivalence check.
An unkeyed seal is checked for record integrity and is not authentication.
Expect refusals on a mismatched request, malformed/noncanonical encoding,
duplicate ordered requests, unsupported gates, failed witness/evidence,
and exceeded admission or checker budgets. Treat timeouts and process
errors distinctly from a mathematical refusal.

## Reproduce

Use Python 3.12 and an independently obtained
[Lean 4.35.0 Linux x86-64 toolchain](https://github.com/leanprover/lean4/releases/tag/v4.35.0).
Check the archive and compiler SHA-256 yourself before running source:

- Archive: `7289597a44543246c9227b8cae501767e095ce17f6d448b95fc4a8dc97268f6d`
- `bin/lean`: `bf8d54e4714cc4b03d3f6bb34c83b7202b87e49c8bfcbff6895c085bb90ceb38`

Run from repository or extracted packet root; use fresh output paths.

```sh
python -OO -B -m tools.freeze_clifford_phase11 check

# Candidate, v3 JSON. Rerun also under normal Python and -O.
python -OO -B -m tools.clifford_witness_v3 verify \
  evidence/rust-quantum-phase6/example-request.json \
  evidence/rust-quantum-phase6/example-witness.json

# Frozen SCW3 Lean reference (a separate executable path).
python -OO -B -m tools.verify_clifford_scw3_lean --lean /path/to/lean \
  evidence/rust-quantum-phase6/example-witness.scw3 \
  evidence/rust-quantum-phase6/example-request.json

# Fresh trust-zero proofs, unchanged archive, finite external-interface controls.
python -OO -B -m tools.replay_scw3_phase11 --lean /path/to/lean \
  --out /tmp/phase11-clean-replay.json

# Recreate the selected offline packet; this neither uploads nor releases it.
python -OO -B -m tools.freeze_clifford_phase11 pack --out /tmp/sharkbyte-review.tar.gz
```

The Phase 10 264-file content manifest and all referenced files are
unchanged. The additional Phase 11 manifest records exact SHA-256 and
Git blob IDs by file. Those identities are reproducibility checks, not
publisher authentication. Do not accept precompiled prover objects from
a certificate producer. The review packet contains no executables or
prover caches. The official compiler and bundled libraries remain a
separate trusted input.

## Start review here

- [Terminal decisions, proof chain, and limitations](../../docs/rust-quantum-phase11-report.md)
- [v2 request contract](../../docs/clifford-contract-v2.md)
- [v3 certificate and independent replay](../../docs/clifford-witness-v3.md)
- [SCW3 reference trust map](../../docs/clifford-byte-mathematics-phase9.md)
- [Phase 10 performance and negative results](../../docs/rust-quantum-phase10-report.md)
- [Inactive packed equality proof and isolated timings](PACKED_KERNEL.md)

Use the theorem's precise premise, inspect maintained witness checks,
then try a valid alternate witness and checked refusal controls before
drawing conclusions. The historical Gate 4c **FAIL**, H4 signed-zero
counterexample and unproved H4 correspondence, and `authenticated:false`
remain in force.
