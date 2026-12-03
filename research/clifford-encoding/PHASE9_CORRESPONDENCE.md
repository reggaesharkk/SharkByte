# Phase 9 SCW3 byte correspondence

For a **caller-supplied retained SCW3 byte array**, the additive check runs the
unchanged Phase 8 reader, independently emits the decoded AST using the
existing canonical SCW3 grammar, and compares every retained byte with the
emitted bytes. It does not trust a separately supplied AST, writer, digest or
file name as a substitute for this comparison.

Lean proves six theorems in `Scw3Correspondence.lean`. Successful checking
implies that the historical reader decoded the same AST, the canonical writer
reproduced the full retained file, the file had the existing magic and 2 MiB
cap, and the reader finished at exactly EOF when started at byte 4 with 262,144
nodes of fuel. A second successful byte witness cannot substitute an AST, and
the canonical writer is injective **on the image of successful checks**.
Successful validation also proves the ordered embedded request equals the externally supplied canonical bytes and passes request-shape admission. Each theorem has exact axiom inventory `[propext, Classical.choice, Quot.sound]`.

The replay actually reads the original 1,084-byte Phase 6 artifact and its
separately retained request file. The digest printed by this replay is the
**declared** seal. The existing Phase 8 runner checks the recomputed seal
independently using SHA-256; it does not thereby authenticate a publisher.
Neither executable establishes numerical correctness, a universal
parser/encoder roundtrip theorem, or Python/Rust implementation refinement.

From the repository root, using Lean 4.35.0:

```sh
L=/path/to/lean-4.35.0/bin/lean
obj=$(mktemp -d)
src=research/clifford-encoding
"$L" --trust=0 --root="$src" -o "$obj/Scw3.olean" "$src/Scw3.lean"
LEAN_PATH="$obj" "$L" --trust=0 --root="$src" -o "$obj/Scw3Correspondence.olean" "$src/Scw3Correspondence.lean"
LEAN_PATH="$obj" "$L" --trust=0 "$src/Scw3CorrespondenceReplay.lean"
```

Raw kernel and replay output is in
`evidence/rust-quantum-phase9/scw3-correspondence-lean435-linux-x86_64.txt`.
