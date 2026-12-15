SharkByte Studio proof bundle
=============================

1 receipt(s), exported 2026-12-15T10:55:05Z from SharkByte Studio 0.7.0-alpha
on motorola edge 60 fusion (Android 17, 8 CPU cores).

Don't take our word for it. Check it yourself in any of three ways:

1. Open report.html in any browser (phone or computer, works offline).
   It re-computes every seal with its own SHA-256 and re-simulates the
   quantum circuits from their source with its own simulator.

2. Run the independent Python verifier (standard library only, no network):

       python3 verify.py
       python3 verify.py --brute    # also re-simulate Scale Lab runs up to 2^20 amplitudes one by one

3. Check the hashes with standard tools:

       sha256sum -c MANIFEST.sha256
       sha256sum receipts/*/receipt.canonical.json   # each equals that receipt's record_sha256

What is in each receipts/<id>/ folder
  receipt.json             the receipt as the app stored it
  receipt.canonical.json   the exact bytes that were hashed into record_sha256
  source.sb                the SharkByte program that produced it (if any)
  attestation.json         a signature over receipt.canonical.json by a key made
                           inside this phone's secure hardware, with its Android
                           Key Attestation certificate chain (if the phone made one)

Scope
  - A seal shows the receipt was not changed after it was made. It is an
    integrity check, not a signature.
  - attestation.json, when present, shows that a key generated in secure
    hardware, for this app's package and signing certificate, on a device
    whose attestation chains to Google's root, signed this exact receipt. It
    does not authenticate the computation or its timings, and offline it
    cannot check revocation (verify.py --attestation-status FILE can).
  - Everything is CPU simulation. No quantum hardware is used.
  - Scale Lab sources are the SharkByte repo file
    examples/frontier_sparse_40_131072.sb plus the listed extra h gates.
    Its billions of amplitudes are exact because that circuit splits into
    independent parts; a general 40-qubit circuit could not be simulated
    this way.
  - Classical SharkVM, hybrid and Lucid ODE receipts are seal-checked only.
