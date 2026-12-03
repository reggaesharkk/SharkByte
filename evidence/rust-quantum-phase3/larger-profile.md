# Larger exact-integer circuit research profile

**PASS for the sampled 7–10-qubit offline research corpus.** The
[Linux x64 evidence](larger-exact-7-to-10q-linux-x64.json) records 13 circuits
whose real integer numerators and Hadamard counts matched an independent
out-of-place, target-indexed evaluator. Every squared norm matched exactly.
The GHZ and reverse-circuit controls also matched their closed-form supports
and numerators. Nine deliberately out-of-profile inputs were refused before
simulation; the existing exact-state verifier still refused 7 and 10 qubits.

The standalone profile accepts computational basis inputs and X, Z, CX and H
gates. It does not expose another SharkByte CLI mode, run Rust, or increase
any public or existing experimental verifier limit. Other gates, complex
inputs and arbitrary amplitudes are outside this profile.

## Bounds

Preflight requires 7–10 qubits (128–1,024 state coordinates), at most 128
gates, at most 48 Hadamards, and a state-gate product
`2^qubits × max(1, gate_count)` of at most 98,304. At 10 qubits that product
admits at most 96 gates. Even without a cache hit, each gate's pair-index scan
visits at most one state vector; gate application updates at most half that
many pairs. The current cache holds at most 64 index collections of at most
512 pairs each. These are algorithmic bounds, not an operating-system
memory, wall-time, or isolation guarantee.

For a circuit with `h` Hadamards, each amplitude is represented by an integer
numerator divided by `sqrt(2)^h`. X/Z/CX only permute or negate numerators.
Each H replaces a pair `(a,b)` by `(a+b,a-b)`, so it at most doubles
the largest absolute numerator and exactly doubles the sum of squares.
Starting from a unit basis state gives numerator bit length at most `h+1`
and squared norm of numerators exactly `2^h`, for every prefix. The
48-Hadamard cancellation control reached a 25-bit final nonzero numerator,
not the 49-bit admission ceiling.

## Reproduction and measurement

From the source checkout, run with an unused output path:

```sh
python -B -m tools.run_quantum_exact_research --output /tmp/larger-exact.json
python -B -O -m tools.run_quantum_exact_research --output /tmp/larger-exact-O.json
python -B -OO -m tools.run_quantum_exact_research --output /tmp/larger-exact-OO.json
```

Use paths appropriate for the host. The runner refuses to overwrite evidence.
Deterministic case fields and refusal records agreed across normal, `-O`
and `-OO` runs on the measured CPython 3.12.16 Linux x64 host. Timings and
allocation measurements are host-dependent. The archived run contains exact
gates, nonzero output numerators, source SHA-256 values, five raw warm-cache
evolution timings per case, and a separate cold-cache `tracemalloc` peak
per case. The largest recorded sample was 2,106,913 ns and the largest
traced peak was 1,078,384 bytes. The timings include the kernel's own integer
energy check but not the independent oracle or CLI latency. Traced bytes
measure Python-managed allocations, not peak RSS or an OS ceiling.

**OPEN:** larger/profile-external circuits, performance on other hosts,
Rust or public CLI expansion, and any H3/H4 word-ledger or formal
correspondence claim. This corpus evaluates real ideal states, not
rounding trajectories or authenticated execution.
