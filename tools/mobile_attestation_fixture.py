#!/usr/bin/env python3
"""Synthetic Android Key Attestation chains for testing the SharkByte proof verifiers.

Builds a TEST root -> intermediate -> attested leaf chain (ECDSA P-256) in pure Python, with a KeyDescription
extension laid out as Android KeyMint writes it, and signs a real phone receipt's canonical bytes with the leaf
key. The test root is NOT one of Google's: the verifiers reject these chains unless a test adds the root's key
to their pinned set. Every key here is derived from a fixed seed, so the fixtures are reproducible; they prove
nothing about any device.

    python tools/mobile_attestation_fixture.py --case valid --out /tmp/attested
"""
import argparse
import base64
import copy
import datetime
import hashlib
import hmac
import json
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import mobile_proof_forge as forge  # noqa: E402

BASE = ROOT / "evidence" / "mobile-scale-20261215" / "v0.6.1" / "sharkbyte-proof-scale-1051110a"
BASE_RID = "scale-1051110a"
APP_PACKAGE = "com.sharkbyte.studio"
APP_SIGNING_CERT_SHA256 = "a5b8cbdd30ce009befaf2b9538a7e4caacd6f2c4d0b113a29e2020b19d2f5b37"

P = 0xffffffff00000001000000000000000000000000ffffffffffffffffffffffff
A = P - 3
N = 0xffffffff00000000ffffffffffffffffbce6faada7179e84f3b9cac2fc632551
G = (0x6b17d1f2e12c4247f8bce6e563a440f277037d812deb33a0f4a13945d898c296,
     0x4fe342e2fe1a7f9b8ee7eb4a7c0f9e162bce33576b315ececbb6406837bf51f5)


# ---------------------------------------------------------------- P-256 (affine; fixtures only, not constant time)
def _add(p1, p2):
    if p1 is None:
        return p2
    if p2 is None:
        return p1
    if p1[0] == p2[0] and (p1[1] + p2[1]) % P == 0:
        return None
    if p1 == p2:
        lam = (3 * p1[0] * p1[0] + A) * pow(2 * p1[1], -1, P) % P
    else:
        lam = (p2[1] - p1[1]) * pow(p2[0] - p1[0], -1, P) % P
    x = (lam * lam - p1[0] - p2[0]) % P
    return (x, (lam * (p1[0] - x) - p1[1]) % P)


def _mul(k, pt):
    out = None
    while k:
        if k & 1:
            out = _add(out, pt)
        pt = _add(pt, pt)
        k >>= 1
    return out


class Key:
    def __init__(self, seed):
        self.d = int.from_bytes(hashlib.sha256(b"sharkbyte-test-key:" + seed.encode()).digest(), "big") % (N - 1) + 1
        self.Q = _mul(self.d, G)

    def point(self):
        return b"\x04" + self.Q[0].to_bytes(32, "big") + self.Q[1].to_bytes(32, "big")

    def sign(self, message):
        """ECDSA-SHA256 with a deterministic nonce (HMAC of key and message); DER-encoded (r, s)."""
        e = int.from_bytes(hashlib.sha256(message).digest(), "big")
        k = int.from_bytes(hmac.new(self.d.to_bytes(32, "big"), message, hashlib.sha256).digest(), "big") % (N - 1) + 1
        r = _mul(k, G)[0] % N
        s = pow(k, -1, N) * (e + r * self.d) % N
        return seq(integer(r), integer(s))


