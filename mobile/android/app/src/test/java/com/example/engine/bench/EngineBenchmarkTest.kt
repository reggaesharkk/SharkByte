package com.example.engine.bench

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.json.JSONObject
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner

@RunWith(RobolectricTestRunner::class)
class EngineBenchmarkTest {
    @Test
    fun allThreeEnginesProduceBitIdenticalArithmetic() {
        // The benchmark only compares speed; it is meaningful only if the three engines do the same work.
        for (threads in listOf(1, 3, 8)) {
            val report = EngineBenchmark.run(bits = 20, rounds = 2, restMillis = 0, threads = threads,
                probe = { EngineBenchmark.Probe(-1, 0.0) }, progress = {})
            assertEquals(6, report.runs.size)
            assertEquals(EngineBenchmark.VARIANTS.toSet(), report.runs.map { it.variant }.toSet())
            assertTrue("engines disagree at $threads threads", report.identicalArithmetic)
        }
    }

    @Test
    fun reportSerialisesMediansForEveryVariant() {
        val report = EngineBenchmark.run(bits = 17, rounds = 1, restMillis = 0, threads = 2,
            probe = { EngineBenchmark.Probe(-1, 0.0) }, progress = {})
        val json = JSONObject(report.toJson("test", "test-device"))
        assertEquals("sharkbyte.engine_benchmark.v1", json.getString("schema"))
        val medians = json.getJSONObject("median_enumerate_millis")
        EngineBenchmark.VARIANTS.forEach { assertTrue(medians.has(it)) }
    }
}
