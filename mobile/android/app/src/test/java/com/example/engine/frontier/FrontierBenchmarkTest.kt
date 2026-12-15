package com.example.engine.frontier

import com.example.engine.HashUtil
import com.example.proof.BundleEnv
import com.example.proof.ProofBundle
import com.example.ui.SavedReceipt
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import java.io.File

/**
 * WP8 container benchmark: runs FrontierPresets.BENCHMARK (the list the phone runs) on this JVM and writes
 * build/frontier-bench/{bundle.zip, jvm.json}. Receipts carry the engine's own measurements; jvm.json adds a
 * sampled heap measurement. Runs only on request (it takes minutes):
 *   touch app/build/frontier-bench.request && ./gradlew testDebugUnitTest --tests '*FrontierBenchmarkTest'
 */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35])
class FrontierBenchmarkTest {

    /** Peak of (totalMemory - freeMemory) sampled every 2 ms above a post-GC baseline: an approximation. */
    private class HeapSampler : Thread() {
        @Volatile var running = true
        @Volatile var peak = 0L
        val rt: Runtime = Runtime.getRuntime()
        override fun run() { while (running) { peak = maxOf(peak, rt.totalMemory() - rt.freeMemory()); sleep(2) } }
    }

    @Test
    fun runSuite() {
        if (!File("build/frontier-bench.request").exists()) return
        val out = File("build/frontier-bench").apply { deleteRecursively(); mkdirs() }
        val saved = ArrayList<SavedReceipt>()
        val jvm = JSONArray()
        for (w in FrontierPresets.BENCHMARK) {
            val c = FrontierCircuit.parse(w.source)
            MpsEngine.run(c, w.budget.budget)                     // warm-up: JIT, as a second phone run would be
            val rt = Runtime.getRuntime()
            System.gc(); Thread.sleep(50)
            val base = rt.totalMemory() - rt.freeMemory()
            val sampler = HeapSampler().also { it.start() }
            val t0 = System.nanoTime()
            val res = MpsEngine.run(c, w.budget.budget)
            val wallNs = System.nanoTime() - t0
            sampler.running = false; sampler.join()
            val receipt = HashUtil.sealReceipt(FrontierJson.receipt(w.source, c, w.budget.budget, res, "0.8.0-alpha", "2026-12-15T00:00:00Z"))
            val sha = receipt.getString("record_sha256")
            saved += SavedReceipt("mps-${sha.take(8)}", "2026-12-15T00:00:00Z", "Frontier Benchmark",
                "bench · ${w.id} · ${res.outcome.name}", sha, receipt.toString(2), w.source)
            jvm.put(JSONObject().put("id", w.id).put("family", w.family).put("record_sha256", sha)
                .put("outcome", res.outcome.name).put("wall_millis_measured_by_test", wallNs / 1e6)
                .put("heap_peak_above_baseline_bytes", maxOf(0L, sampler.peak - base)))
            println("bench ${w.id}: ${res.outcome} bond ${res.maxBond} ${"%.1f".format(wallNs / 1e6)} ms")
        }
        val env = BundleEnv("0.8.0-alpha", "development container (JVM, Robolectric)", "n/a",
            Runtime.getRuntime().availableProcessors(), "2026-12-15T00:00:00Z")
        File(out, "bundle.zip").writeBytes(ProofBundle.build(saved, env, File("src/main/assets/proof/report.html").readText(),
            File("src/main/assets/proof/verify.py").readText()))
        File(out, "jvm.json").writeText(JSONObject()
            .put("java_version", System.getProperty("java.version"))
            .put("java_vm", System.getProperty("java.vm.name"))
            .put("os_arch", System.getProperty("os.arch"))
            .put("cores", Runtime.getRuntime().availableProcessors())
            .put("max_heap_bytes", Runtime.getRuntime().maxMemory())
            .put("heap_method", "peak of Runtime.totalMemory()-freeMemory() sampled every 2 ms during the timed run, minus the " +
                "value after System.gc(); garbage not yet collected counts, so this over-approximates live memory")
            .put("timing_method", "System.nanoTime() around MpsEngine.run after one warm-up run of the same workload")
            .put("runs", jvm).toString(2))
        assertEquals(FrontierPresets.BENCHMARK.size, saved.size)
    }
}
