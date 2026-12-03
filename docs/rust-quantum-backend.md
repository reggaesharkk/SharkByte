# Experimental Rust quantum backend

The standard SharkByte Python installation and its default VM, quantum,
hybrid and Studio paths are unchanged. Build the optional Rust executable
separately (Rust 1.74 or newer). No Cargo dependencies or Python extension
modules are required.

From the checkout on WSL/Linux:

```sh
python3 -m pip install .
cargo build --locked --release --manifest-path native/sharkbyte-rust/Cargo.toml
sharkbyte run examples/bell.sb --mode quantum --backend rust --rust-worker ./native/sharkbyte-rust/target/release/sharkbyte-quantum-worker
```

From PowerShell with a working native Rust toolchain:

```powershell
python -m pip install .
cargo build --locked --release --manifest-path native/sharkbyte-rust/Cargo.toml
sharkbyte run examples/bell.sb --mode quantum --backend rust --rust-worker .\native\sharkbyte-rust\target\release\sharkbyte-quantum-worker.exe
```

This backend accepts **1–6 qubits, up to 256 X/Z/CX/H gates**, and the usual
seeded measurement syntax. Python still parses the circuit, checks the
returned amplitudes against its independent matrix reference, samples the
shots, and writes the normal source-bound execution record (labeled
`rust_statevector_simulator`). Rotations and controlled phase are refused;
use the default Python backend for those gates. Rust failures do not
silently fall back to Python.

The subprocess accepts a bounded versioned binary request (SBQ1, qubit
count, then 3 bytes per gate); its response is exactly one little-endian
binary64 real amplitude per basis state, least-significant-bit qubit
indexing. The launcher uses an explicit binary path and a five-second
timeout. **Supply only a worker you trust.** This is not OS sandboxing,
formal certification, a speedup claim, or a change to the H3/H4 research
lanes. It does not increase any simulation or memory limit.

Verification: run `cargo test --locked --manifest-path native/sharkbyte-rust/Cargo.toml`
and `python tools/verify_rust_quantum_cli.py --cli /path/to/sharkbyte --worker /path/to/sharkbyte-quantum-worker`
after installing the package and building the worker. The CI matrix covers hosted Linux and Windows on x64 and ARM64;
see the workflow results for actual pass/fail status. Hosted Linux ARM64
is not a run on a Windows-on-ARM laptop under WSL.
