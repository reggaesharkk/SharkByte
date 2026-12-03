# Phase 10: independent audit and reference review freeze

Base: [draft PR #42 at Phase 9](https://github.com/reggaesharkk/SharkByte/commit/a8bb98ef26f96c5e2eb22a964dc5f1c2c6936d3c).
All nine prior phases, 343 recorded theorem declarations, fourteen green
baseline workflows, historical failures and source/evidence are preserved.
No previously tracked file is changed by this audit. It is not a release,
registry entry, or change to installed behavior.

## PASS: the mathematical target, with explicit boundaries

The audited headline theorem is
[`byte_to_original_circuit`](../research/clifford-byte-bridge/Scw3Mathematics.lean).
Its premise is a successful proof-bearing Lean reference check, not a
producer claim or an assumption that a physical state is already correct.
The accepted structure carries exact checked parsing/re-encoding, independent
canonical request equality, literal field extraction and a Boolean checked
binding to the circuit/result data. The proof applies the existing exact
typed circuit theorem to those inputs. The existence of ordinary valid
archives and other inputs that pass the actual checker rules out the
simple “always rejects” failure; it is not a completeness theorem.

The review follows H growth/contraction, canonical packed phase and absolute
sign, exact common-denominator scaling, image/partition/dual rank witnesses,
ordered query tuples and exact dyadic marginal extraction. Each piece must
be read at its actual statement boundary. In particular:

- The headline byte theorem retains accepted re-encoding and external
  canonical equality. The exact field tying the selected request AST to
  the envelope is carried by `AcceptedBytes.envelopeRequest`; the
  full request-shape and advertised-query checks are in the checked
  transport/extraction path. This is not a theorem about arbitrary
  JSON parsers or arbitrary noncanonical input equivalence.
- The headline theorem does not restate advertised terminal-state
  equality. That checked conclusion is available from
  `CheckedBridge.accepted_original_circuit` on the same replay, where
  exact raw offset, ordered basis columns, sign mask, rows and bit
  widths are proved. No claimed production Python/Rust implementation
  proof is thereby obtained.
- A fresh valid checksum can accompany invalid mathematics. Only the
  mathematical checker determines whether the proposed claims deserve
  a verdict; integrity is a separate runner check. No legitimate
  witness was declared invalid merely because its encoding differed
  mathematically on irrelevant bits. The reference is fail-closed, not
  a proof that all other semantically valid witness formats must pass.

Independent reviewers found no accepted-path mathematical counterexample in
this bounded model. Read the [hostile theorem audit](phase10-mathematical-audit.md)
and the [rank, phase and normalization review](phase10-phase-rank-audit.md)
for the exact dependency premises and the checks they challenged. In
particular, a standalone formal decoder-inversion theorem for each external
ordered query field would strengthen the interface; accepted transport and
literal field equations presently provide the checked binding. This is not
a reported runtime rebinding or an absence-of-defects theorem.

The [independent two-wire exact oracle](../evidence/rust-quantum-phase10/independent-two-wire-orbit.json)
closed all eight gate instances over the four computational-basis seeds,
reaching 48 signed states and 384 directed edges. A shortest representative
of every state and a witness path for every rank-decreasing H edge were
replayed through the frozen Lean byte checker: 96 records, 384 signed claims
and 1,248 ordered marginals matched the independent dense-integer result.
This is finite nonvacuity and regression evidence, not general completeness
or a proof by testing.

## PASS: independent clean kernel reproduction

[Exact reproduction report](../evidence/rust-quantum-phase10/clean-lean-linux-x86_64.json)
records the pinned Linux x86-64 Lean 4.35.0 executable, exact build commands,
fresh local OLean objects, full available theorem/axiom streams, printed
headline dependency statements, and successful original-archive replay.
All **19** module object hashes match the pinned Phase 9 inventory and
all **242** axiom entries in this specific dependency closure match. The
entire project history contains more entries; this result is not a claim
that every historical toolchain or proof was replayed again.

On this host the fresh module chain took **19.44 s**, with **21.05 s**
for the complete clean run including compiler identity, theorem printing
and archive replay. The largest single child peak was **1,662,732 KiB**;
that observation is not a resource bound or simultaneous family peak.
Every invocation and status is recorded by the driver, including any
failure on a repeat. No prior project OLean is loaded. The official binary
and bundled library, kernel elaboration/execution stack and file host
remain trusted; reproducible objects do not prove the compiler.

## PASS, scoped: independent finite boundary checks

The unchanged Lean and Python verifiers ran
[29 deterministic finite controls](../evidence/rust-quantum-phase10/hostile-format-linux-x86_64.json):
3 accepted valid certificates and 26 structured expected refusals. The
largest file was 1,305 bytes. Cases exercise minimum and maximum integer
length/width, exact nesting boundary, duplicate and out-of-order fields,
externally altered request data, and deliberately resealed invalid signed
claims, projection/hint evidence and width cases. Details distinguish a
valid transport value subsequently refused by the envelope from a raw
parser refusal. There were no stress or containment tests; these samples
do not prove general parser or runtime refinement.

## FAIL, bounded practical performance; OPEN beyond the measured window

The complete comparison retains all 19 admitted Phase 5 workloads and two
expected producer refusals. At the **18 s per Lean process** benchmark
deadline, the unchanged Phase 9 source verifier completed **8/19** admitted
cases and timed out on **11/19**; the direct compiled research checker
completed **10/19** and timed out on **9/19**. A first-timeout trial is retained
and the not-repeated second trial is explicitly labeled. These are censored
valid workloads, not mathematical refusals or proven impossibility to finish.
The Python v2 JSON, v3 JSON and SCW3 paths completed all admitted fixtures and
retained both refusals in the same benchmark method.

The separate signed **sparse 1,000-wire GHZ** completed. Median direct
producer-through-verification time was **7.06 s** on the source Lean path,
**1.55 s** on the direct compiled path, and **29.7 / 23.4 / 38.5 ms** across
the Python v2 JSON, v3 JSON and SCW3 paths. The compiled comparison includes
reading and hashing the exact local build and launching it, not the
production-style staging copy. These are host-specific direct totals,
not sums/subtractions of stage medians. A 1,000-wire small-rank case is not
evidence that expensive lower-width or dense-rank inputs finish quickly.

Separate samples measure warm object/source identity checks, process launch
and wait, and instrumented decode/re-encode, request binding, proof
extraction and combined proof preparation/mathematical verification.
The latter interval is **combined**: it is not inferred by subtracting
independently measured totals. Both stage instrumentation and approved
binary staging have their own non-comparable diagnostic measurements.
See [benchmark report](../evidence/rust-quantum-phase10/lean-reference-benchmark.md)
and the retained raw files, including every timed-out fixture.

## PASS, scoped: separate compiled reference experiment

The [compiled research path](../research/clifford-compiled/README.md) builds
fresh Lean objects and generated C with trust zero and links a pinned
119,003,712-byte executable. Only the historical standalone CLI declaration
name is changed in a temporary source copy; the mathematical acceptance
code is unchanged. The earlier pinner size-cap refusal, strip probe failure,
and an initial interpreted timeout are
[retained as preliminary evidence](../evidence/rust-quantum-phase10/scw3-compiled-preliminary-linux-x86_64.md).
On the separate 35-case parity suite, there were **34 paired agreements**:
7 byte-identical accepted packets and 27 matching refusals. The compiled
checker passed the 33-wire positive for which the interpreted run hit its
separate 20 s replay deadline; this row remains **OPEN for parity in that
window**. The wrong executable pin was refused before launch. No compiler,
loader, bundled runtime or staging refinement is inferred from these
observations. No executable or compiled object is distributed.

## Review candidate and trust decisions

The smallest experimental candidate is still the existing offline **Python
v3 JSON** checker with the separately retained v2 request, explicit
unauthenticated receipt and its existing caps. Leave the independent Lean
SCW3 reference, optimized Rust, and compiled Lean path as separate review
tools. They are not installed, not active and not part of the minimal
candidate. [Reviewer packet](../research/clifford-review/README.md)
explains how to reproduce locally and how to build the content-hashed
offline bundle. Nothing was published as a release.

- **Historical FAIL:** Gate 4c strict containment, and complex signed-zero
  representation for SBQ1. Neither mathematical proof nor checksum repairs
  those failures. No general OS sandbox or production deadline claim.
- **OPEN:** parser specification correspondence beyond the checked
  accepted image, implementation refinement to CPython/Rust, compiled Lean
  machine and library behavior, trusted host/cache/crypto correctness,
  H4 signed-zero/word/prefix correspondence, bounds on valid computations
  and authenticated provenance. No private Certify integration was examined.
- **UNSUPPORTED:** non-X/Z/CX/H gates, arbitrary complex states, state-vector
  enumeration as a feature, sampling certificates, cryptographic proof
  status, authorization or new public limits.

A case not found by testing is not a proof of absence of defects. Keep
exact timing/timeout observations and failures when reproducing.
