package com.example.engine.frontier

import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import java.io.File

/**
 * Runs the engine over validation/frontier_mps/corpus and writes app/build/frontier-dump/results.json for the
 * independent Python cross-check (tools/frontier_crosscheck.py). This test asserts nothing about correctness:
 * the engine is not its own oracle.
 */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35])
class FrontierCorpusDumpTest {
    @Test
    fun dumpCorpusResults() {
        val dir = File("../../../validation/frontier_mps/corpus")
        val files = dir.listFiles { f -> f.name.endsWith(".sb") }?.sortedBy { it.name } ?: emptyList()
        assertTrue("corpus not found at ${dir.absolutePath}", files.isNotEmpty())
        val budget = MpsEngine.Budget(maxBond = 256, maxMemoryBytes = 1L shl 30, maxWork = 50_000_000_000L,
            maxWallMillis = 60_000, policy = MpsEngine.Policy.NO_TRUNCATION, tolerance = null)
        val out = JSONObject()
        out.put("budget", JSONObject().put("max_bond", budget.maxBond).put("max_memory_bytes", budget.maxMemoryBytes)
            .put("max_work", budget.maxWork).put("max_wall_millis", budget.maxWallMillis).put("policy", budget.policy.name))
        val runs = JSONObject()
        for (f in files) {
            val c = FrontierCircuit.parse(f.readText())
            val r = MpsEngine.run(c, budget, fullStateUpTo = 12)
            runs.put(f.name, FrontierJson.result(c, r).also { o ->
                r.fullState?.let { v -> o.put("full_state", JSONArray().apply { v.forEach { put(it) } }) }
            })
        }
        out.put("runs", runs)
        // Truncated runs: the same circuits with a capped bond, to test the reported bound against exact references.
        val truncated = JSONObject()
        for (f in files.filter { it.name.startsWith("growth_20_d") || it.name.startsWith("adversarial_") }) {
            val c = FrontierCircuit.parse(f.readText())
            if (c.qubits > 24) continue
            for (chi in intArrayOf(4, 8, 16, 32)) {
                val tb = MpsEngine.Budget(chi, 1L shl 30, 50_000_000_000L, 60_000, MpsEngine.Policy.TRUNCATE_TO_MAX_BOND, null)
                val r = MpsEngine.run(c, tb, entropy = false)
                if (r.truncationEvents > 0) truncated.put("${f.name}@chi$chi", FrontierJson.result(c, r))
            }
        }
        out.put("truncated_runs", truncated)
        File("build/frontier-dump").mkdirs()
        File("build/frontier-dump/results.json").writeText(out.toString(1))
    }
}
