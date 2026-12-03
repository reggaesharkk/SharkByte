# Phase 7: one producer, many independent Clifford verifications

Raw Linux x86-64 record: [part 1](fanout-benchmark-linux-x86_64.json.gz.part-00), [part 2](fanout-benchmark-linux-x86_64.json.gz.part-01), [part 3](fanout-benchmark-linux-x86_64.json.gz.part-02), [part 4](fanout-benchmark-linux-x86_64.json.gz.part-03).
This benchmark compares legacy Python v2 JSON with Python witness v3 JSON
and SCW3. All three modes use the same pinned Phase 5 requests and the
same abstract arithmetic and ordered claims. The baseline v2 output
bytes must match their archived canonical SHA-256 values. The measured
producer is Python in all three modes; this does not time a native
producer or change any default.

All 19 admitted requests were tested at fanouts **1, 10, and 100**.
The **1,000** fanout was predeclared for seven representative requests,
one from each admitted family, using Phase 6 observed costs to keep
runtime bounded: cluster-chain 64q, dense-quadratic-phase 24q,
repeated-expand-contract 6q, seeded-mixed-clifford 192q,
long-adjacent-cancellations 128q, nonzero-basis-signed 120q, and seeded
inverse-roundtrip 6q. These are not necessarily the largest fixture
within a family. The other 12 admitted fixtures were **not measured at
1,000**. Both historical refusal controls were attempted under each
mode and stopped before producing a transferable certificate.

## Observed fanout results

The report records **81,981 independent parser and replay calls**
plus **18 expected producer refusals** across the three modes.
Successful modes agreed on the compact state and ordered claims for
every measured request/trial.

A ratio below 1 means that mode had lower median **complete pipeline**
time than legacy v2 JSON for that case. Ratios in the table are medians
over the indicated cases, not an aggregate system speedup. The 1,000
row has different case coverage from the preceding rows.

| Fanout | Admitted cases measured | Witness JSON: lower median / ratio | SCW3: lower median / ratio |
| ---: | ---: | ---: | ---: |
| 1 | 19 | 7/19 / 1.128 | 4/19 / 1.258 |
| 10 | 19 | 13/19 / 0.919 | 5/19 / 1.083 |
| 100 | 19 | 15/19 / 0.948 | 3/19 / 1.127 |
| 1,000 | 7 | 3/7 / 1.003 | 0/7 / 1.282 |

For the seven measured 1,000-recipient cases (v2 JSON / witness JSON / SCW3):

| Fixture | Parent total median (s) | Wire bytes (one artifact) | Process peak median (KiB) |
| --- | ---: | ---: | ---: |
| cluster-chain 64q | 14.964 / 15.013 / 16.804 | 5,374 / 8,029 / 5,409 | 16,788 / 16,764 / 17,060 |
| dense-quadratic-phase 24q | 26.733 / 24.751 / 30.459 | 11,427 / 16,913 / 12,266 | 17,060 / 16,996 / 17,300 |
| repeated-expand-contract 6q | 3.382 / 4.018 / 4.871 | 2,904 / 4,264 / 3,240 | 16,692 / 16,676 / 16,980 |
| seeded-mixed-clifford 192q | 38.693 / 36.114 / 43.999 | 18,825 / 27,278 / 17,102 | 17,188 / 17,048 / 17,376 |
| long-adjacent-cancellations 128q | 41.703 / 39.045 / 55.800 | 36,556 / 47,660 / 32,030 | 18,000 / 17,668 / 17,996 |
| nonzero-basis-signed 120q | 4.150 / 4.383 / 5.409 | 4,180 / 6,069 / 3,755 | 16,696 / 16,664 / 16,976 |
| seeded-inverse-roundtrip 6q | 4.546 / 5.080 / 5.829 | 3,718 / 4,312 / 3,387 | 16,752 / 16,708 / 17,020 |

For those same seven cases, the table below separates the first lower
**observed median** on the tested grid from the constant-cost model.
A model dash means the observed per-recipient saving was not positive;
the model does not predict a crossover. Neither column locates the
exact changeover.

| Fixture | First observed lower: JSON / SCW3 | Modeled crossover: JSON / SCW3 |
| --- | ---: | ---: |
| cluster-chain 64q | 100 / none | 4621 / – |
| dense-quadratic-phase 24q | 10 / none | 8 / – |
| repeated-expand-contract 6q | 10 / 1 | – / – |
| seeded-mixed-clifford 192q | 1 / 100 | 4 / – |
| long-adjacent-cancellations 128q | 1 / none | 1 / – |
| nonzero-basis-signed 120q | 1 / 1 | – / – |
| seeded-inverse-roundtrip 6q | 100 / none | – / – |

