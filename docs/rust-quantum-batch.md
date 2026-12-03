# Experimental bounded Rust quantum batching (SBB2)

`sharkbyte quantum-batch` is additive. The Python batch backend is the
default for this command, the existing `sharkbyte run` and SBQ1 are
unchanged, and the native capability registry remains inactive.

Build and pin an executable you trust. Linux/WSL example, with SharkByte
installed into a Python virtual environment:

```sh
cargo build --locked --release --manifest-path native/sharkbyte-rust/Cargo.toml --bin sharkbyte-quantum-batch-worker
worker=./native/sharkbyte-rust/target/release/sharkbyte-quantum-batch-worker
pin=$(sha256sum "$worker" | cut -d' ' -f1)
printf '%s\n' '["qubits 2; shots 32; h 0; cx 0 1; measure_all;","qubits 1; shots 32; x 0; measure_all;"]' > circuits.json
sharkbyte quantum-batch circuits.json --backend rust-batch --rust-worker "$worker" --rust-worker-sha256 "$pin" --output batch.json --profile batch-profile.json
sharkbyte quantum-batch circuits.json --output python-batch.json
```

On Windows use the `.exe` suffix and obtain the pin for your own trusted
build with `(Get-FileHash -LiteralPath $worker -Algorithm SHA256).Hash`.
A digest supplied alongside an untrusted download is not a trust root.
The experimental `python-real` path provides a representation-matched
control; it is never selected implicitly.

## Admission and framing

The manifest is a regular UTF-8 file, at most 4 MiB, with a JSON array of
1–1,000 independent SharkByte sources. Each admits 1–6 qubits, 0–256
X/Z/CX/H gates and 1–4,096 shots. The two cumulative limits are each
16,384,000: sum of `2^n * max(1, gate_count)` for gate work and sum of
`2^n * shots` for sampling work. These bound counts of operations, not
resident memory or CPU time. The existing single-run path keeps its own
limits and supported syntax.

One bounded session copies, hashes and pins one explicit Rust executable,
launches it once, and sends a finite request from a file (on Windows a
gated copy is sent after Job assignment). Here are the exact wire records;
all integer fields are unsigned little-endian:

| Direction | Header | Each ordered frame |
| --- | --- | --- |
| Request | ASCII `SBB2`, u16 count | u16 zero-based index, u16 nested length, one canonical SBQ1 request (5–773 bytes) |
| Response | ASCII `SBB2`, u16 count | u16 index, u16 nested length, exact request echo, u16 amplitude byte length, packed LE real binary64 amplitudes |

The worker rejects invalid nested syntax, dimensions, count, indices,
lengths, work or trailing bytes. It reads the bounded request through EOF
and constructs the bounded result before writing; a bad late request
cannot yield a successful prefix. Maximum request: 777,006 bytes.
Maximum legal response: 1,291,006 bytes. The host reads no more than the
exact expected total plus one byte and checks every frame against the
host's original request, not against a digest asserted by the worker.
Order matters, even for duplicate circuits. The host verifies exact EOF
and successful exit; no receipt is produced on worker or numerical refusal.

The host allows five seconds for each response stage (header, frame, or
final EOF/exit), bounded by a 30-second worker session. With the buffered
worker the header window includes full batch computation. The worker
also checks elapsed computation per circuit (five seconds) and per batch
(30 seconds) between its bounded operations. The host checks a separate
120-second preparation/verification deadline and five-second per-circuit
evaluation windows at operation boundaries. These are not interruptible
filesystem, OS creation or hard real-time guarantees. See [process cleanup
and its limits](rust-batch-process-cleanup.md), including the preserved
historical Gate 4c failure.

## Verification and evidence

SBB2 never sends a seed or shots to the worker; those are performed in
Python. Every returned state is compared with the same independent
floating-point matrix reference and normalization check as SBQ1 and the
default Python path. The top-level batch receipt binds the original
manifest bytes, backend, count, and ordered per-row source and exact
SBQ1-request SHA-256s; Rust also records the staged worker's SHA-256 and
`SBB2`. The per-row result schema is the common classical-simulation
result; the top-level backend identifies the implementation. The
unkeyed receipt is integrity evidence, not authenticated execution or
H4 certification. `verify-run` remains a verifier for the single-run
schema and is not a batch receipt verifier.

The optional profile times stages during the same command invocation.
The parent reads the worker's output while it runs. Worker wait/IPC is
observed from the parent, not a measurement of the worker's CPU time.
No stage is estimated by subtracting independently measured medians.
See the [decision report](rust-quantum-phase2-report.md).
