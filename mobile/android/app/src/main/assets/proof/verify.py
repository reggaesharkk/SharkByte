#!/usr/bin/env python3
# SharkByte Studio proof-bundle verifier (hardened, bundle format v1, receipt schemas scale v1/v2).
#
# Independent of the app: Python 3.8+ standard library only, no network. Works under python, -O and -OO
# (no assert statements, no reliance on docstrings). Run it from the unzipped bundle folder:
#
#     python3 verify.py                 # every check
#     python3 verify.py --brute         # also brute-force re-simulate runs whose independently
#                                       # computed support is at most --brute-max (default 2^20)
#     python3 verify.py --json          # machine-readable summary on stdout
#     python3 verify.py --bundle DIR    # verify a bundle somewhere else
#
# It reports four separate verdicts, because they establish different things:
#
#   1. Receipt integrity   MANIFEST.sha256, bundle.json and each seal (SHA-256 of the canonical bytes).
#                          Detects edits made WITHOUT resealing. The seal is unkeyed: anyone can edit a
#                          receipt and reseal it, so integrity alone proves nothing about a run.
#   2. State correctness   The circuit is rebuilt from source.sb and re-simulated here; every recorded
#                          mathematical claim (source identity, counts, components, supports, factored
#                          state digest, uniformity, work partition, enumeration fingerprint) must match.
#                          The device's probability sum and maximum error are its own floating-point
#                          measurements: they are checked against the thresholds and labelled
#                          self-reported, and this verifier reports its own exact values beside them.
#                          The fingerprint detects any single amplitude error but not cancelling ones, and
#                          its value is computable without enumerating: it is consistency, not execution.
#   3. Performance claims  Timings and throughput are self-reported by the device. They are only checked
#                          for internal consistency. This verifier did not observe the run.
#   4. Provenance          Who signed, at most. A receipt with attestation.json (app 0.7.0+) is checked as an
#                          Android Key Attestation: chain to a pinned Google root, challenge = record_sha256,
#                          secure-hardware key generated on the device, signature over the canonical bytes,
#                          app package and signing certificate, verified-boot state. That identifies the
#                          signing app build and device class; it does not authenticate the computation or
#                          its timings. Receipts without one: NOT ESTABLISHED, since every check above can
#                          be satisfied by a receipt computed without running the app.
#
# Exit status: 0 when nothing FAILED, 1 when any check failed, 2 for usage errors.

import argparse
import base64
import cmath
import datetime
import decimal
from fractions import Fraction
import hashlib
import hmac
import json
import math
import os
import re
import sys
import time

VERIFIER_VERSION = "2.3"
DESCRIPTION = "Independently verify a SharkByte Studio proof bundle."

PRUNE = 1e-30                      # |amplitude|^2 at or below this is zero (the app's documented rule)
REPO_BASE_SHA256 = "a24d8f389850e4a298f611d45ab4c5e953ead59c153777071916ecea73cd5316"
SCALE_ADDED_SEQUENCE = [14, 16, 18, 20, 22, 2, 6, 1, 3, 5, 7, 9, 11, 13, 15, 17, 19]
SCALE_MIN_BITS, SCALE_REPO_MAX_BITS, SCALE_MAX_BITS = 17, 24, 34
CROSS_CHECK_METHOD = "brute_force_sparse_evolution_full_register"
FINGERPRINT_TOLERANCE = 1e-9          # ScaleEngine.FINGERPRINT_TOLERANCE, required exactly
INNER_TABLE_MAX = 1 << 16             # ScaleEngine.INNER_TABLE_MAX
CHUNKS_PER_THREAD = 32                # ScaleEngine: chunks = min(threads * 32, outer_count)
CROSS_CHECK_SKIP_NOTE = "Skipped: brute-force sparse cross-check runs up to 2^20 states on a phone."

# Resource admission. Every limit is applied to properties this verifier computes itself, never to a
# number taken from a receipt.
MAX_FILE_BYTES = 8 << 20
MAX_SOURCE_BYTES = 65536
MAX_GATES = 1024
MAX_QUBITS = 40
MAX_COMPONENT_QUBITS = 16          # dense per-component simulation here: 2^16 amplitudes at most
DEFAULT_BRUTE_MAX = 1 << 20
HARD_BRUTE_MAX = 1 << 22
SPARSE_CAP = 1 << 20               # bounded sparse re-simulation for frontier receipts

HEX64 = re.compile(r"^[0-9a-f]{64}$")
TIMESTAMP = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")


def valid_timestamp(text):
    """YYYY-MM-DDTHH:MM:SSZ naming a real calendar instant (no Feb 30, hour 24 or leap second)."""
    if not isinstance(text, str) or not TIMESTAMP.match(text):
        return False
    try:
        datetime.datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return False
    return True
INV_SQRT2 = 1.0 / math.sqrt(2.0)
PHI = (math.sqrt(5.0) - 1.0) / 2.0

COLORS = {"PASS": "\033[32m", "FAIL": "\033[31m", "WARN": "\033[33m", "SKIP": "\033[2m", "INFO": "\033[36m"}
BOLD, DIM, RESET = "\033[1m", "\033[2m", "\033[0m"


class Invalid(Exception):
    """A receipt or bundle that is malformed in a way that stops further checking."""


# ============================================================================ strict JSON
def _no_duplicates(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise Invalid("duplicate key %r" % k)
        out[k] = v
    return out


def _reject_constant(name):
    raise Invalid("non-finite number %s" % name)


def _finite_float(text):
    x = float(text)
    if math.isnan(x) or math.isinf(x):
        raise Invalid("non-finite number %s" % text)
    return x


def strict_loads(data, what):
    """Parse JSON rejecting duplicate keys, NaN/Infinity, overflowing numbers and bad UTF-8."""
    if isinstance(data, bytes):
        if len(data) > MAX_FILE_BYTES:
            raise Invalid("%s is larger than %d bytes" % (what, MAX_FILE_BYTES))
        try:
            data = data.decode("utf-8")
        except UnicodeDecodeError:
            raise Invalid("%s is not valid UTF-8" % what)
    try:
        return json.loads(data, object_pairs_hook=_no_duplicates, parse_constant=_reject_constant,
                          parse_float=_finite_float)
    except Invalid as e:
        raise Invalid("%s: %s" % (what, e))
    except (ValueError, RecursionError) as e:
        raise Invalid("%s is not valid JSON (%s)" % (what, e))


# ============================================================================ Java/Android formatting
def java_double(x):
    """Format a float exactly like java.lang.Double.toString (shortest round-trip digits)."""
    if x == 0.0:
        return "-0.0" if math.copysign(1.0, x) < 0 else "0.0"
    sign = "-" if x < 0 else ""
    d = decimal.Decimal(repr(abs(x)))
    digits = "".join(str(t) for t in d.as_tuple().digits).rstrip("0") or "0"
    e = d.adjusted()
    if 1e-3 <= abs(x) < 1e7:
        if e >= 0:
            return "%s%s.%s" % (sign, digits[:e + 1].ljust(e + 1, "0"), digits[e + 1:] or "0")
        return "%s0.%s" % (sign, "0" * (-e - 1) + digits)
    return "%s%s.%sE%d" % (sign, digits[0], digits[1:] or "0", e)


def java_quote(s):
    out = ['"']
    for ch in s:
        o = ord(ch)
        if ch in '"\\/':
            out.append("\\" + ch)
        elif ch in "\t\b\n\r\f":
            out.append({"\t": "\\t", "\b": "\\b", "\n": "\\n", "\r": "\\r", "\f": "\\f"}[ch])
        elif o <= 0x1F or o in (0x2028, 0x2029):
            out.append("\\u%04x" % o)
        else:
            out.append(ch)
    out.append('"')
    return "".join(out)


def canonical(v):
    if v is None:
        return "null"
    if v is True:
        return "true"
    if v is False:
        return "false"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        return java_double(v)
    if isinstance(v, str):
        return java_quote(v)
    if isinstance(v, list):
        return "[" + ",".join(canonical(x) for x in v) + "]"
    if isinstance(v, dict):
        return "{" + ",".join(java_quote(k) + ":" + canonical(v[k]) for k in sorted(v)) + "}"
    raise Invalid("unsupported JSON value %r" % type(v).__name__)


# ============================================================================ report
class Report:
    CATEGORIES = ("integrity", "state", "numerical", "performance", "provenance")

    def __init__(self, color):
        self.color = color
        self.checks = []
        self.attestation_serials = []
        self.attested = {}          # receipt id -> "google" | "weak" | "fail" | None

    def add(self, category, status, name, detail="", receipt=None):
        self.checks.append({"category": category, "status": status, "name": name, "detail": detail,
                            "receipt": receipt})
        if not self.quiet:
            c, r = (COLORS[status], RESET) if self.color else ("", "")
            d = ((DIM if self.color else "") + "  " + detail + (RESET if self.color else "")) if detail else ""
            print("  %s%-4s%s  %-11s %s%s" % (c, status, r, category, name, d))

    quiet = False

    def failed(self, category=None):
        return [c for c in self.checks if c["status"] == "FAIL" and (category is None or c["category"] == category)]


# ============================================================================ circuits
def parse_circuit(source, max_qubits):
    """Parse the SharkByte `quantum name { ... }` subset with the app's limits.
    Gates are tuples: ("h"|"x"|"z", None, q) / ("cx", None, c, t) / ("cp", angle, c, t) / ("rx"|"ry"|"rz", angle, q)."""
    if len(source.encode("utf-8")) > MAX_SOURCE_BYTES:
        raise Invalid("source exceeds %d bytes" % MAX_SOURCE_BYTES)
    stripped = "\n".join(line.split("//", 1)[0] for line in source.split("\n"))
    m = re.match(r"^\s*quantum\s+([A-Za-z_]\w*)\s*\{([\s\S]*)\}\s*$", stripped)
    body = m.group(2) if m else stripped
    n, measured, gates, shots, seed = None, False, [], 1024, 20261109
    for stmt in body.split(";"):
        parts = stmt.split()
        if not parts:
            continue
        op, args = parts[0].lower(), parts[1:]

        def idx(s):
            if not re.match(r"^\d+$", s):
                raise Invalid("invalid qubit index %r" % s)
            q = int(s)
            if n is None or not 0 <= q < n:
                raise Invalid("qubit index %s out of range" % s)
            return q

        def angle(s):
            if not re.match(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)$", s):
                raise Invalid("invalid angle %r" % s)
            a = float(s)
            if abs(a) > 4 * math.pi:
                raise Invalid("angle outside [-4pi, 4pi]")
            return a

        if measured and op != "measure_all":
            raise Invalid("statement after measure_all")
        if op == "qubits":
            if n is not None or len(args) != 1 or not re.match(r"^\d+$", args[0]):
                raise Invalid("bad qubits declaration")
            n = int(args[0])
            if not 1 <= n <= max_qubits:
                raise Invalid("qubit count %d outside [1, %d]" % (n, max_qubits))
        elif op == "shots":
            shots = int(args[0])
        elif op == "seed":
            seed = int(args[0])
        elif op == "measure_all":
            if n is None or args or measured:
                raise Invalid("invalid measure_all")
            measured = True
        elif op in ("h", "x", "z") and len(args) == 1:
            gates.append((op, None, idx(args[0])))
        elif op == "cx" and len(args) == 2:
            c, t = idx(args[0]), idx(args[1])
            if c == t:
                raise Invalid("cx control equals target")
            gates.append(("cx", None, c, t))
        elif op == "cp" and len(args) == 3:
            a, c, t = angle(args[0]), idx(args[1]), idx(args[2])
            if c == t:
                raise Invalid("cp control equals target")
            gates.append(("cp", a, c, t))
        elif op in ("rx", "ry", "rz") and len(args) == 2:
            gates.append((op, angle(args[0]), idx(args[1])))
        else:
            raise Invalid("unsupported statement %r" % stmt.strip()[:40])
        if len(gates) > MAX_GATES:
            raise Invalid("more than %d gates" % MAX_GATES)
    if n is None or not measured:
        raise Invalid("circuit needs `qubits N;` and `measure_all;`")
    return {"name": m.group(1) if m else "circuit", "n": n, "gates": gates, "shots": shots, "seed": seed}


def components_of(n, gates):
    parent = list(range(n))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for g in gates:
        if g[0] in ("cx", "cp"):
            parent[find(g[2])] = find(g[3])
    groups = {}
    for q in range(n):
        groups.setdefault(find(q), []).append(q)
    return sorted((sorted(g) for g in groups.values()), key=lambda g: g[0])


def evolve_component_exact(qs, gates):
    """Dense evolution of one component, operation for operation as the app's ScaleEngine does it, so the
    resulting IEEE-754 values (and the factored-state digest) can be compared bit for bit."""
    loc = dict((q, i) for i, q in enumerate(qs))
    n = 1 << len(qs)
    v = [0.0] * (2 * n)
    v[0] = 1.0
    s2 = 1.0 / math.sqrt(2.0)

    def pair(m, ar, ai, br, bi, cr, ci, dr, di):
        for i in range(n):
            if i & m == 0:
                j = i | m
                xr, xi, yr, yi = v[2 * i], v[2 * i + 1], v[2 * j], v[2 * j + 1]
                v[2 * i] = ar * xr - ai * xi + br * yr - bi * yi
                v[2 * i + 1] = ar * xi + ai * xr + br * yi + bi * yr
                v[2 * j] = cr * xr - ci * xi + dr * yr - di * yi
                v[2 * j + 1] = cr * xi + ci * xr + dr * yi + di * yr

    for g in gates:
        op = g[0]
        if op in ("cx", "cp"):
            if g[2] not in loc:
                continue
            if op == "cx":
                c, t = 1 << loc[g[2]], 1 << loc[g[3]]
                for i in range(n):
                    if i & c and not i & t:
                        j = i | t
                        v[2 * i], v[2 * i + 1], v[2 * j], v[2 * j + 1] = v[2 * j], v[2 * j + 1], v[2 * i], v[2 * i + 1]
            else:
                both = (1 << loc[g[2]]) | (1 << loc[g[3]])
                pc, ps = math.cos(g[1]), math.sin(g[1])
                for i in range(n):
                    if i & both == both:
                        r, im = v[2 * i], v[2 * i + 1]
                        v[2 * i] = r * pc - im * ps
                        v[2 * i + 1] = r * ps + im * pc
            continue
        if g[2] not in loc:
            continue
        m = 1 << loc[g[2]]
        if op == "h":
            pair(m, s2, 0.0, s2, 0.0, s2, 0.0, -s2, 0.0)
        elif op == "x":
            pair(m, 0.0, 0.0, 1.0, 0.0, 1.0, 0.0, 0.0, 0.0)
        elif op == "z":
            for i in range(n):
                if i & m:
                    v[2 * i], v[2 * i + 1] = -v[2 * i], -v[2 * i + 1]
        elif op == "rx":
            c, s = math.cos(g[1] / 2), math.sin(g[1] / 2)
            pair(m, c, 0.0, 0.0, -s, 0.0, -s, c, 0.0)
        elif op == "ry":
            c, s = math.cos(g[1] / 2), math.sin(g[1] / 2)
            pair(m, c, 0.0, -s, 0.0, s, 0.0, c, 0.0)
        elif op == "rz":
            c, sn = math.cos(g[1] / 2), math.sin(g[1] / 2)
            for i in range(n):
                s = sn if i & m else -sn
                r, im = v[2 * i], v[2 * i + 1]
                v[2 * i] = r * c - im * s
                v[2 * i + 1] = r * s + im * c
    support = [i for i in range(n) if v[2 * i] * v[2 * i] + v[2 * i + 1] * v[2 * i + 1] > PRUNE]
    return v, support


def one_qubit_matrix(op, a):
    if op == "h":
        return ((INV_SQRT2, INV_SQRT2), (INV_SQRT2, -INV_SQRT2))
    if op == "x":
        return ((0, 1), (1, 0))
    if op == "z":
        return ((1, 0), (0, -1))
    c, s = math.cos(a / 2), math.sin(a / 2)
    if op == "rx":
        return ((c, -1j * s), (-1j * s, c))
    if op == "ry":
        return ((c, -s), (s, c))
    return ((complex(c, -s), 0), (0, complex(c, s)))


def dense_simulate(n, gates):
    """Plain complex statevector (structurally different from evolve_component_exact)."""
    size = 1 << n
    psi = [0j] * size
    psi[0] = 1 + 0j
    for g in gates:
        if g[0] == "cx":
            cm, tm = 1 << g[2], 1 << g[3]
            for i in range(size):
                if i & cm and not i & tm:
                    psi[i], psi[i | tm] = psi[i | tm], psi[i]
        elif g[0] == "cp":
            both, ph = (1 << g[2]) | (1 << g[3]), cmath.exp(1j * g[1])
            for i in range(size):
                if i & both == both:
                    psi[i] *= ph
        else:
            (a, b), (c, d) = one_qubit_matrix(g[0], g[1])
            m = 1 << g[2]
            for lo in range(size):
                if not lo & m:
                    x0, x1 = psi[lo], psi[lo | m]
                    psi[lo], psi[lo | m] = a * x0 + b * x1, c * x0 + d * x1
    return psi


class CapExceeded(Exception):
    pass


def sparse_simulate(n, gates, cap):
    """Dictionary statevector over the whole register. Stops as soon as more than `cap` amplitudes are
    populated, so resource use is bounded by the verifier, not by any receipt claim."""
    psi = {0: 1 + 0j}
    for g in gates:
        if g[0] == "cx":
            cm, tm = 1 << g[2], 1 << g[3]
            psi = dict(((k ^ tm if k & cm else k), v) for k, v in psi.items())
        elif g[0] == "cp":
            both, ph = (1 << g[2]) | (1 << g[3]), cmath.exp(1j * g[1])
            psi = dict((k, v * ph if k & both == both else v) for k, v in psi.items())
        else:
            (a, b), (c, d) = one_qubit_matrix(g[0], g[1])
            m = 1 << g[2]
            out = {}
            for k in psi:
                lo = k & ~m
                if lo in out:
                    continue
                x0, x1 = psi.get(lo, 0j), psi.get(lo | m, 0j)
                y0, y1 = a * x0 + b * x1, c * x0 + d * x1
                if abs(y0) ** 2 > PRUNE:
                    out[lo] = y0
                if abs(y1) ** 2 > PRUNE:
                    out[lo | m] = y1
                if len(out) > cap:
                    raise CapExceeded()
            psi = out
    return psi


def scale_weight_phase(q):
    """Public enumeration-fingerprint weights: theta_q = 2*pi*frac((q+1)*phi)."""
    x = (q + 1) * PHI
    return 2.0 * math.pi * (x - math.floor(x))


# ============================================================================ field validation
def need(obj, key, kind, where):
    if not isinstance(obj, dict) or key not in obj:
        raise Invalid("missing field %s%s" % (where, key))
    v = obj[key]
    ok = {
        "str": isinstance(v, str),
        "bool": isinstance(v, bool),
        "int": isinstance(v, int) and not isinstance(v, bool),
        "num": isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v),
        "list": isinstance(v, list),
        "dict": isinstance(v, dict),
        "hex": isinstance(v, str) and bool(HEX64.match(v)),
    }[kind]
    if not ok:
        raise Invalid("field %s%s has an invalid value (%s expected)" % (where, key, kind))
    return v


