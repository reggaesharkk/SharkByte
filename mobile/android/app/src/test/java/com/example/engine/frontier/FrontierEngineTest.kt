package com.example.engine.frontier

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import kotlin.math.abs
import kotlin.math.sqrt
import kotlin.random.Random

/** Budget, outcome and parser behaviour. Correctness oracles here are closed forms only, never the engine. */
class FrontierEngineTest {
    private fun corpus(name: String) = File("../../../validation/frontier_mps/corpus/$name").readText()
    private fun budget(bond: Int = 64, mem: Long = 1L shl 30, work: Long = 50_000_000_000L, wall: Long = 60_000,
                       policy: MpsEngine.Policy = MpsEngine.Policy.NO_TRUNCATION, tol: Double? = null) =
        MpsEngine.Budget(bond, mem, work, wall, policy, tol)

    private fun assertNoResults(r: MpsEngine.Result) {
        assertFalse(r.outcome.success)
        assertTrue(r.amplitudes.isEmpty()); assertTrue(r.expectations.isEmpty()); assertNull(r.normSquared)
    }

    @Test
    fun ghzMatchesClosedForm() {
        val c = FrontierCircuit.parse(corpus("ghz_chain_100.sb"))
        val r = MpsEngine.run(c, budget())
        assertEquals(MpsEngine.Outcome.NUMERICAL, r.outcome)
        for (a in r.amplitudes) {
            val want = if (a.bits.all { it == '0' } || a.bits.all { it == '1' }) 1 / sqrt(2.0) else 0.0
            assertEquals(want, a.re, 1e-12); assertEquals(0.0, a.im, 1e-12)
        }
        assertEquals(2, r.maxBond)
        assertEquals(1.0, r.normSquared!!, 1e-12)
    }

    @Test
    fun reversedControlIsRoutedCorrectly() {
        val c = FrontierCircuit.parse("quantum t { qubits 4; x 3; cx 3 0; swap 1 3; amplitude 1100; amplitude 1001; }")
        val r = MpsEngine.run(c, budget())
        assertEquals(1.0, r.amplitudes[0].re, 1e-12)
        assertEquals(0.0, r.amplitudes[1].re, 1e-12)
    }

    @Test
    fun bondBudgetStopsWithoutResults() {
        val r = MpsEngine.run(FrontierCircuit.parse(corpus("growth_20_d10_s1p0_2716.sb")), budget(bond = 8))
        assertEquals(MpsEngine.Outcome.BUDGET_EXHAUSTED, r.outcome)
        assertTrue(r.reason!!.startsWith("bond"))
        assertNoResults(r)
    }

    @Test
    fun memoryWorkWallAndCancelEachStop() {
        val c = FrontierCircuit.parse(corpus("growth_20_d10_s1p0_2716.sb"))
        MpsEngine.run(c, budget(mem = 20_000)).let { assertEquals("memory", it.reason); assertNoResults(it) }
        MpsEngine.run(c, budget(work = 100_000)).let { assertEquals("work", it.reason); assertNoResults(it) }
        val big = FrontierCircuit.parse(corpus("growth_20_d14_s1p0_34307.sb"))
        MpsEngine.run(big, budget(bond = 256, wall = 1)).let { assertEquals("wall_time", it.reason); assertNoResults(it) }
        val m = MpsEngine.Monitor().apply { cancelled = true }
        MpsEngine.run(c, budget(), m).let { assertEquals(MpsEngine.Outcome.CANCELLED, it.outcome); assertNoResults(it) }
    }

