"""Deterministic corpus of connected circuits for the v0.8.0 MPS engine (Project FRONTIER).

Every circuit is written in the frontier grammar (see mobile/android/.../frontier/FrontierCircuit.kt):
    quantum NAME { qubits N; GATES...; amplitude BITS; expect P_i ...; }
Bit strings put qubit 0 first. Run `python3 -m validation.frontier_mps.corpus` to (re)write corpus/.

Families (GHZ and cluster are analytic controls, not evidence of general simulation ability):
  ghz_chain, ghz_star  -- (|0..0> + |1..1>)/sqrt2, nearest-neighbour and long-range (routing) preparations
  cluster              -- linear cluster state H^n then CZ chain
  brick                -- connected non-Clifford brickwork: ry/rz layers + CZ/CX brick pattern (+ T gates)
  growth               -- the brickwork at fixed width and increasing depth (bond dimension grows)
  adversarial          -- random long-range entangling layers expected to exceed resource budgets
"""
from __future__ import annotations

import hashlib
import json
import math
import random
from decimal import Decimal
from pathlib import Path

MASTER_SEED = 2026121500
OUT = Path(__file__).resolve().parent / "corpus"


def tok(x: float) -> str:
    """Decimal token that round-trips to the same double in Kotlin and Python."""
    return format(Decimal(repr(float(x))), "f")


def bits(rng: random.Random, n: int) -> str:
    return "".join(rng.choice("01") for _ in range(n))


def render(name: str, n: int, header: dict, gates: list[str], amps: list[str], expects: list[str]) -> str:
    lines = [f"// {json.dumps(header, sort_keys=True)}", f"quantum {name} {{", f"  qubits {n};"]
    lines += [f"  {g};" for g in gates]
    seen = set()
    for a in amps:
        if a not in seen:
            seen.add(a)
            lines.append(f"  amplitude {a};")
    lines += [f"  expect {e};" for e in expects]
    lines.append("}")
    return "\n".join(lines) + "\n"


def ghz(n: int, star: bool, seed: int) -> str:
    rng = random.Random(seed)
    gates = ["h 0"] + ([f"cx 0 {k}" for k in range(1, n)] if star else [f"cx {k} {k + 1}" for k in range(n - 1)])
    amps = ["0" * n, "1" * n, "0" * (n - 1) + "1", bits(rng, n)]
    expects = [f"Z0 Z{n - 1}", "Z0", " ".join(f"X{k}" for k in range(n))]
    if n >= 3:
        expects.append(f"Y0 Y1 {' '.join(f'X{k}' for k in range(2, n))}")   # = -1 for GHZ
    fam = "ghz_star" if star else "ghz_chain"
    return render(f"{fam}_{n}", n, {"family": fam, "n": n, "seed": seed}, gates, amps, expects)


def cluster(n: int, seed: int) -> str:
    rng = random.Random(seed)
    gates = [f"h {k}" for k in range(n)] + [f"cz {k} {k + 1}" for k in range(n - 1)]
    amps = ["0" * n, "1" * n] + [bits(rng, n) for _ in range(4)]
    mid = n // 2
    expects = [f"X0 Z1", f"Z{n - 2} X{n - 1}", "Z0", f"X{mid}"]
    if n >= 3:
        expects.insert(1, f"Z{mid - 1} X{mid} Z{mid + 1}")
    return render(f"cluster_{n}", n, {"family": "cluster", "n": n, "seed": seed}, gates, amps, expects)


