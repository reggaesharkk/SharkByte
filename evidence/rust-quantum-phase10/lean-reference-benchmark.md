# Phase 10 reference-checker benchmark

Linux x86-64, CPython 3.12.16 and pinned Lean 4.35.0. The input corpus is
the original **19 admitted plus 2 expected refusals**, and a separately
reported sparse signed GHZ with 1,000 wires, 1,001 gates and rank one.
Accepted output seals and exact ordered signed/marginal claims are compared
against the pinned cases; historical v2 JSON bytes are hash-checked.

Each completed route has two trials. The Python and direct compiled routes
use CPU slots 0–2; the literal source replay uses 3–4. This is controlled
local scheduling, not a claim of host isolation, simultaneous comparison or
portable performance. After a deadline hit the repeat is explicitly recorded
as not run. The Lean execution deadline was **18 seconds** (separate
25-second outer measurement-process deadline).

| Route | Cases completed among 19 admitted | Deadline-censored | Expected producer-refusal controls |
| --- | ---: | ---: | ---: |
| Python v2 JSON | 19 | 0 | 2 |
| Python v3 JSON | 19 | 0 | 2 |
| Python v3 SCW3 | 19 | 0 | 2 |
| Literal Phase 9 Lean source verifier | 8 | 11 | 2 |
| Direct compiled research verifier | 10 | 9 | 2 |

Both Lean routes timed out on chain 64/256, dense 24/32, repeated contraction
64/128, mixed 192, and inverse 96/256. The source route was additionally
censored on mixed 64 and signed 120. All those requests were admitted; these
are **timeouts**, not mathematical refusals, malformed-input behavior or
upper bounds on how long a subsequent run might take. The two historical
refusals happened at producer admission and did not reach mathematical replay.

Selected direct producer-through-checker medians in ms:

| Fixture | Python v2 JSON | Python v3 JSON | Python v3 SCW3 | Literal Lean | Direct compiled |
| --- | ---: | ---: | ---: | ---: | ---: |
| Chain 6 | 4.09 | 3.50 | 4.89 | 1,132 | 236 |
| Adjacent cancellations 128 | 59.17 | 59.31 | 91.09 | 2,840 | 736 |
| Nonzero signed 120 | 7.90 | 9.64 | 10.99 | > deadline | 6,852 |
| Sparse signed GHZ 1,000 | 29.66 | 23.37 | 38.50 | 7,063 | 1,550 |

The sparse GHZ control took 69.6 ms median to recheck the warmed trusted
source/object/compiler identity, and 6,980 ms median for its timed source
Lean process. These are measured sub-windows, not a decomposition by
subtracting independent medians. The independent fresh module build was
19.435 seconds; see [clean proof replay](clean-lean-linux-x86_64.json)
for every compile invocation, RSS and total. The separate native compiler's
C-linking and generated-object hashes are in
[compiled build evidence](scw3-compiled-build-linux-x86_64.json).

## Boundaries, memory and diagnostic splits

- The uninstrumented source mode calls the original verifier through a
  private, separately rebuilt warm object cache. Its object hashes match
  all 19 independent clean-build objects. The measured process scope
  includes process/runtime initialization and Lean source entrance.
- Direct compiled performance includes reading and hashing the approved
  local executable, writing the independent inputs, measured spawn/wait,
  and final host checksum comparison. It does **not** include staging
  a fresh private copy of the large executable using the companion
  wrapper. Separate wrapper diagnostics do: chain 6 measured 233.5 ms
  staging and 64.8 ms child work; cancellations 128 measured 174.6 ms
  staging and 509.4 ms child work. Do not compare them as paired medians.
- The separately built profiler times read, parser/re-encoder,
  expected-request binding and shape, original-field extraction, and
  combined typed proof preparation / mathematical verification. It
  cross-checks unchanged acceptance outside the intervals and is **not**
  the timing binary for full-path claims. On sparse GHZ 1,000 the sample
  was 0.473 / 5.438 / 5.404 / 0.508 / 1,022.9 ms respectively. No
  independent internal separation of the last combined computation is
  claimed. Source Lean inner decode/typed/math stages were not individually
  instrumented.
- For completed rows, maximum observed Python parent high-water mark
  across three modes was 27,156 KiB. For the literal source route, the
  parent maximum was 27,800 KiB and waited-child observation 1,633,532 KiB.
  The compiled route maximum parent and waited-child observations were
  each 141,948 KiB (accounting can include the pre-exec footprint). These
  are observations, not isolated heaps, simultaneous family RSS or
  resource bounds.

## Raw files and reproduction

- [Compiled and Python comparison](lean-compiled-comparison-linux-x86_64.json.gz):
  gzip SHA-256 `4060f6916aa0522b35360bd9120882e139a553d7156a27d59b1d21f627dc8e05`.
- [Literal source comparison](lean-source-comparison-linux-x86_64.json.gz):
  gzip SHA-256 `49b63aa26faaee53d5eb6b05f44302c114951848a55f95b154256ef43d6f2d6c`.
- [Instrumented boundaries and pinned wrapper](lean-instrumented-boundaries-linux-x86_64.json.gz):
  gzip SHA-256 `7d1f6505a151370e2076c81182cce0a50ce9ea9def5204a1cbe632e6cf110343`.

Use `gzip -dc` to inspect the raw JSON, including each timeout diagnostic,
warm identity checks, source and executable hashes, order and observations.
`python -I tools/benchmark_scw3_lean.py --help` lists explicit trusted
executable, built object cache, CPU set and per-route flags.
`python -I tools/profile_scw3_lean_boundaries.py --help` lists the separate
profiled build flags. Build under your own trust boundary using the
[compiled checker guide](../../research/clifford-compiled/README.md);
do not substitute an unauthenticated binary/cache. No claims are made
about a compiler refinement proof or production speed on this evidence.
