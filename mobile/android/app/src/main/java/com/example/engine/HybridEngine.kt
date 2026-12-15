package com.example.engine

import kotlin.math.PI
import kotlin.math.abs

class HybridException(message: String) : Exception(message)

data class HybridIterationRecord(
    val iteration: Int,
    val thetaBefore: Double,
    val thetaAfter: Double,
    val generatedCircuit: String,
    val counts: Map<String, Int>,
    val probabilities: Map<String, Double>,
    val feedbackStdout: String
)

data class HybridExecutionResult(
    val name: String,
    val qubits: Int,
    val shots: Int,
    val iterations: Int,
    val initialTheta: Double,
    val finalTheta: Double,
    val step: Double,
    val history: List<HybridIterationRecord>,
    val sourceSha256: String,
    val wallMillis: Long
)

object HybridEngine {
    const val MIN_QUBITS = 2
    const val MAX_QUBITS = 6
    const val MAX_ITERATIONS = 8
    private val HEADER_REGEX = Regex("^\\s*hybrid\\s+([A-Za-z_]\\w*)\\s*\\{([\\s\\S]*)\\}\\s*$")

    private fun extractBlock(body: String, keyword: String): String? {
        val pattern = Regex("\\b$keyword\\s*\\{")
        val match = pattern.find(body) ?: return null
        var idx = match.range.last + 1
        var depth = 1
        val start = idx
        while (idx < body.length && depth > 0) {
            when (body[idx]) {
                '{' -> depth++
                '}' -> depth--
            }
            idx++
        }
        if (depth != 0) throw HybridException("Unterminated '$keyword' block")
        return body.substring(start, idx - 1).trim()
    }

    fun run(source: String): HybridExecutionResult {
        val startNs = System.nanoTime()
        val stripped = source.lines().joinToString("\n") { it.substringBefore("//") }
        val match = HEADER_REGEX.matchEntire(stripped)
            ?: throw HybridException("Expected 'hybrid NAME { prepare { ... } quantum { ... } feedback { ... } update { ... } }'")
        val name = match.groupValues[1]
        val body = match.groupValues[2]

        val prepareBlock = extractBlock(body, "prepare")
            ?: throw HybridException("Missing prepare { ... } block")
        val quantumBlock = extractBlock(body, "quantum")
            ?: throw HybridException("Missing quantum { ... } block")
        val feedbackBlock = extractBlock(body, "feedback")
            ?: throw HybridException("Missing feedback { ... } block")
        val updateBlock = extractBlock(body, "update")

        val settings = mutableMapOf<String, Double>()
        for (rawStmt in prepareBlock.split(";")) {
            val stmt = rawStmt.trim()
            if (stmt.isEmpty()) continue
            val parts = stmt.split("=")
            if (parts.size != 2) throw HybridException("Invalid prepare statement: $stmt")
            val key = parts[0].trim()
            val value = parts[1].trim().toDoubleOrNull()
                ?: throw HybridException("Invalid numeric value in prepare: $stmt")
            settings[key] = value
        }

        val qubits = (settings["qubits"] ?: throw HybridException("prepare requires qubits")).toInt()
        if (qubits !in MIN_QUBITS..MAX_QUBITS) {
            throw HybridException("Hybrid qubits must be in $MIN_QUBITS..$MAX_QUBITS")
        }
        val shots = (settings["shots"] ?: 1024.0).toInt()
        val seedBase = (settings["seed"] ?: 20261110.0).toLong()
        val iterations = (settings["iterations"] ?: 1.0).toInt()
        if (iterations !in 1..MAX_ITERATIONS) {
            throw HybridException("Hybrid iterations must be in 1..$MAX_ITERATIONS")
        }
        val initialTheta = settings["theta"] ?: 0.0
        val step = settings["step"] ?: 0.0
        var theta = initialTheta

        val history = mutableListOf<HybridIterationRecord>()

        for (iter in 1..iterations) {
            if (abs(theta) > PI + 1e-9) {
                throw HybridException("theta ($theta) moved outside bounded range [-π, π]")
            }
            val iterSeed = seedBase + (iter - 1)
            val expandedQuantum = buildString {
                appendLine("quantum ${name}_iter$iter {")
                appendLine("    qubits $qubits;")
                appendLine("    shots $shots;")
                appendLine("    seed $iterSeed;")
                for (rawStmt in quantumBlock.split(";")) {
                    val stmt = rawStmt.trim()
                    if (stmt.isEmpty()) continue
                    val tokens = stmt.split(Regex("\\s+")).toMutableList()
                    val op = tokens[0].lowercase()
                    if (op in listOf("cp", "rx", "ry", "rz") && tokens.size >= 2 && tokens[1] == "theta") {
                        tokens[1] = "%.12f".format(java.util.Locale.US, theta)
                    }
                    appendLine("    ${tokens.joinToString(" ")};")
                }
                appendLine("}")
            }

            val qRes = QuantumEngine.evaluateDense(expandedQuantum)

            // Build classical SharkVM feedback program with injected count_XX variables
            val vmProgram = buildString {
                for ((bitstring, count) in qRes.counts) {
                    appendLine("let count_$bitstring = $count;")
                }
                appendLine("let shots = $shots;")
                appendLine("let iteration = $iter;")
                appendLine(feedbackBlock)
            }
            val fbRes = SharkVmEngine.run(vmProgram)

            // Evaluate update block if provided
            val thetaBefore = theta
            if (!updateBlock.isNullOrBlank()) {
                theta = evaluateUpdate(updateBlock, theta, step, qRes.counts)
            }

            history.add(
                HybridIterationRecord(
                    iteration = iter,
                    thetaBefore = thetaBefore,
                    thetaAfter = theta,
                    generatedCircuit = expandedQuantum.trim(),
                    counts = qRes.counts,
                    probabilities = qRes.probabilities,
                    feedbackStdout = fbRes.stdout.trim()
                )
            )
        }

        val wallMs = (System.nanoTime() - startNs) / 1_000_000L
        return HybridExecutionResult(
            name = name,
            qubits = qubits,
            shots = shots,
            iterations = iterations,
            initialTheta = initialTheta,
            finalTheta = theta,
            step = step,
            history = history,
            sourceSha256 = HashUtil.sha256Hex(source),
            wallMillis = wallMs
        )
    }

