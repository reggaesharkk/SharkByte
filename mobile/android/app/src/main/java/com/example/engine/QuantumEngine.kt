package com.example.engine

import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.cos
import kotlin.math.hypot
import kotlin.math.sin
import kotlin.math.sqrt
import kotlin.random.Random

class QuantumException(message: String) : Exception(message)

data class Complex(val re: Double, val im: Double) {
    operator fun plus(o: Complex) = Complex(re + o.re, im + o.im)
    operator fun minus(o: Complex) = Complex(re - o.re, im - o.im)
    operator fun times(o: Complex) = Complex(re * o.re - im * o.im, re * o.im + im * o.re)
    operator fun times(s: Double) = Complex(re * s, im * s)
    operator fun unaryMinus() = Complex(-re, -im)
    fun conj() = Complex(re, -im)
    fun absSq(): Double = re * re + im * im
    fun absVal(): Double = hypot(re, im)

    companion object {
        val ZERO = Complex(0.0, 0.0)
        val ONE = Complex(1.0, 0.0)
    }
}

sealed interface QuantumGate {
    data class H(val target: Int) : QuantumGate
    data class X(val target: Int) : QuantumGate
    data class Z(val target: Int) : QuantumGate
    data class Cx(val control: Int, val target: Int) : QuantumGate
    data class Cp(val angle: Double, val control: Int, val target: Int) : QuantumGate
    data class Rx(val angle: Double, val target: Int) : QuantumGate
    data class Ry(val angle: Double, val target: Int) : QuantumGate
    data class Rz(val angle: Double, val target: Int) : QuantumGate
}

data class ParsedCircuit(
    val name: String,
    val qubits: Int,
    val shots: Int,
    val seed: Long,
    val gates: List<QuantumGate>
)

data class DenseQuantumResult(
    val circuitName: String,
    val qubits: Int,
    val gateCount: Int,
    val shots: Int,
    val seed: Long,
    val normalization: Double,
    val referenceMaxAmplitudeError: Double,
    val probabilities: Map<String, Double>,
    val counts: Map<String, Int>,
    val openQasm: String,
    val sourceSha256: String,
    val wallMillis: Long
)

data class SparseFrontierResult(
    val circuitName: String,
    val qubits: Int,
    val gateCount: Int,
    val supportCap: Int,
    val peakPopulatedStates: Int,
    val finalPopulatedStates: Int,
    val normalization: Double,
    val topProbabilities: List<Pair<String, Double>>,
    val sourceSha256: String,
    val wallMillis: Long,
    val status: String
)

object QuantumEngine {
    const val MAX_DENSE_QUBITS = 6
    const val MAX_FRONTIER_QUBITS = 40
    const val MAX_GATES = 1024
    const val MAX_SHOTS = 100_000
    private val INV_SQRT2 = 1.0 / sqrt(2.0)
    private val BLOCK_REGEX = Regex("^\\s*quantum\\s+([A-Za-z_]\\w*)\\s*\\{([\\s\\S]*)\\}\\s*$")
    private val DECIMAL_REGEX = Regex("[+-]?(?:[0-9]+(?:\\.[0-9]*)?|\\.[0-9]+)")

