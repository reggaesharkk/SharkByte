# Connected circuits on a phone: the Frontier MPS engine (v0.8.0-alpha)

Status: development candidate on the branch `claude/determined-hopper-dk5avs`, not a release. Container
measurements are recorded here. Phone measurements had not been taken when this report was written; they
belong in `evidence/frontier-v0.8.0/benchmark/phone.*` once they exist. This mobile track is separate from
the desktop connected-circuit work in [connected-circuit-frontier.md](connected-circuit-frontier.md) and from
any other research system.

## 1. Why a new engine

Scale Lab (0.5.0–0.7.1) reaches 2^34 amplitudes because its circuit factors into eight independent parts: the
state is a product, and every amplitude is a product of small factors. A circuit whose two-qubit gates connect
all the qubits does not factor, and the dense alternative needs 2^n complex numbers (16 GiB at n = 30).

The desktop repository was checked first for something to reuse. It has a sparse-support backend (cost grows
with the number of nonzero amplitudes, which a connected non-Clifford circuit quickly makes 2^n) and a
Qiskit/Cirq validation harness, but no tensor-network engine. The engine is therefore new, in Kotlin with no
dependency; the harness pattern, the `.sb` grammar style and the receipt conventions are reused.

## 2. Representation

The register is a matrix product state on a 1D chain:

ψ(x_0 … x_{n-1}) = A_0[x_0] A_1[x_1] ⋯ A_{n-1}[x_{n-1}],

where A_k[s] is a χ_{k-1} × χ_k complex matrix (χ_{-1} = χ_{n-1} = 1). Storage is Σ_k 2 χ_{k-1} χ_k complex
numbers; for bond dimensions χ it is O(n χ²), not 2^n. The receipts record both numbers
(`stored_complex_numbers`, `theoretical_state_space`) so they are never confused.

The bond dimension needed at cut k is the Schmidt rank of the state across that cut, at most
2^min(k+1, n−k−1). It measures entanglement, not qubit count: a 100-qubit GHZ state needs χ = 2, while random
long-range circuits need χ close to the ceiling. This is the whole reason the method works on some circuits and
must fail on others.

## 3. Algorithm

- **One-qubit gates** multiply one site tensor.
- **Two-qubit gates on neighbouring sites** contract the two tensors into
  θ[(l, s_1), (s_2, r)], apply the 4 × 4 gate, and split θ again by a singular value decomposition
  θ = U S V†. Before the split the orthogonality centre is moved onto the pair (two-site updates with the
  identity), so the tensors on either side are isometries and the singular values of θ are the Schmidt
  coefficients of the whole state across that cut.
- **Distant gates** are routed with SWAP gates toward the first operand; the qubit-to-site permutation is kept
  and reported (`final_qubit_order`). SWAPs are applied by the same two-site update.
- **SVD**: complex one-sided Jacobi, written for this engine. Orthogonality tolerance max(1e−15, 4 m ε);
  columns below 1e−100 ‖A‖_F are not rotated; at most 60 sweeps. A sweep limit reached is reported as
  `NUMERICAL_FAILURE`, never as a result. (During development this happened once, on matrices whose column norms
  underflowed when multiplied; the convergence test now uses √α √β instead of √(αβ). The engine had stopped
  rather than return a wrong answer.)
- **Queries**: an amplitude ⟨x|ψ⟩ is a product of n small matrices; a Pauli expectation ⟨ψ|P|ψ⟩ is a transfer
  matrix contraction. Neither enumerates the state. Entanglement entropies per cut come from the singular values
  in canonical form.

## 4. Error accounting (what is proven, and under which assumption)

At each split the engine discards singular values: those at or below 1e−12 · s_max (the numerical-zero floor,
always applied) and, only under `TRUNCATE_TO_MAX_BOND`, those beyond the bond cap. Let w_k be the squared weight
discarded at split k (floor and truncation together), and let ψ be the exact state and φ the engine's
(unnormalised) state.

**Claim.** In exact arithmetic, ‖ψ − φ‖ ≤ B := Σ_k √w_k, and ‖φ‖² = 1 − Σ_k w_k.

