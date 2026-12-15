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

    @Test
    fun cancellationStopsEveryWorkerAndThePoolIsReusable() {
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
        canceller.join()
        val stoppedAt = m.done.get()
        Thread.sleep(200)
        assertEquals("no chunk kept running after cancellation", stoppedAt, m.done.get())
        assertTrue(stoppedAt < (1L shl 34))
        println("cancelled 2^34 after ${"%,d".format(stoppedAt)} amplitudes in ${(System.nanoTime() - t0) / 1_000_000} ms")
        val after = ScaleEngine.run(20, crossCheck = false, threads = 4)
        assertTrue(after.passed)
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
