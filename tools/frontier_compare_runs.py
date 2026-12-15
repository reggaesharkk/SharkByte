#!/usr/bin/env python3
"""Compare two Frontier MPS benchmark bundles workload by workload.

Pairs receipts by (source_sha256, budget) and reports, for the first receipt of each pair, whether the final
bonds and work counts match and the largest difference in the returned amplitudes and expectations. Timings are
ignored. Neither side is an oracle: this shows how far two platforms' floating-point results sit apart.

    python3 tools/frontier_compare_runs.py PHONE_BUNDLE CONTAINER_BUNDLE_OR_ZIP > out.md
"""
import json
import sys
import tempfile
import zipfile
from pathlib import Path


def bundle_root(path: Path, tmp: Path) -> Path:
    if path.is_file():
        with zipfile.ZipFile(path) as z:
            for n in z.namelist():
                if n.startswith("/") or ".." in Path(n).parts:
                    raise SystemExit("unsafe path in zip: %s" % n)
            z.extractall(tmp)
        path = tmp
    return next(p for p in sorted(path.rglob("bundle.json"))).parent


def load(root: Path) -> dict:
    out = {}
    for e in json.loads((root / "bundle.json").read_text(encoding="utf-8"))["receipts"]:
        rec = json.loads((root / e["dir"] / "receipt.json").read_text(encoding="utf-8"))
        if rec.get("schema") != "sharkbyte.frontier_mps.v1":
            continue
        out.setdefault((rec["source_sha256"], json.dumps(rec["execution"]["budget"], sort_keys=True)), rec)
    return out


def maxdiff(xs, ys) -> float:
    return max([abs(complex(x["re"], x["im"]) - complex(y["re"], y["im"])) for x, y in zip(xs, ys)] or [0.0])


def main() -> int:
    with tempfile.TemporaryDirectory() as t:
        a = load(bundle_root(Path(sys.argv[1]), Path(t) / "a"))
        b = load(bundle_root(Path(sys.argv[2]), Path(t) / "b"))
        print("| workload | budget bond | outcome (A / B) | same final bonds | same work count | max amplitude diff "
              "| max expectation diff | bound A | bound B |")
        print("|---|---|---|---|---|---|---|---|---|")
        for k in sorted(set(a) & set(b), key=lambda k: (a[k]["circuit"]["name"], a[k]["execution"]["budget"]["max_bond"])):
            p, c = a[k], b[k]
            pr, cr = p["result"], c["result"]
            if [x["bits"] for x in pr["amplitudes"]] != [y["bits"] for y in cr["amplitudes"]]:
                raise SystemExit("queried amplitudes differ for %s" % p["circuit"]["name"])
            outcome = pr["outcome"] if pr["outcome"] == cr["outcome"] else "%s / **%s**" % (pr["outcome"], cr["outcome"])
            print("| %s | %d | %s | %s | %s | %.1e | %.1e | %.2e | %.2e |" % (
                p["circuit"]["name"], p["execution"]["budget"]["max_bond"], outcome,
                "yes" if p["resources"]["final_bonds"] == c["resources"]["final_bonds"] else "**no**",
                "yes" if p["resources"]["work_complex_madds"] == c["resources"]["work_complex_madds"] else "no",
                maxdiff(pr["amplitudes"], cr["amplitudes"]), maxdiff(pr["expectations"], cr["expectations"]),
                p["error"]["truncation_bound"], c["error"]["truncation_bound"]))
        missing = sorted(set(a) ^ set(b))
        if missing:
            print("\n%d workload(s) present on one side only." % len(missing))
    return 0


if __name__ == "__main__":
    sys.exit(main())
