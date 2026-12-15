# Engine benchmark, 0.7.1-alpha (motorola edge 60 fusion)

`benchmark.json` is the text the app's **Copy results** button produced, pasted by the owner on
2026-12-15. It is self-reported by the phone: it carries no signature, seal or attestation.

Workload: Scale Lab enumeration at 2^32 (4,294,967,296 amplitudes), 8 threads, three rounds in rotating
order. All nine runs gave bit-identical probability sums and fingerprints. The phone reported thermal
status 0 (none) and 26.7 °C battery temperature before and after every run.

| Engine | Runs (s) | Median (s) | vs A |
|---|---|---|---|
| A, frozen 0.6.0 engine | 4.96, 4.70, 4.78 | 4.78 | — |
| B, frozen 0.7.0 engine | 5.75, 5.50, 5.44 | 5.50 | +15.1% |
| C, current engine | 6.85, 4.59, 4.60 | 4.60 | −3.7% |

## Reading

- B was slower than A in every round, with no heating, so the 0.6.1/0.7.0 slowdown came from the
  code, not the phone's conditions. Times four, the medians match the earlier single 2^34 runs: A about
  19.1 s against 19.4 and 20.0 s (0.6.0), B about 22.0 s against 23.3 s (0.6.1) and 22.8 s (0.7.0).
- C, which moves the hook-free loop into its own method, recovers it in rounds 2 and 3. That is about
  18.4 s at 2^34, not yet measured as a 2^34 run.
- C's first run (6.85 s) is an outlier with an unknown cause; JIT compilation is a plausible guess but
  is not established. One benchmark on one phone is a small sample.
