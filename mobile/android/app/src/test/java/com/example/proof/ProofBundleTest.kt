package com.example.proof

import android.os.Looper
import com.example.engine.HashUtil
import com.example.ui.StudioViewModel
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import java.io.ByteArrayInputStream
import java.io.File
import java.util.zip.ZipInputStream

/**
 * Produces real receipts through the view model, builds a proof bundle, and checks its structure.
 * The bundle is also written to build/proof-test/ so verify.py and report.html can be run on it.
 */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35])
class ProofBundleTest {

    private fun waitFor(timeoutMs: Long = 120_000, cond: () -> Boolean) {
        val end = System.currentTimeMillis() + timeoutMs
        while (!cond()) {
            shadowOf(Looper.getMainLooper()).idle()
            if (System.currentTimeMillis() > end) throw AssertionError("timed out")
            Thread.sleep(10)
        }
    }

    @Test
    fun bundleFromRealRuns() {
        val vm = StudioViewModel()
        val dir = File("build/proof-test/store").apply { deleteRecursively() }
        vm.attachStore(ReceiptStore(dir))
        waitFor { !vm.uiState.value.isComputeRunning && !vm.uiState.value.isLucidRunning }

        for (id in listOf("bell", "phase_rec", "hello", "sparse40", "million")) {
            val before = vm.uiState.value.receipts.size
            vm.loadExample(id)
            vm.runCompute()
            waitFor { !vm.uiState.value.isComputeRunning && (vm.uiState.value.receipts.size > before || vm.uiState.value.computeError != null) }
            assertEquals("run $id", null, vm.uiState.value.computeError)
        }
        for (bits in listOf(20, 32)) {
            val before = vm.uiState.value.receipts.size
            vm.selectScaleBits(bits)
            vm.setScaleCrossCheck(bits <= 20)
            vm.runScale()
            waitFor(240_000) { vm.uiState.value.receipts.size > before && !vm.uiState.value.isScaleRunning }
        }
        val receipts = vm.uiState.value.receipts
        // 5 compute + 2 scale runs by the user, plus the startup Bell and Lucid runs.
        assertEquals(9, receipts.size)

        // Persistence: user runs are saved, startup runs are not.
        waitFor { ReceiptStore(dir).loadAll().size == 7 }
        val reloaded = ReceiptStore(dir).loadAll()
        assertTrue(reloaded.all { it.receiptJson.isNotBlank() })
        assertTrue(reloaded.filter { it.workspace == "Scale Lab" }.all { it.sourceText != null })

        val env = BundleEnv("test", "Robolectric", "15", 4, "2026-12-15T00:00:00Z")
        val report = File("src/main/assets/proof/report.html").readText()
        val verify = File("src/main/assets/proof/verify.py").readText()
        val zip = ProofBundle.build(receipts, env, report, verify)
        val out = File("build/proof-test/bundle.zip").apply { parentFile!!.mkdirs(); writeBytes(zip) }
        assertTrue(out.length() > 1000)

        val entries = LinkedHashMap<String, ByteArray>()
        ZipInputStream(ByteArrayInputStream(zip)).use { z ->
            while (true) {
                val e = z.nextEntry ?: break
                entries[e.name.substringAfter('/')] = z.readBytes()
            }
        }
        for (f in listOf("README.txt", "report.html", "verify.py", "bundle.json", "MANIFEST.sha256")) {
            assertNotNull(f, entries[f])
        }
        assertFalse(String(entries.getValue("report.html")).contains(ProofBundle.DATA_PLACEHOLDER))

        // Every seal checks against its canonical bytes, exactly as an outside sha256sum would.
        for (r in receipts) {
            val dirName = entries.keys.first { it.endsWith("receipt.json") && String(entries.getValue(it)) == r.receiptJson }
                .removeSuffix("receipt.json")
            val canonical = entries.getValue(dirName + "receipt.canonical.json")
            assertEquals(r.recordSha256, HashUtil.sha256Hex(canonical))
            assertTrue(HashUtil.verifyReceiptJson(r.receiptJson).isValid)
            val src = JSONObject(r.receiptJson).optString("source_sha256")
            if (src.isNotEmpty()) assertEquals(src, HashUtil.sha256Hex(entries.getValue(dirName + "source.sb")))
        }

        // Manifest covers every other file.
        val manifest = String(entries.getValue("MANIFEST.sha256")).trim().lines()
        assertEquals(entries.size - 1, manifest.size)
        for (line in manifest) {
            val (hash, name) = line.split("  ", limit = 2)
            assertEquals(name, hash, HashUtil.sha256Hex(entries.getValue(name)))
        }

        // Delete removes it from the phone too.
        val victim = reloaded.first()
        vm.deleteReceipt(victim.id)
        waitFor { ReceiptStore(dir).loadAll().none { it.id == victim.id } }
    }

    @Test
    fun attestationTravelsWithItsReceipt() {
        // Robolectric has no AndroidKeyStore: a real device writes this JSON; here a placeholder checks the plumbing.
        val receipt = HashUtil.sealReceipt(JSONObject().put("schema", "sharkbyte.run.v1").put("x", 1))
        val sha = receipt.getString("record_sha256")
        val att = "{\"format\": \"${ReceiptAttestor.FORMAT}\"}"
        val saved = com.example.ui.SavedReceipt("run-${sha.take(8)}", "2026-12-15T00:00:00Z", "SharkVM", "t", sha,
            receipt.toString(2), null, att)
        val dir = File("build/proof-test/att-store").apply { deleteRecursively() }
        ReceiptStore(dir).save(saved)
        assertEquals(att, ReceiptStore(dir).loadAll().single().attestationJson)
        val env = BundleEnv("test", "Robolectric", "15", 4, "2026-12-15T00:00:00Z")
        val zip = ProofBundle.build(listOf(saved), env, "__SHARKBYTE_BUNDLE_DATA__", "")
        val entries = LinkedHashMap<String, ByteArray>()
        ZipInputStream(ByteArrayInputStream(zip)).use { z ->
            while (true) { val e = z.nextEntry ?: break; entries[e.name.substringAfter('/')] = z.readBytes() }
        }
        val dirName = "receipts/run-${sha.take(8)}/"
        assertEquals(att, String(entries.getValue(dirName + "attestation.json")))
        assertTrue(String(entries.getValue("MANIFEST.sha256")).contains("  ${dirName}attestation.json\n"))
        val index = JSONObject(String(entries.getValue("bundle.json"))).getJSONArray("receipts").getJSONObject(0)
        assertTrue(index.getBoolean("has_attestation"))
        val data = JSONObject(String(entries.getValue("report.html")))
        assertEquals(att, data.getJSONArray("receipts").getJSONObject(0).getString("attestation"))
    }
}