def exact_keys(obj, required, optional, where):
    extra = sorted(set(obj) - set(required) - set(optional))
    missing = sorted(set(required) - set(obj))
    if missing:
        raise Invalid("missing field(s) %s%s" % (where, ", ".join(missing)))
    if extra:
        raise Invalid("unexpected field(s) %s%s" % (where, ", ".join(extra)))


SCALE_TOP = ["schema", "mode", "timestamp_utc", "backend", "real_quantum_hardware_used",
             "dense_statevector_allocated", "source_sha256", "base_source_sha256", "added_gates", "result",
             "record_sha256"]
SCALE_TOP_V2 = SCALE_TOP + ["producer"]
SCALE_RESULT = ["status", "qubits", "gates", "final_active_states", "enumerated_amplitudes", "probability_sum",
                "max_uniform_probability_error", "components", "factored_state_sha256", "threads",
                "enumerate_millis", "total_millis", "states_per_second"]
SCALE_RESULT_V2 = SCALE_RESULT + ["enumeration_check", "partition"]


# ============================================================================ scale receipts
def verify_scale(rep, rid, receipt, source, brute, brute_max):
    v2 = receipt["schema"] == "sharkbyte.scale.v2"
    S = lambda st, name, detail="": rep.add("state", st, name, detail, rid)
    P = lambda st, name, detail="": rep.add("performance", st, name, detail, rid)

    exact_keys(receipt, SCALE_TOP_V2 if v2 else SCALE_TOP, [], "")
    res = need(receipt, "result", "dict", "")
    exact_keys(res, SCALE_RESULT_V2 if v2 else SCALE_RESULT, ["cross_check"], "result.")
    for k, kind in (("mode", "str"), ("timestamp_utc", "str"), ("backend", "str"),
                    ("real_quantum_hardware_used", "bool"), ("dense_statevector_allocated", "bool"),
                    ("source_sha256", "hex"), ("base_source_sha256", "hex"), ("added_gates", "list")):
        need(receipt, k, kind, "")
    for k, kind in (("status", "str"), ("qubits", "int"), ("gates", "int"), ("final_active_states", "int"),
                    ("enumerated_amplitudes", "int"), ("probability_sum", "num"),
                    ("max_uniform_probability_error", "num"), ("components", "list"),
                    ("factored_state_sha256", "hex"), ("threads", "int"), ("enumerate_millis", "num"),
                    ("total_millis", "num"), ("states_per_second", "num")):
        need(res, k, kind, "result.")
    if v2:
        prod = need(receipt, "producer", "dict", "")
        exact_keys(prod, ["app", "version", "engine"], [], "producer.")
        for k in ("app", "version", "engine"):
            if not isinstance(prod[k], str) or not 0 < len(prod[k]) <= 80:
                raise Invalid("producer.%s must be a short string" % k)
    S("PASS", "schema", "%s: every required field present exactly once, typed and finite; no unknown fields"
      % receipt["schema"])

    # --- exact source correspondence -----------------------------------------------------------
    added = receipt["added_gates"]
    for g in added:
        if not (isinstance(g, list) and len(g) == 2 and g[0] == "h" and isinstance(g[1], int)
                and not isinstance(g[1], bool)):
            raise Invalid("added_gates entries must be [\"h\", qubit]")
    added_q = [g[1] for g in added]
    k = len(added_q)
    bits = SCALE_MIN_BITS + k
    if not SCALE_MIN_BITS <= bits <= SCALE_MAX_BITS or added_q != SCALE_ADDED_SEQUENCE[:k]:
        S("FAIL", "workload identity", "added gates %s are not a prefix of the Scale Lab sequence" % added_q)
        return
    lines = source.split("\n")
    try:
        mi = lines.index("    measure_all;")
    except ValueError:
        S("FAIL", "workload identity", "source has no `    measure_all;` line")
        return
    expect_tail = ["    h %d;" % q for q in added_q]
    base = "\n".join(lines[:mi - k] + lines[mi:])
    base_sha = hashlib.sha256(base.encode("utf-8")).hexdigest()
    if lines[mi - k:mi] != expect_tail or base_sha != REPO_BASE_SHA256 or receipt["base_source_sha256"] != REPO_BASE_SHA256:
        S("FAIL", "workload identity", "source is not examples/frontier_sparse_40_131072.sb plus exactly the listed h lines")
        return
    want_mode = "support_scaling" if bits <= SCALE_REPO_MAX_BITS else "support_scaling_mobile_extension"
    if receipt["mode"] != want_mode:
        S("FAIL", "workload identity", "mode %r, but 2^%d is %r" % (receipt["mode"], bits, want_mode))
        return
    S("PASS", "workload identity", "source = repository base (sha256 %s...) + %d h gates; 2^%d is %s"
      % (base_sha[:12], k, bits, "the repository family" if bits <= SCALE_REPO_MAX_BITS else "a mobile-only extension"))
    if receipt["backend"] != "factored_exact_streaming_cpu" or receipt["real_quantum_hardware_used"] is not False \
            or receipt["dense_statevector_allocated"] is not False:
        S("FAIL", "backend claims", "backend must be factored_exact_streaming_cpu, with no quantum hardware and no dense vector")
        return
    S("PASS", "backend claims", "CPU factored streaming; no quantum hardware; no dense 2^40 vector")

    circuit = parse_circuit(source, MAX_QUBITS)
    n, gates = circuit["n"], circuit["gates"]
    if (res["qubits"], res["gates"]) != (n, len(gates)):
        S("FAIL", "register and gate count", "receipt %d qubits / %d gates; source has %d / %d"
          % (res["qubits"], res["gates"], n, len(gates)))
        return
    S("PASS", "register and gate count", "%d qubits, %d gates, recounted from source.sb" % (n, len(gates)))

    # --- independent recomputation -----------------------------------------------------------
    t0 = time.time()
    groups = components_of(n, gates)
    if max(len(g) for g in groups) > MAX_COMPONENT_QUBITS:
        S("FAIL", "components", "a component has more than %d qubits; refusing to simulate" % MAX_COMPONENT_QUBITS)
        return
    comps = []
    for qs in groups:
        gl = [g for g in gates if any(q in qs for q in g[2:])]
        v, sup = evolve_component_exact(qs, gl)
        # Second, structurally different simulation of the same component.
        loc = dict((q, i) for i, q in enumerate(qs))
        psi = dense_simulate(len(qs), [g[:2] + tuple(loc[q] for q in g[2:]) for g in gl])
        worst = max(abs(complex(v[2 * i], v[2 * i + 1]) - psi[i]) for i in range(len(psi)))
        if worst > 1e-12:
            S("FAIL", "component simulation", "two independent simulators disagree by %.1e" % worst)
            return
        comps.append({"qubits": qs, "v": v, "support": sup})
    N = 1
    for c in comps:
        N *= len(c["support"])
    want_components = sorted(({"qubits": c["qubits"], "support": len(c["support"])} for c in comps),
                             key=lambda c: (-c["support"], c["qubits"][0]))
    got_components = res["components"]
    for c in got_components:
        if not isinstance(c, dict):
            raise Invalid("components entries must be objects")
        exact_keys(c, ["qubits", "support"], [], "result.components[].")
        need(c, "support", "int", "result.components[].")
        if not all(isinstance(q, int) and not isinstance(q, bool) for q in need(c, "qubits", "list", "result.components[].")):
            raise Invalid("component qubits must be integers")
    if got_components != want_components:
        S("FAIL", "components", "recorded qubit membership or supports differ from the circuit's components")
        return
    S("PASS", "components", "%d components; exact qubit membership and supports recomputed (%s)"
      % (len(comps), " x ".join(str(c["support"]) for c in want_components)))
    if N != 1 << bits or res["final_active_states"] != N or res["enumerated_amplitudes"] != N:
        S("FAIL", "populated amplitudes", "recomputed N = %s; receipt final_active_states %s, enumerated_amplitudes %s"
          % (format(N, ","), format(res["final_active_states"], ","), format(res["enumerated_amplitudes"], ",")))
        return
    S("PASS", "populated amplitudes", "N = %s = 2^%d; final_active_states and enumerated_amplitudes both equal N"
      % (format(N, ","), bits))

    digest_text = "".join("q=%s;%s\n" % (",".join(map(str, c["qubits"])), "".join(
        "%d:%s,%s;" % (l, java_double(c["v"][2 * l]), java_double(c["v"][2 * l + 1])) for l in c["support"]))
        for c in comps)
    digest = hashlib.sha256(digest_text.encode("utf-8")).hexdigest()
    if digest != res["factored_state_sha256"]:
        S("FAIL", "factored state digest", "recomputed %s..., receipt %s..." % (digest[:16], res["factored_state_sha256"][:16]))
        return
    S("PASS", "factored state digest", "SHA-256 of every component amplitude, recomputed bit for bit (%s...)" % digest[:16])

    worst_rel, total_p = 0.0, 1.0
    for c in comps:
        s = len(c["support"])
        ps = [c["v"][2 * l] ** 2 + c["v"][2 * l + 1] ** 2 for l in c["support"]]
        total_p *= math.fsum(ps)
        worst_rel = max([worst_rel] + [abs(p * s - 1.0) for p in ps])
    if worst_rel > 1e-9 or abs(total_p - 1.0) > 1e-12:
        S("FAIL", "uniform distribution", "worst relative error %.1e, sum p - 1 = %.1e" % (worst_rel, total_p - 1))
        return
    S("PASS", "uniform distribution", "every populated amplitude has probability 1/N (worst relative error %.1e)" % worst_rel)

    # Independent, exact: every amplitude is a product of component amplitudes, so the true probabilities of
    # the recomputed binary64 state are dyadic rationals; their sum and the largest |p - 1/N| follow from the
    # per-component extremes (all probabilities are positive).
    exact_sum, hi, lo = Fraction(1), Fraction(1), Fraction(1)
    for c in comps:
        ps = [Fraction(c["v"][2 * l]) ** 2 + Fraction(c["v"][2 * l + 1]) ** 2 for l in c["support"]]
        exact_sum *= sum(ps)
        hi *= max(ps)
        lo *= min(ps)
    exact_err = max(abs(hi - Fraction(1, N)), abs(lo - Fraction(1, N)))
    S("PASS" if abs(exact_sum - 1) <= Fraction(1, 10 ** 12) and exact_err <= Fraction(1, N) / 10 ** 12 else "FAIL",
      "independent probability measurement",
      "exact rational arithmetic over the recomputed amplitudes: |sum p - 1| = %.2e, max |p - 1/N| = %.2e "
      "(computed here, not taken from the receipt)" % (float(abs(exact_sum - 1)), float(exact_err)))
    psum, perr = float(res["probability_sum"]), float(res["max_uniform_probability_error"])
    rule = abs(psum - 1.0) <= 1e-12 and 0.0 <= perr <= 1e-12 / N
    if res["status"] != "PASS" or not rule:
        S("FAIL", "recorded pass rule", "status %r; |sum p - 1| = %.1e (limit 1e-12); max uniform error %.3e (limit %.3e)"
          % (res["status"], abs(psum - 1), perr, 1e-12 / N))
        return
    S("PASS", "recorded pass rule", "status PASS; the device's own measurements |sum p - 1| = %.1e and max uniform "
      "error %.2e comply with the thresholds. These two numbers are self-reported floating-point measurements: "
      "compliance is checked, the values themselves are not reproducible here" % (abs(psum - 1), perr))

    cc = res.get("cross_check")
    if cc is not None:
        if not isinstance(cc, dict):
            raise Invalid("result.cross_check must be an object")
        exact_keys(cc, ["method", "note"], ["states", "max_amplitude_delta", "millis"], "result.cross_check.")
        if need(cc, "method", "str", "result.cross_check.") != CROSS_CHECK_METHOD:
            raise Invalid("result.cross_check.method must be %r" % CROSS_CHECK_METHOD)
        if "millis" in cc and not (need(cc, "millis", "num", "result.cross_check.") >= 0):
            raise Invalid("result.cross_check.millis must be >= 0")
        note = need(cc, "note", "str", "result.cross_check.")
        if bits > 20:
            ok = note == CROSS_CHECK_SKIP_NOTE and set(cc) == {"method", "note"}
            S("PASS" if ok else "FAIL", "device cross-check claim",
              "device reports the brute-force cross-check as skipped above 2^20 (nothing claimed)" if ok
              else "a brute-force cross-check above 2^20 is claimed; the app cannot run one")
        elif note == "PASS":
            st, dl = need(cc, "states", "int", "result.cross_check."), need(cc, "max_amplitude_delta", "num", "result.cross_check.")
            ok = st == N and 0 <= dl <= 1e-12
            S("PASS" if ok else "FAIL", "device cross-check claim",
              "device reports %s amplitudes re-simulated, max |delta| %.1e (self-reported)" % (format(st, ","), dl))
        else:
            S("INFO", "device cross-check claim", "device note: %s" % note)

    if v2:
        verify_enumeration_check(rep, rid, res, comps, N, res["threads"])

    t_ms = (time.time() - t0) * 1000
    S("INFO", "recompute time", "independent recomputation took %.0f ms here" % t_ms)

    if brute:
        if N > brute_max:
            S("SKIP", "brute force", "independently computed N = %s exceeds --brute-max %s; not started"
              % (format(N, ","), format(brute_max, ",")))
        else:
            brute_force(rep, rid, n, gates, comps, N, brute_max)
    elif N <= DEFAULT_BRUTE_MAX:
        S("SKIP", "brute force", "add --brute to re-simulate all %s amplitudes of the 40-qubit register one by one" % format(N, ","))

    # --- performance: self-reported --------------------------------------------------------------
    thr, em, tm, sps = res["threads"], float(res["enumerate_millis"]), float(res["total_millis"]), float(res["states_per_second"])
    problems = []
    if not 1 <= thr <= 256:
        problems.append("threads %d outside 1..256" % thr)
    if not em > 0:
        problems.append("enumerate_millis must be > 0")
    if not tm >= em:
        problems.append("total_millis %.3f < enumerate_millis %.3f" % (tm, em))
    if em > 0 and abs(sps - N / (em / 1000.0)) > 1e-9 * max(1.0, sps):
        problems.append("states_per_second %.6g != N / enumerate time = %.6g" % (sps, N / (em / 1000.0)))
    if not valid_timestamp(receipt["timestamp_utc"]):
        problems.append("timestamp_utc is not YYYY-MM-DDTHH:MM:SSZ")
    if problems:
        P("FAIL", "timing consistency", "; ".join(problems))
    else:
        P("PASS", "timing consistency", "%s amplitudes in %.3f s on %d threads = %.4g amplitudes/s (arithmetic consistent)"
          % (format(N, ","), em / 1000.0, thr, sps))
        P("INFO", "observed performance", "self-reported by the device; not measured or authenticated by this verifier")