**Proof.** Let φ_k be the engine state just before split k, φ′_k the state after it, and U_k the unitary gates
applied between splits. With the centre at the cut, the split writes φ_k = φ′_k + r_k where φ′_k keeps the
retained Schmidt terms and r_k the discarded ones; the two are orthogonal and ‖r_k‖² = w_k. Hence
‖φ′_k‖² = ‖φ_k‖² − w_k (Pythagoras), and summing gives the norm identity because unitaries preserve the norm.
The exact evolution applies the same unitaries without discarding, so by the triangle inequality and unitary
invariance the final difference is at most Σ_k ‖r_k‖ = B. ∎

**Consequences.** For a basis state |x⟩, |⟨x|ψ⟩ − ⟨x|φ⟩| ≤ ‖ψ − φ‖ ≤ B. For a Pauli string P (‖P‖ = 1),
|⟨ψ|P|ψ⟩ − ⟨φ|P|φ⟩| ≤ ‖ψ − φ‖ (‖ψ‖ + ‖φ‖) ≤ 2B, since ‖φ‖ ≤ 1. The engine never renormalises φ, so these bounds
apply to the values it reports. A verifier can check B ≥ √(Σ w) and B ≤ √(K Σ w) for K events
(Cauchy–Schwarz) from the receipt alone.

**What is not proven.** All of this holds in exact arithmetic. The engine computes in IEEE binary64 and no
rounding-error analysis bounds the floating-point result. The norm identity residual
|‖φ‖² − (1 − Σ w)| is reported as a rounding *diagnostic* (it was below 6e−12 on every container run); it is
not a bound. In practice the bound is also loose: across 38 truncated cross-check runs the largest observed
amplitude error was 3.6 % of B, and some bounds exceed 1 and say nothing.

## 5. Outcomes

The engine returns exactly one outcome per run; budgets are checked before each allocation and each step, and a
run that would exceed one stops with no answer.

| Outcome | When | Answers returned |
|---|---|---|
| `NUMERICAL` | no truncation beyond the counted floor | yes; floating point, **not** exact |
| `TRUNCATION_BOUNDED_APPROXIMATION` | truncation allowed, a tolerance declared, B ≤ tolerance | yes; B holds in exact arithmetic only |
| `UNCERTIFIED_APPROXIMATION` | truncation allowed, no tolerance declared | yes, with B reported and no accuracy claimed |
| `ACCURACY_BUDGET_EXCEEDED` | B passed the declared tolerance | no |
| `BUDGET_EXHAUSTED` | bond (under `NO_TRUNCATION`), memory, work or wall time | no |
| `UNSUPPORTED`, `NUMERICAL_FAILURE`, `CANCELLED` | parse error / SVD non-convergence / user | no |

Mapping to the categories asked for: *exact algebraic* results are produced only by the verifiers' closed forms
for the GHZ and cluster controls, never by the engine. *Certified approximation* is not emitted: B is rigorous
only in exact arithmetic, so `TRUNCATION_BOUNDED_APPROXIMATION` is named for what it is. The engine never moves
from `NO_TRUNCATION` to truncation on its own; that policy is part of the declared budget, and bond growth under
it ends in `BUDGET_EXHAUSTED`.

Memory is *engine-accounted*: live tensor bytes plus the predicted SVD workspace at each split, checked before
the allocation. It is not a heap measurement; the container benchmark adds a sampled JVM heap figure for
comparison, and the phone has none.

## 6. Independent validation (WP5)

`tools/frontier_crosscheck.py` compares the engine with references that share no code with it: Qiskit Aer
statevector (n ≤ 24), Qiskit Aer and Cirq full state vectors (n ≤ 12), Qiskit Aer's MPS simulator (n > 24), and
closed forms. Corpus: 91 circuits, generated with fixed seeds and kept in `validation/frontier_mps/corpus`.

- 88 agree, 0 disagree, 3 stopped (adversarial 20/30/40 qubits needing bond 512 > 256, which the exact
  reference rank confirms for n = 20).
- Largest differences: amplitudes 2.1e−11, expectations 6.6e−11, full state 3.2e−14 (both Qiskit and Cirq),
  entropies 1.3e−13, closed-form amplitudes 2.8e−17, relative phase 2.6e−11, |‖φ‖² − 1| 5.2e−12.
- Truncation bound: 38 truncated runs, 0 violations, largest error/bound 0.036.

Acceptance is |engine − reference| ≤ 1e−10 + 2B. Since 0.8.0 the relative phase of two amplitudes is held to
(π/2)(2 · limit)/min|z|, the phase uncertainty of a complex number known to within the limit; at n ≥ 30 queried
amplitudes are around 1e−5 and an absolute limit on their phase would be meaningless.

