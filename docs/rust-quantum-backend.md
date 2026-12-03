# Experimental Rust quantum backend

Python remains the default; the standard Python install, SharkVM, hybrid
and Studio paths require neither Cargo nor a worker. Build the optional
executable separately with Rust 1.74 or newer. The Rust crate has no external
Cargo dependencies and installs no Python extension.

## Build and run

Use a Python virtual environment on Linux/WSL:

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
cargo build --locked --release --manifest-path native/sharkbyte-rust/Cargo.toml
worker=./native/sharkbyte-rust/target/release/sharkbyte-quantum-worker
pin=$(sha256sum "$worker" | cut -d' ' -f1)
sharkbyte run examples/bell.sb --mode quantum --backend rust --rust-worker "$worker" --rust-worker-sha256 "$pin" --output bell-rust.json
sharkbyte verify-run bell-rust.json --expected-rust-worker-sha256 "$pin"
```

On Windows PowerShell with a working native Rust toolchain:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install .
cargo build --locked --release --manifest-path native/sharkbyte-rust/Cargo.toml
$worker = ".\native\sharkbyte-rust\target\release\sharkbyte-quantum-worker.exe"
$pin = (Get-FileHash -LiteralPath $worker -Algorithm SHA256).Hash
.\.venv\Scripts\sharkbyte.exe run examples/bell.sb --mode quantum --backend rust --rust-worker $worker --rust-worker-sha256 $pin --output bell-rust.json
.\.venv\Scripts\sharkbyte.exe verify-run bell-rust.json --expected-rust-worker-sha256 $pin
```

Computing the pin as above is for an executable you just built from trusted
sources. When obtaining a worker elsewhere, use a trusted source for its
expected digest. Do not accept a downloaded executable merely by calculating
its own digest. The Rust path now refuses a missing pin; existing Python
commands and default integrity-only receipt verification are unchanged.

## What the launcher verifies

- The caller supplies an expected 64-digit SHA-256 and an explicit path.
  SharkByte copies at most 64 MiB into a temporary staging directory, checks
  the copied bytes against the pin, and launches the staged file, not the
  original path. It records `worker_sha256` and `worker_protocol: SBQ1` in the
  source-bound receipt. A pin does not authenticate the publisher, loader,
  libraries, execution environment, or origin of an unsigned receipt.
- Only **1–6 qubits** and **up to 256 X/Z/CX/H gates** are admitted.
  The bounded request contains at most 773 bytes. The worker sends one
  little-endian binary64 real amplitude per basis state (at most 512 bytes).
  Python reads at most one byte past the exact expected size, discards stderr,
  and refuses short, oversized, or nonfinite results and nonzero exits.
- The deadline is five seconds for launch/response/exit, plus up to one
  second to confirm direct-child termination on error. Copying the executable
  is outside that deadline. OS process creation is not always interruptible
  ([Python subprocess documentation](https://docs.python.org/3/library/subprocess.html#timeout-behavior)).
  This is not a filesystem, memory, CPU, or process-tree sandbox. A descendant
  that keeps stdout open is not managed by this launcher. Run only a trusted
  worker. No silent fallback occurs.
- Python still parses the circuit, compares final amplitudes against its
  independent floating-point matrix reference (absolute tolerance `1e-11`),
  checks normalization (`1e-10`), samples shots, and creates the receipt.
  It is not an exact, per-gate, or certified-error check. For rotations or
  controlled phase, use the default Python backend.
- The optional expected-pin check in `verify-run` only compares the recorded
  evidence with the expected pin after verifying unkeyed hashes. It does not
  replay the workload or prove that an executable actually ran.

See the [hardening decision report](rust-quantum-hardening-report.md) for measured
performance, tests, and H3/H4 limits, and the [inactive interface proposal](native-backend-interface-design.md)
for future capabilities. No release or general sandbox is implied.