def engine_partition(comps, N, threads):
    """The exact work partition ScaleEngine.run uses for these components and thread count.

    Components are kept in first-qubit order, then stably sorted by support (ascending). The inner table is
    the largest component, plus the second largest while their product is at most INNER_TABLE_MAX; the other
    components are decoded from the outer index in that order, least significant first. Chunk c covers
    outer indices [outer*c//chunks, outer*(c+1)//chunks)."""
    ordered = sorted(comps, key=lambda c: len(c["support"]))          # stable, like Kotlin sortedBy
    inner = ordered[-1:]
    if len(ordered) >= 2 and len(ordered[-1]["support"]) * len(ordered[-2]["support"]) <= INNER_TABLE_MAX:
        inner = ordered[-2:]
    inner_size = 1
    for c in inner:
        inner_size *= len(c["support"])
    outer_count = N // inner_size
    chunks = max(1, min(threads * CHUNKS_PER_THREAD, outer_count))
    return {"chunks": chunks, "inner_size": inner_size, "outer_count": outer_count}


def verify_enumeration_check(rep, rid, res, comps, N, threads):
    S = lambda st, name, detail="": rep.add("state", st, name, detail, rid)
    ec = need(res, "enumeration_check", "dict", "result.")
    exact_keys(ec, ["method", "count", "sum_re", "sum_im", "analytic_re", "analytic_im", "tolerance", "status"], [],
               "result.enumeration_check.")
    if ec["method"] != "phase_weighted_sum_v1":
        raise Invalid("unknown enumeration_check method")
    for key in ("sum_re", "sum_im", "analytic_re", "analytic_im", "tolerance"):
        need(ec, key, "num", "result.enumeration_check.")
    need(ec, "count", "int", "result.enumeration_check.")
    need(ec, "status", "str", "result.enumeration_check.")
    pt = need(res, "partition", "dict", "result.")
    exact_keys(pt, ["chunks", "inner_size", "outer_count"], [], "result.partition.")
    for key in ("chunks", "inner_size", "outer_count"):
        need(pt, key, "int", "result.partition.")
    if ec["tolerance"] != FINGERPRINT_TOLERANCE:
        S("FAIL", "enumeration fingerprint", "recorded tolerance %r; the engine's tolerance is exactly %r"
          % (ec["tolerance"], FINGERPRINT_TOLERANCE))
        return
    want = engine_partition(comps, N, threads)
    if ec["count"] != N or dict(pt) != want:
        S("FAIL", "enumeration coverage", "count %s and partition %s; ScaleEngine's rule for these components on %d "
          "threads gives count %s and partition %s" % (ec["count"], dict(pt), threads, N, want))
        return
    S("PASS", "enumeration coverage", "partition %d chunks x %s outer indices x %d inner amplitudes is exactly "
      "ScaleEngine's rule for these components on %d threads, and covers N = %s once"
      % (want["chunks"], format(want["outer_count"], ","), want["inner_size"], threads, format(N, ",")))
    # Own value: F = prod_c sum_{x in supp_c} w_c(x) a_c(x), w_c(x) = exp(i sum_{q in c} theta_q bit_q(x)).
    F = 1 + 0j
    for c in comps:
        th = [scale_weight_phase(q) for q in c["qubits"]]
        s = 0j
        for l in c["support"]:
            ph = sum(th[b] for b in range(len(th)) if (l >> b) & 1)
            s += cmath.exp(1j * ph) * complex(c["v"][2 * l], c["v"][2 * l + 1])
        F *= s
    term = 1.0 / math.sqrt(N)            # magnitude of any single weighted amplitude
    tol = FINGERPRINT_TOLERANCE
    if not tol < term / 4:
        S("FAIL", "enumeration fingerprint", "N too large for this fingerprint to detect a single amplitude")
        return
    analytic_delta = abs(complex(ec["analytic_re"], ec["analytic_im"]) - F)
    if analytic_delta > 1e-12:
        S("FAIL", "enumeration fingerprint", "the device's recorded analytic value differs from the independent "
          "product formula by %.2e" % analytic_delta)
        return
    got = complex(ec["sum_re"], ec["sum_im"])
    delta = abs(got - F)
    if delta > tol or ec["status"] != "PASS":
        S("FAIL", "enumeration fingerprint", "device sum %s vs independent %s (|delta| %.2e > %.0e), status %r"
          % (got, F, delta, tol, ec["status"]))
        return
    S("PASS", "enumeration fingerprint",
      "the device's phase-weighted sum over its %s enumerated (index, signed complex amplitude) pairs equals the "
      "independent product formula, |delta| %.1e. Any single omitted, duplicated, misplaced or sign-flipped "
      "amplitude would move it by at least %.1e. Limits: it is one linear functional, so several errors can "
      "cancel; and its correct value is computable without enumerating, so it shows consistency, not that the "
      "enumeration ran" % (format(N, ","), delta, term))


def brute_force(rep, rid, n, gates, comps, N, cap):
    S = lambda st, name, detail="": rep.add("state", st, name, detail, rid)
    t0 = time.time()
    try:
        psi = sparse_simulate(n, gates, min(cap, HARD_BRUTE_MAX))
    except CapExceeded:
        S("FAIL", "brute force", "the register populated more than %s amplitudes; stopped" % format(cap, ","))
        return
    except MemoryError:
        S("SKIP", "brute force", "not enough memory here")
        return
    worst = 0.0
    if len(psi) != N:
        S("FAIL", "brute force", "%s amplitudes populated, factored N = %s" % (format(len(psi), ","), format(N, ",")))
        return
    for key, amp in psi.items():
        prod = 1 + 0j
        for c in comps:
            local = 0
            for b, q in enumerate(c["qubits"]):
                if (key >> q) & 1:
                    local |= 1 << b
            prod *= complex(c["v"][2 * local], c["v"][2 * local + 1])
        worst = max(worst, abs(prod - amp))
    ok = worst <= 1e-12
    S("PASS" if ok else "FAIL", "brute force: full register",
      "%s amplitudes simulated over all %d qubits without factoring in %.1f s; every signed complex amplitude "
      "matches the factored product, max |delta| %.1e" % (format(N, ","), n, time.time() - t0, worst))


# ============================================================================ other receipt kinds
def verify_dense(rep, rid, receipt, source):
    S = lambda st, name, detail="": rep.add("state", st, name, detail, rid)
    res = need(receipt, "result", "dict", "")
    c = parse_circuit(source, 6)
    psi = dense_simulate(c["n"], c["gates"])
    probs = dict((format(i, "0%db" % c["n"]), abs(a) ** 2) for i, a in enumerate(psi))
    recorded = need(res, "probabilities", "dict", "result.")
    if set(recorded) - set(probs):
        S("FAIL", "probabilities", "receipt lists basis states the register does not have")
        return
    worst = 0.0
    for key, p in probs.items():
        r = recorded.get(key, 0.0)
        if isinstance(r, bool) or not isinstance(r, (int, float)):
            raise Invalid("probabilities must be numbers")
        worst = max(worst, abs(p - r))
    S("PASS" if worst <= 1e-9 else "FAIL", "probabilities", "%d basis states re-simulated, max |dp| %.1e" % (len(probs), worst))
    counts = need(res, "counts", "dict", "result.")
    shots = need(res, "shots", "int", "result.")
    if any(isinstance(v, bool) or not isinstance(v, int) or v < 0 for v in counts.values()):
        raise Invalid("counts must be non-negative integers")
    bad = [k for k, v in counts.items() if v > 0 and probs.get(k, 0.0) <= 1e-12]
    ok = sum(counts.values()) == shots and not bad
    S("PASS" if ok else "FAIL", "shot counts", "%d shots, all on outcomes the circuit can produce" % shots if ok
      else "counts total %d vs %d shots; impossible outcomes %s" % (sum(counts.values()), shots, bad[:3]))
    if (need(res, "qubits", "int", "result."), need(res, "gates", "int", "result.")) != (c["n"], len(c["gates"])):
        S("FAIL", "register and gate count", "receipt counts differ from source.sb")


def verify_frontier(rep, rid, receipt, source):
    S = lambda st, name, detail="": rep.add("state", st, name, detail, rid)
    c = parse_circuit(source, MAX_QUBITS)
    if (need(receipt, "qubits", "int", ""), need(receipt, "gates", "int", "")) != (c["n"], len(c["gates"])):
        S("FAIL", "register and gate count", "receipt counts differ from source.sb")
        return
    t0 = time.time()
    try:
        psi = sparse_simulate(c["n"], c["gates"], SPARSE_CAP)
    except CapExceeded:
        S("SKIP", "re-simulation", "more than %s populated amplitudes; outside this verifier's admission limit"
          % format(SPARSE_CAP, ","))
        return
    want = need(receipt, "final_populated_states", "int", "")
    S("PASS" if len(psi) == want else "FAIL", "populated states", "%s re-simulated in %.0f ms (receipt %s)"
      % (format(len(psi), ","), (time.time() - t0) * 1000, format(want, ",")))
    total = math.fsum(abs(v) ** 2 for v in psi.values())
    norm = need(receipt, "normalization", "num", "")
    S("PASS" if abs(total - norm) <= 1e-9 else "FAIL", "normalization", "sum p = %.15f" % total)
    top = need(receipt, "top_probabilities", "dict", "")
    worst = 0.0
    for k, p in top.items():
        if not re.match(r"^[01]{%d}$" % c["n"], k) or isinstance(p, bool) or not isinstance(p, (int, float)):
            raise Invalid("top_probabilities keys must be %d-bit strings" % c["n"])
        worst = max(worst, abs(abs(psi.get(int(k, 2), 0j)) ** 2 - p))
    S("PASS" if worst <= 1e-9 else "FAIL", "top states", "%d recorded states, max |dp| %.1e" % (len(top), worst))


# ============================================================================ connected circuits (frontier_mps.v1)
# Receipts from the v0.8.0 matrix-product-state engine. Everything below is written independently of the app:
# its own parser, its own dense simulator, its own MPS replay (one-sided Jacobi SVD in plain Python) and closed
# forms for the GHZ and linear-cluster controls. Admission limits apply to what this verifier computes itself.
FMPS_SCHEMA = "sharkbyte.frontier_mps.v1"
FMPS_ENGINE = "sharkbyte.mps.v1"
FMPS_MAX_SOURCE_BYTES = 262144
FMPS_MAX_QUBITS = 128
FMPS_MAX_GATES = 20000
FMPS_MAX_QUERIES = 64
FMPS_FLOOR_REL = 1e-12                # the engine's numerical-zero floor, required exactly
FMPS_DENSE_MAX = 12                   # dense replay here up to 2^12 amplitudes
FMPS_REPLAY_MAX_BOND = 32             # this verifier's own MPS bond cap (--mps-bond raises it, up to 256)
FMPS_REPLAY_SECONDS = 120.0           # per receipt (--mps-seconds changes it)
FMPS_HARD_MAX_BOND = 256
FMPS_TOL = 1e-9                       # agreement tolerance beyond the engine's (and replay's) bounds
FMPS_NORM_IDENTITY_MAX = 1e-8         # rounding residual of ||psi||^2 = 1 - sum w above this is not credible
FMPS_ONE_Q = ("h", "x", "y", "z", "s", "sdg", "t", "tdg")
FMPS_ROT = ("rx", "ry", "rz")
FMPS_TWO_Q = ("cx", "cz", "swap")
FMPS_TWO_Q_ANGLE = ("cp", "rzz")
FMPS_CLIFFORD = ("h", "x", "y", "z", "s", "sdg", "cx", "cz", "swap")
FMPS_OUTCOMES = {
    "NUMERICAL": (True, "numerical (floating point, no truncation)"),
    "TRUNCATION_BOUNDED_APPROXIMATION": (True, "approximation within declared truncation bound"),
    "UNCERTIFIED_APPROXIMATION": (True, "uncertified approximation (no tolerance declared)"),
    "ACCURACY_BUDGET_EXCEEDED": (False, "stopped: truncation bound exceeded the declared tolerance"),
    "BUDGET_EXHAUSTED": (False, "stopped: resource budget exhausted"),
    "UNSUPPORTED": (False, "unsupported workload"),
    "NUMERICAL_FAILURE": (False, "stopped: numerical failure"),
    "CANCELLED": (False, "cancelled"),
}
FMPS_BOUND_SEMANTICS = ("||psi - phi|| <= truncation_bound in exact arithmetic (psi unnormalised result, phi exact "
                        "state); |amplitude error| <= truncation_bound; |Pauli expectation error| <= "
                        "2*truncation_bound. Floating-point rounding is not bounded.")
