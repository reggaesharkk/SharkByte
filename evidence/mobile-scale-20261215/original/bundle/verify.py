#!/usr/bin/env python3
"""SharkByte Studio proof-bundle verifier.

Independent of the app: Python 3.8+ standard library only, no network.
Run it from the unzipped bundle folder:

    python3 verify.py            # every check
    python3 verify.py --brute    # also brute-force re-simulate Scale Lab runs up to 2^20 states

What it checks, for every receipt in receipts/:
  1. MANIFEST.sha256 lists the SHA-256 of every file in the bundle (same check as `sha256sum -c`).
  2. Seal: SHA-256(receipt.canonical.json) equals the receipt's record_sha256, and the canonical
     file says exactly what receipt.json says.
  3. Source: SHA-256(source.sb) equals the receipt's source_sha256.
  4. Recompute: the circuit in source.sb is re-simulated here with this file's own simulator
     (written separately from the app's Kotlin engines) and compared with the recorded results.
     Classical SharkVM, hybrid and Lucid ODE receipts are not re-executed here (no second VM);
     for those, only the seal and source hash are checked, and the report says so.

Exit status: 0 when no check FAILs, 1 otherwise.

Scope: this proves the receipts are internally consistent, untampered since sealing, and that the
quantum results follow from the recorded source. It is not proof of who produced them, nor of the
device or the timings. CPU simulation only; no quantum hardware is involved.
"""
import argparse
import cmath
import hashlib
import json
import math
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PRUNE = 1e-30  # |amplitude|^2 at or below this counts as zero (same rule the app documents)
REPO_BASE_SHA256 = "a24d8f389850e4a298f611d45ab4c5e953ead59c153777071916ecea73cd5316"
INV_SQRT2 = 1.0 / math.sqrt(2.0)

GREEN, RED, YELLOW, DIM, BOLD, RESET = "\033[32m", "\033[31m", "\033[33m", "\033[2m", "\033[1m", "\033[0m"
if not sys.stdout.isatty() or os.environ.get("NO_COLOR"):
    GREEN = RED = YELLOW = DIM = BOLD = RESET = ""


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


class Report:
    def __init__(self):
        self.counts = {"PASS": 0, "FAIL": 0, "SKIP": 0, "WARN": 0}

    def line(self, status, name, detail=""):
        self.counts[status] += 1
        color = {"PASS": GREEN, "FAIL": RED, "SKIP": DIM, "WARN": YELLOW}[status]
        print("  %s%-4s%s  %s%s" % (color, status, RESET, name, (DIM + "  " + detail + RESET) if detail else ""))


# ----------------------------------------------------------------------------- circuit parsing
class Circuit:
    def __init__(self, name, qubits, shots, seed, gates):
        self.name, self.qubits, self.shots, self.seed, self.gates = name, qubits, shots, seed, gates


def parse_circuit(source, max_qubits):
    """Parse the SharkByte `quantum name { ... }` subset: qubits, shots, seed, h, x, z, cx, cp,
    rx, ry, rz, measure_all. Gates are tuples: (op, angle_or_None, qubit, ...)."""
    stripped = "\n".join(line.split("//", 1)[0] for line in source.split("\n"))
    body, name = stripped, "circuit"
    s = stripped.strip()
    if s.startswith("quantum"):
        head, _, rest = s.partition("{")
        name = head.replace("quantum", "", 1).strip() or "circuit"
        body = rest.rsplit("}", 1)[0]
    n, shots, seed, measured, gates = None, 1024, 20261109, False, []
    for stmt in body.replace("\n", " ").split(";"):
        parts = stmt.split()
        if not parts:
            continue
        op, args = parts[0].lower(), parts[1:]
        if op == "qubits":
            n = int(args[0])
            if not 1 <= n <= max_qubits:
                raise ValueError("qubit count %d outside [1, %d]" % (n, max_qubits))
        elif op == "shots":
            shots = int(args[0])
        elif op == "seed":
            seed = int(args[0])
        elif op == "measure_all":
            measured = True
        elif op in ("h", "x", "z"):
            gates.append((op, None, int(args[0])))
        elif op == "cx":
            gates.append(("cx", None, int(args[0]), int(args[1])))
        elif op == "cp":
            gates.append(("cp", float(args[0]), int(args[1]), int(args[2])))
        elif op in ("rx", "ry", "rz"):
            gates.append((op, float(args[0]), int(args[1])))
        else:
            raise ValueError("unsupported operation: " + op)
    if n is None or not measured:
        raise ValueError("circuit needs `qubits N;` and `measure_all;`")
    for g in gates:
        for q in g[2:]:
            if not 0 <= q < n:
                raise ValueError("qubit index %d out of range" % q)
    return Circuit(name, n, shots, seed, gates)


