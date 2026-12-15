package com.example.engine

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Test
import kotlin.math.cos
import kotlin.math.sin
import kotlin.math.sqrt

/**
 * Audit of ScaleEngine's enumeration loop: complete index coverage with no omitted or duplicated work,
 * signed complex amplitudes, thread partitioning, cancellation and bounded memory.
 */
class ScaleEnumerationTest {

    /** Brute-force sum_k w(k) a_k over the whole 40-qubit register, with no factoring. */
    private fun bruteFingerprint(bits: Int): Pair<Double, Double> {
        val circuit = QuantumEngine.parseCircuit(ScaleEngine.sourceFor(bits), QuantumEngine.MAX_FRONTIER_QUBITS)
        var st = SparseState.basis(0L)
        for (g in circuit.gates) st = SparseState.apply(st, g, 1 shl bits, circuit.qubits)
        assertEquals(1 shl bits, st.size)
        var re = 0.0; var im = 0.0
        st.forEach { key, r, i ->
            var ph = 0.0
            for (q in 0 until circuit.qubits) if ((key ushr q) and 1L == 1L) ph += ScaleEngine.enumerationWeight(q)
            val c = cos(ph); val s = sin(ph)
            re += c * r - s * i; im += c * i + s * r
        }
        return re to im
    }

    @Test
    fun fingerprintEqualsBruteForceSumOverEverySignedAmplitude() {
        for (bits in listOf(17, 18, 20)) {
            val (bre, bim) = bruteFingerprint(bits)
            for (threads in listOf(1, 2, 3, 8)) {
                val r = ScaleEngine.run(bits, crossCheck = false, threads = threads)
                val f = r.fingerprint
                val d = sqrt((f.sumRe - bre) * (f.sumRe - bre) + (f.sumIm - bim) * (f.sumIm - bim))
                assertTrue("2^$bits/$threads threads: |F - brute| = $d", d <= 1e-11)
                assertTrue(f.passed && r.passed)
                assertEquals(r.states, f.count)
                // A single amplitude moves F by 1/sqrt(N): the check can see one wrong term.
                assertTrue(f.tolerance < 0.25 / sqrt(r.states.toDouble()))
            }
        }
    }

    @Test
    fun partitionCoversEveryIndexExactlyOnceForAnyThreadCount() {
        for (bits in listOf(17, 21, 26)) {
            for (threads in listOf(1, 3, 5, 8, 16)) {
                val r = ScaleEngine.run(bits, crossCheck = false, threads = threads)
                val p = r.partition
                val outer = p.outerCount
                // Recreate the chunk bounds exactly as the loop computes them.
                var next = 0L
                for (c in 0 until p.chunks) {
                    val from = outer * c / p.chunks; val to = outer * (c + 1) / p.chunks
                    assertEquals("chunk $c starts where chunk ${c - 1} ended", next, from)
                    assertTrue(to >= from); next = to
                }
                assertEquals(outer, next)
                assertEquals(r.states, p.innerSize.toLong() * p.outerCount)
                assertEquals(r.states, r.enumerated)
                assertTrue(p.chunks in 1..outer)
            }
        }
    }

    @Test
    fun resultIsIndependentOfThreadCount() {
        val ref = ScaleEngine.run(22, crossCheck = false, threads = 1)
        for (threads in listOf(2, 4, 7, 16)) {
            val r = ScaleEngine.run(22, crossCheck = false, threads = threads)
            assertEquals(ref.states, r.enumerated)
            assertEquals(ref.factoredStateSha256, r.factoredStateSha256)
            assertEquals(ref.fingerprint.sumRe, r.fingerprint.sumRe, 1e-12)
            assertEquals(ref.fingerprint.sumIm, r.fingerprint.sumIm, 1e-12)
            assertEquals(ref.probabilitySum, r.probabilitySum, 1e-14)
        }
    }