    fun parseCircuit(source: String, maxQubits: Int = MAX_DENSE_QUBITS): ParsedCircuit {
        if (source.toByteArray(Charsets.UTF_8).size > 65536) {
            throw QuantumException("Source exceeds 65536 bytes")
        }
        val stripped = source.lines().joinToString("\n") { it.substringBefore("//") }
        val blockMatch = BLOCK_REGEX.matchEntire(stripped)
        val circuitName = blockMatch?.groupValues?.get(1) ?: "circuit"
        val body = blockMatch?.groupValues?.get(2) ?: stripped

        var n: Int? = null
        var shots = 1024
        var seed = 20261109L
        var measured = false
        val gates = mutableListOf<QuantumGate>()

        val lines = body.lines()
        lines.forEachIndexed { lineIdx, rawLine ->
            val clean = rawLine.substringBefore("//")
            for (rawStmt in clean.split(";")) {
                val stmt = rawStmt.trim()
                if (stmt.isEmpty()) continue
                val parts = stmt.split(Regex("\\s+"))
                val op = parts[0].lowercase()
                val args = parts.drop(1)
                val lineNo = lineIdx + 1
                try {
                    when (op) {
                        "qubits" -> {
                            if (n != null || args.size != 1) throw QuantumException("One qubit declaration required")
                            val count = args[0].toIntOrNull() ?: throw QuantumException("Invalid qubit count")
                            if (count !in 1..maxQubits) {
                                throw QuantumException("Qubit count $count outside supported range [1, $maxQubits]")
                            }
                            n = count
                        }
                        "shots" -> {
                            if (args.size != 1) throw QuantumException("shots requires one integer")
                            val s = args[0].toIntOrNull() ?: throw QuantumException("Invalid shots")
                            if (s !in 1..MAX_SHOTS) throw QuantumException("Shot limit exceeded (1..$MAX_SHOTS)")
                            shots = s
                        }
                        "seed" -> {
                            if (args.size != 1) throw QuantumException("seed requires one integer")
                            val s = args[0].toLongOrNull() ?: throw QuantumException("Invalid seed")
                            if (s < 0L) throw QuantumException("Seed must be non-negative")
                            seed = s
                        }
                        "measure_all" -> {
                            if (n == null || args.isNotEmpty() || measured) {
                                throw QuantumException("Invalid measure_all placement")
                            }
                            measured = true
                        }
                        "cp" -> {
                            val qCount = n ?: throw QuantumException("Declare qubits before gates")
                            if (measured) throw QuantumException("Gate after measure_all")
                            if (args.size != 3) throw QuantumException("cp requires angle control target")
                            if (!DECIMAL_REGEX.matches(args[0])) throw QuantumException("Invalid CP decimal angle")
                            val angle = args[0].toDouble()
                            if (!angle.isFinite() || abs(angle) > 4.0 * PI) {
                                throw QuantumException("CP angle outside [-4π, 4π]")
                            }
                            val ctrl = args[1].toIntOrNull() ?: throw QuantumException("Invalid CP control index")
                            val tgt = args[2].toIntOrNull() ?: throw QuantumException("Invalid CP target index")
                            if (ctrl !in 0 until qCount || tgt !in 0 until qCount || ctrl == tgt) {
                                throw QuantumException("Invalid CP control/target indices")
                            }
                            gates.add(QuantumGate.Cp(angle, ctrl, tgt))
                        }
                        "rx", "ry", "rz" -> {
                            val qCount = n ?: throw QuantumException("Declare qubits before gates")
                            if (measured || args.size != 2) throw QuantumException("$op requires angle and qubit")
                            if (!DECIMAL_REGEX.matches(args[0])) throw QuantumException("Invalid rotation decimal angle")
                            val angle = args[0].toDouble()
                            if (!angle.isFinite() || abs(angle) > 4.0 * PI) {
                                throw QuantumException("Rotation angle outside [-4π, 4π]")
                            }
                            val tgt = args[1].toIntOrNull() ?: throw QuantumException("Invalid qubit index")
                            if (tgt !in 0 until qCount) throw QuantumException("Qubit index $tgt out of range")
                            gates.add(
                                when (op) {
                                    "rx" -> QuantumGate.Rx(angle, tgt)
                                    "ry" -> QuantumGate.Ry(angle, tgt)
                                    else -> QuantumGate.Rz(angle, tgt)
                                }
                            )
                        }
                        "h", "x", "z" -> {
                            val qCount = n ?: throw QuantumException("Declare qubits before gates")
                            if (measured) throw QuantumException("Gate after measure_all")
                            if (args.size != 1) throw QuantumException("$op requires 1 qubit index")
                            val tgt = args[0].toIntOrNull() ?: throw QuantumException("Invalid qubit index")
                            if (tgt !in 0 until qCount) throw QuantumException("Qubit index $tgt out of range")
                            gates.add(
                                when (op) {
                                    "h" -> QuantumGate.H(tgt)
                                    "x" -> QuantumGate.X(tgt)
                                    else -> QuantumGate.Z(tgt)
                                }
                            )
                        }
                        "cx" -> {
                            val qCount = n ?: throw QuantumException("Declare qubits before gates")
                            if (measured) throw QuantumException("Gate after measure_all")
                            if (args.size != 2) throw QuantumException("cx requires control and target")
                            val ctrl = args[0].toIntOrNull() ?: throw QuantumException("Invalid control index")
                            val tgt = args[1].toIntOrNull() ?: throw QuantumException("Invalid target index")
                            if (ctrl !in 0 until qCount || tgt !in 0 until qCount || ctrl == tgt) {
                                throw QuantumException("Invalid cx indices ($ctrl, $tgt)")
                            }
                            gates.add(QuantumGate.Cx(ctrl, tgt))
                        }
                        else -> throw QuantumException("Unsupported quantum operation: $op")
                    }
                    if (gates.size > MAX_GATES) throw QuantumException("Gate limit exceeded ($MAX_GATES)")
                } catch (e: QuantumException) {
                    throw QuantumException("Line $lineNo: ${e.message}")
                }
            }
        }

        val finalQubits = n ?: throw QuantumException("Circuit requires qubits declaration")
        if (!measured) throw QuantumException("Circuit requires measure_all;")
        return ParsedCircuit(circuitName, finalQubits, shots, seed, gates)
    }