# ----------------------------------------------------------------------------- simulators
def one_qubit_matrix(op, angle):
    if op == "h":
        return ((INV_SQRT2, INV_SQRT2), (INV_SQRT2, -INV_SQRT2))
    if op == "x":
        return ((0, 1), (1, 0))
    if op == "z":
        return ((1, 0), (0, -1))
    c, s = math.cos(angle / 2), math.sin(angle / 2)
    if op == "rx":
        return ((c, -1j * s), (-1j * s, c))
    if op == "ry":
        return ((c, -s), (s, c))
    if op == "rz":
        return ((complex(c, -s), 0), (0, complex(c, s)))
    raise ValueError(op)


def dense_simulate(n, gates):
    """Plain statevector simulation: index bit q is qubit q."""
    size = 1 << n
    psi = [0j] * size
    psi[0] = 1 + 0j
    for g in gates:
        op = g[0]
        if op == "cx":
            cm, tm = 1 << g[2], 1 << g[3]
            for i in range(size):
                if i & cm and not i & tm:
                    j = i | tm
                    psi[i], psi[j] = psi[j], psi[i]
        elif op == "cp":
            both = (1 << g[2]) | (1 << g[3])
            ph = cmath.exp(1j * g[1])
            for i in range(size):
                if i & both == both:
                    psi[i] *= ph
        else:
            (a, b), (c, d) = one_qubit_matrix(op, g[1])
            m = 1 << g[2]
            for lo in range(size):
                if lo & m:
                    continue
                hi = lo | m
                x0, x1 = psi[lo], psi[hi]
                psi[lo] = a * x0 + b * x1
                psi[hi] = c * x0 + d * x1
    return psi


def sparse_simulate(n, gates):
    """Dictionary statevector: only non-zero amplitudes are stored (works for wide registers)."""
    psi = {0: 1 + 0j}
    for g in gates:
        op = g[0]
        if op == "cx":
            cm, tm = 1 << g[2], 1 << g[3]
            psi = {(k ^ tm if k & cm else k): v for k, v in psi.items()}
        elif op == "cp":
            both = (1 << g[2]) | (1 << g[3])
            ph = cmath.exp(1j * g[1])
            psi = {k: (v * ph if k & both == both else v) for k, v in psi.items()}
        else:
            (a, b), (c, d) = one_qubit_matrix(op, g[1])
            m = 1 << g[2]
            out = {}
            for k in psi:
                lo = k & ~m
                if lo in out:
                    continue
                hi = lo | m
                x0, x1 = psi.get(lo, 0j), psi.get(hi, 0j)
                y0, y1 = a * x0 + b * x1, c * x0 + d * x1
                out[lo] = y0
                out[hi] = y1
            psi = {k: v for k, v in out.items() if abs(v) ** 2 > PRUNE}
    return psi


def components_of(n, gates):
    """Union-find over qubits: two-qubit gates join their qubits. Returns sorted qubit groups."""
    parent = list(range(n))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for g in gates:
        if g[0] in ("cx", "cp"):
            ra, rb = find(g[2]), find(g[3])
            if ra != rb:
                parent[ra] = rb
    groups = {}
    for q in range(n):
        groups.setdefault(find(q), []).append(q)
    return sorted(groups.values(), key=lambda grp: grp[0])