FMPS_CONTRACTION = {
    "method": "two-site updates with SVD splits in mixed canonical form",
    "svd": "complex one-sided Jacobi, orthogonality tolerance max(1e-15, 4 m eps), columns below 1e-100 ||A||_F "
           "left unrotated, at most 60 sweeps",
    "routing": "SWAP chain toward the first operand; qubit-to-site permutation kept",
    "initial_order": "identity",
    "renormalisation": "none",
}
FMPS_MEMORY_METHOD = "engine-accounted: live tensor bytes + predicted SVD workspace at each split (not a heap measurement)"
FMPS_DECIMAL = re.compile(r"^[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?$")
FMPS_INDEX = re.compile(r"^(?:0|[1-9][0-9]{0,2})$")
FMPS_PAULI = re.compile(r"^([XYZ])(0|[1-9][0-9]{0,2})$")


def fmps_parse(source):
    """The frontier grammar: quantum NAME { qubits N; gates; amplitude BITS; expect P_i ...; }."""
    if len(source.encode("utf-8")) > FMPS_MAX_SOURCE_BYTES:
        raise Invalid("source exceeds %d bytes" % FMPS_MAX_SOURCE_BYTES)
    stripped = "\n".join(line.split("//", 1)[0] for line in source.split("\n"))
    m = re.match(r"^\s*quantum\s+([A-Za-z_]\w{0,63})\s*\{([\s\S]*)\}\s*$", stripped)
    if not m:
        raise Invalid("source is not a quantum NAME { ... } block")
    n, gates, queries = -1, [], []
    for raw in m.group(2).split(";"):
        stmt = raw.strip()
        if not stmt:
            continue
        p = stmt.split()
        op, a = p[0], p[1:]

        def q(s):
            if not FMPS_INDEX.match(s) or int(s) >= n:
                raise Invalid("bad qubit %r in %r" % (s, stmt))
            return int(s)

        def ang(s):
            if not FMPS_DECIMAL.match(s):
                raise Invalid("bad angle %r" % s)
            v = float(s)
            if not math.isfinite(v) or abs(v) > 4 * math.pi:
                raise Invalid("angle outside [-4pi, 4pi] in %r" % stmt)
            return v

        if op == "qubits":
            if n >= 0 or len(a) != 1 or not FMPS_INDEX.match(a[0]) or not 1 <= int(a[0]) <= FMPS_MAX_QUBITS:
                raise Invalid("bad qubits declaration %r" % stmt)
            n = int(a[0])
            continue
        if n < 0:
            raise Invalid("statement before qubits: %r" % stmt)
        if op in FMPS_ONE_Q + FMPS_ROT + FMPS_TWO_Q + FMPS_TWO_Q_ANGLE:
            if queries:
                raise Invalid("gate after a query: %r" % stmt)
            if op in FMPS_ONE_Q and len(a) == 1:
                gates.append((op, (q(a[0]),), 0.0))
            elif op in FMPS_ROT and len(a) == 2:
                gates.append((op, (q(a[1]),), ang(a[0])))
            elif op in FMPS_TWO_Q and len(a) == 2:
                gates.append((op, (q(a[0]), q(a[1])), 0.0))
            elif op in FMPS_TWO_Q_ANGLE and len(a) == 3:
                gates.append((op, (q(a[1]), q(a[2])), ang(a[0])))
            else:
                raise Invalid("wrong operand count in %r" % stmt)
            if len(gates[-1][1]) == 2 and gates[-1][1][0] == gates[-1][1][1]:
                raise Invalid("two-qubit gate on one qubit: %r" % stmt)
        elif op == "amplitude":
            if len(a) != 1 or len(a[0]) != n or set(a[0]) - set("01"):
                raise Invalid("amplitude needs a %d-bit string" % n)
            queries.append(("amp", a[0]))
        elif op == "expect":
            if not a:
                raise Invalid("expect needs Pauli factors")
            ps = []
            for t in a:
                mm = FMPS_PAULI.match(t)
                if not mm:
                    raise Invalid("bad Pauli factor %r" % t)
                ps.append((q(mm.group(2)), mm.group(1)))
            if len(set(x for x, _ in ps)) != len(ps):
                raise Invalid("repeated qubit in %r" % stmt)
            ps.sort()
            queries.append(("exp", " ".join("%s%d" % (pp, qq) for qq, pp in ps), ps))
        else:
            raise Invalid("unsupported operation %r" % op)
        if len(gates) > FMPS_MAX_GATES or len(queries) > FMPS_MAX_QUERIES:
            raise Invalid("gate or query limit exceeded")
    if n < 0 or not queries:
        raise Invalid("circuit needs a qubits declaration and at least one query")
    return {"name": m.group(1), "n": n, "gates": gates, "queries": queries}


def fmps_stats(c):
    n, gates = c["n"], c["gates"]
    level, depth = [0] * n, 0
    for _, qs, _ in gates:
        lv = max(level[x] for x in qs) + 1
        for x in qs:
            level[x] = lv
        depth = max(depth, lv)
    parent = list(range(n))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for _, qs, _ in gates:
        if len(qs) == 2:
            parent[find(qs[0])] = find(qs[1])
    return {"name": c["name"], "qubits": n, "gates": len(gates),
            "two_qubit_gates": sum(1 for g in gates if len(g[1]) == 2),
            "non_clifford_gates": sum(1 for g in gates if g[0] not in FMPS_CLIFFORD),
            "depth": depth, "interaction_graph_connected": len(set(find(x) for x in range(n))) == 1,
            "queries": len(c["queries"])}


def fmps_routing(c):
    """Replay the engine's deterministic routing and centre moves: swaps, two-site updates, final order."""
    n = c["n"]
    site_of, qubit_at = list(range(n)), list(range(n))
    st = {"center": 0, "updates": 0, "swaps": 0}

    def two_site(k, right):
        st["updates"] += 1
        st["center"] = k + 1 if right else k

    def towards(k):
        while st["center"] < k:
            two_site(st["center"], True)
        while st["center"] > k + 1:
            two_site(st["center"] - 1, False)
    for _, qs, _ in c["gates"]:
        if len(qs) != 2:
            continue
        a, b = qs
        while abs(site_of[a] - site_of[b]) > 1:
            s = site_of[b]
            nxt = s + 1 if site_of[a] > s else s - 1
            k = min(s, nxt)
            towards(k)
            two_site(k, nxt > s)
            qa, qb = qubit_at[k], qubit_at[k + 1]
            qubit_at[k], qubit_at[k + 1] = qb, qa
            site_of[qb], site_of[qa] = k, k + 1
            st["swaps"] += 1
        k = min(site_of[a], site_of[b])
        towards(k)
        two_site(k, st["center"] == k)
    return st["swaps"], st["updates"], qubit_at


def fmps_one(op, a):
    r = 1 / math.sqrt(2)
    c, s = math.cos(a / 2), math.sin(a / 2)
    t = cmath.exp(1j * math.pi / 4)
    return {"h": [[r, r], [r, -r]], "x": [[0, 1], [1, 0]], "y": [[0, -1j], [1j, 0]], "z": [[1, 0], [0, -1]],
            "s": [[1, 0], [0, 1j]], "sdg": [[1, 0], [0, -1j]], "t": [[1, 0], [0, t]], "tdg": [[1, 0], [0, t.conjugate()]],
            "rx": [[c, -1j * s], [-1j * s, c]], "ry": [[c, -s], [s, c]],
            "rz": [[complex(c, -s), 0], [0, complex(c, s)]]}[op]


def fmps_two(op, a):
    """4x4 matrix, basis index = first operand * 2 + second operand."""
    m = [[0j] * 4 for _ in range(4)]
    if op == "cx":
        for i, j in ((0, 0), (1, 1), (2, 3), (3, 2)):
            m[i][j] = 1
    elif op == "swap":
        for i, j in ((0, 0), (1, 2), (2, 1), (3, 3)):
            m[i][j] = 1
    elif op in ("cz", "cp"):
        for i in range(3):
            m[i][i] = 1
        m[3][3] = -1 if op == "cz" else cmath.exp(1j * a)
    elif op == "rzz":
        for i, sg in ((0, -1), (1, 1), (2, 1), (3, -1)):
            m[i][i] = cmath.exp(1j * sg * a / 2)
    return m


def fmps_dense(c):
    n = c["n"]
    psi = [0j] * (1 << n)
    psi[0] = 1 + 0j
    for op, qs, a in c["gates"]:
        if len(qs) == 1:
            g, b = fmps_one(op, a), 1 << qs[0]
            for i in range(1 << n):
                if not i & b:
                    x, y = psi[i], psi[i | b]
                    psi[i], psi[i | b] = g[0][0] * x + g[0][1] * y, g[1][0] * x + g[1][1] * y
        else:
            g, b0, b1 = fmps_two(op, a), 1 << qs[0], 1 << qs[1]
            for i in range(1 << n):
                if not i & (b0 | b1):
                    idx = [i, i | b1, i | b0, i | b0 | b1]
                    v = [psi[j] for j in idx]
                    for r in range(4):
                        psi[idx[r]] = sum(g[r][k] * v[k] for k in range(4))
    return psi


def fmps_dense_query(psi, n, q):
    if q[0] == "amp":
        return psi[sum(1 << k for k, ch in enumerate(q[1]) if ch == "1")]
    tot = 0j
    for i, amp in enumerate(psi):
        if amp == 0:
            continue
        j, ph = i, 1 + 0j
        for qq, p in q[2]:
            bit = (i >> qq) & 1
            if p == "X":
                j ^= 1 << qq
            elif p == "Y":
                j ^= 1 << qq
                ph *= 1j if bit == 0 else -1j
            elif bit:
                ph = -ph
        tot += psi[j].conjugate() * ph * amp    # <psi| P |i> amp_i with P|i> = ph |j>
    return tot


class FmpsReplayLimit(Exception):
    pass


def fmps_svd(rows, cols, mat, deadline):
    """One-sided Jacobi SVD of a rows x cols complex matrix given as a list of columns. Returns (U cols, s, V cols)."""
    if rows < cols:
        t = [[mat[j][i].conjugate() for j in range(cols)] for i in range(rows)]
        u, s, v = fmps_svd(cols, rows, t, deadline)
        return v, s, u
    w = [col[:] for col in mat]
    v = [[1 + 0j if i == j else 0j for i in range(cols)] for j in range(cols)]
    tol = max(1e-15, 4.0 * rows * 2.220446049250313e-16)
    tiny = 1e-100 * math.sqrt(sum(abs(x) ** 2 for col in w for x in col))
    n2 = lambda col: math.sqrt(sum(x.real * x.real + x.imag * x.imag for x in col))
    norms = [n2(col) for col in w]     # kept current: only rotated columns change
    for _ in range(60):
        if time.time() > deadline:
            raise FmpsReplayLimit("time")
        rotated = False
        for p in range(cols - 1):
            for q in range(p + 1, cols):
                wp, wq = w[p], w[q]
                na, nb = norms[p], norms[q]
                if na <= tiny or nb <= tiny:
                    continue
                g = sum(x.conjugate() * y for x, y in zip(wp, wq))
                ag = abs(g)
                if ag == 0 or na <= tiny or nb <= tiny or ag <= tol * na * nb:
                    continue
                rotated = True
                e = (g / ag).conjugate()
                zeta = (nb * nb - na * na) / (2 * ag)
                t = (1.0 if zeta >= 0 else -1.0) / (abs(zeta) + math.sqrt(1 + zeta * zeta))
                cc = 1 / math.sqrt(1 + t * t)
                ss = cc * t
                for arr in (w, v):
                    x, y = arr[p], arr[q]
                    yy = [b * e for b in y]
                    arr[p] = [cc * a - ss * b for a, b in zip(x, yy)]
                    arr[q] = [ss * a + cc * b for a, b in zip(x, yy)]
                norms[p], norms[q] = n2(w[p]), n2(w[q])
        if not rotated:
            break
    else:
        raise FmpsReplayLimit("svd did not converge")
    norms = [math.sqrt(math.fsum(abs(x) ** 2 for x in col)) for col in w]
    order = sorted(range(cols), key=lambda j: -norms[j])
    u = [[x / norms[j] for x in w[j]] if norms[j] > 0 else [0j] * rows for j in order]
    return u, [norms[j] for j in order], [v[j] for j in order]


