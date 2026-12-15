# SharkByte Studio Mobile 0.6.1-alpha: two phone receipts (2026-12-15)

Same phone as [`../v0.6.0/`](../v0.6.0/README.md) (motorola edge 60 fusion, Android 17, 8 cores, as
reported by Android). The bundles are byte for byte as exported. The 2^34 receipt was exported twice;
the copy in `second-export-039b54b2/` differs only in its export time. Uploaded archive digests are in
`benchmarks.json`. Both bundles ship verifier 2.1.

| Receipt | Amplitudes | Enumerate (self-reported) | Amplitudes/s (self-reported) | Cross-check |
|---|---|---|---|---|
| `1051110a` | 2^20 = 1,048,576 | 4.82 ms | 2.18 × 10^8 | device PASS, max \|Δ\| 4.6 × 10^-19; reproduced here |
| `039b54b2` | 2^34 = 17,179,869,184 | 23.296 s | 7.37 × 10^8 | not possible above 2^20 |

- **State correctness (recomputed):** `verify.py` 2.1 passes both under `python`, `-O` and `-OO`, and so
  does the `report.html` core. For `1051110a`, `verify.py --brute` simulated all 1,048,576 amplitudes over
  the full 40-qubit register without factoring. Every signed complex amplitude matches (max |Δ|
  4.6 × 10^-19), the same figure the phone reported for its own cross-check.
- **Performance (self-reported):** the 2^34 run is 15–20% slower than the two 0.6.0 runs (19.4 s and
  20.0 s). One run cannot separate device conditions from the cost of the 0.6.1 changes.
- **Receipt integrity:** unkeyed. **Execution provenance:** not established.