def bits(index, n):
    return format(index, "0%db" % n)


# ----------------------------------------------------------------------------- receipt checks
def check_seal(rep, receipt, receipt_text, canonical_bytes):
    recorded = receipt.get("record_sha256", "")
    if canonical_bytes is None:
        rep.line("FAIL", "seal", "receipt.canonical.json missing")
        return
    digest = sha256_bytes(canonical_bytes)
    if digest == recorded:
        rep.line("PASS", "seal", "SHA-256(receipt.canonical.json) = record_sha256 = %s..." % recorded[:16])
    else:
        rep.line("FAIL", "seal", "computed %s... but receipt records %s..." % (digest[:16], recorded[:16]))
    body = dict(receipt)
    body.pop("record_sha256", None)
    try:
        same = json.loads(canonical_bytes.decode("utf-8")) == body
    except ValueError:
        same = False
    if same:
        rep.line("PASS", "canonical = receipt", "canonical file and receipt.json say the same thing")
    else:
        rep.line("FAIL", "canonical = receipt", "receipt.json differs from the sealed canonical bytes")


def check_source(rep, receipt, source):
    want = receipt.get("source_sha256")
    if not want:
        rep.line("SKIP", "source hash", "this receipt kind records no source")
        return False
    if source is None:
        rep.line("FAIL", "source hash", "source.sb missing from the bundle")
        return False
    got = sha256_bytes(source.encode("utf-8"))
    if got == want:
        rep.line("PASS", "source hash", "SHA-256(source.sb) = source_sha256")
        return True
    rep.line("FAIL", "source hash", "SHA-256(source.sb) = %s..., receipt says %s..." % (got[:16], want[:16]))
    return False


def check_scale(rep, receipt, source, brute):
    res = receipt.get("result", {})
    want_states = int(res.get("final_active_states", -1))
    circuit = parse_circuit(source, 40)

    # Rebuild the repo base circuit by removing the added `h q;` lines, then hash it.
    added = [int(g[1]) for g in receipt.get("added_gates", [])]
    lines = source.split("\n")
    mi = next(i for i, l in enumerate(lines) if l.strip() == "measure_all;")
    tail = lines[mi - len(added):mi] if added else []
    if [l.strip() for l in tail] == ["h %d;" % q for q in added]:
        base = "\n".join(lines[:mi - len(added)] + lines[mi:])
        base_sha = sha256_bytes(base.encode("utf-8"))
        ok = base_sha == receipt.get("base_source_sha256") == REPO_BASE_SHA256
        rep.line("PASS" if ok else "FAIL", "base circuit",
                 "source = examples/frontier_sparse_40_131072.sb (sha256 %s...) + %d added h gates" % (base_sha[:12], len(added))
                 if ok else "base circuit hash %s... does not match the SharkByte repo file" % base_sha[:12])
    else:
        rep.line("FAIL", "base circuit", "added gates are not where the receipt says")

    t0 = time.time()
    groups = components_of(circuit.qubits, circuit.gates)
    product, total_p, worst_rel = 1, 1.0, 0.0
    sizes = []
    for grp in groups:
        local = {q: i for i, q in enumerate(grp)}
        gl = [g[:2] + tuple(local[q] for q in g[2:]) for g in circuit.gates if g[2] in local]
        psi = dense_simulate(len(grp), gl)
        probs = [abs(a) ** 2 for a in psi if abs(a) ** 2 > PRUNE]
        s = len(probs)
        product *= s
        total_p *= sum(probs)
        worst_rel = max([worst_rel] + [abs(p * s - 1.0) for p in probs])
        sizes.append(s)
    ms = (time.time() - t0) * 1000
    want_comp = sorted(int(c.get("support", 0)) for c in res.get("components", []) if int(c.get("support", 0)) > 1)
    got_comp = sorted(s for s in sizes if s > 1)
    rep.line("PASS" if product == want_states else "FAIL", "recompute: populated amplitudes",
             "%s = %s (receipt: %s) in %s" % (" x ".join(str(s) for s in got_comp), format(product, ","), format(want_states, ","), "%.0f ms" % ms if ms >= 1 else "<1 ms"))
    rep.line("PASS" if got_comp == want_comp else "FAIL", "recompute: components",
             "%d entangled components, supports match the receipt" % len(got_comp) if got_comp == want_comp
             else "receipt %s vs recomputed %s" % (want_comp, got_comp))
    uniform = worst_rel <= 1e-9
    rep.line("PASS" if uniform and abs(total_p - 1) <= 1e-12 else "FAIL", "recompute: uniform distribution",
             "every populated amplitude has probability 1/N (worst relative error %.1e); sum p = 1 %+.1e" % (worst_rel, total_p - 1))
    if abs(float(res.get("probability_sum", 0)) - 1) <= 1e-12 and res.get("status") == "PASS":
        rep.line("PASS", "recorded pass rule", "receipt: sum p within 1e-12 of 1, max uniform error %s" % res.get("max_uniform_probability_error"))
    else:
        rep.line("FAIL", "recorded pass rule", "receipt status %s, sum p %s" % (res.get("status"), res.get("probability_sum")))

    if brute:
        if want_states > (1 << 20):
            rep.line("SKIP", "brute force", "only runs up to 2^20 states (this run has %s)" % format(want_states, ","))
        else:
            t0 = time.time()
            psi = sparse_simulate(circuit.qubits, circuit.gates)
            n = len(psi)
            worst = max(abs(abs(v) ** 2 * n - 1) for v in psi.values())
            total = math.fsum(abs(v) ** 2 for v in psi.values())
            ok = n == want_states and worst <= 1e-9 and abs(total - 1) <= 1e-12
            rep.line("PASS" if ok else "FAIL", "brute force: full 40-qubit register",
                     "%s amplitudes simulated one by one in %.1f s; sum p = 1 %+.1e" % (format(n, ","), time.time() - t0, total - 1))
    elif want_states <= (1 << 20):
        rep.line("SKIP", "brute force", "add --brute to re-simulate all %s amplitudes one by one" % format(want_states, ","))


