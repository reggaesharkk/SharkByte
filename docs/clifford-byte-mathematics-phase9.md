# Phase 9 trust-boundary map: existing SCW3 to typed mathematics

Base: draft PR #42 at `acaf39f60f071e059d08901edd85e49e4c568f3f`. This
experiment adds no certificate format, changes no public limit, and does not
replace the existing offline Python v3 verifier.

## What crosses each boundary

| Step | Authoritative data and checks | Remaining trust / scope |
| --- | --- | --- |
| File input | Runner opens a bounded regular certificate and a separately supplied bounded expected request; snapshots the inspected bytes to an owned temporary directory. | Python file and subprocess I/O, OS, file selection by caller. |
| Certificate frame | The unchanged Phase 8 SCW3 parser reads exactly one frame under byte/node/depth limits. Independent Lean canonical re-encoding must reproduce every retained byte. Success identifies the decoded AST, exact consumed frame, and canonical encoder output; another successful decode of those same bytes cannot substitute a different AST. | Soundness is about the executable Lean definitions; no claim of refinement of other parsers, external language standards, machine behavior or all possible inputs to the encoder. |
| Expected request | The canonical serialized embedded request must equal the independent expected UTF-8 bytes, allowing one terminal LF. Exact v2 request schema and policy, all admitted wires, gate operands, width, basis and ordered distinct query lists are checked. | The external authority is defined by this restricted canonical request serialization, not arbitrary JSON parsing or Unicode equivalence. |
| Ordered typed inputs | Compare literal decoded fields to the actual typed width, initial basis, every ordered gate and operand, exact query tuples, numeric results and span hints. Converting a natural to a fixed-width word first requires that it fit. | AST field extraction and request serialization are named source functions; no alternate JSON implementation or runtime refinement is presumed. |
| Terminal state | Equality to the replayed packed terminal offset, ordered columns, sign constant, linear mask and upper-triangular rows. A raw out-of-range value cannot pass by wrapping modulo the width. | This compares the reference representation, not equivalence up to coordinate reparametrization, global phase, or unsafe changes to worker stdout. |
| Missing typed proof fields | Independently derive full-space triangular dual rows, a least set pivot for each H contraction, and the free-coordinate selected/complement lookup. Reconstruct the selected columns' implicit unit coordinates. Wire-order packing turns physical projection dual masks into the exact requested tuple order. | Solver output is not a trusted verdict: the actual typed checker checks all span, independence, rank, recomposition and partition equations. |
| Mathematical acceptance | Run the actual typed compact replay and terminal checker. Reference theorem connects accepted ordered claims to the original pointwise X/Z/CX/H recurrence and both exact query families. | This is the existing bounded typed real-Clifford scope. No compiled Lean, Python, Rust, H4, performance bound or OS-containment refinement is claimed. |
| Seal and verdict | After Lean mathematical success, the runner compares SHA-256 of Lean's canonical certificate body to the stored seal. Returned status is unauthenticated. | SHA-256 implementation and interpreter/runner behavior remain trusted. A seal is neither a signature nor any authorization; a correct seal cannot supply the mathematical acceptance premise. |

### Exact encodings that differ by definition

On disk, exact zero amplitude uses exponent zero. In the typed model it uses
the common rank exponent; the bridge checks the canonical on-disk zero,
and re-encodes a typed zero with exponent zero. This is a representation
change, not a different number. The rank itself is still fixed by replay.

Hadamard witnesses appear only for H on disk. The typed trace has one hint
per input gate, so non-H gates get `plain` and an H member mask gets its
least set coordinate as an auxiliary pivot. Missing or surplus H masks are
refused. Every member mask must fit the dynamically replayed support rank.

Each SCW3 projection proof belongs to the first occurrence of its physical
wire set, independently of query wire order. Rank duals are physical masks,
required to vanish outside the measured wires. They are repacked into the
actual tuple order, including when the same set is reused in reversed order.
An outcome separator may have irrelevant bits outside that set; its
restriction is preserved exactly, and those erased bits have no meaning
for this projection. Membership coordinates always index the complete
ordered support basis. Empty projections and reordered tuples are valid
distinct use cases within the original policy.

## Entry point and trust-zero replay

```sh
python -B -OO -m tools.verify_clifford_scw3_lean --lean /path/to/lean \
  --build-dir /tmp/phase9-build \
  evidence/rust-quantum-phase6/example-witness.scw3 \
  evidence/rust-quantum-phase6/example-request.json
```

The directory must be empty on first use. Use only a caller-controlled private
directory for cache reuse; a cache is not an untrusted proof input.
The runner records exact Lean
source and generated object SHA-256 hashes and exact printed axiom
inventories in its manifest; a reuse must match the inventory. Lean 4.35.0
is selected explicitly, with `--trust=0`. Digest checks on generated
objects here are replay evidence, not proof of compiler correctness.


Replay the archived file, larger positives and the complete deterministic
mutation corpus using the same checker entry:

```sh
python -OO -B -m tools.replay_scw3_lean_adversarial --lean /path/to/lean \
  --build-dir /tmp/phase9-controls-build --output /tmp/phase9-controls.json
```

The ordinary four-platform workflow exercises the fixture generator and
legacy independent Python oracle. The large-download Linux Lean hosted
replay is a separate opt-in job; local trust-zero integrated evidence is
archived and must not be characterized as four-platform Lean execution.
