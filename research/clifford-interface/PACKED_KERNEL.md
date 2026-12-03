# Whole-word comparison refinement (inactive)

The candidate replaces only the frozen coordinate branch's physical
support comparison. `packedSame` compares two exact-width `BitVec` values
directly instead of unpacking every coordinate and checking a list. It
does not truncate words, change the LSB-first wire order, compare only
probabilities, change how support or phase is computed, or bypass the
denominator, signed numerator, and separator checks.

Lean 4.35.0 accepts these results at `--trust=0`:

| Theorem | Scope | Exact axiom inventory |
|---|---|---|
| `unpack_injective` | Exact-width words with equal unpacked coordinates are equal | `propext, Quot.sound` |
| `packedSame_eq` | Equality Boolean equals frozen `TerminalWitness.same`, at all widths including zero | `propext, Quot.sound` |
| `checkClaimPacked_eq` | Isolated changed single-claim checker returns exactly the frozen Boolean on both witness variants | `propext, Classical.choice, Quot.sound` |
| `checkClaimPacked_sound` | Composes the equivalence with the frozen independent-columns premise and exact signed-amplitude result | `propext, Classical.choice, Quot.sound` |

The candidate has **no caller in any deployed verifier**. These are
source-level refinements of named operations, not whole-checker refinement,
formal compiler correctness, or a new approval for any execution route.

## Targeted measurement

From the repository root, compile the unchanged dependencies and the
candidate into fresh Lean/C objects, record hashes, and run:

```sh
bash research/clifford-interface/replay-packed-kernel.sh /path/to/lean-4.35.0/bin/lean \
  > packed-kernel.csv 2> packed-kernel.log
```

Each recorded row times 2,048 comparisons of the same prepared pairs
through each separately named kernel. Equal values are constructed
separately. Unequal values flip the first or last bit, which coincide at
width one. Every fixture's two Boolean results are checked before timings;
each timed run checks and emits its true-count checksum. Seven passes over
the same warm fixtures per width and pattern alternate candidate-first and
frozen-first order. Separate no-inline functions and shared traversal
include both call and loop overhead equally. Reported intervals exclude
pair construction, fixture validation, process startup, and proof checking.

This single Linux x86-64 microbenchmark's median elapsed time per
comparison (ns, rounded):

| Bits | Pair pattern | Frozen | Candidate |
|---:|---|---:|---:|
| 1 | equal | 77 | 7 |
| 64 | equal | 4,738 | 10 |
| 64 | first mismatch | 858 | 10 |
| 64 | last mismatch | 4,749 | 10 |
| 1,000 | equal | 288,355 | 53 |
| 1,000 | first mismatch | 10,014 | 20 |
| 1,000 | last mismatch | 294,921 | 40 |

The measurements compare only the named frozen per-bit list checker and
whole-word experiment. They do **not** quantify complete CLI or verification
speedup, memory use, Rust improvement, rank-check acceleration, cold-cache
latency, or performance on another platform. Raw rows and kernel/compiler
output are retained in `evidence/rust-quantum-phase11/packed-kernel-*`.
