# Preliminary compiled SCW3 process observations

Before the final replay runner recorded per-case progress, a fresh
historical interpreted run stopped at its 45-second per-process limit:

```text
subprocess.TimeoutExpired: Command '[PosixPath('/tmp/sharkbyte-p10-lean/lean-4.35.0-linux/bin/lean'), '--trust=0', PosixPath('/tmp/sharkbyte-phase10/research/clifford-byte-bridge/Scw3Entry.lean')]' timed out after 45 seconds
```

The case identity was not logged by the initial runner and is **unknown**.
The intended fresh paired command was
`python -B -OO -m tools.replay_scw3_compiled --lean /tmp/sharkbyte-p10-lean/lean-4.35.0-linux/bin/lean --compiled /tmp/sb-p10-scw3-build/scw3-compiled --sha256 c127602d82ffbcd21fc11b12aee7fb89e2909396ebc7004f06b03954156093cc`.
This run aborted, so it is not counted as completed agreement and should
not be assigned to a particular final replay row. The final runner reports
timeout separately from mathematical refusal.

An earlier host smoke also refused to launch the 114 MiB Lean executable
under the existing Rust worker staging rule:

```text
Compiled SCW3 refused: Rust worker executable size is outside the 64 MiB limit
```

This was a Phase 10 staging integration failure, not failed kernel replay,
Lean/C compilation or mathematical rejection. A local stripped-copy probe
was about 76 MiB, also above 64 MiB, and was not used for verification,
benchmarks, or publication. The new offline Lean experiment instead uses
its own bound of 128 MiB with the exact same approved unstripped executable
hash. The Rust staging limit was not changed. Both fresh linked Lean builds
completed; no build or link failure was observed.