    private fun evaluateUpdate(
        block: String,
        theta: Double,
        step: Double,
        counts: Map<String, Int>
    ): Double {
        val compact = block.replace(Regex("\\s+"), " ").trim()
        val ifElse = Regex(
            "^if\\s*\\(\\s*(\\w+)\\s*(==|!=|<=|>=|<|>)\\s*(\\w+)\\s*\\)\\s*\\{([^}]*)\\}\\s*(?:else\\s*\\{([^}]*)\\})?$"
        ).matchEntire(compact)

        val chosenAssign = if (ifElse != null) {
            val lhs = resolveCountOrInt(ifElse.groupValues[1], counts)
            val op = ifElse.groupValues[2]
            val rhs = resolveCountOrInt(ifElse.groupValues[3], counts)
            val cond = when (op) {
                "==" -> lhs == rhs
                "!=" -> lhs != rhs
                "<" -> lhs < rhs
                "<=" -> lhs <= rhs
                ">" -> lhs > rhs
                ">=" -> lhs >= rhs
                else -> false
            }
            if (cond) ifElse.groupValues[4].trim() else ifElse.groupValues[5].trim()
        } else {
            compact
        }

        if (chosenAssign.isEmpty()) return theta
        val stmt = chosenAssign.trim().removeSuffix(";").trim()
        return when {
            stmt == "theta = theta - step" -> theta - step
            stmt == "theta = theta + step" -> theta + step
            stmt == "theta = theta" -> theta
            stmt.startsWith("theta =") -> {
                val rhs = stmt.substringAfter("=").trim()
                rhs.toDoubleOrNull() ?: throw HybridException("Unsupported update expression: $stmt")
            }
            else -> throw HybridException("Unsupported update statement: $stmt")
        }
    }

    private fun resolveCountOrInt(token: String, counts: Map<String, Int>): Long {
        token.toLongOrNull()?.let { return it }
        if (token.startsWith("count_")) {
            val key = token.removePrefix("count_")
            return (counts[key] ?: 0).toLong()
        }
        throw HybridException("Unknown variable in update condition: $token")
    }
}
