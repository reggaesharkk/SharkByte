"""Generate an offline v3 proposal with an explicitly pinned Rust worker."""
import argparse
from pathlib import Path
import sys

from tools import clifford_contract_v2 as v2
from tools import clifford_native as native
from tools import clifford_witness_binary as binary
from tools import clifford_witness_v3 as v3


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("request", type=Path)
    parser.add_argument("--worker", required=True, type=Path)
    parser.add_argument("--worker-sha256", required=True)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--format", choices=("json", "binary"), default="json")
    parser.add_argument("--timeout", type=float, default=30.0)
    args = parser.parse_args(argv)
    try:
        cert = native.make_certificate(v2.load_request(args.request), args.worker,
                                       args.worker_sha256, timeout=args.timeout)
        payload = binary.encode(cert) if args.format == "binary" else v3.canonical(cert) + b"\n"
        with args.output.open("xb") as sink:
            sink.write(payload)
    except (OSError, ValueError, RuntimeError, TypeError) as exc:
        print(f"native Clifford proposal refused: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
