# Standalone Lean exact-integer verifier model

**Status: PASS for this model; implementation refinement and interval/certificate
proofs are OPEN.** This directory uses only Lean core, with no mathlib, SharkByte
imports, or private dependencies. It is research-only and does not change any
launcher, verification API, registry, or default backend.

## Model and kernel-checked statements

The state is a list of disjoint ordered amplitude pairs with values in Lean
`Int`. On a pair `(a,b)`, X swaps the coordinates, Z negates the second
coordinate, CX swaps only when the Boolean control for that pair is set, and
H maps to `(a+b,a-b)`. The pair energy is `a*a + b*b`. H doubles that
energy; X, Z, and CX preserve it. The layer theorems lift these statements to
a complete list of pairs and preserve list length. The pairing and control
assignment are supplied by the abstract schedule: this model does not prove
wire-index selection, pair relayouts between differently addressed gates,
bit order, array mutability, or any producer/consumer format.

For a signed integer numerator register after `h` modeled H layers, the
squared-norm interpretation is integer energy divided by `2^h`; the Lean
definition uses the exact identity `energy = 2^h` rather than a machine
division. Either orientation of a single nonzero basis pair, padded on either
side by arbitrarily many zero pairs, initializes energy 1. Fold theorems prove
preserved width and normalization, the exact accumulated H count, and
`energy(prefix) = 2^(H count of prefix)` at every prefix obtained with
`List.take`.

Lean v4.19.0 accepted **22 theorems** with trust level zero. Its exact
`#print axioms` inventory reports 5 with no axioms, 10 with `propext`
only, and 7 with `propext` and `Quot.sound`. No theorem depends on
`sorryAx`, `Classical.choice`, or any custom axiom. The per-theorem
inventory, raw Lean output, compiler and source hashes, and observed
`.olean` hash are in the [local kernel replay record](../../evidence/rust-quantum-phase3/lean-v4.19.0-linux-x86_64.json).
Hashes identify bytes observed in this run and are not provenance attestation.

## Replay

Use the official [Lean v4.19.0 release](https://github.com/leanprover/lean4/releases/tag/v4.19.0),
commit `6caaee842e94`, and Python 3.10 or newer. From the SharkByte checkout:

```sh
python -B -OO research/exact-integer-verifier/replay.py --lean /path/to/lean-4.19.0/bin/lean
```

With an installed toolchain via elan, pass the path reported by
`elan which lean` after selecting v4.19.0. To archive a new evidence file,
include `--output /path/to/new-record.json`; this will not overwrite an
existing record. If the official x86-64 Linux archive was retained, also
pass `--linux-distribution-archive /path/to/lean-4.19.0-linux.tar.zst`
to verify and record the pinned distribution SHA-256. Replay rechecks imports
at Lean trust level zero, emits a temporary `.olean`, fails closed on Lean
diagnostics or any deviation from the exact axiom inventory, and retains no
build products in the repository.

## Not established

The Lean kernel result does not certify the Rust or Python decoder,
simulator, normalizer, or float/interval implementation. No abstraction
relation from any executable to this model is proved. The model does not
assert a binary64 rounding or signed-zero result, probability intervals,
digest or receipt acceptance, hardware behavior, containment, or universal
conformance to an external gate contract. Its arbitrary-precision statements
do not supply executable integer-width or resource bounds.
