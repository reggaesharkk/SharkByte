# Hostile cases: connected-circuit receipts (`sharkbyte.frontier_mps.v1`)

Each folder is a one-receipt bundle cut from the engine's own sample receipts
(`tests/fixtures/frontier-mps-v1/bundle`), edited, and resealed the way the app seals (an unkeyed
SHA-256 that anyone can recompute). `verify.py` and `report.html` are left out of these folders; run
the shipped copies against them:

```bash
python3 mobile/android/app/src/main/assets/proof/verify.py --bundle evidence/frontier-v0.8.0/hostile/f01-amplitude-altered
```

Regenerate everything with `python3 tools/frontier_mps_forge.py --write-evidence`. `results.json` holds the
outcome of verifier 2.3 under Python (normal, `-O`, `-OO`, identical in every case) and of the browser core
under Node. `tests/test_frontier_mps_verifier.py` rebuilds the cases and checks the same outcomes.

| Case | Edit | Check that fails | `verify.py` | `report.html` |
|---|---|---|---|---|
| `f01-amplitude-altered` | one amplitude moved by 1e-3 | independent replay | rejected | rejected |
| `f02-phase-flipped` | one amplitude's phase rotated by pi (sign flip) | independent replay | rejected | rejected |
| `f03-relative-phase-conjugated` | one amplitude conjugated (relative phase), MPS replay | independent replay | rejected | PARTIAL, not rejected |
| `f04-expectation-altered` | a Pauli expectation moved by 1e-4 | independent replay | rejected | PARTIAL, not rejected |
| `f05-ghz-amplitude-altered` | 100-qubit GHZ amplitude off its closed form by 1% | exact algebraic reference | rejected | rejected |
| `f06-omitted-gate-summary-kept` | a two-qubit gate removed from source.sb, receipt summary left as it was | circuit summary | rejected | rejected |
| `f07-omitted-gate-summary-recomputed` | a gate removed and every count recomputed: the answers no longer fit | independent replay | rejected | rejected |
| `f08-fabricated-two-site-updates` | one extra two-site update claimed | contraction record | rejected | rejected |
| `f09-fabricated-bond` | first bond set beyond its Schmidt-rank ceiling 2 | contraction record | rejected | rejected |
| `f10-contraction-claims-exact` | contraction strategy rewritten to claim exactness | contraction strategy | rejected | rejected |
| `f11-budget-below-usage` | declared bond budget lowered below the bond actually used | contraction record | rejected | rejected |
| `f12-truncation-hidden` | a truncated run relabelled NUMERICAL with its truncation erased | error accounting | rejected | rejected |
| `f13-bound-understated` | truncation bound divided by 1000 | error accounting | rejected | rejected |
| `f14-norm-forged` | ||psi||^2 forged to 1 on a truncated state | error accounting | rejected | rejected |
| `f15-false-precision-tolerance` | a tolerance stop relabelled as a success within tolerance | receipt rejected | rejected | rejected |
| `f16-entropy-inflated` | entanglement entropy above log2 of its bond | contraction record | rejected | rejected |
| `f17-stopped-run-with-results` | a budget stop that still reports an amplitude | error accounting | rejected | rejected |
| `f18-unresealed-edit` | an edit without resealing | seal | rejected | rejected |
| `u01-stop-reason-swapped` | a work stop relabelled as a memory stop: stop reasons are self-reported and not replayed | — | **passes** | **passes** |
| `u02-budget-stop-rewritten-as-success` | a 30-qubit bond stop rewritten as a NUMERICAL success with an invented amplitude: it needs bond 256, beyond the verifier's replay, so the state verdict is PARTIAL and nothing contradicts it | — | **passes** | **passes** |
| `u03-bound-understated-but-consistent` | bound lowered to sqrt(total discarded weight), still a valid lower limit for the sum of square roots; the per-event weights are not in the receipt | — | **passes** | **passes** |

## What the three passing cases mean

- `u01`: stop reasons (work, memory, wall time, bond) are the engine's own report. A stopped run claims no
  answers, so a wrong reason changes no claimed value, but nothing here can tell which budget actually ran out.
- `u02`: a 30-qubit run that stopped at bond 256 was rewritten as a NUMERICAL success with an invented answer
  for every query and a contraction record made consistent with the circuit. The verifier's replay is capped at
  bond 32 by default, so it cannot recompute the answers; the state verdict reads **PARTIAL**, not PASS, and
  the receipt is not rejected. `verify.py --mps-bond 128` raises the cap, at a cost of hours in pure Python
  for this circuit; that run was not attempted. Hardware attestation, where present, shows which app signed it,
  not that the computation happened.
- `u03`: the reported bound was lowered to sqrt(total discarded weight). That is the smallest value a sum of
  square roots can take, and the receipt does not list the per-event weights, so the verifier cannot prove the
  true sum was larger. In this case the true error is still far below the lowered bound (the replay with
  `--mps-bond 64` agreed to within 1e-4 on amplitudes and 8e-4 on expectations in a development run), so no false answer results, but the bound itself is unverified.
- `f03` and `f04` change a 16-qubit receipt. `report.html` replays densely only up to 12 qubits, so it does not
  reject them; it reports **PARTIAL**. `verify.py` rejects both with its own MPS replay.