    private fun simulateStatevector(circuit: ParsedCircuit): Array<Complex> {
        val size = 1 shl circuit.qubits
        val state = Array(size) { Complex.ZERO }
        state[0] = Complex.ONE

        for (gate in circuit.gates) {
            when (gate) {
                is QuantumGate.H -> {
                    val mask = 1 shl gate.target
                    for (i in 0 until size) {
                        if ((i and mask) != 0) continue
                        val j = i or mask
                        val a = state[i]
                        val b = state[j]
                        state[i] = (a + b) * INV_SQRT2
                        state[j] = (a - b) * INV_SQRT2
                    }
                }
                is QuantumGate.X -> {
                    val mask = 1 shl gate.target
                    for (i in 0 until size) {
                        if ((i and mask) != 0) continue
                        val j = i or mask
                        val tmp = state[i]
                        state[i] = state[j]
                        state[j] = tmp
                    }
                }
                is QuantumGate.Z -> {
                    val mask = 1 shl gate.target
                    for (i in 0 until size) {
                        if ((i and mask) != 0) state[i] = -state[i]
                    }
                }
                is QuantumGate.Cx -> {
                    val ctrlMask = 1 shl gate.control
                    val tgtMask = 1 shl gate.target
                    for (i in 0 until size) {
                        if ((i and ctrlMask) != 0 && (i and tgtMask) == 0) {
                            val j = i or tgtMask
                            val tmp = state[i]
                            state[i] = state[j]
                            state[j] = tmp
                        }
                    }
                }
                is QuantumGate.Cp -> {
                    val both = (1 shl gate.control) or (1 shl gate.target)
                    val phase = Complex(cos(gate.angle), sin(gate.angle))
                    for (i in 0 until size) {
                        if ((i and both) == both) state[i] = state[i] * phase
                    }
                }
                is QuantumGate.Rx -> {
                    val mask = 1 shl gate.target
                    val c = cos(gate.angle / 2.0)
                    val s = sin(gate.angle / 2.0)
                    val minusIS = Complex(0.0, -s)
                    for (low in 0 until size) {
                        if ((low and mask) != 0) continue
                        val high = low or mask
                        val a = state[low]
                        val b = state[high]
                        state[low] = a * c + b * minusIS
                        state[high] = b * c + a * minusIS
                    }
                }
                is QuantumGate.Ry -> {
                    val mask = 1 shl gate.target
                    val c = cos(gate.angle / 2.0)
                    val s = sin(gate.angle / 2.0)
                    for (low in 0 until size) {
                        if ((low and mask) != 0) continue
                        val high = low or mask
                        val a = state[low]
                        val b = state[high]
                        state[low] = a * c - b * s
                        state[high] = a * s + b * c
                    }
                }
                is QuantumGate.Rz -> {
                    val mask = 1 shl gate.target
                    val c = cos(gate.angle / 2.0)
                    val s = sin(gate.angle / 2.0)
                    val pLow = Complex(c, -s)
                    val pHigh = Complex(c, s)
                    for (low in 0 until size) {
                        if ((low and mask) != 0) continue
                        val high = low or mask
                        state[low] = state[low] * pLow
                        state[high] = state[high] * pHigh
                    }
                }
            }
        }
        return state
    }

