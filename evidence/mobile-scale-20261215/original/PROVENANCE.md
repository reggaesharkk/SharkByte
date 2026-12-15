# Original 2^34 Scale Lab proof bundle (preserved unchanged)

Every file in `bundle/` is byte-for-byte the content of the proof bundle the
owner exported from SharkByte Studio Mobile 0.5.0-alpha and uploaded on 2026-12-15:

- uploaded archive: `sharkbyte-proof-scale-285bdb45.zip`,
  SHA-256 `3d5b37e11b6c7e41e1f1e23af49cb15a8bf1823cffe1f04f7cce25d10196bd4a` (archive not committed)
- receipt: `bundle/receipts/scale-285bdb45/`, `record_sha256`
  `285bdb45abc24353ba0ab150ae53e180d9194114b27a279a2138964778a699fd`
- `bundle/bundle.json` and `bundle/README.txt` give the exporting device as reported by Android:
  motorola edge 60 fusion, Android 17, 8 CPU cores
- `bundle/verify.py` and `bundle/report.html` are the 0.5.0-alpha verifiers that shipped in the bundle. Hostile
  testing later showed they accept forged, resealed receipts (see `../hostile/`), so they are kept
  for the record and must not be used to judge a receipt.

`bundle/MANIFEST.sha256` still matches: `cd bundle && sha256sum -c MANIFEST.sha256`. These files are marked `-text` in
`.gitattributes` so Git never rewrites their bytes.

What this receipt does and does not establish is in `../README.md`.
