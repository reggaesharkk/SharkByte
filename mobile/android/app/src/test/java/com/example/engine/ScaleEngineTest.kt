package com.example.engine

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class ScaleEngineTest {

    @Test
    fun baseCircuitIsByteIdenticalToRepositoryExample() {
        assertEquals(ScaleEngine.BASE_SOURCE_SHA256, HashUtil.sha256Hex(ScaleEngine.BASE_SOURCE))
    }

    @Test
    fun repositoryFamilyMatchesDesktopSupportCounts() {
        for (bits in ScaleEngine.REPO_MIN_BITS..ScaleEngine.REPO_MAX_BITS) {
            val r = ScaleEngine.run(bits, crossCheck = false)
            assertEquals("support for 2^$bits", 1L shl bits, r.states)
            assertEquals(r.states, r.enumerated)
            assertTrue("pass 2^$bits: sum=${r.probabilitySum} err=${r.maxUniformProbabilityError}", r.passed)
            println("2^$bits  states=${r.states}  components=${r.components.size}  enum=${"%.1f".format(r.enumerateMillis)} ms")
        }
    }

    @Test
    fun bruteForceSparseEvolutionAgreesWithFactoredState() {
        for (bits in listOf(17, 20)) {
            val r = ScaleEngine.run(bits, crossCheck = true)
            assertEquals(1 shl bits, r.crossCheckStates)
            assertTrue("cross-check delta ${r.crossCheckMaxAmplitudeDelta}", r.crossCheckMaxAmplitudeDelta!! <= 1e-12)
            assertEquals("PASS", r.crossCheckNote)
            println("cross-check 2^$bits: ${r.crossCheckStates} states, max |Δamp| = ${r.crossCheckMaxAmplitudeDelta}, ${"%.0f".format(r.crossCheckMillis)} ms")
        }
    }

    @Test
    fun sparseStateMatchesDenseSimulatorOnSmallCircuits() {
        val src = """
            quantum t {
                qubits 5;
                h 0; cx 0 1; ry 0.7 2; cp 1.1 2 3; rx -0.4 4; h 3; cx 3 4; rz 0.9 1; z 2; x 0; h 4;
                measure_all;
            }
        """.trimIndent()
        val dense = QuantumEngine.evaluateDense(src)
        val circuit = QuantumEngine.parseCircuit(src, 40)
        var st = SparseState.basis(0)
        for (g in circuit.gates) st = SparseState.apply(st, g, 1 shl 20, circuit.qubits)
        st.forEach { k, r, i ->
            val bitstring = k.toString(2).padStart(5, '0')
            val expected = dense.probabilities[bitstring] ?: 0.0
            assertEquals("p($bitstring)", expected, r * r + i * i, 1e-12)
        }
        assertEquals(1.0, st.normSquared(), 1e-12)
    }

    @Test
    fun billionScaleTimings() {
        for (bits in listOf(24, 28, 32)) {
            val r = ScaleEngine.run(bits, crossCheck = false)
            assertTrue(r.passed)
            println(
                "2^$bits = ${"%,d".format(r.states)} states: enum ${"%.0f".format(r.enumerateMillis)} ms on ${r.threads} threads " +
                    "(${"%.2f".format(r.statesPerSecond / 1e9)} G states/s), sum=${r.probabilitySum}, err=${r.maxUniformProbabilityError}"
            )
        }
    }
}

class PerformanceTest {
    @Test
    fun vmThroughputExampleRunsWithinDocumentedLimit() {
        val r = SharkVmEngine.run(SharkByteExamples.CLASSICAL_THROUGHPUT)
        println("VM: ${r.instructionsExecuted} instructions in ${r.wallMillis} ms -> ${"%.1f".format(r.instructionsExecuted / (r.wallMillis / 1000.0) / 1e6)} M instr/s; stdout=${r.stdout.trim().replace('\n', ' ')}")
        assertTrue(r.instructionsExecuted <= 50_000_000)
    }

    @Test
    fun frontierMillionStateRunsOnPrimitiveSparseState() {
        val r = QuantumEngine.evaluateFrontierSparse(SharkByteExamples.FRONTIER_MILLION, 1 shl 20)
        println("Frontier million: ${r.finalPopulatedStates} states, norm=${r.normalization}, ${r.wallMillis} ms")
        assertEquals(1 shl 20, r.finalPopulatedStates)
        assertEquals(1.0, r.normalization, 1e-12)
    }
}
