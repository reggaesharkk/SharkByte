"""Freeze an additive Phase 11 delta over the unchanged 264-file reviewer packet."""
import argparse
import gzip
import hashlib
import io
import json
from pathlib import Path
import tarfile

from tools import freeze_clifford_review as base

ROOT = base.ROOT
INDEX = "evidence/rust-quantum-phase11/review-delta.json"
PARENT = "697cf77a8ab744303866237ff5334cb7ddedfc54"
TREE = "15684c99ce6e7b7af696cf16f42f9ab64a4268dd"
EXPECTED_OLD_MANIFEST = "bb9dbe1272f0d89b00b0abc4d54ef47a9ddd3ded24e97bdd92cda0c22fed54b3"
PREFIXES = ("research/clifford-interface/", "research/clifford-phase11/",
            "evidence/rust-quantum-phase11/")

EXPLICIT = frozenset((
    "docs/rust-quantum-phase11-report.md",
    "tools/freeze_clifford_phase11.py",
    "tools/replay_scw3_phase11.py",
    "tools/replay_scw3_phase11_controls.py",
    "tools/profile_scw3_phase11.py",
))


def allowed(path):
    return path != INDEX and (path.startswith(PREFIXES) or path in EXPLICIT) and Path(
        path).suffix in {".py", ".lean", ".md", ".json", ".csv", ".gz", ".txt", ".sh"}


def row_for(path, mode):
    target = ROOT / path
    base.require(not target.is_symlink() and target.resolve().is_relative_to(ROOT)
                 and target.is_file(), f"invalid file: {path}")
    data = target.read_bytes()
    return {"path": path, "mode": mode, "bytes": len(data), "sha256": base.sha(data),
            "git_blob_sha1": hashlib.sha1(f"blob {len(data)}\0".encode("ascii") + data).hexdigest()}


def generate(paths):
    base.require(base.git("rev-parse", f"{PARENT}^{{tree}}").decode().strip() == TREE,
                 "Phase 10 tree does not match")
    base.require(paths and len(set(paths)) == len(paths), "empty or duplicate delta")
    entries = base.git("diff", "--cached", "--name-status", "-z", PARENT).decode().split("\0")[:-1]
    base.require(len(entries) % 2 == 0, "renames or malformed staging")
    staged = dict(zip(entries[1::2], entries[::2], strict=True))
    base.require(staged == {path: "A" for path in paths}, "delta does not match the additive staged set")
    rows = []
    for path in sorted(paths):
        base.require(allowed(path), f"path outside delta scope: {path}")
        meta = base.git("ls-files", "-s", "--", path).split(b"\t", maxsplit=1)[0].decode().split()
        mode, blob, index = meta
        base.require(mode in ("100644", "100755") and index == "0", f"invalid staged file: {path}")
        row = row_for(path, mode)
        base.require(row["git_blob_sha1"] == blob, f"unstaged content: {path}")
        rows.append(row)
    body = {"schema": "sharkbyte-phase11-review-delta/v1", "phase10_parent": PARENT,
            "phase10_tree": TREE, "prior_manifest_sha256": EXPECTED_OLD_MANIFEST, "files": rows}
    return body | {"manifest_sha256": base.sha(base.canonical(body))}


def load():
    old, old_bytes = base.load_index()
    base.require(old["manifest_sha256"] == EXPECTED_OLD_MANIFEST and len(old["files"]) == 264,
                 "changed Phase 10 manifest")
    current_bytes = (ROOT / INDEX).read_bytes()
    manifest = json.loads(current_bytes)
    body = {k: v for k, v in manifest.items() if k != "manifest_sha256"}
    base.require(base.sha(base.canonical(body)) == manifest["manifest_sha256"] and
                 body["schema"] == "sharkbyte-phase11-review-delta/v1" and
                 body["phase10_parent"] == PARENT and body["phase10_tree"] == TREE and
                 body["prior_manifest_sha256"] == EXPECTED_OLD_MANIFEST, "invalid delta manifest")
    paths = [row["path"] for row in body["files"]]
    historical = {row["path"] for row in old["files"]} | {base.INDEX}
    base.require(paths == sorted(set(paths)) and bool(paths), "bad delta file order")
    for row in body["files"]:
        p = row["path"]
        base.require(allowed(p) and p not in historical and not Path(p).is_absolute()
                     and ".." not in Path(p).parts and row["mode"] in ("100644", "100755")
                     and row_for(p, row["mode"]) == row, f"untrusted or changed delta path: {p}")
    return old, old_bytes, manifest, current_bytes


def pack(path, old, old_bytes, manifest, current_bytes):
    records = old["files"] + manifest["files"]
    with path.open("xb") as handle, gzip.GzipFile(fileobj=handle, mode="wb", filename="", mtime=0) as z:
        with tarfile.open(fileobj=z, mode="w|", format=tarfile.PAX_FORMAT) as archive:
            def put(relative, data, mode):
                entry = tarfile.TarInfo(f"sharkbyte-clifford-phase11-review/{relative}")
                entry.size = len(data)
                entry.mode = int(mode, 8) & 0o777
                archive.addfile(entry, io.BytesIO(data))
            for row in sorted(records, key=lambda f: f["path"]):
                raw = (ROOT / row["path"]).read_bytes()
                base.require(base.sha(raw) == row["sha256"], f"changed while packing: {row['path']}")
                put(row["path"], raw, row["mode"])
            put(base.INDEX, old_bytes, "100644")
            put(INDEX, current_bytes, "100644")
    with path.open("rb") as handle:
        print("SHA-256:", hashlib.file_digest(handle, "sha256").hexdigest())


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    make = sub.add_parser("manifest")
    make.add_argument("--out", type=Path, required=True)
    make.add_argument("paths", nargs="+")
    sub.add_parser("check")
    bundle = sub.add_parser("pack")
    bundle.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    if args.cmd == "manifest":
        value = generate(args.paths)
        with args.out.open("x", encoding="utf-8", newline="\n") as output:
            json.dump(value, output, indent=2, sort_keys=True)
            output.write("\n")
    else:
        components = load()
        if args.cmd == "check":
            delta = components[2]
            print(f"Verified 264 historical + {len(delta['files'])} additive content files")
            print(f"Delta SHA-256: {delta['manifest_sha256']}")
        else:
            pack(args.out, *components)


if __name__ == "__main__":
    main()