    @Test
    fun truncationOutcomesFollowTheDeclaredTolerance() {
        val c = FrontierCircuit.parse(corpus("growth_20_d10_s1p0_2716.sb"))
        val tr = MpsEngine.Policy.TRUNCATE_TO_MAX_BOND
        val tight = MpsEngine.run(c, budget(bond = 8, policy = tr, tol = 1e-6))
        assertEquals(MpsEngine.Outcome.ACCURACY_BUDGET_EXCEEDED, tight.outcome); assertNoResults(tight)
        val loose = MpsEngine.run(c, budget(bond = 8, policy = tr, tol = 10.0))
        assertEquals(MpsEngine.Outcome.TRUNCATION_BOUNDED_APPROXIMATION, loose.outcome)
        assertTrue(loose.truncationBound <= 10.0 && loose.truncationEvents > 0 && loose.maxBond <= 8)
        val none = MpsEngine.run(c, budget(bond = 8, policy = tr, tol = null))
        assertEquals(MpsEngine.Outcome.UNCERTIFIED_APPROXIMATION, none.outcome)
        // In exact arithmetic ||psi||^2 = 1 - discarded weight; the residual is rounding only.
        assertTrue(none.normIdentityResidual!! < 1e-10)
        // A circuit that never needs truncation stays NUMERICAL under the truncating policy.
        val ghz = MpsEngine.run(FrontierCircuit.parse(corpus("ghz_chain_40.sb")), budget(bond = 2, policy = tr, tol = 0.0))
        assertEquals(MpsEngine.Outcome.NUMERICAL, ghz.outcome)
    }

    @Test
    fun boundIsSumOfSquareRoots() {
        val r = MpsEngine.run(FrontierCircuit.parse(corpus("growth_20_d10_s1p0_2716.sb")),
            budget(bond = 8, policy = MpsEngine.Policy.TRUNCATE_TO_MAX_BOND))
        val w = r.floorWeight + r.truncatedWeight
        assertTrue(r.truncationBound >= sqrt(w) * (1 - 1e-12))
        assertTrue(r.truncationBound <= sqrt((r.truncationEvents + r.floorEvents) * w) * (1 + 1e-9))
    }

    @Test
    fun parserRejectsMalformedSources() {
        val bad = listOf(
            "quantum t { qubits 2; h 0; }",                              // no query
            "quantum t { qubits 2; amplitude 00; h 0; }",                // gate after query
            "quantum t { qubits 2; ccx 0 1; amplitude 00; }",            // unsupported gate
            "quantum t { qubits 2; rx 13.0 0; amplitude 00; }",          // angle outside [-4pi, 4pi]
            "quantum t { qubits 2; cx 0 0; amplitude 00; }",             // same qubit twice
            "quantum t { qubits 2; h 2; amplitude 00; }",                // out of range
            "quantum t { qubits 2; amplitude 0; }",                      // wrong length
            "quantum t { qubits 2; expect Z0 Z0; }",                     // repeated qubit
            "quantum t { qubits 129; amplitude 0; }",                    // too many qubits
            "qubits 2; amplitude 00;",                                   // no block
        )
        for (s in bad) assertThrows(s, FrontierParseException::class.java) { FrontierCircuit.parse(s) }
    }

    @Test
    fun jacobiSvdReconstructsAndHandlesUnderflowingColumns() {
        val rnd = Random(7)
        for ((m, n) in listOf(1 to 1, 3 to 5, 8 to 8, 17 to 6, 64 to 64)) {
            val re = DoubleArray(m * n) { rnd.nextDouble(-1.0, 1.0) }; val im = DoubleArray(m * n) { rnd.nextDouble(-1.0, 1.0) }
            // Make some columns tiny, as truncated states do (norms around 1e-157).
            if (n > 4) for (i in 0 until m) { re[2 * m + i] *= 1e-157; im[2 * m + i] *= 1e-157; re[3 * m + i] *= 1e-160 }
            val s = ComplexSvd.svd(m, n, re, im)
            for (j in 1 until s.p) assertTrue(s.s[j - 1] >= s.s[j])
            var worst = 0.0
            for (i in 0 until m) for (j in 0 until n) {
                var ar = 0.0; var ai = 0.0
                for (k in 0 until s.p) {   // sum_k U[i,k] s_k conj(V[j,k])
                    val ur = s.uRe[i + k * m]; val ui = s.uIm[i + k * m]; val vr = s.vRe[j + k * n]; val vi = -s.vIm[j + k * n]
                    ar += s.s[k] * (ur * vr - ui * vi); ai += s.s[k] * (ur * vi + ui * vr)
                }
                worst = maxOf(worst, abs(ar - re[i + j * m]), abs(ai - im[i + j * m]))
            }
            assertTrue("reconstruction error $worst for ${m}x$n", worst < 1e-12)
        }
    }
}
