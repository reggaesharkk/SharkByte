# AFP1: isolated packed affine kernel experiment

AFP1 is a separately built research example, not a new protocol on SBQ1 or
SBB2, a producer or checker replacement, or a native registry member. It
computes a packed-word GF(2) factorization once and uses it for ordered
basis-membership and quadratic-sign queries on one supplied affine state.
It uses safe, dependency-free Rust. The checked-in Python benchmark is a
trusted-local-build harness, not a sandbox.

## Wire and work contract

- Request: ASCII `AFP1`, three little-endian u16 fields `n, rank, query_count`,
  and one global phase bit byte. Then offset, all support columns, phase linear
  bits, all phase rows, and ordered queries. Each (k)-bit vector occupies
  `ceil(k/64)` fixed little-endian u64 words; unused high bits must be zero.
  Support vectors and queries have width `n`; phase vectors have width `rank`.
  Phase rows are strictly upper triangular. Counts are bounded by
  `1 <= n <= 1000`, `0 <= rank <= n`, `1 <= query_count <= 256`.
- Response: ASCII `AFP1`, little-endian u16 query count; for each query
  one signed byte, little-endian u16 rank, and one coefficient vector at
  rank-width. A nonmember returns sign/rank/coordinates all zero. A member
  returns sign ±1, input rank, and the unique coefficient witness. Python
  derives the result independently with the existing integer-bitset solver
  and additionally recomposes every nonzero witness and rechecks its phase.
- Input read is bounded; lengths and padding are canonical, extra data is
  refused, and the kernel bounds charged packed operations to 32 million per
  factor/evaluate invocation. This is not a deadline, process containment,
  or authenticated receipt. The timing-only `--time` mode permits 1–31
  timed iterations per call, in addition to one warm-up.

## Evidence and timings

[Raw Linux x86-64 samples](kernel-linux-x86_64.json) bind the exact source
hashes, executable hash, compiler, seeded circuit generation and ordered
request/response bytes by digest. The benchmark compared 448 exact
sign/rank/coordinate witnesses and refused seven malformed requests.
Three Rust unit groups passed; `--check-only` passed under Python `-OO`.

Median milliseconds, 15 samples per case:

| Qubits / rank / queries | Python in-process factor + queries | Rust in-process factor + queries | Rust full worker round trip |
| --- | ---: | ---: | ---: |
| 10 / 10 / 64 | 0.156 | 0.009 | 1.265 |
| 100 / 65 / 128 | 2.313 | 0.060 | 1.653 |
| 1000 / 512 / 128 | 14.322 | 0.681 | 2.735 |
| 1000 / 1000 / 128 | 56.385 | 2.245 | 5.186 |

Both in-process paths build their pivots in every sample; they reuse the
pivots across that sample's queries. Raw factor/query phases are separately
timed, and the paired total is formed per sample before summarizing.
The Rust round trip also includes process launch, IPC, binary decoding,
and output; no phase cost is inferred by subtracting independent medians.
The smallest worker round trip was slower than the in-process Python work.
On this host the three larger worker round trips were faster, and all four
isolated Rust medians were lower. These are benchmark results for the
selected cases and data representations, not a general or end-to-end win.

Separate instrumented Python producer profiles appear in the raw record.
For rank 512 at 1,000 wires, repeated `_linear_basis` formation accounted for
256 calls and 74.9 ms exclusive under profiling. For the rank-1,000 fixture
the producer's gate loop and generator expressions dominated. Those are
profile observations, not durations subtracted from an independently
timed producer. AFP1 does not run or accelerate the producer or the
independent circuit checker as a whole.

## Reproduce from the checkout

```sh
cargo test --locked --manifest-path native/sharkbyte-rust/Cargo.toml --example affine_packed_kernel
cargo build --locked --release --manifest-path native/sharkbyte-rust/Cargo.toml --example affine_packed_kernel
worker=native/sharkbyte-rust/target/release/examples/affine_packed_kernel
python -B -OO -m tools.benchmark_affine_packed_kernel --kernel "$worker" --check-only
python -B -OO -m tools.benchmark_affine_packed_kernel --kernel "$worker" --repeats 15 --output new-kernel-record.json
```

The measured build used Rust 1.85.1. On Windows use the example executable
with its `.exe` suffix. Exact correctness and performance remain separate;
the sample durations are not expected to match across reruns or hosts.
