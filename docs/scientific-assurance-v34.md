# V34 optional scientific assurance adapter

This research branch adds an optional Python benchmark module under `benchmarks/sb_quantum_benchmark/scientific_assurance.py`. It does not add SharkByte VM instructions or extend the existing SharkByte Certify API. The main branch and existing release artifacts are unchanged.

Requirements: little-endian host, Python with NumPy, and a C++17 compiler with unsigned/signed 128-bit integer support (tested with GCC). GMP headers/library are optional. CUDA/PyTorch is optional and only used when explicitly supplied to the GPU method.

Run the scoped tests from repository root:

    python -m unittest discover -s tests -p test_scientific_assurance.py -v

## Wide arithmetic

The request accepts exactly sized immutable, little-endian two's-complement 128-bit or 256-bit operands, up to 65,536 terms per dot and 1,024 batched dots, subject to the input byte cap. Outputs are signed 320-bit or 576-bit fixed-width values, enough for every admitted exact sum. The 64-bit-limb producer and independent 32-bit signed-digit verifier are distinct arithmetic implementations; optional GMP provides another exact comparison. The GPU path uses bounded integer-valued FP64 matrix products and exact host reconstruction. No GPU speed claim is made by the integration tests.

Request and result hashes are bound to the receipt; verification recomputes exact arithmetic. These receipts are runtime evidence, not formal kernel proofs or authenticated provenance. They never authorize actions. This is not an untrusted-code sandbox.

## Structured quantum adapter

Only H on the first h positions followed by x, z, s and cx is admitted. The state is a sorted populated basis/phase array with common normalization. The inverse replay certificate checks the canonical representation. The public certificate API compatibility test checks 128 populated entries for the common x/z/cx subset using unnormalized unit initial values; this does not extend the existing signed-permutation certificate to mixing gates or arbitrary circuits.

No global performance or production-security claim is made. Core dependencies and the existing certificates are unchanged.
