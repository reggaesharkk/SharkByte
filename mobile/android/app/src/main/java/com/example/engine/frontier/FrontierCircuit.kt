package com.example.engine.frontier

import kotlin.math.PI
import kotlin.math.abs

class FrontierParseException(message: String) : Exception(message)

/** One gate of a connected circuit. [qubits] has one or two entries; [angle] is used by rx/ry/rz/cp/rzz. */
class FGate(val name: String, val qubits: IntArray, val angle: Double = 0.0) {
    val isTwoQubit get() = qubits.size == 2
    /** Clifford gates are H, X, Y, Z, S, Sdg, CX, CZ, SWAP. Rotations count as non-Clifford whatever their angle. */
    val isClifford get() = name in CLIFFORD

    companion object {
        val ONE_QUBIT = setOf("h", "x", "y", "z", "s", "sdg", "t", "tdg")
        val ROTATIONS = setOf("rx", "ry", "rz")
        val TWO_QUBIT = setOf("cx", "cz", "swap")
        val TWO_QUBIT_ANGLE = setOf("cp", "rzz")
        val CLIFFORD = setOf("h", "x", "y", "z", "s", "sdg", "cx", "cz", "swap")
    }
}

/** A query evaluated on the final state: one basis amplitude, or the expectation of a Pauli product. */
sealed interface FQuery {
    /** [bits] has one character per qubit; character k is qubit k (qubit 0 first). */
    class Amplitude(val bits: String) : FQuery
    /** [paulis] maps qubit -> one of 'X', 'Y', 'Z'; written like `Z0 Z39`. */
    class Expect(val text: String, val paulis: List<Pair<Int, Char>>) : FQuery
}