    /** Global basis index of (outer, inner) from the partition the engine reports. */
    private fun globalIndex(p: ScaleEngine.Partition, outer: Long, inner: Int): Long {
        var key = 0L
        fun place(qs: List<Int>, local: Int) { for (b in qs.indices) if ((local shr b) and 1 == 1) key = key or (1L shl qs[b]) }
        var r = outer
        for (k in p.outerComponents.indices) {
            val size = p.outerSupports[k].size
            place(p.outerComponents[k], p.outerSupports[k][(r % size).toInt()]); r /= size
        }
        assertEquals("outer index $outer decodes completely", 0L, r)
        when (p.innerComponents.size) {
            1 -> place(p.innerComponents[0], p.innerSupports[0][inner])
            2 -> {
                val sb = p.innerSupports[1].size
                place(p.innerComponents[0], p.innerSupports[0][inner / sb]); place(p.innerComponents[1], p.innerSupports[1][inner % sb])
            }
        }
        return key
    }

    @Test
    fun productionLoopIsBitIdenticalToTheTracedLoop() {
        // The coverage test below observes the traced copy of the loop; this ties the untraced production copy to it.
        for (bits in listOf(17, 20, 22)) for (threads in listOf(1, 3, 8)) {
            val plain = ScaleEngine.run(bits, crossCheck = false, threads = threads)
            val traced = ScaleEngine.run(bits, crossCheck = false, threads = threads,
                trace = ScaleEngine.AmplitudeTrace { _, _, _, _ -> })
            assertEquals(traced.probabilitySum.toRawBits(), plain.probabilitySum.toRawBits())
            assertEquals(traced.maxUniformProbabilityError.toRawBits(), plain.maxUniformProbabilityError.toRawBits())
            assertEquals(traced.fingerprint.sumRe.toRawBits(), plain.fingerprint.sumRe.toRawBits())
            assertEquals(traced.fingerprint.sumIm.toRawBits(), plain.fingerprint.sumIm.toRawBits())
            assertEquals(traced.fingerprint.count, plain.fingerprint.count)
        }
    }

    @Test
    fun theRealLoopVisitsEveryBasisIndexOnceWithItsSignedAmplitude() {
        for (bits in listOf(17, 19, 20)) {
            val circuit = QuantumEngine.parseCircuit(ScaleEngine.sourceFor(bits), QuantumEngine.MAX_FRONTIER_QUBITS)
            var st = SparseState.basis(0L)
            for (g in circuit.gates) st = SparseState.apply(st, g, 1 shl bits, circuit.qubits)
            val brute = HashMap<Long, DoubleArray>(st.size * 2)
            st.forEach { k, r, i -> brute[k] = doubleArrayOf(r, i) }
            for (threads in listOf(1, 3, 8)) {
                val seen = java.util.concurrent.ConcurrentHashMap<Long, Long>(1 shl (bits + 1))
                val raw = java.util.concurrent.ConcurrentLinkedQueue<DoubleArray>()
                val r = ScaleEngine.run(bits, crossCheck = false, threads = threads,
                    trace = { o, j, re, im -> raw.add(doubleArrayOf(o.toDouble(), j.toDouble(), re, im)) })
                var worst = 0.0
                for (e in raw) {
                    val key = globalIndex(r.partition, e[0].toLong(), e[1].toInt())
                    assertEquals("basis index $key visited twice", null, seen.putIfAbsent(key, 1L))
                    val b = brute[key] ?: throw AssertionError("visited index $key is not populated")
                    worst = maxOf(worst, kotlin.math.hypot(e[2] - b[0], e[3] - b[1]))
                }
                assertEquals("2^$bits/$threads threads: every populated index visited", brute.size, seen.size)
                assertEquals(r.states, raw.size.toLong())
                assertTrue("2^$bits/$threads: max signed amplitude delta $worst", worst <= 1e-15)
            }
        }
    }