# ---------------------------------------------------------------- DER
def tlv(tag, body):
    n = len(body)
    if n < 0x80:
        ln = bytes([n])
    else:
        b = n.to_bytes((n.bit_length() + 7) // 8, "big")
        ln = bytes([0x80 | len(b)]) + b
    return tag + ln + body


def seq(*parts):
    return tlv(b"\x30", b"".join(parts))


def set_of(*parts):
    return tlv(b"\x31", b"".join(sorted(parts)))


def integer(v, tag=b"\x02"):
    b = v.to_bytes(max(1, (v.bit_length() + 8) // 8), "big", signed=True)
    return tlv(tag, b)


def enum(v):
    return integer(v, b"\x0a")


def octets(b):
    return tlv(b"\x04", b)


def boolean(v):
    return tlv(b"\x01", b"\xff" if v else b"\x00")


def oid(dotted):
    parts = [int(x) for x in dotted.split(".")]
    out = bytearray([40 * parts[0] + parts[1]])
    for v in parts[2:]:
        chunk = [v & 0x7F]
        v >>= 7
        while v:
            chunk.append(0x80 | (v & 0x7F))
            v >>= 7
        out += bytes(reversed(chunk))
    return tlv(b"\x06", bytes(out))


def bits(b):
    return tlv(b"\x03", b"\x00" + b)


def explicit(num, body):
    """Context-specific constructed tag [num] (high tag numbers use the multi-byte form)."""
    if num < 31:
        tag = bytes([0xA0 | num])
    else:
        groups = []
        v = num
        while True:
            groups.append(v & 0x7F)
            v >>= 7
            if not v:
                break
        tag = bytes([0xBF]) + bytes([g | 0x80 for g in reversed(groups[1:])] + [groups[0]])
    return tlv(tag, body)


def gtime(dt):
    return tlv(b"\x18", dt.strftime("%Y%m%d%H%M%SZ").encode())


def name(cn):
    return seq(set_of(seq(oid("2.5.4.3"), tlv(b"\x0c", cn.encode()))))


ECDSA_SHA256 = seq(oid("1.2.840.10045.4.3.2"))
EC_P256 = seq(oid("1.2.840.10045.2.1"), oid("1.2.840.10045.3.1.7"))


def certificate(serial, issuer, subject, key, signer, not_before, not_after, extensions=()):
    tbs = seq(explicit(0, integer(2)), integer(serial), ECDSA_SHA256, name(issuer),
              seq(gtime(not_before), gtime(not_after)), name(subject), seq(EC_P256, bits(key.point())),
              *([explicit(3, seq(*extensions))] if extensions else []))
    return seq(tbs, ECDSA_SHA256, bits(signer.sign(tbs)))


def key_description(challenge, level=1, origin=0, package=APP_PACKAGE, digest=APP_SIGNING_CERT_SHA256,
                    locked=True, boot_state=0, created_ms=0):
    app_id = seq(set_of(seq(octets(package.encode()), integer(70))), set_of(octets(bytes.fromhex(digest))))
    sw = seq(explicit(701, integer(created_ms)), explicit(709, octets(app_id)))
    hw = seq(explicit(1, set_of(integer(2))), explicit(2, integer(3)), explicit(3, integer(256)),
             explicit(5, set_of(integer(4))), explicit(10, integer(1)), explicit(702, integer(origin)),
             explicit(704, seq(octets(b"\x11" * 32), boolean(locked), enum(boot_state), octets(b"\x22" * 32))),
             explicit(705, integer(170000)), explicit(706, integer(202612)))
    return seq(integer(400), enum(level), integer(400), enum(level), octets(challenge), octets(b""), sw, hw)


# ---------------------------------------------------------------- bundles
ROOT_KEY, INTER_KEY = Key("root"), Key("intermediate")
TEST_ROOT_SPKI_SHA256 = hashlib.sha256(seq(EC_P256, bits(ROOT_KEY.point()))).hexdigest()
CASES = {
    "valid": "a well-formed chain to the test root; TEE key, locked verified device, the SharkByte app and signer",
    "strongbox": "as valid, attested by StrongBox",
    "wrong-challenge": "the key's attestation challenge is another receipt's hash",
    "signature-other-bytes": "the attested key signed different bytes",
    "receipt-edited": "the receipt was edited and resealed after it was attested",
    "software-level": "the attestation comes from a software keystore, not secure hardware",
    "imported-key": "the key was imported into the keystore rather than generated inside it",
    "wrong-package": "the attested app is another package",
    "unknown-signer": "the SharkByte package, signed with a certificate other than the known one",
    "unlocked-device": "the device's bootloader is unlocked and verified boot is Unverified",
    "broken-chain": "the intermediate certificate was edited after it was signed",
    "expired-intermediate": "the intermediate certificate had expired at the receipt's time",
    "attestation-removed": "bundle.json says the receipt is attested, but attestation.json was removed",
}


def build(case, dst):
    dst = Path(dst)
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(BASE, dst)
    rdir = dst / "receipts" / BASE_RID
    if case == "receipt-edited":
        forge.reseal_bundle(dst, BASE_RID, lambda r: r.update(timestamp_utc="2026-12-15T10:24:50Z"))
        record = json.loads((BASE / "receipts" / BASE_RID / "receipt.json").read_text())["record_sha256"]
        canon = (BASE / "receipts" / BASE_RID / "receipt.canonical.json").read_bytes()
    else:
        record = json.loads((rdir / "receipt.json").read_text())["record_sha256"]
        canon = (rdir / "receipt.canonical.json").read_bytes()
    when = datetime.datetime(2026, 12, 15, 10, 23, 51)
    leaf_key = Key("leaf-" + case)
    kd = key_description(
        hashlib.sha256(b"another receipt").digest() if case == "wrong-challenge" else bytes.fromhex(record),
        level={"strongbox": 2, "software-level": 0}.get(case, 1),
        origin=2 if case == "imported-key" else 0,
        package="com.example.other" if case == "wrong-package" else APP_PACKAGE,
        digest="00" * 32 if case == "unknown-signer" else APP_SIGNING_CERT_SHA256,
        locked=case != "unlocked-device", boot_state=2 if case == "unlocked-device" else 0,
        created_ms=int((when - datetime.datetime(1970, 1, 1)).total_seconds() * 1000))
    root = certificate(1, "SharkByte TEST attestation root", "SharkByte TEST attestation root", ROOT_KEY, ROOT_KEY,
                       datetime.datetime(2025, 1, 1), datetime.datetime(2045, 1, 1))
    inter_end = datetime.datetime(2026, 12, 1) if case == "expired-intermediate" else datetime.datetime(2027, 6, 1)
    inter = certificate(0x5EED, "SharkByte TEST attestation root", "SharkByte TEST intermediate", INTER_KEY, ROOT_KEY,
                        datetime.datetime(2026, 1, 1), inter_end)
    if case == "broken-chain":
        i = inter.index(b"SharkByte TEST intermediate") + len("SharkByte TEST intermediat")
        inter = inter[:i] + b"E" + inter[i + 1:]
    leaf = certificate(1, "SharkByte TEST intermediate", "Android Keystore Key", leaf_key, INTER_KEY,
                       datetime.datetime(1970, 1, 1), datetime.datetime(2048, 1, 1),
                       [seq(oid("1.3.6.1.4.1.11129.2.1.17"), octets(kd))])
    if case == "broken-chain":
        # the leaf's issuer must still name the edited subject for the chain to be read at all
        leaf = certificate(1, "SharkByte TEST intermediatE", "Android Keystore Key", leaf_key, INTER_KEY,
                           datetime.datetime(1970, 1, 1), datetime.datetime(2048, 1, 1),
                           [seq(oid("1.3.6.1.4.1.11129.2.1.17"), octets(kd))])
    signed = canon + (b" " if case == "signature-other-bytes" else b"")
    att = {"format": "sharkbyte.android_key_attestation.v1", "record_sha256": record,
           "signed_file": "receipt.canonical.json", "signature_algorithm": "SHA256withECDSA",
           "signature_der_base64": base64.b64encode(leaf_key.sign(signed)).decode(),
           "strongbox_requested": case == "strongbox",
           "certificate_chain_der_base64": [base64.b64encode(c).decode() for c in (leaf, inter, root)]}
    if case != "attestation-removed":
        (rdir / "attestation.json").write_text(json.dumps(att, indent=2), encoding="utf-8", newline="\n")
    index = json.loads((dst / "bundle.json").read_text(encoding="utf-8"))
    for e in index["receipts"]:
        e["has_attestation"] = True
    (dst / "bundle.json").write_text(json.dumps(index, indent=2), encoding="utf-8", newline="\n")
    forge.render_report(dst, ROOT / "mobile/android/app/src/main/assets/proof/report.html", dst / "report.html")
    shutil.copyfile(ROOT / "mobile/android/app/src/main/assets/proof/verify.py", dst / "verify.py")
    names = sorted(str(p.relative_to(dst)).replace(os.sep, "/") for p in dst.rglob("*")
                   if p.is_file() and p.name != "MANIFEST.sha256")
    (dst / "MANIFEST.sha256").write_text(
        "".join("%s  %s\n" % (hashlib.sha256((dst / n).read_bytes()).hexdigest(), n) for n in names),
        encoding="utf-8", newline="\n")
    return {"inter_serial": format(0x5EED, "x")}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--case", choices=sorted(CASES), required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    build(a.case, a.out)
    print("wrote %s (%s); test root public key sha256 %s" % (a.out, CASES[a.case], TEST_ROOT_SPKI_SHA256))


if __name__ == "__main__":
    main()
