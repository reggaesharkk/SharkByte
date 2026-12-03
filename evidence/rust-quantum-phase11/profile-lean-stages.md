# Phase 11: localizing the literal Lean SCW3 verifier

[Raw Linux x86-64 observations](profile-lean-stages-linux-x86_64.json.gz).
This is a **timing-only diagnostic entry**, not a replacement verifier.
It reuses the exact 19 imported objects whose SHA-256 values match the
[Phase 10 authoritative clean-build record](../rust-quantum-phase10/clean-lean-linux-x86_64.json).
It runs literal Lean 4.35.0 with trust zero, then repeats the unchanged
Phase 9 guarded acceptance outside the profiled breakdown. A successful
diagnostic must emit the same digest and canonical body as that guard;
the Python harness separately checks the SHA-256 of the body.

## Results

Four controls reached checked acceptance, two historical producer-limit
controls refused before any Lean checker ran, and five other admitted
requests exceeded the **18-second instrumented subprocess deadline**.

| Completed fixture | Typed request (ms) | First transition replay (ms) | Terminal pack and bind (ms) | Terminal duals (ms) | Signed amplitude prep (ms) | Projection and marginal prep (ms) | Final checked bridge (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Cluster-chain 6q | 0.487 | 9.225 | 0.156 | 0.320 | 0.076 | 0.672 | 10.218 |
| Repeated expand/contract 6q | 1.323 | 43.453 | 0.044 | 0.158 | 0.087 | 0.477 | 43.906 |
| Long-adjacent cancellations 128q | 18.310 | 937.940 | 0.137 | 0.051 | 0.150 | 1.802 | 958.298 |
| Signed sparse GHZ 1,000q | 8.052 | 2,479.559 | 0.796 | 65.262 | 0.155 | 5.166 | 3,010.190 |

One observation per fixture, not medians. The GHZ control has rank one
and does not represent arbitrary high-rank circuits. Its checked binary
decode/re-encode took 41.222 ms and its ordered external request binding
and structural validation took 35.732 ms. The redundant **diagnostic**
acceptance check afterwards took another 5,659.825 ms and is not a
production latency or proof stage above.

All five timeouts had **entered but not finished the first transition
replay**: cluster-chain 64q, dense quadratic phase 24q, repeated
expansion/contraction 64q, seeded mixed Clifford 192q, and signed nonzero
basis 120q. Their stage marks were flushed to an owned temporary progress
file, so the last started stage survives process termination. This is
censoring, not a mathematical refusal or a completed first-replay
duration. The two normal producer refusals were dense quadratic phase
33q (Hadamard cap) and over-width 1,001q.

## Interpretation

The unchanged [translation path](../../research/clifford-byte-bridge/Scw3Mathematics.lean)
first replays the transition witness to obtain a dependent terminal
rank/state. After binding the terminal state, preparing its duals and
constructing typed query proofs, it calls
[`CheckedBridge.check`](../../research/clifford-byte-bridge/CheckedBridge.lean),
which includes **another transition replay** as well as binding and
claim checks. The separate 2.480 s and 3.010 s intervals in sparse
GHZ1000 motivate studying proof-preserving reuse on completing cases.
The final checked interval is not an exclusive measurement of that
second replay. Eliminating duplicate replay alone cannot explain a
rescue for any censored case: every one was still in its **first**
replay. Captured times do not establish a causal speedup or justify
removing shape, wire, request, state, signed claim, or proof checks.

## Reproduce

Use the official pinned Lean 4.35.0 and an existing rebuild of the
Phase 9 object inventory. The harness checks the compiler and all 19
object bytes against the preserved Phase 10 record before running,
and checks object/source identity again afterwards. It does not
compile or accept a different cache. On Linux with eligible CPU IDs
0 and 1:

```sh
python3 -I tools/profile_scw3_phase11.py \
  --lean "$LEAN" --objects "$OBJECTS" --cpus 0 1 --deadline 18 \
  --output /tmp/phase11-lean-diagnostic.json.gz
gzip -dc /tmp/phase11-lean-diagnostic.json.gz
```

The observed command window includes literal entry elaboration,
instrumentation, and a full unchanged parity replay. Do not compare
its total as ordinary checker latency against the Phase 10 compiled
runner. Stage timers are direct boundaries, not residuals obtained
by subtracting independent medians. CPU pinning does not eliminate
contention or establish a resource cap.

- Gzip bytes SHA-256: `b93ee0f5b8279b44f9147afdee0eb6c708c8fa7857c0d0a10da7d9ad5a8b2316`.
- Uncompressed bytes SHA-256: `775415c82f710147076d55b5b8f0853242f07c6567da2d8efab09736090fd226`.
- Canonical report self-hash: `b8841ab58378c704a34eeb6e383573d27086bf512b1ad8f2a644a3077dfe9503`.