def check_dense(rep, receipt, source):
    res = receipt.get("result", {})
    circuit = parse_circuit(source, 6)
    psi = dense_simulate(circuit.qubits, circuit.gates)
    probs = {bits(i, circuit.qubits): abs(a) ** 2 for i, a in enumerate(psi)}
    recorded = res.get("probabilities", {})
    keys = set(probs) | set(recorded)
    worst = max(abs(probs.get(k, 0.0) - float(recorded.get(k, 0.0))) for k in keys)
    rep.line("PASS" if worst <= 1e-9 else "FAIL", "recompute: probabilities",
             "%d basis states re-simulated, max |dp| = %.1e" % (len(probs), worst))
    counts = res.get("counts", {})
    total = sum(int(v) for v in counts.values())
    impossible = [k for k, v in counts.items() if int(v) > 0 and probs.get(k, 0.0) <= 1e-12]
    ok = total == int(res.get("shots", -1)) and not impossible
    rep.line("PASS" if ok else "FAIL", "shot counts",
             "%d shots, all on states the circuit can produce" % total if ok
             else "count total %d vs shots %s; impossible outcomes %s" % (total, res.get("shots"), impossible[:4]))


def check_frontier(rep, receipt, source):
    circuit = parse_circuit(source, 40)
    t0 = time.time()
    psi = sparse_simulate(circuit.qubits, circuit.gates)
    ms = (time.time() - t0) * 1000
    n_want = int(receipt.get("final_populated_states", -1))
    rep.line("PASS" if len(psi) == n_want else "WARN", "recompute: populated states",
             "%s re-simulated in %.0f ms (receipt: %s)" % (format(len(psi), ","), ms, format(n_want, ",")))
    total = math.fsum(abs(v) ** 2 for v in psi.values())
    rep.line("PASS" if abs(total - float(receipt.get("normalization", 0))) <= 1e-9 else "FAIL", "recompute: normalization",
             "sum p = %.15f" % total)
    top = receipt.get("top_probabilities", {})
    worst = 0.0
    for k, p in top.items():
        worst = max(worst, abs(abs(psi.get(int(k, 2), 0j)) ** 2 - float(p)))
    rep.line("PASS" if worst <= 1e-9 else "FAIL", "recompute: top states",
             "%d recorded basis states match, max |dp| = %.1e" % (len(top), worst))