    /** Independent out-of-place reference simulator matching sharkbyte_alpha/quantum.py */
    private fun independentReference(circuit: ParsedCircuit): Array<Complex> {
        val size = 1 shl circuit.qubits
        var state = Array(size) { Complex.ZERO }
        state[0] = Complex.ONE

        for (gate in circuit.gates) {
            val updated = Array(size) { Complex.ZERO }
            when (gate) {
                is QuantumGate.H -> {
                    val mask = 1 shl gate.target
                    for (i in 0 until size) {
                        val amp = state[i]
                        if (amp.re == 0.0 && amp.im == 0.0) continue
                        val low = i and mask.inv()
                        val high = i or mask
                        updated[low] = updated[low] + amp * INV_SQRT2
                        val sign = if ((i and mask) != 0) -1.0 else 1.0
                        updated[high] = updated[high] + amp * (INV_SQRT2 * sign)
                    }
                }
                is QuantumGate.X -> {
                    val mask = 1 shl gate.target
                    for (i in 0 until size) updated[i xor mask] = updated[i xor mask] + state[i]
                }
                is QuantumGate.Z -> {
                    val mask = 1 shl gate.target
                    for (i in 0 until size) {
                        val sign = if ((i and mask) != 0) -1.0 else 1.0
                        updated[i] = updated[i] + state[i] * sign
                    }
                }
                is QuantumGate.Cx -> {
                    val ctrlMask = 1 shl gate.control
                    val tgtMask = 1 shl gate.target
                    for (i in 0 until size) {
                        val dest = if ((i and ctrlMask) != 0) i xor tgtMask else i
                        updated[dest] = updated[dest] + state[i]
                    }
                }
                is QuantumGate.Cp -> {
                    val both = (1 shl gate.control) or (1 shl gate.target)
                    val phase = Complex(cos(gate.angle), sin(gate.angle))
                    for (i in 0 until size) {
                        updated[i] = if ((i and both) == both) state[i] * phase else state[i]
                    }
                }
                is QuantumGate.Rx -> {
                    val mask = 1 shl gate.target
                    val phase = Complex(cos(gate.angle / 2.0), sin(gate.angle / 2.0))
                    val flip = Complex(0.0, -phase.im)
                    for (i in 0 until size) {
                        val amp = state[i]
                        updated[i] = updated[i] + amp * phase.re
                        updated[i xor mask] = updated[i xor mask] + amp * flip
                    }
                }
                is QuantumGate.Ry -> {
                    val mask = 1 shl gate.target
                    val c = cos(gate.angle / 2.0)
                    val s = sin(gate.angle / 2.0)
                    for (i in 0 until size) {
                        val amp = state[i]
                        val high = (i and mask) != 0
                        updated[i] = updated[i] + amp * c
                        updated[i xor mask] = updated[i xor mask] + amp * (if (high) -s else s)
                    }
                }
                is QuantumGate.Rz -> {
                    val mask = 1 shl gate.target
                    val phase = Complex(cos(gate.angle / 2.0), sin(gate.angle / 2.0))
                    val conj = phase.conj()
                    for (i in 0 until size) {
                        val high = (i and mask) != 0
                        updated[i] = updated[i] + state[i] * (if (high) phase else conj)
                    }
                }
            }
            state = updated
        }
        return state
    }

    fun toOpenQasm(circuit: ParsedCircuit): String {
        val lines = mutableListOf(
            "OPENQASM 3.0;",
            "include \"stdgates.inc\";",
            "qubit[${circuit.qubits}] q;",
            "bit[${circuit.qubits}] c;"
        )
        for (gate in circuit.gates) {
            when (gate) {
                is QuantumGate.H -> lines.add("h q[${gate.target}];")
                is QuantumGate.X -> lines.add("x q[${gate.target}];")
                is QuantumGate.Z -> lines.add("z q[${gate.target}];")
                is QuantumGate.Cx -> lines.add("cx q[${gate.control}], q[${gate.target}];")
                is QuantumGate.Cp -> lines.add("cp(${gate.angle}) q[${gate.control}], q[${gate.target}];")
                is QuantumGate.Rx -> lines.add("rx(${gate.angle}) q[${gate.target}];")
                is QuantumGate.Ry -> lines.add("ry(${gate.angle}) q[${gate.target}];")
                is QuantumGate.Rz -> lines.add("rz(${gate.angle}) q[${gate.target}];")
            }
        }
        for (i in 0 until circuit.qubits) {
            lines.add("c[$i] = measure q[$i];")
        }
        return lines.joinToString("\n")
    }