    @Test
    fun cancellationStopsEveryWorkerBeforeRunReturns() {
        val m = ScaleEngine.Monitor()
        val canceller = Thread {
            while (m.done.get() < 50_000_000L) Thread.sleep(1)
            m.cancelled = true
        }
        canceller.start()
        val t0 = System.nanoTime()
        try {
            ScaleEngine.run(34, crossCheck = false, monitor = m, threads = 4)
            fail("expected Cancelled")
        } catch (e: ScaleEngine.Cancelled) { }
        // Read immediately: run() only returns once every started chunk has stopped.
        val stoppedAt = m.done.get()
        canceller.join()
        Thread.sleep(300)
        assertEquals("no chunk kept running after cancellation", stoppedAt, m.done.get())
        assertTrue(stoppedAt < (1L shl 34))
        println("cancelled 2^34 after ${"%,d".format(stoppedAt)} amplitudes in ${(System.nanoTime() - t0) / 1_000_000} ms")
        val after = ScaleEngine.run(20, crossCheck = false, threads = 4)
        assertTrue(after.passed)
    }

    @Test
    fun aFailingTraceStopsTheRunAndLeavesNoWork() {
        val m = ScaleEngine.Monitor()
        val calls = java.util.concurrent.atomic.AtomicLong()
        try {
            ScaleEngine.run(26, crossCheck = false, monitor = m, threads = 4,
                trace = { _, _, _, _ -> if (calls.incrementAndGet() == 1_000_000L) throw IllegalStateException("boom") })
            fail("expected the trace failure")
        } catch (e: IllegalStateException) { assertEquals("boom", e.message) }
        val after = calls.get()
        Thread.sleep(300)
        assertEquals("no chunk kept running after a failure", after, calls.get())
    }

    @Test
    fun concurrentRunsAreSerializedAndBothCorrect() {
        val results = java.util.concurrent.ConcurrentLinkedQueue<ScaleEngine.Result>()
        val errors = java.util.concurrent.ConcurrentLinkedQueue<Throwable>()
        val ts = listOf(2, 4, 3).map { n -> Thread { try { results.add(ScaleEngine.run(23, crossCheck = false, threads = n)) } catch (t: Throwable) { errors.add(t) } } }
        ts.forEach { it.start() }; ts.forEach { it.join() }
        assertTrue("errors: $errors", errors.isEmpty())
        assertEquals(3, results.size)
        assertTrue(results.all { it.passed && it.enumerated == 1L shl 23 })
    }

    @Test
    fun partitionRuleMatchesTheOwnersPhoneReceipts() {
        // Five Edge 60 Fusion receipts (8 threads): 2^20 -> 256 x 4096 x 256, 2^32 -> 256 x 1048576 x 4096,
        // 2^34 -> 256 x 4194304 x 4096. The rule is computed before enumeration, so check it on small runs and
        // 2^34 uses the same 64 x 64 inner table (checked against those receipts by verify.py).
        val r20 = ScaleEngine.run(20, crossCheck = false, threads = 8)
        assertEquals(ScaleEngine.Partition(256, 256, 4096), r20.partition.copy(outerComponents = emptyList(),
            innerComponents = emptyList(), outerSupports = emptyList(), innerSupports = emptyList()))
        val r32 = ScaleEngine.run(32, crossCheck = false, threads = 8).partition
        assertEquals(Triple(256L, 4096, 1_048_576L), Triple(r32.chunks, r32.innerSize, r32.outerCount))
        assertEquals(listOf(64, 64), r32.innerSupports.map { it.size })
    }

    @Test
    fun memoryIsBoundedByTheFactoredRepresentation() {
        for (bits in listOf(17, 24, 30)) {
            val r = ScaleEngine.run(bits, crossCheck = false)
            assertTrue("2^$bits uses ${r.factoredBytes} bytes", r.factoredBytes < 1L shl 20)
            assertTrue(r.partition.innerSize <= ScaleEngine.INNER_TABLE_MAX)
        }
    }

    @Test
    fun corruptedReceiptValuesWouldBeDetectableByTheFingerprint() {
        val r = ScaleEngine.run(20, crossCheck = false)
        val term = 1.0 / sqrt(r.states.toDouble())
        // Dropping or duplicating one amplitude of magnitude 1/sqrt(N) shifts F by that much.
        assertTrue(term > 1000 * r.fingerprint.tolerance)
        assertFalse(r.fingerprint.sumRe.isNaN() || r.fingerprint.sumIm.isNaN())
    }
}
