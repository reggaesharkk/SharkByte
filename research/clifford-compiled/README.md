# Phase 10 fresh compiled SCW3 checker

The isolated offline executable calls the unchanged Phase 9
`Scw3Mathematics.acceptBytes`. The pinned host snapshots the caller's retained
SCW3 and separate expected request, runs the approved executable bytes, and
compares the SHA-256 of the emitted canonical body before reporting
`VERIFIED_BY_COMPILED_LEAN`. The raw executable emits the body and declared
seal, **not** a result that establishes SHA-256 integrity on its own.

Build from repository root using official Lean 4.35.0:

```sh
L=/path/to/lean-4.35.0/bin/lean
python -m tools.verify_clifford_scw3_compiled build --lean "$L" --build-dir /tmp/fresh-scw3
python -m tools.verify_clifford_scw3_compiled verify --executable /tmp/fresh-scw3/scw3-compiled \
  --sha256 <approved-executable-sha256> CERT.scw3 EXPECTED_REQUEST.json
python -OO -m tools.replay_scw3_compiled --lean "$L" --compiled /tmp/fresh-scw3/scw3-compiled \
  --sha256 <approved-executable-sha256>
```

The build uses a fresh source tree and fresh Lean objects with `--trust=0`.
The only scratch source change to the historical dependency graph is the
rename of the old standalone `main` in the SHA-256-pinned Phase 8 file, to
avoid conflict with the new CLI symbol. No checker implementation is changed by
that rename. Source, transformed source, generated C, fresh Lean object,
compiler, linker driver, and final executable hashes are retained in the
build manifests. The compiled checker is about 114 MiB in this Linux build;
the separate research wrapper caps and stages it at 128 MiB. This does not
change any worker, certificate, CLI, or default limit in existing interfaces.

For breakdown only, build into a second new directory with `build --profiling`.
Its distinct executable takes the same two paths and emits a third JSON line
with adjacent in-process measurements: reads, decode/reencode, request/shape
checks, original-input extraction, and typed translation plus check combined.
It then verifies agreement with the unchanged core outside those reported
stages. This repeat is **not** part of any stage's measurement, but is part of
the profiled executable's process duration; use the uninstrumented build for
end-to-end process or verified latency. No internal readout is obtained by
subtracting independent aggregate medians.

The compiled/interpretive controls are process-level observations, not a proof
of Lean C code generation, compiler or linker correctness, platform libraries,
runtime, input/output handling, or Python/Rust refinement. A pinned executable
hash identifies its bytes; it does not authenticate a publisher or pin all
runtime libraries. The runner bounds input and output, discards the failed
result and reaps its direct child on timeout. It does not claim OS sandboxing
or arbitrary descendant containment.
