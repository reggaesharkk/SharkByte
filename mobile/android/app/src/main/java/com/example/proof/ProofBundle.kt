package com.example.proof

import com.example.engine.HashUtil
import com.example.ui.SavedReceipt
import org.json.JSONArray
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.util.zip.ZipEntry
import java.util.zip.ZipOutputStream

/** Where and on what a bundle was exported. Shown in the report; not part of any seal. */
data class BundleEnv(
    val appVersion: String,
    val device: String,
    val android: String,
    val cores: Int,
    val generatedUtc: String
)

/**
 * Builds a self-verifying proof bundle (zip):
 *
 *   README.txt
 *   report.html                     open in any browser: re-hashes and re-simulates everything offline
 *   verify.py                       independent Python verifier (stdlib only)
 *   bundle.json                     index of receipts and the export environment
 *   receipts/<id>/receipt.json      the receipt exactly as stored
 *   receipts/<id>/receipt.canonical.json   the exact bytes whose SHA-256 is record_sha256
 *   receipts/<id>/source.sb         the program that produced it (when there is one)
 *   receipts/<id>/attestation.json  hardware key attestation over the canonical bytes (when the device made one)
 *   MANIFEST.sha256                 SHA-256 of every file above (`sha256sum -c MANIFEST.sha256`)
 */
object ProofBundle {

    const val DATA_PLACEHOLDER = "__SHARKBYTE_BUNDLE_DATA__"

    fun fileName(receipts: List<SavedReceipt>, generatedUtc: String): String {
        val stamp = generatedUtc.replace(Regex("[^0-9]"), "").take(14)
        return if (receipts.size == 1) "sharkbyte-proof-${safe(receipts[0].id)}.zip"
        else "sharkbyte-proof-${receipts.size}-receipts-$stamp.zip"
    }

    fun build(
        receipts: List<SavedReceipt>,
        env: BundleEnv,
        reportTemplate: String,
        verifyPy: String
    ): ByteArray {
        require(receipts.isNotEmpty()) { "Nothing to export" }
        val files = LinkedHashMap<String, ByteArray>()
        val index = JSONArray()
        val embedded = JSONArray()
        val usedDirs = HashSet<String>()

        for (r in receipts) {
            var dir = safe(r.id)
            var n = 2
            while (!usedDirs.add(dir)) dir = "${safe(r.id)}-${n++}"
            val receipt = JSONObject(r.receiptJson)
            val canonical = canonicalBytesOf(receipt)
            val base = "receipts/$dir/"
            files[base + "receipt.json"] = r.receiptJson.toByteArray(Charsets.UTF_8)
            files[base + "receipt.canonical.json"] = canonical.toByteArray(Charsets.UTF_8)
            r.sourceText?.let { files[base + "source.sb"] = it.toByteArray(Charsets.UTF_8) }
            r.attestationJson?.let { files[base + "attestation.json"] = it.toByteArray(Charsets.UTF_8) }

            index.put(JSONObject().apply {
                put("id", r.id)
                put("dir", base)
                put("title", r.title)
                put("workspace", r.workspace)
                put("timestamp_utc", r.timestampUtc)
                put("schema", receipt.optString("schema"))
                put("record_sha256", r.recordSha256)
                put("has_source", r.sourceText != null)
                put("has_attestation", r.attestationJson != null)
            })
            embedded.put(JSONObject().apply {
                put("id", r.id)
                put("title", r.title)
                put("workspace", r.workspace)
                put("timestamp", r.timestampUtc)
                put("receipt", r.receiptJson)
                put("canonical", canonical)
                put("source", r.sourceText ?: JSONObject.NULL)
                put("attestation", r.attestationJson ?: JSONObject.NULL)
            })
        }

        val envJson = JSONObject().apply {
            put("app_version", env.appVersion)
            put("device", env.device)
            put("android", env.android)
            put("cores", env.cores)
            put("generated_utc", env.generatedUtc)
        }
        files["bundle.json"] = JSONObject().apply {
            put("schema", "sharkbyte.proof_bundle.v1")
            put("env", envJson)
            put("receipts", index)
        }.toString(2).toByteArray(Charsets.UTF_8)

        // '<' only occurs inside JSON strings, so < keeps the data intact and cannot close the <script> tag.
        val data = JSONObject().put("env", envJson).put("receipts", embedded).toString().replace("<", "\\u003c")
        files["report.html"] = reportTemplate.replace(DATA_PLACEHOLDER, data).toByteArray(Charsets.UTF_8)
        files["verify.py"] = verifyPy.toByteArray(Charsets.UTF_8)
        files["README.txt"] = readme(receipts.size, env).toByteArray(Charsets.UTF_8)

        val manifest = files.entries.sortedBy { it.key }.joinToString("") { (name, bytes) ->
            "${HashUtil.sha256Hex(bytes)}  $name\n"
        }

        val root = fileName(receipts, env.generatedUtc).removeSuffix(".zip") + "/"
        val bos = ByteArrayOutputStream()
        ZipOutputStream(bos).use { zip ->
            fun put(name: String, bytes: ByteArray) {
                zip.putNextEntry(ZipEntry(root + name))
                zip.write(bytes)
                zip.closeEntry()
            }
            put("README.txt", files.getValue("README.txt"))
            put("report.html", files.getValue("report.html"))
            files.filterKeys { it != "README.txt" && it != "report.html" }.forEach { (k, v) -> put(k, v) }
            put("MANIFEST.sha256", manifest.toByteArray(Charsets.UTF_8))
        }
        return bos.toByteArray()
    }

    /** The exact text whose SHA-256 is the receipt's record_sha256 (same rule the app's verifier uses). */
    fun canonicalBytesOf(receipt: JSONObject): String {
        val copy = JSONObject(receipt.toString())
        copy.remove("record_sha256")
        return HashUtil.canonicalJson(copy)
    }

    private fun safe(id: String): String =
        id.replace(Regex("[^A-Za-z0-9._-]"), "_").take(64).ifEmpty { "receipt" }

    private fun readme(count: Int, env: BundleEnv): String = """
SharkByte Studio proof bundle
=============================

$count receipt(s), exported ${env.generatedUtc} from SharkByte Studio ${env.appVersion}
on ${env.device} (Android ${env.android}, ${env.cores} CPU cores).

Don't take our word for it. Check it yourself in any of three ways:

1. Open report.html in any browser (phone or computer, works offline).
   It re-computes every seal with its own SHA-256 and re-simulates quantum
   Compute circuits, Scale Lab components and connected (MPS) circuits of up to
   12 qubits with its own simulator. Larger MPS circuits are replayed only
   by verify.py.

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
""".trimStart()
}