def fmps_mps_replay(c, deadline):
    """This verifier's own MPS evaluation, without any truncation beyond its own 1e-12 floor (counted)."""
    n = c["n"]
    bond = [1] * (n + 1)
    A = [[1 + 0j, 0j] for _ in range(n)]
    site_of, qubit_at = list(range(n)), list(range(n))
    st = {"center": 0, "bound": 0.0, "maxbond": 1}

    def two_site(k, g, right):
        dl, dm, dr = bond[k], bond[k + 1], bond[k + 2]
        rows, cols = 2 * dl, 2 * dr
        L, R = A[k], A[k + 1]
        th = [[0j] * rows for _ in range(cols)]          # columns col = s2*dr + r, rows row = l*2 + s1
        for row in range(rows):
            for mm in range(dm):
                x = L[row * dm + mm]
                if x == 0:
                    continue
                for col in range(cols):
                    s2, r = divmod(col, dr)
                    th[col][row] += x * R[(mm * 2 + s2) * dr + r]
        if g is not None:
            for l in range(dl):
                for r in range(dr):
                    vec = [th[s2 * dr + r][l * 2 + s1] for s1 in (0, 1) for s2 in (0, 1)]
                    for o in range(4):
                        th[(o % 2) * dr + r][l * 2 + o // 2] = sum(g[o][x] * vec[x] for x in range(4))
        u, s, v = fmps_svd(rows, cols, th, deadline)
        if not s or not s[0] > 0:
            raise FmpsReplayLimit("zero state")
        keep = sum(1 for x in s if x > FMPS_FLOOR_REL * s[0])
        if keep > FMPS_REPLAY_MAX_BOND:
            raise FmpsReplayLimit("needs bond %d > %d" % (keep, FMPS_REPLAY_MAX_BOND))
        st["bound"] += math.sqrt(math.fsum(x * x for x in s[keep:]))
        st["maxbond"] = max(st["maxbond"], keep)
        nl, nr = [0j] * (rows * keep), [0j] * (keep * cols)
        for j in range(keep):
            sl, sr = (1.0, s[j]) if right else (s[j], 1.0)
            for row in range(rows):
                nl[row * keep + j] = u[j][row] * sl
            for col in range(cols):
                s2, r = divmod(col, dr)
                nr[(j * 2 + s2) * dr + r] = v[j][col].conjugate() * sr
        A[k], A[k + 1], bond[k + 1] = nl, nr, keep
        st["center"] = k + 1 if right else k

    def towards(k):
        while st["center"] < k:
            two_site(st["center"], None, True)
        while st["center"] > k + 1:
            two_site(st["center"] - 1, None, False)
    swap = fmps_two("swap", 0.0)
    for op, qs, a in c["gates"]:
        if time.time() > deadline:
            raise FmpsReplayLimit("time")
        if len(qs) == 1:
            g, k = fmps_one(op, a), site_of[qs[0]]
            T, dr = A[k], bond[k + 1]
            for l in range(bond[k]):
                for r in range(dr):
                    i0, i1 = (l * 2) * dr + r, (l * 2 + 1) * dr + r
                    x, y = T[i0], T[i1]
                    T[i0], T[i1] = g[0][0] * x + g[0][1] * y, g[1][0] * x + g[1][1] * y
            continue
        qa, qb = qs
        while abs(site_of[qa] - site_of[qb]) > 1:
            s0 = site_of[qb]
            nxt = s0 + 1 if site_of[qa] > s0 else s0 - 1
            k = min(s0, nxt)
            towards(k)
            two_site(k, swap, nxt > s0)
            x0, x1 = qubit_at[k], qubit_at[k + 1]
            qubit_at[k], qubit_at[k + 1] = x1, x0
            site_of[x1], site_of[x0] = k, k + 1
        k = min(site_of[qa], site_of[qb])
        g = fmps_two(op, a)
        if qubit_at[k] != qa:
            sw = lambda x: (x % 2) * 2 + x // 2  # noqa: E731
            g = [[g[sw(o)][sw(x)] for x in range(4)] for o in range(4)]
        towards(k)
        two_site(k, g, st["center"] == k)

    def amplitude(bits):
        vec = [1 + 0j]
        for k in range(n):
            b, dl, dr = int(bits[qubit_at[k]]), bond[k], bond[k + 1]
            vec = [sum(vec[l] * A[k][(l * 2 + b) * dr + r] for l in range(dl)) for r in range(dr)]
        return vec[0]

    def expectation(ps):
        ops = dict(ps)
        L = [[1 + 0j]]
        for k in range(n):
            dl, dr, T = bond[k], bond[k + 1], A[k]
            p = ops.get(qubit_at[k])

            def oa(l, s, r):
                if p is None:
                    return T[(l * 2 + s) * dr + r]
                if p == "Z":
                    return T[(l * 2 + s) * dr + r] * (1 if s == 0 else -1)
                o = T[(l * 2 + (1 - s)) * dr + r]
                return o if p == "X" else o * (-1j if s == 0 else 1j)
            nL = [[0j] * dr for _ in range(dr)]
            for l in range(dl):
                for lp in range(dl):
                    x = L[l][lp]
                    if x == 0:
                        continue
                    for s in (0, 1):
                        for r in range(dr):
                            y = x * oa(l, s, r)
                            if y == 0:
                                continue
                            row = nL[r]
                            for rp in range(dr):
                                row[rp] += y * T[(lp * 2 + s) * dr + rp].conjugate()
            L = nL
        return L[0][0]
    vals = [amplitude(q[1]) if q[0] == "amp" else expectation(q[2]) for q in c["queries"]]
    return vals, expectation([]), st["bound"], st["maxbond"]


def fmps_analytic(c):
    """Exact values for the canonical GHZ (chain or star) and linear-cluster preparations, else None."""
    n, g = c["n"], c["gates"]
    chain = [("h", (0,), 0.0)] + [("cx", (k, k + 1), 0.0) for k in range(n - 1)]
    star = [("h", (0,), 0.0)] + [("cx", (0, k), 0.0) for k in range(1, n)]
    clus = [("h", (k,), 0.0) for k in range(n)] + [("cz", (k, k + 1), 0.0) for k in range(n - 1)]
    out = []
    if g == chain or g == star:
        for q in c["queries"]:
            if q[0] == "amp":
                out.append(complex(2 ** -0.5) if q[1] in ("0" * n, "1" * n) else 0j)
                continue
            ops = dict(q[2])
            if all(p == "Z" for p in ops.values()):
                out.append(complex(1.0 if len(ops) % 2 == 0 else 0.0))
            elif set(ops) == set(range(n)):
                ny = sum(1 for p in ops.values() if p == "Y")
                out.append(0j if ny % 2 else complex((-1) ** (ny // 2)))
            else:
                return None
        return "GHZ", out
    if g == clus:
        for q in c["queries"]:
            if q[0] == "amp":
                b = q[1]
                out.append(complex((-1) ** sum(int(b[k]) * int(b[k + 1]) for k in range(n - 1)) * 2 ** (-n / 2)))
                continue
            ops = dict(q[2])
            xs = [x for x, p in ops.items() if p == "X"]
            if len(xs) == 1 and set(ops) == set(y for y in (xs[0] - 1, xs[0], xs[0] + 1) if 0 <= y < n) \
                    and all(ops[y] == "Z" for y in ops if y != xs[0]):
                out.append(1 + 0j)
            elif all(p == "Z" for p in ops.values()) or (len(ops) == 1 and "X" in ops.values()):
                out.append(0j)
            else:
                return None
        return "linear cluster", out
    return None


def verify_frontier_mps(rep, rid, receipt, source):
    S = lambda st, name, detail="": rep.add("state", st, name, detail, rid)
    N = lambda st, name, detail="": rep.add("numerical", st, name, detail, rid)
    P = lambda st, name, detail="": rep.add("performance", st, name, detail, rid)
    exact_keys(receipt, ["schema", "timestamp_utc", "producer", "source_sha256", "circuit", "execution", "result",
                         "error", "resources", "assurance", "record_sha256"], [], "")
    if not TIMESTAMP.match(need(receipt, "timestamp_utc", "str", "")) or not valid_timestamp(receipt["timestamp_utc"]):
        raise Invalid("timestamp_utc is not a valid UTC timestamp")
    prod = need(receipt, "producer", "dict", "")
    exact_keys(prod, ["app_version", "engine"], [], "producer.")
    need(prod, "app_version", "str", "producer.")
    if need(prod, "engine", "str", "producer.") != FMPS_ENGINE:
        raise Invalid("producer.engine must be %s" % FMPS_ENGINE)
    if source is None:
        raise Invalid("source.sb is required for %s" % FMPS_SCHEMA)
    c = fmps_parse(source)
    n = c["n"]
    circ = need(receipt, "circuit", "dict", "")
    exact_keys(circ, list(fmps_stats(c)), [], "circuit.")
    stats = fmps_stats(c)
    diff = sorted(k for k in stats if circ.get(k) != stats[k] or type(circ.get(k)) is not type(stats[k]))
    if diff:
        S("FAIL", "circuit summary", "receipt disagrees with source.sb on %s (recomputed %s)"
          % (", ".join(diff), ", ".join("%s=%s" % (k, stats[k]) for k in diff)))
        return
    S("PASS", "circuit summary", "%d qubits, %d gates (%d two-qubit, %d non-Clifford), depth %d, interaction graph %s; "
      "recomputed from source.sb" % (n, stats["gates"], stats["two_qubit_gates"], stats["non_clifford_gates"],
                                     stats["depth"], "connected" if stats["interaction_graph_connected"] else "NOT connected"))

    ex = need(receipt, "execution", "dict", "")
    exact_keys(ex, ["mode", "budget", "contraction"], [], "execution.")
    if need(ex, "mode", "str", "execution.") != "mps_1d":
        raise Invalid("execution.mode must be mps_1d")
    bud = need(ex, "budget", "dict", "execution.")
    exact_keys(bud, ["max_bond", "max_memory_bytes", "max_work", "max_wall_millis", "policy", "tolerance"], [], "execution.budget.")
    for k in ("max_bond", "max_memory_bytes", "max_work", "max_wall_millis"):
        if need(bud, k, "int", "execution.budget.") <= 0:
            raise Invalid("execution.budget.%s must be positive" % k)
    if not 1 <= bud["max_bond"] <= 4096:
        raise Invalid("execution.budget.max_bond out of range")
    policy = need(bud, "policy", "str", "execution.budget.")
    if policy not in ("NO_TRUNCATION", "TRUNCATE_TO_MAX_BOND"):
        raise Invalid("unknown truncation policy %r" % policy)
    tol = bud["tolerance"]
    if tol is not None and (isinstance(tol, bool) or not isinstance(tol, (int, float)) or not math.isfinite(tol) or tol < 0):
        raise Invalid("execution.budget.tolerance must be null or a non-negative number")
    if need(ex, "contraction", "dict", "execution.") != FMPS_CONTRACTION:
        N("FAIL", "contraction strategy", "execution.contraction is not the strategy engine %s implements" % FMPS_ENGINE)
        return

    res = need(receipt, "result", "dict", "")
    exact_keys(res, ["outcome", "success", "outcome_label", "reason", "gates_applied", "amplitudes", "expectations",
                     "norm_squared"], [], "result.")
    outcome = need(res, "outcome", "str", "result.")
    if outcome not in FMPS_OUTCOMES:
        raise Invalid("unknown outcome %r" % outcome)
    success, label = FMPS_OUTCOMES[outcome]
    if need(res, "success", "bool", "result.") != success or need(res, "outcome_label", "str", "result.") != label:
        N("FAIL", "outcome", "success flag or label does not match outcome %s" % outcome)
        return
    gates_applied = need(res, "gates_applied", "int", "result.")
    if res["reason"] is not None and not isinstance(res["reason"], str):
        raise Invalid("result.reason must be null or text")
    err = need(receipt, "error", "dict", "")
    exact_keys(err, ["floor_rel", "floor_weight", "truncated_weight", "truncation_bound", "truncation_events",
                     "floor_events", "norm_identity_residual", "bound_semantics"], [], "error.")
    fw, tw, bound = (need(err, k, "num", "error.") for k in ("floor_weight", "truncated_weight", "truncation_bound"))
    tev, fev = need(err, "truncation_events", "int", "error."), need(err, "floor_events", "int", "error.")
    if need(err, "floor_rel", "num", "error.") != FMPS_FLOOR_REL or need(err, "bound_semantics", "str", "error.") != FMPS_BOUND_SEMANTICS:
        N("FAIL", "error semantics", "floor or bound statement differs from what engine %s does" % FMPS_ENGINE)
        return
    rs = need(receipt, "resources", "dict", "")
    exact_keys(rs, ["representation", "max_bond", "max_rank_before_truncation", "final_bonds", "entropy_bits",
                    "two_site_updates", "swaps", "svd_sweeps_max", "accounted_peak_bytes", "memory_method",
                    "work_complex_madds", "wall_millis", "final_qubit_order", "stored_complex_numbers",
                    "theoretical_state_space"], [], "resources.")
    asr = need(receipt, "assurance", "dict", "")
    exact_keys(asr, ["receipt_integrity", "signer_identity", "mathematical_correctness", "numerical_error",
                     "execution_provenance", "performance"], [], "assurance.")
    if any(not isinstance(v, str) for v in asr.values()):
        raise Invalid("assurance entries must be text")

    # ---- numerical assurance: the error accounting must be internally coherent and match the outcome ---------
    problems = []
    if min(fw, tw, bound) < 0 or min(tev, fev) < 0:
        problems.append("negative weight, bound or event count")
    if bound < math.sqrt(fw + tw) * (1 - 1e-12):
        problems.append("bound %.3e is below sqrt(total discarded weight) %.3e, which no sum of square roots can be"
                        % (bound, math.sqrt(fw + tw)))
    if bound > math.sqrt(max(tev + fev, 0) * (fw + tw)) * (1 + 1e-9) + 1e-300:
        problems.append("bound %.3e exceeds sqrt(events * weight) (Cauchy-Schwarz) for %d events" % (bound, tev + fev))
    if (tev == 0) != (tw == 0):
        problems.append("truncation events and truncated weight disagree")
    if policy == "NO_TRUNCATION" and tev:
        problems.append("truncation recorded under NO_TRUNCATION")
    if outcome == "NUMERICAL" and tev:
        problems.append("NUMERICAL outcome with truncation")
    if outcome == "TRUNCATION_BOUNDED_APPROXIMATION" and not (tev and tol is not None and bound <= tol and policy == "TRUNCATE_TO_MAX_BOND"):
        problems.append("TRUNCATION_BOUNDED_APPROXIMATION needs truncation, a declared tolerance and bound <= tolerance")
    if outcome == "UNCERTIFIED_APPROXIMATION" and not (tev and tol is None):
        problems.append("UNCERTIFIED_APPROXIMATION is only for truncated runs without a declared tolerance")
    if success and tol is not None and bound > tol:
        problems.append("success reported with bound %.3e above the declared tolerance %.3e" % (bound, tol))
    if outcome == "ACCURACY_BUDGET_EXCEEDED" and not (tol is not None and bound > tol):
        problems.append("ACCURACY_BUDGET_EXCEEDED without a bound above the tolerance")
    norm = res["norm_squared"]
    amps, exps = need(res, "amplitudes", "list", "result."), need(res, "expectations", "list", "result.")
    if success:
        if gates_applied != stats["gates"] or res["reason"] is not None:
            problems.append("successful run must apply every gate and give no stop reason")
        if isinstance(norm, bool) or not isinstance(norm, (int, float)) or not math.isfinite(norm):
            raise Invalid("result.norm_squared must be a number for a successful run")
        nres = abs(norm - (1.0 - fw - tw))
        rec = err["norm_identity_residual"]
        if isinstance(rec, bool) or not isinstance(rec, (int, float)) or abs(rec - nres) > 1e-15 + 1e-9 * nres:
            problems.append("norm_identity_residual is not |norm_squared - (1 - discarded weight)|")
        if nres > FMPS_NORM_IDENTITY_MAX:
            problems.append("||psi||^2 = %.15g but 1 - discarded weight = %.15g: off by %.1e, beyond rounding"
                            % (norm, 1 - fw - tw, nres))
    else:
        if amps or exps or norm is not None or err["norm_identity_residual"] is not None:
            problems.append("a stopped run (%s) must not report results" % outcome)
        if not 0 <= gates_applied <= stats["gates"]:
            problems.append("gates_applied out of range")
    N("FAIL" if problems else "PASS", "error accounting", "; ".join(problems) if problems else
      "outcome %s; discarded weight %.2e (floor %.2e, truncation %.2e) over %d event(s); bound %.2e = sum of "
      "sqrt(w_k), consistent with both sqrt(sum w) and Cauchy-Schwarz%s" % (
          outcome, fw + tw, fw, tw, tev + fev, bound,
          "; norm identity residual %.1e (rounding diagnostic)" % abs(norm - (1 - fw - tw)) if success else ""))
    if problems:
        return
    if outcome == "NUMERICAL":
        N("INFO", "what NUMERICAL means", "floating-point contraction with no truncation beyond the 1e-12 numerical-zero "
          "floor (counted in the bound). It is not an exact or symbolic result, and rounding is not bounded")

    # ---- contraction information: deterministic quantities recomputed here ---------------------------------
    for k in ("max_bond", "max_rank_before_truncation", "two_site_updates", "swaps", "svd_sweeps_max",
              "accounted_peak_bytes", "work_complex_madds", "stored_complex_numbers"):
        if need(rs, k, "int", "resources.") < 0:
            raise Invalid("resources.%s must be non-negative" % k)
    fb, fo = need(rs, "final_bonds", "list", "resources."), need(rs, "final_qubit_order", "list", "resources.")
    if rs["representation"] != "matrix product state, 1D chain, complex double" or rs["memory_method"] != FMPS_MEMORY_METHOD \
            or rs["theoretical_state_space"] != "2^%d" % n:
        raise Invalid("resources description fields differ from the engine's")
    if len(fb) != n - 1 or any(isinstance(b, bool) or not isinstance(b, int) or b < 1 for b in fb) or sorted(fo) != list(range(n)) \
            or any(isinstance(x, bool) or not isinstance(x, int) for x in fo):
        raise Invalid("final_bonds or final_qubit_order is malformed")
    cprob = []
    if success:
        swaps, updates, order = fmps_routing(c)
        if (rs["swaps"], rs["two_site_updates"], fo) != (swaps, updates, order):
            cprob.append("routing replay gives %d swaps, %d two-site updates and order %s; receipt says %d, %d, %s"
                         % (swaps, updates, order[:8], rs["swaps"], rs["two_site_updates"], fo[:8]))
    for k, b in enumerate(fb):
        if b > 2 ** min(k + 1, n - k - 1):
            cprob.append("bond %d at cut %d exceeds the Schmidt-rank ceiling 2^%d" % (b, k, min(k + 1, n - k - 1)))
            break
    if fb and max(fb) > rs["max_bond"]:
        cprob.append("a final bond exceeds max_bond")
    if rs["max_bond"] > bud["max_bond"]:
        cprob.append("max_bond %d exceeds the budget %d" % (rs["max_bond"], bud["max_bond"]))
    if policy == "NO_TRUNCATION" and success and rs["max_rank_before_truncation"] != rs["max_bond"]:
        cprob.append("without truncation the kept bond must equal the required rank")
    if rs["max_rank_before_truncation"] < rs["max_bond"]:
        cprob.append("kept bond larger than the required rank")
    stored = sum(2 * (1 if k == 0 else fb[k - 1]) * (1 if k == n - 1 else fb[k]) for k in range(n))
    if rs["stored_complex_numbers"] != stored:
        cprob.append("stored_complex_numbers %d != %d from final_bonds" % (rs["stored_complex_numbers"], stored))
    ent = rs["entropy_bits"]
    if ent is not None:
        if not isinstance(ent, list) or len(ent) != n - 1 or any(isinstance(e, bool) or not isinstance(e, (int, float)) for e in ent):
            raise Invalid("entropy_bits is malformed")
        if any(e < -1e-9 or e > math.log2(b) + 1e-9 for e, b in zip(ent, fb)):
            cprob.append("an entanglement entropy exceeds log2 of its bond dimension")
    N("FAIL" if cprob else "PASS", "contraction record", "; ".join(cprob) if cprob else
      "routing replayed here: %d SWAPs, %d two-site updates, same final qubit order; bonds within Schmidt-rank "
      "ceilings and the budget; stored size %s complex numbers (state space 2^%d)%s"
      % (rs["swaps"], rs["two_site_updates"], format(stored, ","), n,
         "" if success else " (routing counts not compared for a stopped run)"))
    if not success:
        S("INFO", "stopped run", "%s (%s): no amplitudes or expectations are claimed. The stop reason is "
          "self-reported and not replayed here" % (outcome, res["reason"]))
        P("PASS" if rs["wall_millis"] >= 0 else "FAIL", "self-reported resources", "stopped after %s of %d gates"
          % (gates_applied, stats["gates"]))
        return
    if cprob:
        return

    # ---- performance claims: self-reported, checked only against the declared budgets ----------------------
    wall = need(rs, "wall_millis", "num", "resources.")
    pp = []
    if wall < 0 or wall > bud["max_wall_millis"]:
        pp.append("wall time %.0f ms outside the %d ms budget" % (wall, bud["max_wall_millis"]))
    if rs["work_complex_madds"] > bud["max_work"]:
        pp.append("work above the budget")
    if rs["accounted_peak_bytes"] > bud["max_memory_bytes"]:
        pp.append("accounted memory above the budget")
    P("FAIL" if pp else "PASS", "resource budgets", "; ".join(pp) if pp else
      "self-reported: %.1f ms, %s complex multiply-adds, %s accounted bytes, all within the declared budget "
      "(not observed by this verifier)" % (wall, format(rs["work_complex_madds"], ","), format(rs["accounted_peak_bytes"], ",")))

    # ---- mathematical correctness: replay the queries independently ----------------------------------------
    qs = c["queries"]
    if len(amps) + len(exps) != len(qs):
        S("FAIL", "queries", "receipt answers %d queries, source.sb asks %d" % (len(amps) + len(exps), len(qs)))
        return
    vals, ai, ei = [], 0, 0
    for q in qs:
        if q[0] == "amp":
            a = amps[ai]
            ai += 1
            if not isinstance(a, dict) or sorted(a) != ["bits", "im", "re"] or a["bits"] != q[1]:
                S("FAIL", "queries", "amplitude answers do not match the source's amplitude queries in order")
                return
        else:
            a = exps[ei]
            ei += 1
            if not isinstance(a, dict) or sorted(a) != ["im", "pauli", "re"] or a["pauli"] != q[1]:
                S("FAIL", "queries", "expectation answers do not match the source's expect queries in order")
                return
        if any(isinstance(a[k], bool) or not isinstance(a[k], (int, float)) or not math.isfinite(a[k]) for k in ("re", "im")):
            raise Invalid("query values must be finite numbers")
        vals.append(complex(a["re"], a["im"]))
    sanity = [i for i, (q, v) in enumerate(zip(qs, vals)) if q[0] == "exp" and (abs(v.imag) > 1e-8 + 2 * bound
              or abs(v.real) > norm + 1e-8)]
    if sanity:
        S("FAIL", "Hermitian expectations", "Pauli expectation(s) %s are not real or exceed ||psi||^2" % sanity)
        return
    agreed = []
    an = fmps_analytic(c)
    if an is not None:
        fam, want = an
        worst = max(abs(v - w) / (2 if q[0] == "exp" else 1) for q, v, w in zip(qs, vals, want))
        ok = worst <= FMPS_TOL + bound
        S("PASS" if ok else "FAIL", "exact algebraic reference", "%s state: every query compared with its closed form "
          "(0, +-1 or +-2^(-k/2)); max |difference| %.1e%s" % (fam, worst, "" if ok else " exceeds tolerance + bound"))
        agreed.append(ok)
    t0 = time.time()
    if n <= FMPS_DENSE_MAX:
        psi = fmps_dense(c)
        ref = [fmps_dense_query(psi, n, q) for q in qs]
        rnorm, rbound, how = math.fsum(abs(x) ** 2 for x in psi), 0.0, "dense state vector (2^%d amplitudes)" % n
    else:
        try:
            # Skipping early on the receipt's own claim can only withhold a PASS, never grant one.
            if rs["max_rank_before_truncation"] > FMPS_REPLAY_MAX_BOND:
                raise FmpsReplayLimit("the receipt reports rank %d > %d" % (rs["max_rank_before_truncation"], FMPS_REPLAY_MAX_BOND))
            ref, rn, rbound, rmax = fmps_mps_replay(c, time.time() + FMPS_REPLAY_SECONDS)
            rnorm, how = rn.real, "this verifier's own MPS (bond up to %d, its own bound %.1e)" % (rmax, rbound)
        except FmpsReplayLimit as e:
            S("SKIP" if not agreed else "INFO", "independent replay", "not feasible within this verifier's limits "
              "(bond %d, %.0f s): %s. %s" % (FMPS_REPLAY_MAX_BOND, FMPS_REPLAY_SECONDS, e,
                                              "The closed form above stands" if agreed else
                                              "Mathematical correctness is NOT established for this receipt"))
            return
    worst_a = max([abs(v - r) for q, v, r in zip(qs, vals, ref) if q[0] == "amp"] or [0.0])
    worst_e = max([abs(v - r) for q, v, r in zip(qs, vals, ref) if q[0] == "exp"] or [0.0])
    lim_a = FMPS_TOL + bound + rbound
    lim_e = FMPS_TOL + 2 * (bound + rbound)
    ok = worst_a <= lim_a and worst_e <= lim_e and abs(norm - rnorm) <= FMPS_TOL + 2 * (bound + rbound)
    S("PASS" if ok else "FAIL", "independent replay", "%s in %.1f s: %d amplitude(s) max |diff| %.1e (limit %.1e), "
      "%d expectation(s) max |diff| %.1e (limit %.1e), ||psi||^2 %.12f vs %.12f%s" % (
          how, time.time() - t0, sum(1 for q in qs if q[0] == "amp"), worst_a, lim_a,
          sum(1 for q in qs if q[0] == "exp"), worst_e, lim_e, norm, rnorm,
          "" if ok else ": the receipt's values or its error bound are wrong"))
    if ok and bound > 0:
        N("PASS", "reported bound vs replay", "the replay agrees within the receipt's own truncation bound %.2e" % bound)


# ============================================================================ bundle
# ============================================================================ hardware key attestation
# Android Key Attestation, checked with the standard library only: a DER/X.509 reader, ECDSA (P-256, P-384) and
# RSA PKCS#1 v1.5 signature checks, and Google's attestation roots pinned by SHA-256 of their public key
# (https://android.googleapis.com/attestation/root, fetched 2026-12-15).
GOOGLE_ROOT_SPKI_SHA256 = {
    "feb2ea7551ee316ed4bb443c8293b884dbfdea40b603ee3e4f4a897e4580fbae": "Google hardware attestation root (RSA-4096, 2022)",
    "3ee44512a1af2beb39c889490c60ea3f82e43f5d5a5532f5ab9419f676cd07ec": "Google Key Attestation CA1 (ECDSA P-384, 2025)",
}
APP_PACKAGE = "com.sharkbyte.studio"
# SHA-256 of the certificate that signs SharkByte Studio Mobile APKs (the owner holds this key).
APP_SIGNING_CERT_SHA256 = {"a5b8cbdd30ce009befaf2b9538a7e4caacd6f2c4d0b113a29e2020b19d2f5b37"}
ATTESTATION_FORMAT = "sharkbyte.android_key_attestation.v1"
KEY_DESCRIPTION_OID = "1.3.6.1.4.1.11129.2.1.17"
MAX_CHAIN = 10
SECURITY_LEVELS = {0: "Software", 1: "TrustedEnvironment", 2: "StrongBox"}
BOOT_STATES = {0: "Verified", 1: "SelfSigned", 2: "Unverified", 3: "Failed"}


class Der:
    """One DER element: tag class, constructed flag, tag number, content bytes and the full encoding."""
    __slots__ = ("cls", "cons", "num", "body", "raw")

    def __init__(self, cls, cons, num, body, raw):
        self.cls, self.cons, self.num, self.body, self.raw = cls, cons, num, body, raw

    def kids(self):
        if not self.cons:
            raise Invalid("DER: expected a constructed element")
        return der_all(self.body)


def der_one(data, pos=0):
    start = pos
    if pos + 2 > len(data):
        raise Invalid("DER: truncated")
    b = data[pos]; pos += 1
    cls, cons, num = b >> 6, bool(b & 0x20), b & 0x1F
    if num == 0x1F:
        num = 0
        for i in range(5):
            if pos >= len(data):
                raise Invalid("DER: truncated tag")
            c = data[pos]; pos += 1
            num = (num << 7) | (c & 0x7F)
            if not c & 0x80:
                break
        else:
            raise Invalid("DER: tag number too long")
    if pos >= len(data):
        raise Invalid("DER: truncated length")
    n = data[pos]; pos += 1
    if n & 0x80:
        k = n & 0x7F
        if k == 0 or k > 4 or pos + k > len(data) or data[pos] == 0:
            raise Invalid("DER: bad length")
        n = int.from_bytes(data[pos:pos + k], "big"); pos += k
        if n < 0x80:
            raise Invalid("DER: non-minimal length")
    end = pos + n
    if end > len(data):
        raise Invalid("DER: element runs past its container")
    return Der(cls, cons, num, bytes(data[pos:end]), bytes(data[start:end])), end


def der_all(data):
    out, pos = [], 0
    while pos < len(data):
        e, pos = der_one(data, pos)
        out.append(e)
    return out


def der_exact(data):
    e, end = der_one(data, 0)
    if end != len(data):
        raise Invalid("DER: trailing bytes")
    return e


def der_int(e):
    if e.cls != 0 or e.num not in (2, 10) or not e.body:
        raise Invalid("DER: expected INTEGER")
    return int.from_bytes(e.body, "big", signed=True)


def der_oid(e):
    if e.cls != 0 or e.num != 6 or not e.body:
        raise Invalid("DER: expected OBJECT IDENTIFIER")
    parts, v = [], 0
    for b in e.body:
        v = (v << 7) | (b & 0x7F)
        if not b & 0x80:
            parts.append(v); v = 0
    first = 0 if parts[0] < 40 else (1 if parts[0] < 80 else 2)
    return ".".join(str(x) for x in [first, parts[0] - 40 * first] + parts[1:])


def der_bits(e):
    if e.cls != 0 or e.num != 3 or not e.body or e.body[0] != 0:
        raise Invalid("DER: expected BIT STRING with no unused bits")
    return e.body[1:]


def der_octets(e):
    if e.cls != 0 or e.num != 4:
        raise Invalid("DER: expected OCTET STRING")
    return e.body


def der_time(e):
    s = e.body.decode("ascii", "replace")
    if e.num == 23 and re.match(r"^\d{12}Z$", s):
        y = int(s[:2]); s = ("19" if y >= 50 else "20") + s
    elif not (e.num == 24 and re.match(r"^\d{14}Z$", s)):
        raise Invalid("X.509: bad time %r" % s)
    return datetime.datetime(int(s[:4]), int(s[4:6]), int(s[6:8]), int(s[8:10]), int(s[10:12]), int(s[12:14]))


def parse_cert(der):
    cert = der_exact(der).kids()
    if len(cert) != 3:
        raise Invalid("X.509: certificate must have 3 parts")
    tbs = cert[0].kids()
    i = 1 if tbs and tbs[0].cls == 2 and tbs[0].num == 0 else 0
    serial = der_int(tbs[i]); issuer = tbs[i + 2].raw; validity = tbs[i + 3].kids(); subject = tbs[i + 4].raw
    spki = tbs[i + 5]
    alg = spki.kids()[0].kids()
    key_oid = der_oid(alg[0])
    pub = der_bits(spki.kids()[1])
    if key_oid == "1.2.840.10045.2.1":
        key = ("ec", der_oid(alg[1]), pub)
    elif key_oid == "1.2.840.113549.1.1.1":
        n, e = (der_int(x) for x in der_exact(pub).kids())
        key = ("rsa", n, e)
    else:
        key = ("unsupported", key_oid, pub)
    exts = {}
    for t in tbs[i + 6:]:
        if t.cls == 2 and t.num == 3:
            for x in der_exact(t.body).kids():
                parts = x.kids()
                oid = der_oid(parts[0])
                if oid in exts:
                    raise Invalid("X.509: extension %s repeated" % oid)
                exts[oid] = der_octets(parts[-1])
    return {"tbs": cert[0].raw, "sig_alg": der_oid(cert[1].kids()[0]), "sig": der_bits(cert[2]),
            "serial": serial, "issuer": issuer, "subject": subject, "not_before": der_time(validity[0]),
            "not_after": der_time(validity[1]), "key": key, "spki": spki.raw, "ext": exts}


# Curve parameters (SEC 2 / FIPS 186-4): p, a, b, Gx, Gy, n.
CURVES = {
    "1.2.840.10045.3.1.7": ("P-256",
        0xffffffff00000001000000000000000000000000ffffffffffffffffffffffff,
        -3, 0x5ac635d8aa3a93e7b3ebbd55769886bc651d06b0cc53b0f63bce3c3e27d2604b,
        0x6b17d1f2e12c4247f8bce6e563a440f277037d812deb33a0f4a13945d898c296,
        0x4fe342e2fe1a7f9b8ee7eb4a7c0f9e162bce33576b315ececbb6406837bf51f5,
        0xffffffff00000000ffffffffffffffffbce6faada7179e84f3b9cac2fc632551),
    "1.3.132.0.34": ("P-384",
        0xfffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffeffffffff0000000000000000ffffffff,
        -3, 0xb3312fa7e23ee7e4988e056be3f82d19181d9c6efe8141120314088f5013875ac656398d8a2ed19d2a85c8edd3ec2aef,
        0xaa87ca22be8b05378eb1c71ef320ad746e1d3b628ba79b9859f741e082542a385502f25dbf55296c3a545e3872760ab7,
        0x3617de4a96262c6f5d9e98bf9292dc29f8f41dbd289a147ce9da3113b5f0b8c00a60b1ce1d7e819d7a431d7c90ea0e5f,
        0xffffffffffffffffffffffffffffffffffffffffffffffffc7634d81f4372ddf581a0db248b0a77aecec196accc52973),
}
HASHES = {"1.2.840.10045.4.3.2": ("ec", "sha256"), "1.2.840.10045.4.3.3": ("ec", "sha384"),
          "1.2.840.10045.4.3.4": ("ec", "sha512"), "1.2.840.113549.1.1.11": ("rsa", "sha256"),
          "1.2.840.113549.1.1.12": ("rsa", "sha384"), "1.2.840.113549.1.1.13": ("rsa", "sha512")}
DIGEST_INFO = {"sha256": bytes.fromhex("3031300d060960864801650304020105000420"),
               "sha384": bytes.fromhex("3041300d060960864801650304020205000430"),
               "sha512": bytes.fromhex("3051300d060960864801650304020305000440")}


def _jac_double(P, p, a):
    X, Y, Z = P
    if Y == 0 or Z == 0:
        return (0, 1, 0)
    S = 4 * X * Y * Y % p
    M = (3 * X * X + a * pow(Z, 4, p)) % p
    X2 = (M * M - 2 * S) % p
    return (X2, (M * (S - X2) - 8 * pow(Y, 4, p)) % p, 2 * Y * Z % p)


def _jac_add(P, Q, p, a):
    if P[2] == 0:
        return Q
    if Q[2] == 0:
        return P
    Z1s, Z2s = P[2] * P[2] % p, Q[2] * Q[2] % p
    U1, U2 = P[0] * Z2s % p, Q[0] * Z1s % p
    S1, S2 = P[1] * Z2s * Q[2] % p, Q[1] * Z1s * P[2] % p
    if U1 == U2:
        return _jac_double(P, p, a) if S1 == S2 else (0, 1, 0)
    H, R = (U2 - U1) % p, (S2 - S1) % p
    H2 = H * H % p; H3 = H * H2 % p; U1H2 = U1 * H2 % p
    X3 = (R * R - H3 - 2 * U1H2) % p
    return (X3, (R * (U1H2 - X3) - S1 * H3) % p, H * P[2] * Q[2] % p)


def ec_point(curve, data):
    name, p, a, b, gx, gy, n = curve
    size = (p.bit_length() + 7) // 8
    if len(data) == 2 * size + 1 and data[0] == 4:
        x, y = int.from_bytes(data[1:1 + size], "big"), int.from_bytes(data[1 + size:], "big")
    elif len(data) == size + 1 and data[0] in (2, 3):
        x = int.from_bytes(data[1:], "big")
        y = pow((x * x * x + a * x + b) % p, (p + 1) // 4, p)
        if y % 2 != data[0] - 2:
            y = p - y
    else:
        raise Invalid("ECDSA: bad public key encoding")
    if not (0 <= x < p and 0 <= y < p) or (y * y - (x * x * x + a * x + b)) % p:
        raise Invalid("ECDSA: public key is not on %s" % name)
    return (x, y, 1)


def ecdsa_verify(curve, pub, digest, sig_der):
    name, p, a, b, gx, gy, n = curve
    parts = der_exact(sig_der).kids()
    if len(parts) != 2:
        return False
    r, s = der_int(parts[0]), der_int(parts[1])
    if not (0 < r < n and 0 < s < n):
        return False
    e = int.from_bytes(digest, "big")
    if len(digest) * 8 > n.bit_length():
        e >>= len(digest) * 8 - n.bit_length()
    w = pow(s, -1, n)
    u1, u2 = e * w % n, r * w % n
    G, Q = (gx, gy, 1), ec_point(curve, pub)
    GQ = _jac_add(G, Q, p, a)
    R = (0, 1, 0)
    for i in range(max(u1.bit_length(), u2.bit_length()) - 1, -1, -1):
        R = _jac_double(R, p, a)
        bit = ((u1 >> i) & 1) | (((u2 >> i) & 1) << 1)
        if bit:
            R = _jac_add(R, (G, Q, GQ)[bit - 1], p, a)
    if R[2] == 0:
        return False
    x = R[0] * pow(R[2] * R[2] % p, -1, p) % p
    return x % n == r


def rsa_verify(n, e, hash_name, digest, sig):
    k = (n.bit_length() + 7) // 8
    if len(sig) != k or n.bit_length() < 2048:
        return False
    s = int.from_bytes(sig, "big")
    if s >= n:
        return False
    t = DIGEST_INFO[hash_name] + digest
    want = b"\x00\x01" + b"\xff" * (k - 3 - len(t)) + b"\x00" + t
    return hmac.compare_digest(pow(s, e, n).to_bytes(k, "big"), want)


def signature_ok(key, alg_oid, message, sig):
    if alg_oid not in HASHES:
        raise Invalid("unsupported signature algorithm %s" % alg_oid)
    kind, hname = HASHES[alg_oid]
    digest = hashlib.new(hname, message).digest()
    if kind == "ec" and key[0] == "ec":
        if key[1] not in CURVES:
            raise Invalid("unsupported curve %s" % key[1])
        return ecdsa_verify(CURVES[key[1]], key[2], digest, sig)
    if kind == "rsa" and key[0] == "rsa":
        return rsa_verify(key[1], key[2], hname, digest, sig)
    raise Invalid("signature algorithm %s does not match a %s key" % (alg_oid, key[0]))


def auth_list(e):
    out = {}
    for item in e.kids():
        if item.cls != 2 or not item.cons:
            raise Invalid("KeyDescription: malformed authorization list")
        if item.num in out:
            raise Invalid("KeyDescription: tag %d repeated" % item.num)
        out[item.num] = der_exact(item.body)
    return out


def parse_key_description(data):
    kd = der_exact(data).kids()
    if len(kd) < 8:
        raise Invalid("KeyDescription: too few fields")
    sw, hw = auth_list(kd[6]), auth_list(kd[7])
    return {"version": der_int(kd[0]), "attestation_level": der_int(kd[1]), "keymint_level": der_int(kd[3]),
            "challenge": der_octets(kd[4]), "sw": sw, "hw": hw}


def parse_app_id(data):
    parts = der_exact(data).kids()
    if len(parts) != 2:
        raise Invalid("attestationApplicationId: expected package infos and signature digests")
    pkgs = [(der_octets(x.kids()[0]).decode("utf-8", "replace"), der_int(x.kids()[1])) for x in parts[0].kids()]
    digests = [der_octets(x).hex() for x in parts[1].kids()]
    return pkgs, digests


def verify_attestation(rep, rid, folder, receipt, canon_bytes, record, trusted_roots):
    """Checks attestation.json. Returns "google" (valid, Google root, verified device), "weak" (valid but with a
    reported limitation), None (absent) or "fail"."""
    path = os.path.join(folder, "attestation.json")
    P = lambda st, name, detail="": rep.add("provenance", st, name, detail, rid)
    if not os.path.isfile(path):
        return None
    try:
        att = strict_loads(read_bytes(path, 256 << 10), "attestation.json")
        if not isinstance(att, dict):
            raise Invalid("attestation.json must be an object")
        exact_keys(att, ["format", "record_sha256", "signed_file", "signature_algorithm", "signature_der_base64",
                         "strongbox_requested", "certificate_chain_der_base64"], [], "attestation.")
        if att["format"] != ATTESTATION_FORMAT or att["signed_file"] != "receipt.canonical.json" \
                or att["signature_algorithm"] != "SHA256withECDSA":
            raise Invalid("attestation.json: unknown format, signed file or algorithm")
        if att["record_sha256"] != record:
            raise Invalid("attestation.json names a different record_sha256")
        chain_b64 = need(att, "certificate_chain_der_base64", "list", "attestation.")
        if not 2 <= len(chain_b64) <= MAX_CHAIN or not all(isinstance(c, str) for c in chain_b64):
            raise Invalid("attestation.json: the certificate chain must hold 2 to %d certificates" % MAX_CHAIN)
        try:
            chain_der = [base64.b64decode(c, validate=True) for c in chain_b64]
            sig = base64.b64decode(need(att, "signature_der_base64", "str", "attestation."), validate=True)
        except (ValueError, TypeError):
            raise Invalid("attestation.json: invalid base64")
        certs = [parse_cert(c) for c in chain_der]

        # 1. The chain: every certificate signed by the next, ending at a pinned root.
        for k in range(len(certs) - 1):
            if certs[k]["issuer"] != certs[k + 1]["subject"]:
                raise Invalid("certificate %d is not issued by certificate %d" % (k, k + 1))
            if not signature_ok(certs[k + 1]["key"], certs[k]["sig_alg"], certs[k]["tbs"], certs[k]["sig"]):
                raise Invalid("certificate %d: signature by certificate %d does not verify" % (k, k + 1))
        root = certs[-1]
        root_id = hashlib.sha256(root["spki"]).hexdigest()
        if root_id not in trusted_roots:
            raise Invalid("the chain ends at a root that is not a pinned attestation root (public key %s...)"
                          % root_id[:16])
        if root["issuer"] != root["subject"] or not signature_ok(root["key"], root["sig_alg"], root["tbs"], root["sig"]):
            raise Invalid("the root certificate is not validly self-signed")
        when = datetime.datetime.strptime(receipt.get("timestamp_utc", ""), "%Y-%m-%dT%H:%M:%SZ") \
            if valid_timestamp(receipt.get("timestamp_utc")) else None
        if when is None:
            raise Invalid("the receipt has no valid timestamp to check certificate validity against")
        for k, c in enumerate(certs[1:], 1):
            if not c["not_before"] <= when <= c["not_after"]:
                raise Invalid("certificate %d was not valid at the receipt's time %s" % (k, receipt["timestamp_utc"]))
        P("PASS", "attestation chain", "%d certificates, each signature verified here, ending at %s; issuing "
          "certificates valid at the receipt's time" % (len(certs), trusted_roots[root_id]))

        # 2. The attested key and what the secure hardware says about it.
        leaf = certs[0]
        if KEY_DESCRIPTION_OID not in leaf["ext"]:
            raise Invalid("the leaf certificate has no key attestation extension")
        if any(KEY_DESCRIPTION_OID in c["ext"] for c in certs[1:]):
            raise Invalid("a certificate above the leaf carries a key attestation extension")
        kd = parse_key_description(leaf["ext"][KEY_DESCRIPTION_OID])
        if kd["challenge"] != bytes.fromhex(record):
            raise Invalid("the attestation challenge is not this receipt's record_sha256")
        level = kd["attestation_level"]
        if level not in (1, 2) or kd["keymint_level"] != level:
            raise Invalid("the key is not attested by secure hardware (level %s)"
                          % SECURITY_LEVELS.get(level, level))
        hw = kd["hw"]
        if 702 not in hw or der_int(hw[702]) != 0:
            raise Invalid("the key was not generated inside the secure hardware (origin is not GENERATED)")
        if 2 not in hw or der_int(hw[2]) != 3:
            raise Invalid("the attested key is not an EC key")
        if leaf["key"][0] != "ec" or leaf["key"][1] != "1.2.840.10045.3.1.7":
            raise Invalid("the attested key is not P-256")
        if not ecdsa_verify(CURVES[leaf["key"][1]], leaf["key"][2], hashlib.sha256(canon_bytes).digest(), sig):
            raise Invalid("the signature over receipt.canonical.json does not verify with the attested key")
        P("PASS", "hardware-attested signature", "the attested key signed receipt.canonical.json (verified here); "
          "the key was generated inside %s for exactly this receipt (attestation challenge = record_sha256)"
          % SECURITY_LEVELS[level])

        # 3. Which app, and the device's boot state (both reported by the attestation; see the limits).
        weak = []
        app = kd["sw"].get(709) or hw.get(709)
        if app is None:
            raise Invalid("the attestation does not name the app")
        pkgs, digests = parse_app_id(der_octets(app))
        names = sorted(set(n for n, _ in pkgs))
        if names != [APP_PACKAGE]:
            raise Invalid("the attested app is %s, not %s" % (", ".join(names) or "unnamed", APP_PACKAGE))
        if set(digests) & APP_SIGNING_CERT_SHA256 and len(set(digests)) == 1:
            P("PASS", "attested app", "%s, signed with the SharkByte Studio signing certificate %s..."
              % (APP_PACKAGE, digests[0][:16]))
        else:
            weak.append("unrecognised signer")
            P("WARN", "attested app", "%s, but signed with certificate(s) %s, not the known SharkByte Studio "
              "signing certificate: a different build of the app" % (APP_PACKAGE, ", ".join(d[:16] + "..." for d in digests)))
        if 704 in hw:
            rot = hw[704].kids()
            locked = rot[1].body == b"\xff"
            state = BOOT_STATES.get(der_int(rot[2]), "unknown")
            if locked and state == "Verified":
                P("PASS", "device boot state", "bootloader locked, verified boot state Verified (attested by %s)"
                  % SECURITY_LEVELS[level])
            else:
                weak.append("device not verified")
                P("WARN", "device boot state", "bootloader %s, verified boot state %s: the operating system that "
                  "reported the app identity is not verified" % ("locked" if locked else "UNLOCKED", state))
        else:
            weak.append("no root of trust")
            P("WARN", "device boot state", "the attestation carries no root of trust")
        if 701 in kd["sw"]:
            created = datetime.datetime(1970, 1, 1) + datetime.timedelta(milliseconds=der_int(kd["sw"][701]))
            P("INFO", "key created", "%sZ by the device clock (receipt time %s)"
              % (created.replace(microsecond=0).isoformat(), receipt.get("timestamp_utc")))
        serials = [format(c["serial"], "x") for c in certs]
        rep.attestation_serials.extend(serials)
        if root_id not in GOOGLE_ROOT_SPKI_SHA256:
            weak.append("non-Google root")
        return "weak" if weak else "google"
    except Invalid as e:
        P("FAIL", "attestation", str(e))
        return "fail"
    except (ValueError, IndexError, KeyError, TypeError, OSError) as e:
        P("FAIL", "attestation", "malformed attestation: %s: %s" % (type(e).__name__, e))
        return "fail"


def safe_path(root, rel):
    if not rel or rel.startswith(("/", "\\")) or "\\" in rel or ":" in rel or any(p in ("", ".", "..") for p in rel.split("/")):
        raise Invalid("unsafe path in manifest: %r" % rel)
    return os.path.join(root, *rel.split("/"))


def read_bytes(path, limit=MAX_FILE_BYTES):
    if os.path.getsize(path) > limit:
        raise Invalid("%s is larger than %d bytes" % (os.path.basename(path), limit))
    with open(path, "rb") as f:
        return f.read()


def check_manifest(rep, root):
    I = lambda st, name, detail="": rep.add("integrity", st, name, detail)
    path = os.path.join(root, "MANIFEST.sha256")
    if not os.path.isfile(path):
        I("FAIL", "MANIFEST.sha256", "missing")
        return
    listed = {}
    for line in read_bytes(path).decode("utf-8", "replace").split("\n"):
        if not line:
            continue
        m = re.match(r"^([0-9a-f]{64})  (.+)$", line)
        if not m:
            I("FAIL", "MANIFEST.sha256", "malformed line %r" % line[:60])
            return
        if m.group(2) in listed:
            I("FAIL", "MANIFEST.sha256", "file listed twice: %s" % m.group(2))
            return
        listed[m.group(2)] = m.group(1)
    present = set()
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d != "__pycache__"]
        for f in filenames:
            rel = os.path.relpath(os.path.join(dirpath, f), root).replace(os.sep, "/")
            if rel != "MANIFEST.sha256":
                present.add(rel)
    bad = []
    for name, digest in sorted(listed.items()):
        full = safe_path(root, name)
        if not os.path.isfile(full):
            bad.append("missing " + name)
        elif hashlib.sha256(read_bytes(full)).hexdigest() != digest:
            bad.append("changed " + name)
    unlisted = sorted(present - set(listed))
    if bad or unlisted:
        I("FAIL", "MANIFEST.sha256", "; ".join(bad + ["unlisted " + u for u in unlisted])[:300])
    else:
        I("PASS", "MANIFEST.sha256", "all %d files listed exactly once and unchanged since the manifest was written" % len(listed))


def verify_receipt_folder(rep, root, entry, brute, brute_max):
    rid = entry["id"]
    folder = safe_path(root, entry["dir"].rstrip("/"))
    I = lambda st, name, detail="": rep.add("integrity", st, name, detail, rid)
    receipt = strict_loads(read_bytes(os.path.join(folder, "receipt.json")), "receipt.json")
    if not isinstance(receipt, dict):
        raise Invalid("receipt.json must be an object")
    canon_bytes = read_bytes(os.path.join(folder, "receipt.canonical.json"))
    canon = strict_loads(canon_bytes, "receipt.canonical.json")
    record = need(receipt, "record_sha256", "hex", "")
    if hashlib.sha256(canon_bytes).hexdigest() != record:
        I("FAIL", "seal", "SHA-256(receipt.canonical.json) != record_sha256")
        return
    body = dict((k, v) for k, v in receipt.items() if k != "record_sha256")
    if canon != body or "record_sha256" in canon:
        I("FAIL", "seal", "receipt.json says something other than the sealed canonical bytes")
        return
    if canonical(body).encode("utf-8") != canon_bytes:
        # Not a security property (the seal is unkeyed); reported so formatting drift is visible.
        I("WARN", "canonical form", "canonical bytes are not byte-identical to this verifier's Java-format emulation")
    if entry.get("record_sha256") != record:
        I("FAIL", "seal", "bundle.json lists a different record_sha256")
        return
    I("PASS", "seal", "SHA-256(canonical bytes) = record_sha256 = %s...; canonical form reproduced byte for byte. "
      "Unkeyed: shows the receipt was not edited without resealing, nothing more" % record[:16])
    rep.attested[rid] = verify_attestation(rep, rid, folder, receipt, canon_bytes, record, rep.trusted_roots)
    if entry.get("has_attestation") is True and rep.attested[rid] is None:
        rep.add("provenance", "FAIL", "attestation", "bundle.json says this receipt is attested but "
                "attestation.json is missing", rid)
        rep.attested[rid] = "fail"

    src_path = os.path.join(folder, "source.sb")
    source = None
    if os.path.isfile(src_path):
        try:
            source = read_bytes(src_path, FMPS_MAX_SOURCE_BYTES).decode("utf-8")   # each parser applies its own limit
        except UnicodeDecodeError:
            raise Invalid("source.sb is not valid UTF-8")
    want_src = receipt.get("source_sha256")
    S = lambda st, name, detail="": rep.add("state", st, name, detail, rid)
    if want_src is not None:
        need(receipt, "source_sha256", "hex", "")
        if source is None or hashlib.sha256(source.encode("utf-8")).hexdigest() != want_src:
            S("FAIL", "source hash", "source.sb missing or does not match source_sha256")
            return
        S("PASS", "source hash", "SHA-256(source.sb) = source_sha256")

    schema = need(receipt, "schema", "str", "")
    if schema in ("sharkbyte.scale.v1", "sharkbyte.scale.v2"):
        verify_scale(rep, rid, receipt, source, brute, brute_max)
    elif schema == "sharkbyte.quantum.v1":
        verify_dense(rep, rid, receipt, source)
    elif schema == "sharkbyte.frontier30.v1":
        verify_frontier(rep, rid, receipt, source)
    elif schema == FMPS_SCHEMA:
        verify_frontier_mps(rep, rid, receipt, source)
    elif schema in ("sharkbyte.run.v1", "sharkbyte.hybrid.v1"):
        S("SKIP", "re-execution", "no second SharkVM here: only the seal and source hash are checked")
    elif "lucid" in schema:
        S("SKIP", "re-integration", "the ODE is not re-integrated here: only the seal is checked")
    else:
        S("FAIL", "schema", "unknown receipt schema %r" % schema)


def verify_bundle(root, brute=False, brute_max=DEFAULT_BRUTE_MAX, color=False, quiet=False,
                  attestation_status=None, trusted_roots=None):
    rep = Report(color)
    rep.quiet = quiet
    rep.trusted_roots = dict(GOOGLE_ROOT_SPKI_SHA256 if trusted_roots is None else trusted_roots)
    check_manifest(rep, root)
    receipts = []
    try:
        bundle = strict_loads(read_bytes(os.path.join(root, "bundle.json")), "bundle.json")
        if not isinstance(bundle, dict) or bundle.get("schema") != "sharkbyte.proof_bundle.v1":
            raise Invalid("bundle.json has an unknown schema")
        entries = need(bundle, "receipts", "list", "bundle.")
        seen = set()
        for e in entries:
            if not isinstance(e, dict):
                raise Invalid("bundle.json receipts must be objects")
            for key in ("id", "dir", "record_sha256"):
                need(e, key, "hex" if key == "record_sha256" else "str", "bundle.receipts[].")
            if e["dir"] in seen:
                raise Invalid("bundle.json lists %s twice" % e["dir"])
            seen.add(e["dir"])
            receipts.append(e)
        on_disk = set()
        rdir = os.path.join(root, "receipts")
        if os.path.isdir(rdir):
            on_disk = set("receipts/%s/" % d for d in os.listdir(rdir))
        if on_disk != seen:
            raise Invalid("receipt folders on disk and in bundle.json differ")
        rep.add("integrity", "PASS", "bundle.json", "%d receipt(s), every folder listed exactly once" % len(receipts))
    except (Invalid, OSError) as e:
        rep.add("integrity", "FAIL", "bundle.json", str(e))
        receipts = []
    except Exception as e:
        rep.add("integrity", "FAIL", "bundle.json", "%s: %s" % (type(e).__name__, e))
        receipts = []
    for e in receipts:
        if not quiet:
            print("\n%s%s%s" % (BOLD if color else "", e["id"], RESET if color else ""))
        try:
            verify_receipt_folder(rep, root, e, brute, brute_max)
        except Invalid as err:
            rep.add("state", "FAIL", "receipt rejected", str(err), e["id"])
        except (OSError, CapExceeded, MemoryError, RecursionError) as err:
            rep.add("state", "FAIL", "receipt rejected", "%s: %s" % (type(err).__name__, err), e["id"])
    if rep.attestation_serials:
        if attestation_status is None:
            rep.add("provenance", "INFO", "certificate revocation", "not checked offline: rerun with "
                    "--attestation-status FILE (from https://android.googleapis.com/attestation/status)")
        else:
            entries = attestation_status.get("entries") if isinstance(attestation_status, dict) else None
            if not isinstance(entries, dict):
                rep.add("provenance", "FAIL", "certificate revocation", "the status file has no 'entries' object")
            else:
                hit = sorted(set(x for x in rep.attestation_serials if x in entries))
                if hit:
                    rep.add("provenance", "FAIL", "certificate revocation", "revoked certificate(s): " + ", ".join(hit))
                else:
                    rep.add("provenance", "PASS", "certificate revocation", "no certificate in any chain is on the "
                            "status list (%d entries)" % len(entries))
    attested = [r for r, v in rep.attested.items() if v in ("google", "weak")]
    if attested:
        rep.add("provenance", "INFO", "what the attestation shows",
                "a key generated in the phone's secure hardware, for the app named above, signed these exact "
                "receipt bytes. It does not authenticate the computation or the timings: those are as trustworthy "
                "as that app build and the device it ran on, and the signing certificate is only as safe as its key")
    if len(attested) < len(rep.attested) or not rep.attested:
        rep.add("provenance", "INFO", "authenticated execution",
                "NOT ESTABLISHED for receipts without a valid attestation: every check above can be satisfied by "
                "a receipt computed without running the app")
    return rep


def verdicts(rep):
    def v(cat):
        checks = [c for c in rep.checks if c["category"] == cat]
        if any(c["status"] == "FAIL" for c in checks):
            return "FAIL"
        if not any(c["status"] == "PASS" for c in checks):
            return "NOT CHECKED"
        if cat == "state":
            unreplayed = sorted(set(c["receipt"] for c in checks if c["status"] == "SKIP" and c["name"] == "independent replay"))
            if unreplayed:
                return "PARTIAL (%d receipt(s) not independently replayed)" % len(unreplayed)
        return "PASS"
    signer = provenance_verdict(rep)
    out = {"receipt_integrity": v("integrity"), "state_correctness": v("state"),
           "numerical_assurance": v("numerical"),
           "performance_claims": "INCONSISTENT" if v("performance") == "FAIL" else
           ("SELF-REPORTED, CONSISTENT" if v("performance") == "PASS" else "NOT CHECKED"),
           "signer_identity": signer,
           # Kept under its historical key: before 2.3 this verdict carried the signer result. Execution itself
           # is never observed by this verifier, so the value is the signer result, labelled as such.
           "execution_provenance": signer}
    return out


def provenance_verdict(rep):
    states = list(rep.attested.values())
    if any(c["category"] == "provenance" and c["status"] == "FAIL" for c in rep.checks):
        return "FAIL"
    good = sum(1 for v in states if v == "google")
    weak = sum(1 for v in states if v == "weak")
    if not states or good + weak == 0:
        return "NOT ESTABLISHED"
    label = "HARDWARE-ATTESTED SIGNER" if weak == 0 else "ATTESTED SIGNER WITH WARNINGS"
    return "%s (%d of %d receipts)" % (label, good + weak, len(states))


def main(argv=None):
    global FMPS_REPLAY_MAX_BOND, FMPS_REPLAY_SECONDS
    ap = argparse.ArgumentParser(description=DESCRIPTION)
    ap.add_argument("--bundle", default=os.path.dirname(os.path.abspath(__file__)), help="bundle folder (default: this file's folder)")
    ap.add_argument("--brute", action="store_true", help="brute-force re-simulate small runs over the whole register")
    ap.add_argument("--brute-max", type=int, default=DEFAULT_BRUTE_MAX,
                    help="largest independently computed support to brute-force (default 2^20, at most 2^22)")
    ap.add_argument("--json", action="store_true", help="print a JSON summary instead of text")
    ap.add_argument("--mps-bond", type=int, default=FMPS_REPLAY_MAX_BOND,
                    help="bond cap of this verifier's own MPS replay for frontier_mps receipts (default %(default)s, at most 256)")
    ap.add_argument("--mps-seconds", type=float, default=FMPS_REPLAY_SECONDS,
                    help="time limit per frontier_mps replay in seconds (default %(default)s)")
    ap.add_argument("--attestation-status", metavar="FILE",
                    help="Google's attestation revocation list (https://android.googleapis.com/attestation/status)")
    args = ap.parse_args(argv)
    if not 2 <= args.mps_bond <= FMPS_HARD_MAX_BOND or not 1 <= args.mps_seconds <= 86400:
        ap.error("--mps-bond must be 2..256 and --mps-seconds 1..86400")
    FMPS_REPLAY_MAX_BOND, FMPS_REPLAY_SECONDS = args.mps_bond, args.mps_seconds
    if not 1 <= args.brute_max <= HARD_BRUTE_MAX:
        ap.error("--brute-max must be between 1 and %d" % HARD_BRUTE_MAX)
    color = sys.stdout.isatty() and not os.environ.get("NO_COLOR") and not args.json
    if not args.json:
        print("%sSharkByte proof bundle verifier %s%s  (independent Python %s, stdlib only)"
              % (BOLD if color else "", VERIFIER_VERSION, RESET if color else "", sys.version.split()[0]))
        print("\nbundle")
    status = None
    if args.attestation_status:
        try:
            status = strict_loads(read_bytes(args.attestation_status, 64 << 20), "attestation status")
        except (Invalid, OSError) as e:
            ap.error("cannot read --attestation-status: %s" % e)
    rep = verify_bundle(os.path.abspath(args.bundle), args.brute, args.brute_max, color, quiet=args.json,
                        attestation_status=status)
    v = verdicts(rep)
    failed = len(rep.failed())
    if args.json:
        print(json.dumps({"verifier_version": VERIFIER_VERSION, "verdicts": v, "failed": failed,
                          "checks": rep.checks}, indent=2, sort_keys=True))
    else:
        print("\nVerdicts")
        print("  receipt integrity     %s   (unkeyed SHA-256: detects edits made without resealing)" % v["receipt_integrity"])
        print("  state correctness     %s   (recomputed independently from source.sb)" % v["state_correctness"])
        if v["numerical_assurance"] != "NOT CHECKED":
            print("  numerical assurance   %s   (error accounting and contraction record; floating point is not exact)"
                  % v["numerical_assurance"])
        print("  performance claims    %s" % v["performance_claims"])
        print("  signer identity       %s   (%s)" % (v["signer_identity"],
              "no valid hardware attestation; SHA-256 is not proof of execution"
              if v["signer_identity"] in ("NOT ESTABLISHED", "FAIL") else
              "who signed, not proof of the computation or its timings"))
        print("  execution provenance  NOT OBSERVED   (no verifier sees the computation run; the line above is about "
              "who signed)")
        print("\n%s" % ("NO CHECK FAILED" if not failed else "%d CHECK(S) FAILED" % failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
