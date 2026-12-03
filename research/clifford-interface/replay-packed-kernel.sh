#!/usr/bin/env bash
# Run from the public repository root with the official Lean 4.35.0 executable.
set -euo pipefail
lean=$(realpath "${1:?expected path to official Lean 4.35.0}")
leanc=$(dirname "$lean")/leanc
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export LEAN_PATH="$tmp"
"$lean" --version >&2
"$leanc" --version >&2
sha256sum "$lean" "$leanc" >&2
items=(
  research/clifford-contract/AffineFoundations.lean
  research/clifford-contract/HadamardContraction.lean
  research/clifford-witness/TerminalWitness.lean
  research/clifford-interface/PackedKernel.lean
  research/clifford-interface/PackedKernelBench.lean
)
cs=()
for source in "${items[@]}"; do
  mod=$(basename "$source" .lean)
  sha256sum "$source" >&2
  cp "$source" "$tmp/$mod.lean"
  "$lean" --trust=0 --root="$tmp" -o "$tmp/$mod.olean" -c "$tmp/$mod.c" "$tmp/$mod.lean" >&2
  cs+=("$tmp/$mod.c")
done
"$leanc" -O3 -o "$tmp/packed-kernel-bench" "${cs[@]}" >&2
# Name is stable in the raw evidence; hash is of the actual executed file.
(cd "$tmp" && sha256sum packed-kernel-bench) >&2
"$tmp/packed-kernel-bench"
