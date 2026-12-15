package com.example.engine.bench

import com.example.engine.ScaleEngine
import org.json.JSONArray
import org.json.JSONObject

/**
 * On-device A/B/C benchmark of the Scale Lab enumeration loop, to tell code changes apart from device
 * conditions (heat, background load). Three engines run the same 2^bits workload back to back, in a rotating
 * order so that a phone warming up penalises each of them equally:
 *
 *   A  ScaleEngineV060  the engine as shipped in 0.6.0-alpha (frozen copy)
 *   B  ScaleEngineV070  the engine as shipped in 0.7.0-alpha (frozen copy)
 *   C  ScaleEngine      the current engine (the one that makes receipts)
 *
 * Every run must reproduce the same probability sum and fingerprint bit for bit, so the three are known to do
 * identical arithmetic. Timings are this phone's own measurements and produce no receipt.
 */
object EngineBenchmark {
    class Probe(val thermalStatus: Int, val batteryTempC: Double)

    class Run(val variant: String, val round: Int, val enumerateMillis: Double, val probabilitySumBits: Long,
              val fingerprintReBits: Long, val fingerprintImBits: Long, val before: Probe, val after: Probe)

    class Report(val bits: Int, val threads: Int, val runs: List<Run>, val identicalArithmetic: Boolean) {
        fun median(v: String): Double = runs.filter { it.variant == v }.map { it.enumerateMillis }.sorted().let {
            if (it.isEmpty()) Double.NaN else if (it.size % 2 == 1) it[it.size / 2] else (it[it.size / 2 - 1] + it[it.size / 2]) / 2
        }

        fun toJson(appVersion: String, device: String): String = JSONObject().apply {
            put("schema", "sharkbyte.engine_benchmark.v1")
            put("app_version", appVersion)
            put("device_reported", device)
            put("bits", bits)
            put("threads", threads)
            put("identical_arithmetic", identicalArithmetic)
            put("note", "Self-reported timings; A = 0.6.0 engine, B = 0.7.0 engine, C = current engine.")
            put("median_enumerate_millis", JSONObject().apply { VARIANTS.forEach { put(it, median(it)) } })
            put("runs", JSONArray().apply {
                runs.forEach { r ->
                    put(JSONObject().apply {
                        put("variant", r.variant); put("round", r.round); put("enumerate_millis", r.enumerateMillis)
                        put("thermal_status_before", r.before.thermalStatus); put("thermal_status_after", r.after.thermalStatus)
                        put("battery_temp_c_before", r.before.batteryTempC); put("battery_temp_c_after", r.after.batteryTempC)
                    })
                }
            })
        }.toString(2)
    }

    val VARIANTS = listOf("A", "B", "C")
    val LABELS = mapOf("A" to "0.6.0 engine", "B" to "0.7.0 engine", "C" to "current engine")

    @Volatile private var cancelled = false
    @Volatile private var monitors: List<Any> = emptyList()

    fun cancel() {
        cancelled = true
        monitors.forEach {
            when (it) {
                is ScaleEngineV060.Monitor -> it.cancelled = true
                is ScaleEngineV070.Monitor -> it.cancelled = true
                is ScaleEngine.Monitor -> it.cancelled = true
            }
        }
    }

    private class Out(val millis: Double, val sum: Double, val fr: Double, val fi: Double)

    private fun runOnce(v: String, bits: Int, threads: Int): Out = when (v) {
        "A" -> ScaleEngineV060.Monitor().let { m -> monitors = listOf(m)
            ScaleEngineV060.run(bits, false, m, threads).let { Out(it.enumerateMillis, it.probabilitySum, it.fingerprint.sumRe, it.fingerprint.sumIm) } }
        "B" -> ScaleEngineV070.Monitor().let { m -> monitors = listOf(m)
            ScaleEngineV070.run(bits, false, m, threads).let { Out(it.enumerateMillis, it.probabilitySum, it.fingerprint.sumRe, it.fingerprint.sumIm) } }
        else -> ScaleEngine.Monitor().let { m -> monitors = listOf(m)
            ScaleEngine.run(bits, false, m, threads).let { Out(it.enumerateMillis, it.probabilitySum, it.fingerprint.sumRe, it.fingerprint.sumIm) } }
    }

    /**
     * Warms each engine up (2^26), then runs [rounds] rounds at 2^[bits] in rotating order (ABC, BCA, CAB, ...),
     * pausing [restMillis] between runs. Throws [InterruptedException] when cancelled.
     */
    fun run(bits: Int = 32, rounds: Int = 3, restMillis: Long = 1500,
            threads: Int = Runtime.getRuntime().availableProcessors().coerceIn(1, 16),
            probe: () -> Probe, progress: (String) -> Unit): Report {
        cancelled = false
        val runs = ArrayList<Run>()
        for (v in VARIANTS) {
            if (cancelled) throw InterruptedException()
            progress("Warming up ${LABELS[v]}…")
            runOnce(v, 26, threads)
        }
        for (round in 0 until rounds) for (k in VARIANTS.indices) {
            if (cancelled) throw InterruptedException()
            val v = VARIANTS[(k + round) % VARIANTS.size]
            progress("Round ${round + 1} of $rounds: ${LABELS[v]} (2^$bits)")
            Thread.sleep(restMillis)
            val before = probe()
            val out = runOnce(v, bits, threads)
            runs += Run(v, round + 1, out.millis, out.sum.toRawBits(), out.fr.toRawBits(), out.fi.toRawBits(), before, probe())
        }
        val identical = runs.map { Triple(it.probabilitySumBits, it.fingerprintReBits, it.fingerprintImBits) }.toSet().size == 1
        return Report(bits, threads, runs, identical)
    }
}