def verify_receipt(rep, folder, brute):
    with open(os.path.join(folder, "receipt.json"), "rb") as f:
        text = f.read().decode("utf-8")
    receipt = json.loads(text)
    canon_path = os.path.join(folder, "receipt.canonical.json")
    canonical = open(canon_path, "rb").read() if os.path.exists(canon_path) else None
    src_path = os.path.join(folder, "source.sb")
    source = open(src_path, "rb").read().decode("utf-8") if os.path.exists(src_path) else None
    schema = receipt.get("schema", "?")
    print("\n%s%s%s  %s%s%s" % (BOLD, os.path.basename(folder), RESET, DIM, schema, RESET))
    check_seal(rep, receipt, text, canonical)
    source_ok = check_source(rep, receipt, source)
    try:
        if schema == "sharkbyte.scale.v1" and source_ok:
            check_scale(rep, receipt, source, brute)
        elif schema == "sharkbyte.quantum.v1" and source_ok:
            check_dense(rep, receipt, source)
        elif schema == "sharkbyte.frontier30.v1" and source_ok:
            check_frontier(rep, receipt, source)
        elif schema in ("sharkbyte.run.v1", "sharkbyte.hybrid.v1"):
            rep.line("SKIP", "recompute", "no second SharkVM here; seal and source hash only")
        elif schema.startswith("sharkbyte.lucid"):
            rep.line("SKIP", "recompute", "ODE not re-integrated here; seal only")
        elif source_ok:
            rep.line("SKIP", "recompute", "unknown receipt kind")
    except Exception as e:  # report, never crash on one receipt
        rep.line("FAIL", "recompute", "%s: %s" % (type(e).__name__, e))


def check_manifest(rep):
    path = os.path.join(HERE, "MANIFEST.sha256")
    if not os.path.exists(path):
        rep.line("FAIL", "MANIFEST.sha256", "missing")
        return
    bad, n = [], 0
    for line in open(path, encoding="utf-8"):
        line = line.rstrip("\n")
        if not line:
            continue
        digest, name = line.split("  ", 1)
        n += 1
        full = os.path.join(HERE, *name.split("/"))
        if not os.path.exists(full) or sha256_file(full) != digest:
            bad.append(name)
    if bad:
        rep.line("FAIL", "MANIFEST.sha256", "changed or missing: " + ", ".join(bad[:5]))
    else:
        rep.line("PASS", "MANIFEST.sha256", "all %d files match their recorded SHA-256" % n)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--brute", action="store_true", help="brute-force re-simulate Scale Lab runs up to 2^20 states")
    args = ap.parse_args()
    rep = Report()
    print("%sSharkByte proof bundle verifier%s  %s(independent Python %s, stdlib only)%s" % (BOLD, RESET, DIM, sys.version.split()[0], RESET))
    print("\nbundle")
    check_manifest(rep)
    root = os.path.join(HERE, "receipts")
    for name in sorted(os.listdir(root)) if os.path.isdir(root) else []:
        if os.path.exists(os.path.join(root, name, "receipt.json")):
            verify_receipt(rep, os.path.join(root, name), args.brute)
    c = rep.counts
    verdict = (GREEN + "ALL CHECKS PASSED" + RESET) if c["FAIL"] == 0 else (RED + "%d CHECK(S) FAILED" % c["FAIL"] + RESET)
    print("\n%s%s  %d pass, %d fail, %d warn, %d skipped" % (BOLD, verdict, c["PASS"], c["FAIL"], c["WARN"], c["SKIP"]))
    sys.exit(1 if c["FAIL"] else 0)


if __name__ == "__main__":
    main()