class FrontierCircuit(
    val name: String,
    val qubits: Int,
    val gates: List<FGate>,
    val queries: List<FQuery>,
) {
    val twoQubitGates get() = gates.count { it.isTwoQubit }
    val nonCliffordGates get() = gates.count { !it.isClifford }

    /** Circuit depth: the longest chain of gates that share a qubit (ASAP layering). */
    fun depth(): Int {
        val level = IntArray(qubits)
        var d = 0
        for (g in gates) {
            val l = g.qubits.maxOf { level[it] } + 1
            g.qubits.forEach { level[it] = l }
            if (l > d) d = l
        }
        return d
    }

    /** The two-qubit interaction graph is connected (every qubit reachable from qubit 0). */
    fun interactionGraphConnected(): Boolean {
        if (qubits == 1) return true
        val parent = IntArray(qubits) { it }
        fun find(x: Int): Int { var a = x; while (parent[a] != a) { parent[a] = parent[parent[a]]; a = parent[a] }; return a }
        for (g in gates) if (g.isTwoQubit) parent[find(g.qubits[0])] = find(g.qubits[1])
        val root = find(0)
        return (0 until qubits).all { find(it) == root }
    }

    companion object {
        const val MAX_QUBITS = 128
        const val MAX_GATES = 20_000
        const val MAX_QUERIES = 64
        const val MAX_SOURCE_BYTES = 262_144
        private val BLOCK = Regex("^\\s*quantum\\s+([A-Za-z_]\\w{0,63})\\s*\\{([\\s\\S]*)\\}\\s*$")
        private val DECIMAL = Regex("[+-]?(?:[0-9]+(?:\\.[0-9]*)?|\\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
        private val INDEX = Regex("0|[1-9][0-9]{0,2}")
        private val PAULI = Regex("([XYZ])(0|[1-9][0-9]{0,2})")

        /**
         * Grammar (one statement per `;`, `//` comments):
         *   quantum NAME { qubits N; GATE...; amplitude BITS; expect P_i P_j ...; }
         * Gates: h x y z s sdg t tdg Q | rx ry rz ANGLE Q | cx cz swap A B | cp rzz ANGLE A B.
         * Angles are decimal radians in [-4π, 4π]. Gates must come before queries.
         */
        fun parse(source: String): FrontierCircuit {
            if (source.toByteArray(Charsets.UTF_8).size > MAX_SOURCE_BYTES) throw FrontierParseException("Source exceeds $MAX_SOURCE_BYTES bytes")
            val stripped = source.lines().joinToString("\n") { it.substringBefore("//") }
            val block = BLOCK.matchEntire(stripped) ?: throw FrontierParseException("Expected: quantum NAME { ... }")
            val name = block.groupValues[1]
            var n = -1
            val gates = ArrayList<FGate>()
            val queries = ArrayList<FQuery>()
            for (raw in block.groupValues[2].split(";")) {
                val stmt = raw.trim()
                if (stmt.isEmpty()) continue
                val p = stmt.split(Regex("\\s+"))
                val op = p[0]
                val a = p.drop(1)
                fun q(s: String): Int {
                    if (!INDEX.matches(s)) throw FrontierParseException("Invalid qubit index '$s' in '$stmt'")
                    val v = s.toInt()
                    if (v >= n) throw FrontierParseException("Qubit $v out of range in '$stmt'")
                    return v
                }
                fun angle(s: String): Double {
                    if (!DECIMAL.matches(s)) throw FrontierParseException("Invalid decimal angle '$s' in '$stmt'")
                    val v = s.toDouble()
                    if (!v.isFinite() || abs(v) > 4 * PI) throw FrontierParseException("Angle outside [-4π, 4π] in '$stmt'")
                    return v
                }
                fun needQubits() { if (n < 0) throw FrontierParseException("Declare qubits before '$stmt'") }
                fun noQueriesYet() { if (queries.isNotEmpty()) throw FrontierParseException("Gate after a query: '$stmt'") }
                when {
                    op == "qubits" -> {
                        if (n >= 0 || a.size != 1 || !INDEX.matches(a[0])) throw FrontierParseException("Invalid qubits declaration '$stmt'")
                        n = a[0].toInt()
                        if (n !in 1..MAX_QUBITS) throw FrontierParseException("Qubit count $n outside [1, $MAX_QUBITS]")
                    }
                    op in FGate.ONE_QUBIT -> {
                        needQubits(); noQueriesYet()
                        if (a.size != 1) throw FrontierParseException("'$op' takes one qubit")
                        gates += FGate(op, intArrayOf(q(a[0])))
                    }
                    op in FGate.ROTATIONS -> {
                        needQubits(); noQueriesYet()
                        if (a.size != 2) throw FrontierParseException("'$op' takes an angle and a qubit")
                        gates += FGate(op, intArrayOf(q(a[1])), angle(a[0]))
                    }
                    op in FGate.TWO_QUBIT || op in FGate.TWO_QUBIT_ANGLE -> {
                        needQubits(); noQueriesYet()
                        val withAngle = op in FGate.TWO_QUBIT_ANGLE
                        if (a.size != (if (withAngle) 3 else 2)) throw FrontierParseException("Wrong operand count in '$stmt'")
                        val off = if (withAngle) 1 else 0
                        val x = q(a[off]); val y = q(a[off + 1])
                        if (x == y) throw FrontierParseException("Two-qubit gate on one qubit: '$stmt'")
                        gates += FGate(op, intArrayOf(x, y), if (withAngle) angle(a[0]) else 0.0)
                    }
                    op == "amplitude" -> {
                        needQubits()
                        if (a.size != 1 || a[0].length != n || a[0].any { it != '0' && it != '1' }) {
                            throw FrontierParseException("amplitude needs a $n-character bit string (qubit 0 first)")
                        }
                        queries += FQuery.Amplitude(a[0])
                    }
                    op == "expect" -> {
                        needQubits()
                        if (a.isEmpty()) throw FrontierParseException("expect needs Pauli factors like Z0 X3")
                        val seen = HashSet<Int>()
                        val ps = a.map { t ->
                            val m = PAULI.matchEntire(t) ?: throw FrontierParseException("Invalid Pauli factor '$t'")
                            val qq = q(m.groupValues[2])
                            if (!seen.add(qq)) throw FrontierParseException("Qubit $qq repeated in '$stmt'")
                            qq to m.groupValues[1][0]
                        }.sortedBy { it.first }
                        queries += FQuery.Expect(ps.joinToString(" ") { "${it.second}${it.first}" }, ps)
                    }
                    else -> throw FrontierParseException("Unsupported operation '$op'")
                }
                if (gates.size > MAX_GATES) throw FrontierParseException("Gate limit exceeded ($MAX_GATES)")
                if (queries.size > MAX_QUERIES) throw FrontierParseException("Query limit exceeded ($MAX_QUERIES)")
            }
            if (n < 0) throw FrontierParseException("Circuit requires a qubits declaration")
            if (queries.isEmpty()) throw FrontierParseException("Circuit requires at least one amplitude or expect query")
            return FrontierCircuit(name, n, gates, queries)
        }
    }
}
