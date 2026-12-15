# Project FRONTIER: v0.8.0-alpha evidence (connected circuits on a phone)

Development candidate on branch `claude/determined-hopper-dk5avs`; not merged and not a release. Everything here
was measured in the development container unless it says phone. Phone: four complete runs of the 27-workload benchmark
([`benchmark/phone.md`](benchmark/phone.md)) and three earlier spot checks ([`phone-spot/`](phone-spot/)).

Report with the mathematics, results and limits: [`docs/frontier-mps-mobile.md`](../../docs/frontier-mps-mobile.md).

## Contents

| Path | What it is |
|---|---|
| [`BASELINE.md`](BASELINE.md) | The frozen v0.7.1 baseline (HEAD, toolchain, suites) before any change |
| [`phone-spot/`](phone-spot/) | Three 0.8.0 phone receipts exported one at a time (ghz_100, adversarial_40, Scale 2^34), all verified |
| [`crosscheck/`](crosscheck/) | 91-circuit cross-check of the engine against Qiskit Aer, Cirq and closed forms (88 agree, 0 disagree, 3 stopped) and 38 truncation-bound checks (0 violations) |
| [`hostile/`](hostile/README.md) | 21 resealed forgeries of connected-circuit receipts and what verifier 2.3 does with each |
| [`benchmark/container.md`](benchmark/container.md) | The 27-workload suite in the container: size, depth, gates, outcome, bond, stored numbers, memory, time, disagreement with Qiskit Aer, verification cost |
| [`benchmark/container-bundle/`](benchmark/container-bundle/) | The 27 container receipts behind `container.md` |
| [`benchmark/phone.md`](benchmark/phone.md) | The same suite on the phone, four runs, with a per-workload repeat table |
| [`benchmark/phone-bundle/`](benchmark/phone-bundle/) | The 108 phone benchmark receipts, filtered from the 150-receipt Evidence export |
| [`benchmark/phone-vs-container.md`](benchmark/phone-vs-container.md) | Phone vs container, workload by workload: outcomes, bonds and floating-point differences |
| [`ARTIFACTS.sha256`](ARTIFACTS.sha256) | SHA-256 of every file above and of the source files the evidence depends on |

The sample receipts used by the tests are in `tests/fixtures/frontier-mps-v1/bundle` (engine output from
`FrontierSampleBundleTest`, one receipt per outcome family).

## Commits (this phase, oldest first)

| Commit | Content |
|---|---|
| `3716810` | Frozen v0.7.1 baseline |
| `573404d` | MPS engine with budgets and outcomes; corpus; cross-check against Qiskit Aer and Cirq |
| `844bb6e` | Navigation: Compute, Frontier Lab, Certify, Evidence; Lucid ODE removed from mobile navigation |
| `c9dc1bb` | Verifier 2.3 (Python and browser) for `sharkbyte.frontier_mps.v1`; hostile cases |
| `7e78832` | Benchmark suite (container and phone) and container results |
| branch tip | Version 0.8.0-alpha, report, documentation, this index |

## Installable build

`SharkByteStudio-0.8.0-alpha.apk` (delivered separately, not committed):

- package `com.sharkbyte.studio`, versionCode 9, versionName `0.8.0-alpha`; installs over 0.7.1 (same package,
  same signing certificate `a5b8cbdd…5b37`);
- SHA-256 `56f7e2bc6d06c05a4ee24512164ad461393158d280e0d11c6de5128946a77f76`.

## Phone replay instructions

1. Install over the existing app (Windows PowerShell, phone connected and authorised):

   ```powershell
   $adb = "$env:LOCALAPPDATA\sharkbyte-adb\platform-tools\adb.exe"; $apk = Get-ChildItem $HOME -Recurse -Filter 'SharkByteStudio-0.8.0*.apk' -File -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -First 1; & $adb wait-for-device; & $adb install -r $apk.FullName; & $adb shell monkey -p com.sharkbyte.studio -c android.intent.category.LAUNCHER 1 | Out-Null; & $adb shell dumpsys package com.sharkbyte.studio | Select-String versionName
   ```

2. Let the phone cool, close other apps, keep the screen on.
3. **Frontier Lab → Run all 27 on this phone.** Each workload produces a sealed, hardware-attested receipt. The
   whole suite took about 6 s of engine time in the container; expect longer on a phone. Cancel stops it.
4. **Evidence → Download all**, and send the zip. (From 0.8.1-alpha, **Download all 27** on the benchmark card exports
   just that run.)
5. Analysis (container):

   ```bash
   python3 tools/frontier_benchmark.py PHONE_BUNDLE.zip --label phone
   ```
   ```bash
   python3 mobile/android/app/src/main/assets/proof/verify.py --bundle UNZIPPED_PHONE_BUNDLE
   ```

   Phone results go to `benchmark/phone.*`, never mixed with `container.*`. Their timings remain the phone's own
   report; the attestation shows which app and device class signed each receipt, not that the computation ran.

## Acceptance status

| Requirement | Status |
|---|---|
| Connected engine with explicit budgets and distinct outcomes | Met in the container. `NUMERICAL` is never called exact; no outcome is called certified |
| Independent correctness (Qiskit Aer / Cirq, closed forms) | Met for the 91-circuit corpus and the 27-workload benchmark (0 disagreements) |
| Rigorous floating-point error bound | **Not met.** The truncation bound holds in exact arithmetic only |
| Offline verification with independent replay | Met within limits: dense to 12 qubits (both verifiers), Python MPS replay to bond 32 by default; beyond that the verdict is PARTIAL |
| Hostile validation | 18 of 21 rejected by `verify.py` at every optimisation level; 3 documented as undetectable |
| Phone measurements | Met on one phone: four attested runs of all 27 workloads, byte-identical to each other, 0 disagreements with Qiskit Aer, no verifier failures ([`benchmark/phone.md`](benchmark/phone.md)) |
