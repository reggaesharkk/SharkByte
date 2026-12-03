"""Index or assemble an offline reviewer bundle without creating a release."""
import argparse
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import tarfile

ROOT = Path(__file__).resolve().parents[1]
INDEX = "evidence/rust-quantum-phase10/review-artifact-manifest.json"
BASE = "a8bb98ef26f96c5e2eb22a964dc5f1c2c6936d3c"
BASE_TREE = "d067de6bb086dfe668d975e40aaed2bc64a8c9d9"

PREFIXES = ("evidence/rust-quantum", "evidence/h4-", "research/clifford-",
            "research/exact-integer-verifier/", "native/sharkbyte-rust/", "sharkbyte_alpha/")
FILTERS = (
    r"docs/(?:rust-quantum|rust-batch|rust-clifford|phase10-|clifford-|compact-clifford|"
    r"quantum-exact|native-backend|sharkbyte-native-release)",
    r"tools/(?:audit_clifford|benchmark_(?:clifford|scw3|affine|rust_quantum|quantum_exact)|"
    r"clifford_|freeze_clifford|produce_clifford|phase10_|profile_scw3|replay_(?:clifford|scw3)|"
    r"verify_(?:clifford|rust_quantum|rust_complex|rust_h4|quantum_exact))",
    r"tests/test_(?:clifford|scw3|quantum_exact|rust_)",
    r"\.github/workflows/(?:clifford|scw3-|h4-software|rust-|quantum-exact|windows-bounded-job|"
    r"independent-quantum-validation|hadamard-foundations|bounded-support|certified-support)",
)
EXACT = {"LICENSE", "pyproject.toml", "BUILD_REQUIREMENTS.txt", "CLAIM_BOUNDARIES.md",
         "COMPATIBILITY.md", "INDEPENDENT_QUANTUM_VALIDATION.md"}


def require(ok, diagnosis):
    if not ok:
        raise ValueError(diagnosis)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def canonical(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("ascii")


def wanted(p):
    return p != INDEX and (p in EXACT or p.startswith(PREFIXES) or
                           any(re.match(rule, p) for rule in FILTERS))


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def generate():
    require(git("rev-parse", f"{BASE}^{{tree}}").decode().strip() == BASE_TREE,
            "pinned Phase 9 parent tree differs")
    matches = []
    for row in git("ls-files", "--stage", "-z").split(b"\0"):
        if not row:
            continue
        meta, raw = row.split(b"\t", 1)
        path = os.fsdecode(raw)
        if not wanted(path):
            continue
        mode, object_id, stage = meta.decode("ascii").split()
        require(stage == "0" and mode in ("100644", "100755"), f"not a regular stage-zero file: {path}")
        data = git("cat-file", "blob", object_id)
        require(data == (ROOT / path).read_bytes(), f"unstaged data in the review scope: {path}")
        matches.append({"path": path, "git_blob_sha1": object_id, "mode": mode,
                        "sha256": sha(data), "bytes": len(data)})
    require(len({row["path"] for row in matches}) == len(matches), "duplicate bundle path")
    require(len(matches) >= 100, "incomplete review scope")
    body = {"schema": "sharkbyte-clifford-offline-review-manifest/v1", "phase9_parent": BASE,
            "phase9_parent_tree": BASE_TREE, "files": sorted(matches, key=lambda m: m["path"]),
            "scope": "selected public research, provenance and verification sources/evidence; no executables, caches or registry activation"}
    return {**body, "manifest_sha256": sha(canonical(body))}


def load_index():
    raw = (ROOT / INDEX).read_bytes()
    manifest = json.loads(raw)
    body = {k: v for k, v in manifest.items() if k != "manifest_sha256"}
    require(manifest["manifest_sha256"] == sha(canonical(body)), "manifest self-hash mismatch")
    require(manifest["phase9_parent"] == BASE and manifest["phase9_parent_tree"] == BASE_TREE,
            "manifest reference differs")
    rows = manifest["files"]
    paths = [row["path"] for row in rows]
    require(paths == sorted(set(paths)), "manifest paths are not unique and ordered")
    for row in rows:
        path = row["path"]
        target = ROOT / path
        require(wanted(path) and not Path(path).is_absolute() and ".." not in Path(path).parts and
                not target.is_symlink() and target.resolve().is_relative_to(ROOT), "invalid bundle path")
        data = target.read_bytes()
        require(len(data) == row["bytes"] and sha(data) == row["sha256"], f"content mismatch: {path}")
        blob = hashlib.sha1(f"blob {len(data)}\0".encode("ascii") + data).hexdigest()
        require(blob == row["git_blob_sha1"], f"git identity mismatch: {path}")
        require(row["mode"] in ("100644", "100755"), f"unexpected path mode: {path}")
    return manifest, raw


def pack(output):
    manifest, raw = load_index()
    with output.open("xb") as sink, gzip.GzipFile(fileobj=sink, mode="wb", filename="", mtime=0) as z:
        with tarfile.open(fileobj=z, mode="w|", format=tarfile.PAX_FORMAT) as ar:
            for row in [*manifest["files"], {"path": INDEX, "mode": "100644"}]:
                relative = row["path"]
                data = raw if relative == INDEX else (ROOT / relative).read_bytes()
                if relative != INDEX:
                    require(sha(data) == row["sha256"], "file changed while packaging")
                item = tarfile.TarInfo("sharkbyte-clifford-offline-review/" + relative)
                item.size = len(data)
                item.mode = int(row["mode"], 8) & 0o777
                ar.addfile(item, io.BytesIO(data))
    with output.open("rb") as src:
        print("Bundle SHA-256:", hashlib.file_digest(src, "sha256").hexdigest())


def main():
    p = argparse.ArgumentParser(description=__doc__)
    s = p.add_subparsers(dest="action", required=True)
    g = s.add_parser("manifest")
    g.add_argument("--out", type=Path, required=True)
    s.add_parser("check")
    b = s.add_parser("pack")
    b.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    if args.action == "manifest":
        value = generate()
        with args.out.open("x", encoding="utf-8", newline="\n") as output:
            json.dump(value, output, sort_keys=True, indent=2)
            output.write("\n")
        print(f"Indexed {len(value['files'])} files")
    elif args.action == "check":
        value, _ = load_index()
        print(f"Verified {len(value['files'])} files: {value['manifest_sha256']}")
    else:
        pack(args.out)


if __name__ == "__main__":
    main()
