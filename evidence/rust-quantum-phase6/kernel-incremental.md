# Incremental packed affine membership experiment

The separately built Rust example compares reuse of an ordered GF(2)
basis factorization against rebuilding it on every transition. It is not
an enabled backend, a change to AFP1, a production verifier, a circuit
simulator, or evidence of whole-path speedup. It measures packed linear
membership and coefficient recovery only; quadratic phase evaluation was
not measured in this example.

## Reuse rule and verification

Both paths use the same array of up to 16 packed `u64` words per binary
vector, highest-wire pivots and coefficient masks. The cached path
accepts reuse only when the old ordered column list is an exact prefix
of the new list. New pivots on a failed append are rolled back. A lost
prefix, truncation, or reorder rebuilds all pivots and publishes the
new cache only on success. A rank-preserving reorder can preserve the
span while invalidating old coordinate witnesses; the test demonstrates
this. Incremental elimination is not a proof that a supplied basis is
the correct circuit state.

All benchmark queries are checked against known independent fixture
construction on every timed and warm-up pass. Triangular columns have
independent highest coordinates before a wire permutation; arbitrary
ordered subsets remain independent. Positive queries are constructed by
explicitly XORing the selected columns with reproducibly generated
coordinates. Every eighth query sets a reserved wire absent from every
column, making it a known nonmember. Both paths recover 1,024 exact
witnesses or nonmembership outcomes per pass across 16 transitions.
Four Cargo tests also cover rollback, malformed bounds and padding,
same-rank reorder, and exhaustion.

Bounds: 1–1,000 wires, at most n basis columns; at most 128 queries per
step, 12 steps per workload, 1–31 measured repeats plus one warm-up.
Packed padding is validated. A deterministic 256-million coarse
word-work cap applies cumulatively within each workload/mode pass,
charging pivot operations, input padding and prefix comparisons. These
bounds are not OS runtime, memory or containment guarantees: allocations,
printing, validation outside the kernel, and all overhead are not measured
by the operation budget. No untrusted wire format or worker is exposed.

## Results

[Raw CSV](kernel-incremental-linux-x86_64.csv) ·
[Compiler, host, hashes and medians](kernel-incremental-metadata.json)

Linux x86-64, Rust 1.85.1. Each row summarizes 15 samples per mode,
alternating which mode ran first. Durations in ms. Total is the median
of per-trial sums across measured transitions and query phases, not the
addition/subtraction of separate medians.

| Case | Incremental transition / queries / total | Rebuild transition / queries / total | Total ratio (rebuild / incremental) |
| --- | ---: | ---: | ---: |
| 100 wires, rank 16→96 | .011 / .043 / .054 | .016 / .043 / .059 | 1.09× |
| 1,000 wires, rank 128→896 | 2.285 / .957 / 3.147 | 4.729 / .992 / 5.803 | 1.84× |
| 1,000 wires, rank 128→768 with two resets | 3.554 / 1.137 / 4.697 | 4.242 / 1.165 / 5.349 | 1.14× |

Measured reset steps did **not** improve: shrink/change was .204 ms
cached versus .175 ms rebuilt, and same-rank reorder was 1.430 versus
1.335 ms. Reset pays replacement/switch overhead without elimination
reuse. Query work was equal mode-for-mode. Larger monotone growth
benefited most; the 100-wire total difference is small and
host-specific. Do not extrapolate to updates that change earlier
columns, production verifier latency, real workloads or other hosts.

## Reproduce

```sh
cargo test --locked --manifest-path native/sharkbyte-rust/Cargo.toml --example incremental_packed_affine
cargo build --locked --release --manifest-path native/sharkbyte-rust/Cargo.toml --example incremental_packed_affine
example=native/sharkbyte-rust/target/release/examples/incremental_packed_affine
"$example" --check-only
"$example" --repeats 15 > new-incremental-kernel-samples.csv
```

Use the example with the `.exe` suffix on Windows. Profiling measures
inside the example and excludes process startup/IPC and result checking.
