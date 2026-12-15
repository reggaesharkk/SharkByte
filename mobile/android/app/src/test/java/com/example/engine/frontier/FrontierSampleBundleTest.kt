package com.example.engine.frontier

import com.example.engine.HashUtil
import com.example.proof.BundleEnv
import com.example.proof.ProofBundle
import com.example.ui.SavedReceipt
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import java.io.File

/**
 * Builds sealed sample receipts covering every outcome family, plus a proof bundle, under
 * build/frontier-samples/. verify.py and report.html are then run on them by
 * tests/test_frontier_mps_verifier.py and evidence/frontier-v0.8.0 tooling.
 */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35])
class FrontierSampleBundleTest {

    private class Case(val id: String, val source: String, val budget: MpsEngine.Budget)

    private val mib = 1L shl 20

    private fun budget(bond: Int, policy: MpsEngine.Policy, tol: Double? = null, work: Long = 20_000_000_000L,
                       mem: Long = 512 * mib, wall: Long = 120_000) = MpsEngine.Budget(bond, mem, work, wall, policy, tol)

    @Test
    fun writeSamples() {
        val num = budget(128, MpsEngine.Policy.NO_TRUNCATION)
        val cases = listOf(
            Case("ghz100", FrontierPresets.ghz(100), num),
            Case("cluster60", FrontierPresets.cluster(60), num),
            Case("brick10_d6", FrontierPresets.brick(10, 6, 10_6), num),
            Case("brick16_d8", FrontierPresets.brick(16, 8, 16_8), num),
            Case("brick50_d4", FrontierPresets.brick(50, 4, 50_4), num),
            Case("brick20_d12_bounded", FrontierPresets.brick(20, 12, 20_12), budget(16, MpsEngine.Policy.TRUNCATE_TO_MAX_BOND, tol = 1.0)),
            Case("brick20_d12_uncertified", FrontierPresets.brick(20, 12, 20_12), budget(8, MpsEngine.Policy.TRUNCATE_TO_MAX_BOND)),
            Case("brick20_d12_tolerance_exceeded", FrontierPresets.brick(20, 12, 20_12), budget(8, MpsEngine.Policy.TRUNCATE_TO_MAX_BOND, tol = 1e-6)),
            Case("adversarial30_bond", FrontierPresets.adversarial(30, 10, 30), num),
            Case("brick30_work", FrontierPresets.brick(30, 10, 30_10), budget(128, MpsEngine.Policy.NO_TRUNCATION, work = 1_000_000L)),
            Case("brick30_memory", FrontierPresets.brick(30, 10, 30_10), budget(128, MpsEngine.Policy.NO_TRUNCATION, mem = 64 * 1024L)),
        )
        val out = File("build/frontier-samples").apply { deleteRecursively(); mkdirs() }
        val saved = ArrayList<SavedReceipt>()
        for (c in cases) {
            val circuit = FrontierCircuit.parse(c.source)
            val res = MpsEngine.run(circuit, c.budget)
            val receipt = HashUtil.sealReceipt(FrontierJson.receipt(c.source, circuit, c.budget, res, "0.8.0-alpha", "2026-12-15T00:00:00Z"))
            val sha = receipt.getString("record_sha256")
            assertTrue(HashUtil.verifyReceiptJson(receipt.toString()).isValid)
            File(out, "${c.id}.receipt.json").writeText(receipt.toString(2))
            File(out, "${c.id}.sb").writeText(c.source)
            saved += SavedReceipt("mps-${sha.take(8)}", "2026-12-15T00:00:00Z", "Frontier Lab",
                "${c.id} · ${res.outcome.name}", sha, receipt.toString(2), c.source)
        }
        val outcomes = saved.map { it.title.substringAfter(" · ") }.toSet()
        for (o in listOf("NUMERICAL", "TRUNCATION_BOUNDED_APPROXIMATION", "UNCERTIFIED_APPROXIMATION",
                "ACCURACY_BUDGET_EXCEEDED", "BUDGET_EXHAUSTED")) assertTrue("$o in $outcomes", o in outcomes)
        val env = BundleEnv("0.8.0-alpha", "Robolectric", "15", 4, "2026-12-15T00:00:00Z")
        val zip = ProofBundle.build(saved, env, File("src/main/assets/proof/report.html").readText(),
            File("src/main/assets/proof/verify.py").readText())
        File(out, "bundle.zip").writeBytes(zip)
        assertEquals(cases.size, saved.size)
    }
}