Appendix: artifact identities

- Gzip file SHA-256: `ae334a09d9161328565f8e6e2051952f8cfd31fd18e11825408386ea0003c36d`.
- Exact decompressed bytes SHA-256: `32be911e8473068f55aed820271feaf5bcaa2cf3971293b9519df94acb6fa06c`.
- Report's canonical unkeyed self-hash: `3fdbf5c956011ebeeb1d528475b3869e262fdb423c7d70428c0cf1973b3b14f3`.


## Measurement boundary

- Each fresh process builds and encodes once, then passes the same
  complete immutable wire bytes to a fresh parser call for each
  recipient. For each parsed object it invokes independent replay
  against the separately generated expected request. No parsed
  certificate, validation result, or proof is reused; this is repeated
  independent verification under sequential calls, not concurrent
  recipients, not a network, and not one OS process per recipient.
- **Parent total** directly brackets producer build, encoding,
  independent parser/replay calls and loop overhead from the first build
  through the last finished recipient. Import/fixture startup and
  external process/IPC timing are separate. The raw report provides
  the direct producer and encode intervals and each recipient's actual
  parse, replay and direct combined interval. No median subtraction is
  used for measured durations.
- Each trial ran in its own Linux process. Within a comparison cell all
  modes and rounds had the same fixed eligible CPU ID; three cyclic
  rounds placed each mode once in each order position. Independent
  cells ran concurrently on allowed IDs 0–5. This matches placement
  within a cell but does not isolate host contention or discover a
  cgroup bandwidth quota. Different fanout cells can run on different
  CPU IDs.
- Wire size is the size of one complete artifact. Multiplying it by
  fanout describes full-copy bytes, not measured network traffic,
  storage compression, or transport overhead. The benchmark report's
  gzip is unrelated to SCW3's runtime byte size.
- Memory is Linux's approximate process-address-space peak
  [`/proc/self/status` `VmHWM`](https://man7.org/linux/man-pages/man5/proc_pid_status.5.html),
  including interpreter, imported code, fixture and benchmark bookkeeping.
  It is neither a checker-only metric nor a contractual peak bound.
- Model estimates compare the fixed build/encode medians and observed
  per-recipient parse/replay means across three trials in a given cell.
  They illustrate a constant-cost crossover **only if per-recipient
  saving is positive**. They do not replace observed parent totals,
  include networking, or guarantee any crossover. Sampled lower
  medians on this host are descriptive, not statistical significance.
- No new Stim benchmark or new 2,404-circuit control replay is claimed.
  The original Phase 5 comparison and the Phase 6
  [2,404-circuit signed/marginal crosscheck](../rust-quantum-phase6/exact-crosscheck.jsonl)
  remain separate historical evidence. The report binds its bytes
  without altering or rerunning that archive.

## Reproduction

Use CPython 3.12 and Linux with six allowed CPU IDs. Change the CPU IDs
to match your environment. The standard-library harness does not
require Stim or change the installed backend.

```sh
python3 -I tools/benchmark_clifford_fanout.py --cpus 0 1 2 3 4 5 --trials 3 \
  --output /tmp/sharkbyte-phase7-fanout.json.gz
gzip -dc /tmp/sharkbyte-phase7-fanout.json.gz > /tmp/sharkbyte-phase7-fanout.json
```

## Compressed artifact parts

These files are consecutive byte ranges of one gzip stream, not
stand-alone gzip files. After downloading every part, reconstruct:

```sh
cat fanout-benchmark-linux-x86_64.json.gz.part-* > fanout-benchmark-linux-x86_64.json.gz
gzip -dc fanout-benchmark-linux-x86_64.json.gz > fanout-benchmark-linux-x86_64.json
```

| Part | Bytes | SHA-256 |
| --- | ---: | --- |
| `fanout-benchmark-linux-x86_64.json.gz.part-00` | 300,000 | `e7793bdfe6bdd156dcddd88b7ece1b1a7bb3656f31c34fd69ff8ef018f12a28d` |
| `fanout-benchmark-linux-x86_64.json.gz.part-01` | 300,000 | `e61d1cc0cf4b41a7eae07401f849beca71bfece557f5ada5bcab336bd7b675c4` |
| `fanout-benchmark-linux-x86_64.json.gz.part-02` | 300,000 | `0f6ff08b2fd98d168a5a04677a893174eb1ea6535f3ea863adfb40de57fab568` |
| `fanout-benchmark-linux-x86_64.json.gz.part-03` | 169,002 | `e96dab8ac34baa2720880a144e40f7ee6b0ec1b952aa6a94f9f3d5f2c1b8231b` |
