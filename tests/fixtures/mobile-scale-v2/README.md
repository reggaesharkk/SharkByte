# Scale Lab v2 receipts used as test fixtures

`bundle/` holds two `sharkbyte.scale.v2` receipts (2^20 and 2^32) produced by the app's own code
(`StudioViewModel` and `ScaleEngine`) in `ProofBundleTest`, running under Robolectric on a Linux
JVM in the development container on 2026-12-15. They did not run on a phone, and their timings
say nothing about phone performance. `bundle.json` and `MANIFEST.sha256` were trimmed to these two
receipts; the receipt folders are unchanged.

They exist so `tests/test_mobile_proof_verifier.py` can exercise the v2 enumeration fingerprint,
the partition record and the 2^20 full-register brute force.