    fun evaluateDense(source: String): DenseQuantumResult {
        val startNs = System.nanoTime()
        val circuit = parseCircuit(source, MAX_DENSE_QUBITS)
        val state = simulateStatevector(circuit)
        val reference = independentReference(circuit)

        var maxError = 0.0
        var norm = 0.0
        for (i in state.indices) {
            val err = (state[i] - reference[i]).absVal()
            if (err > maxError) maxError = err
            norm += state[i].absSq()
        }
        if (maxError > 1e-11) throw QuantumException("Quantum reference mismatch: $maxError")
        if (abs(norm - 1.0) > 1e-10) throw QuantumException("State normalization failed: $norm")

        val probs = LinkedHashMap<String, Double>()
        val labels = mutableListOf<String>()
        val cumulative = DoubleArray(state.size)
        var running = 0.0
        for (i in state.indices) {
            val label = i.toString(2).padStart(circuit.qubits, '0')
            val p = state[i].absSq()
            probs[label] = p
            labels.add(label)
            running += p / norm
            cumulative[i] = running
        }

        val rng = Random(circuit.seed)
        val counts = LinkedHashMap<String, Int>()
        labels.forEach { counts[it] = 0 }
        repeat(circuit.shots) {
            val r = rng.nextDouble()
            var chosen = labels.lastIndex
            for (i in cumulative.indices) {
                if (r < cumulative[i]) {
                    chosen = i
                    break
                }
            }
            val key = labels[chosen]
            counts[key] = (counts[key] ?: 0) + 1
        }

        val wallMs = (System.nanoTime() - startNs) / 1_000_000L
        return DenseQuantumResult(
            circuitName = circuit.name,
            qubits = circuit.qubits,
            gateCount = circuit.gates.size,
            shots = circuit.shots,
            seed = circuit.seed,
            normalization = norm,
            referenceMaxAmplitudeError = maxError,
            probabilities = probs,
            counts = counts,
            openQasm = toOpenQasm(circuit),
            sourceSha256 = HashUtil.sha256Hex(source),
            wallMillis = wallMs
        )
    }

    /**
     * Frontier30 sparse CPU simulator: supports up to 40 qubits with an explicit
     * populated-state support cap. Refuses expansion cleanly when cap would be exceeded.
     */
    fun evaluateFrontierSparse(source: String, supportCap: Int = 16384): SparseFrontierResult {
        val startNs = System.nanoTime()
        val circuit = parseCircuit(source, MAX_FRONTIER_QUBITS)
        // Primitive open-addressing sparse state (no boxing): fast and memory-lean at 10^5..10^6 states.
        var state = SparseState.basis(0L)
        var peakStates = 1
        for (gate in circuit.gates) {
            state = SparseState.apply(state, gate, supportCap, circuit.qubits)
            if (state.size > peakStates) peakStates = state.size
        }
        val norm = state.normSquared()

        // Top-64 by probability without sorting the whole support.
        val top = java.util.PriorityQueue<Pair<Long, Double>>(65, compareBy { it.second })
        state.forEach { k, r, i ->
            val p = r * r + i * i
            if (top.size < 64) top.add(k to p) else if (p > top.peek()!!.second) { top.poll(); top.add(k to p) }
        }
        val sortedTop = top.sortedByDescending { it.second }
            .map { (k, p) -> k.toString(2).padStart(circuit.qubits, '0') to p }

        val wallMs = (System.nanoTime() - startNs) / 1_000_000L
        return SparseFrontierResult(
            circuitName = circuit.name,
            qubits = circuit.qubits,
            gateCount = circuit.gates.size,
            supportCap = supportCap,
            peakPopulatedStates = peakStates,
            finalPopulatedStates = state.size,
            normalization = norm,
            topProbabilities = sortedTop,
            sourceSha256 = HashUtil.sha256Hex(source),
            wallMillis = wallMs,
            status = "FRONTIER_SPARSE_COMPLETED"
        )
    }
}
