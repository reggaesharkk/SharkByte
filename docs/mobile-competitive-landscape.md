# SharkByte Studio Mobile: competitive landscape (surveyed 2026-12-15)

This is a survey of public sources, not a benchmark. No competitor was run or measured here, and nothing
below claims that SharkByte is faster, larger or more accurate than any of them.

## Mobile quantum-circuit apps

| App | Platform | What it publicly offers |
|---|---|---|
| [SQQuantum](https://www.appbrain.com/app/sqquantum/com.sapiensqualia.sqquantum) | Android | circuit simulator; new listing with a small install base |
| [QuantumNative](https://apps.apple.com/be/app/quantumnative/id6757658709) | iOS | on-device circuit editor and simulator, up to 8 qubits |
| [QASM Studio](https://apps.apple.com/us/app/-/id6764269090), [Quantum Park](https://apps.apple.com/app/id6747092214) | iOS | circuit editing and simulation, learning-oriented |
| [App Inventor simulator](https://community.appinventor.mit.edu/t/mobile-quantum-circuit-simulator-developed-with-app-inventor/175797) | Android | educational few-qubit simulator |

None of the listings surveyed advertises exportable receipts that a third party can re-verify offline.
That is the narrow area where SharkByte Studio Mobile currently differs: each run can be exported as a
proof bundle whose state claims two independent verifiers recompute from the source (see
[`evidence/mobile-scale-20261215/`](../evidence/mobile-scale-20261215/README.md)).

## Large-scale simulation (not comparable workloads)

- Full state-vector simulation of 50 qubits on the JUPITER supercomputer, about 2 PB of memory
  ([ScienceDaily](https://sciencedaily.com/releases/2026/05/260510234715.htm)); 45 qubits on 0.5 PB at
  ETH ([arXiv:1704.01127](https://arxiv.org/pdf/1704.01127)); 1,024 H100 GPUs at Osaka
  ([Osaka University](https://resou.osaka-u.ac.jp/en/research/2026/20260312_2)).
- Stabilizer simulators such as Stim handle thousands of qubits and millions of gates in seconds
  ([arXiv:2103.02202](https://arxiv.org/pdf/2103.02202v1)), and GPU stabilizer work goes further
  ([arXiv:2603.14641](https://arxiv.org/pdf/2603.14641)).

Scale Lab's 2^34 workload is a 40-qubit circuit that factors into eight independent components. Its
populated amplitude count is large, but tensor-network or product-state methods handle this circuit
family easily, and so does Scale Lab: that is why it fits on a phone. It is not a dense 40-qubit
simulation, and these results are not in the same category as the dense supercomputer runs above.

## Proving that a run happened

The current receipts are sealed with an unkeyed SHA-256, so they establish state correctness, not
execution provenance. Published options for stronger evidence:

- signing receipts with a hardware-backed key and Android Key Attestation (see
  [arXiv:2604.06693](https://arxiv.org/pdf/2604.06693) and
  [Duarte et al., MobiQuitous 2018](https://syssec.dpss.inesc-id.pt/papers/duarte_mobiquitous18.pdf));
- succinct proofs of correct execution ([arXiv:1802.08032](https://arxiv.org/pdf/1802.08032),
  [arXiv:2606.27092](https://arxiv.org/pdf/2606.27092)), at a large proving cost.

Even attested receipts would show which app key signed a result, not that a timing was honest:
benchmark timings are not authenticated by signing ([arXiv:2610.01756](https://arxiv.org/pdf/2610.01756)).
SharkByte Studio Mobile 0.7.0-alpha adds Key Attestation signing (see [`mobile/README.md`](../mobile/README.md)). The first real attestations, from one phone's TEE, verify with the app's own verifiers and with OpenSSL ([`evidence/mobile-scale-20261215/v0.7.0/`](../evidence/mobile-scale-20261215/v0.7.0/README.md)).