def brick(n: int, depth: int, scale: float, seed: int, family: str = "brick", t_gates: bool = True) -> str:
    rng = random.Random(seed)
    gates: list[str] = []
    for layer in range(depth):
        for q in range(n):
            gates.append(f"ry {tok(rng.uniform(-math.pi, math.pi) * scale)} {q}")
            gates.append(f"rz {tok(rng.uniform(-math.pi, math.pi) * scale)} {q}")
        if t_gates:
            for q in range(layer % 2, n, 3):
                gates.append(f"t {q}")
        op = "cz" if layer % 2 == 0 else "cx"
        for q in range(layer % 2, n - 1, 2):
            gates.append(f"{op} {q} {q + 1}")
    amps = ["0" * n] + [bits(rng, n) for _ in range(5)]
    mid = n // 2
    expects = ["Z0", f"Z{mid}", f"Z{mid} Z{mid + 1}" if n > 1 else "Z0", f"X{mid}", f"Y{n - 1}"]
    name = f"{family}_{n}_d{depth}_s{str(scale).replace('.', 'p')}_{seed % 100000}"
    hdr = {"family": family, "n": n, "depth_layers": depth, "angle_scale": scale, "seed": seed, "t_gates": t_gates}
    return render(name, n, hdr, gates, amps, expects)


def adversarial(n: int, layers: int, seed: int) -> str:
    rng = random.Random(seed)
    gates: list[str] = []
    for _ in range(layers):
        for q in range(n):
            gates.append(f"ry {tok(rng.uniform(-math.pi, math.pi))} {q}")
        order = list(range(n))
        rng.shuffle(order)
        for i in range(0, n - 1, 2):
            a, b = order[i], order[i + 1]
            gates.append(f"rzz {tok(rng.uniform(-math.pi, math.pi))} {a} {b}" if rng.random() < 0.5 else f"cx {a} {b}")
    amps = ["0" * n] + [bits(rng, n) for _ in range(3)]
    return render(f"adversarial_{n}_l{layers}_{seed % 100000}", n,
                  {"family": "adversarial", "n": n, "layers": layers, "seed": seed}, gates, amps, ["Z0", f"Z{n // 2}"])


def build() -> dict[str, str]:
    rng = random.Random(MASTER_SEED)
    s = lambda: rng.randrange(1 << 31)  # noqa: E731
    out: dict[str, str] = {}

    def add(src: str) -> None:
        name = src.split("quantum ", 1)[1].split(" ", 1)[0]
        assert name not in out, name
        out[name] = src

    for n in (4, 8, 12, 20, 30, 40, 50, 60, 100):
        add(ghz(n, False, s()))
        add(cluster(n, s()))
    for n in (6, 12, 20, 40):
        add(ghz(n, True, s()))
    for n in (3, 5, 6, 8, 10, 12):                    # full state compared against dense references
        for depth in (2, 5):
            for scale in (0.15, 1.0):
                add(brick(n, depth, scale, s()))
    for n in (16, 20, 24):
        for depth in (3, 6):
            add(brick(n, depth, 1.0, s()))
    for n in (30, 40, 50, 60, 100):
        for depth in (1, 2, 4):
            add(brick(n, depth, 1.0, s()))
        add(brick(n, 6, 0.15, s()))
    for depth in range(1, 15):
        add(brick(20, depth, 1.0, s(), family="growth", t_gates=False))
    for n, layers in ((8, 4), (12, 6), (20, 8), (30, 10), (40, 12)):
        add(adversarial(n, layers, s()))
    return out


def corpus_sha256(corpus: dict[str, str]) -> str:
    h = hashlib.sha256()
    for name in sorted(corpus):
        h.update(name.encode() + b"\0" + hashlib.sha256(corpus[name].encode()).digest())
    return h.hexdigest()


def main() -> None:
    corpus = build()
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("*.sb"):
        old.unlink()
    for name, src in corpus.items():
        (OUT / f"{name}.sb").write_text(src, encoding="utf-8", newline="\n")
    manifest = {"master_seed": MASTER_SEED, "count": len(corpus), "corpus_sha256": corpus_sha256(corpus),
                "files": {f"{k}.sb": hashlib.sha256(v.encode()).hexdigest() for k, v in sorted(corpus.items())}}
    (OUT / "MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(len(corpus), "circuits", manifest["corpus_sha256"])


if __name__ == "__main__":
    main()