## 7. Receipts and verification (WP6, WP7)

Schema `sharkbyte.frontier_mps.v1` binds the source hash, engine version, execution mode, budget (bond, memory,
work, wall time, policy, tolerance), contraction strategy (method, SVD, routing, initial order,
renormalisation), outcome, answers, error accounting and resources, and is sealed like every receipt. On the
phone it is also signed with a hardware-attested key when the device supports it, as since 0.7.0.

Verifier 2.3 (`verify.py`, standard library only; and the browser core in `report.html`) reports these
separately: receipt integrity, signer identity, state correctness, numerical assurance, performance claims,
and execution provenance (never observed). For a connected-circuit receipt it:

1. re-parses `source.sb` and recomputes the circuit summary;
2. checks the outcome against the error accounting (the rules in §5, B against √Σw and Cauchy–Schwarz, the norm
   identity, that a stopped run claims nothing);
3. replays the routing to get the SWAP and update counts and the final order, and checks every bond against its
   Schmidt-rank ceiling and the budget;
4. compares GHZ and cluster answers with closed forms;
5. replays the circuit with its own simulator: dense up to 12 qubits (both verifiers), and in Python its own MPS
   with its own Jacobi SVD (default bond cap 32, `--mps-bond` up to 256), accepting a difference up to
   1e−9 + B + its own bound.

When no replay is possible the state verdict is **PARTIAL**, never PASS.

Hostile cases (`evidence/frontier-v0.8.0/hostile`, 21 cases, resealed as the app would): 18 rejected by
`verify.py` under normal, `-O` and `-OO`; two of those (16-qubit edits) are PARTIAL rather than rejected in the
browser, which replays only dense circuits. Three pass and are documented: a swapped stop reason, a budget stop
rewritten as a success with consistent invented answers on a circuit beyond the replay cap (verdict PARTIAL),
and a bound lowered to √Σw (the per-event weights are not in the receipt).

## 8. Benchmark (WP8, container)

`FrontierPresets.BENCHMARK`, 27 workloads, run on the development container's JVM (4 cores, one thread used by
the engine). Full table: `evidence/frontier-v0.8.0/benchmark/container.md`.

| Family | n | max bond | wall (ms, self-reported) | disagreement vs Qiskit Aer |
|---|---|---|---|---|
| GHZ, cluster (controls) | 20–100 | 2 | ≤ 1.6 | ≤ 3.1e−14 |
| brickwork depth 4 (ry, rz, T, CZ/CX) | 20–100 | 4 | 1.6–7.1 | ≤ 1.4e−11 |
| brickwork n = 30, depth 6 / 8 / 10 / 12 | 30 | 8 / 16 / 32 / 64 | 7 / 44 / 345 / 2766 | ≤ 3.6e−11 |
| depth 14, bond 32, tolerance 1e−2 | 30 | 32 | 1109 | stopped: B = 0.0123 > 0.01 |
| depth 14, bond 16, no tolerance | 30 | 16 | 311 | 1.0e−2 (uncertified; B reported) |
| adversarial, 10 random long-range layers | 20–40 | 128 | 167–1082 | stopped: needs bond 256 |

What the table shows: cost follows bond dimension, which follows entanglement; qubit count alone says little.
Each doubling of χ in the depth sweep costs roughly 8× (the χ³ of the SVD). Under these budgets, the frontier on
this hardware is near-linear brickwork of depth about 12 at 30 qubits; random long-range circuits are out of
reach at any of the sizes tried, as expected. The 100-qubit results are for shallow or analytically simple
circuits only.

Verification cost: under 0.5 s per receipt except where the Python MPS replay runs at bond 16–32 (4–46 s);
receipts needing more than its cap are not replayed and stay PARTIAL.

## 8b. Benchmark on a phone

Four complete runs of the same 27 workloads on a motorola edge 60 fusion (Android 17, 8 cores; the engine uses
one), app 0.8.0-alpha, all four exported in one Evidence bundle. Tables: `evidence/frontier-v0.8.0/benchmark/phone.md`
and `phone-vs-container.md`; receipts: `benchmark/phone-bundle/`. Times are the phone's own report.

| Family | n | max bond | phone median wall (ms) | container (ms) | disagreement vs Qiskit Aer |
|---|---|---|---|---|---|
| GHZ, cluster (controls) | 20–100 | 2 | 0.4–2.3 | 0.6–1.6 | AGREE |
| brickwork depth 4 | 20–100 | 4 | 3.5–11.0 | 1.6–7.1 | AGREE |
| brickwork n = 30, depth 6 / 8 / 10 / 12 | 30 | 8 / 16 / 32 / 64 | 19 / 113 / 899 / 7313 | 7 / 44 / 345 / 2766 | AGREE |
| depth 14, bond 32, tolerance 1e−2 | 30 | 32 | 2890 | 1109 | stopped: B = 0.0123 > 0.01 |
| depth 14, bond 16, no tolerance | 30 | 16 | 781 | 311 | AGREE within its reported bound (uncertified) |
| adversarial | 20–40 | 128 | 431–2609 | 167–1082 | stopped: needs bond 256 |

- **Repeatability:** the four phone runs are byte-identical in results, error records, final bonds and work
  counts; on the workloads above 100 ms, per-workload wall time varies by at most 12% across the four runs (depth 8), and
  by under 7% on the rest.
- **Speed:** on the heavier workloads the phone takes 2.4–2.7× the container's time per workload.
- **Platform agreement:** every outcome and final bond matches the container. Clifford-only workloads are
  bit-identical; workloads with rotations differ by at most 2.7e−17 in amplitudes and 9.4e−15 in expectations, so
  receipts are not reproducible bit for bit across platforms.
- **Reference:** 92 phone receipts compared with Qiskit Aer, all AGREE; 16 were stops with nothing to compare.
- **Verification:** `verify.py` on all 150 receipts of the phone export (benchmark and earlier runs) fails no
  check under `python`, `-O` and `-OO`. At its default replay cap (bond 32) the eight depth-12 and depth-14
  explore receipts stay PARTIAL; replayed at bond 64, a depth-12 receipt agrees (amplitudes within 2.6e-18, 496 s;
  the other three are byte-identical). The depth-14 explore receipts stay PARTIAL even at bond 64: the
  verifier replays the untruncated circuit, which needs bond 122, so this truncated phone result has only the
  Qiskit Aer comparison behind it.
  The browser core (`report.html`) also fails no check; it replays only up to 12 qubits, so 44 receipts stay
  PARTIAL there.

## 9. Limitations and unresolved obligations

1. **Floating point is not bounded.** No certified error bound covers rounding; a rigorous floating-point
   analysis of the Jacobi SVD and contractions (or interval arithmetic) is open.
2. **The truncation bound is loose**: in the cross-check every bound was at least 28× the observed error, and some bounds exceed 1 and say nothing.
3. **Stop reasons, budgets and timings are self-reported.** No verifier replays a stop, and timings are never
   observed. Hardware attestation identifies the signing app and device class, not that the computation ran.
4. **Replay coverage.** The browser replays only up to 12 qubits; the Python MPS replay is pure Python and slow
   (about 4 minutes per receipt at bond 64 in the container). Receipts beyond the replay cap are PARTIAL, and
   a consistent forgery of such a receipt is not detected (hostile case `u02`).
5. **Per-event weights are not in the receipt**, so a bound lowered to √Σw cannot be refuted (case `u03`).
6. **1D chain only.** Long-range structure is handled by SWAP routing from the identity order; no qubit-order
   optimisation, tree tensor networks or 2D methods.
7. **Memory** is engine-accounted on the phone; no heap measurement is taken there.
8. **One engine thread.** The engine is single-threaded; Scale Lab's multi-core streaming does not apply here.
9. **One phone model.** §8b covers a single device; other phones, thermal states and Android versions are untested.
   Memory there is engine-accounted only, and timings are self-reported.

## 10. Reproducing

```bash
pip install -r requirements-frontier-validation.txt
```
```bash
cd mobile/android && ./gradlew testDebugUnitTest --tests '*FrontierCorpusDumpTest' && cd ../.. && python3 tools/frontier_crosscheck.py
```
```bash
touch mobile/android/app/build/frontier-bench.request && (cd mobile/android && ./gradlew testDebugUnitTest --tests '*FrontierBenchmarkTest')
```
```bash
python3 tools/frontier_benchmark.py mobile/android/app/build/frontier-bench/bundle.zip --label container --jvm mobile/android/app/build/frontier-bench/jvm.json
```
```bash
python3 tools/frontier_mps_forge.py --write-evidence
```
```bash
python3 -m unittest tests.test_frontier_mps_verifier
```
