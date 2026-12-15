package com.example.ui

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.example.BuildConfig
import com.example.engine.ComputeMode
import com.example.engine.HashUtil
import com.example.engine.HybridEngine
import com.example.engine.HybridIterationRecord
import com.example.engine.LucidConfig
import com.example.engine.LucidDynamicsEngine
import com.example.engine.LucidPreset
import com.example.engine.LucidSimulationResult
import com.example.engine.QuantumEngine
import com.example.engine.ScaleEngine
import com.example.engine.frontier.FrontierCircuit
import com.example.engine.frontier.FrontierJson
import com.example.engine.frontier.FrontierParseException
import com.example.engine.frontier.FrontierPresets
import com.example.engine.frontier.MpsEngine
import com.example.proof.ProofBundle
import com.example.proof.ReceiptAttestor
import com.example.proof.ReceiptStore
import com.example.engine.ReceiptVerificationResult
import com.example.engine.SharkByteExamples
import com.example.engine.SharkVmEngine
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.TimeZone
import java.util.UUID
import kotlin.math.abs

enum class ResultTab(val label: String) {
    OUTPUT("Output"),
    METRICS("Metrics"),
    ARTIFACT("Bytecode / QASM"),
    RECEIPT("JSON Receipt")
}

data class ProbabilityBarEntry(
    val bitstring: String,
    val probability: Double,
    val count: Int? = null
)

data class ComputeRunOutput(
    val executionId: String,
    val mode: ComputeMode,
    val statusLine: String,
    val outputText: String,
    val metricsText: String,
    val artifactText: String,
    val receiptJson: String,
    val recordSha256: String,
    val sourceSha256: String,
    val wallMillis: Long,
    val probabilityBars: List<ProbabilityBarEntry> = emptyList(),
    val hybridHistory: List<HybridIterationRecord> = emptyList()
)

data class SavedReceipt(
    val id: String,
    val timestampUtc: String,
    val workspace: String,
    val title: String,
    val recordSha256: String,
    val receiptJson: String,
    /** The program that produced this receipt (hashed into source_sha256), when there is one. */
    val sourceText: String? = null,
    /** Hardware key attestation over this receipt (ReceiptAttestor), when the device produced one. */
    val attestationJson: String? = null
)

/** One finished Frontier Lab run: the parsed circuit, the engine result and the sealed receipt hash. */
data class FrontierRun(val circuit: FrontierCircuit, val result: MpsEngine.Result, val recordSha256: String,
                       val budget: FrontierPresets.BudgetPreset)

data class StudioUiState(
    // Compute workspace
    val mode: ComputeMode = ComputeMode.QUANTUM,
    val sourceCode: String = SharkByteExamples.QUANTUM_BELL,
    val selectedExampleId: String = "bell",
    val sparseSupportCap: Int = 16384,
    val isComputeRunning: Boolean = false,
    val computeError: String? = null,
    val latestCompute: ComputeRunOutput? = null,
    /** Incremented when a user-started compute run finishes (success or error); drives UI auto-scroll. */
    val computeRunSeq: Int = 0,
    val activeResultTab: ResultTab = ResultTab.OUTPUT,
    val phaseFlipRate: Float = 0.10f,

    // Lucid Dynamics workspace
    val lucidPresetId: String = "IVb_coupled_memory",
    val lucidP0: Float = 0.0f,
    val lucidLambdaSim: Float = 7.20f,
    val lucidLambdaLucid: Float = 0.30f,
    val lucidKappaMeta: Float = 2.50f,
    val lucidDuration: Float = 160f,
    val isLucidRunning: Boolean = false,
    val lucidError: String? = null,
    val latestLucid: LucidSimulationResult? = null,

    // Scale Lab workspace
    val scaleBits: Int = 24,
    val scaleCrossCheck: Boolean = true,
    val isScaleRunning: Boolean = false,
    val scalePhase: String = "",
    val scaleProgress: Float = 0f,
    val scaleProcessed: Long = 0,
    val scaleTotal: Long = 0,
    val scaleElapsedMs: Long = 0,
    val scaleError: String? = null,
    val latestScale: ScaleEngine.Result? = null,
    val scaleRecordSha256: String? = null,
    val scaleHistory: List<ScaleEngine.Result> = emptyList(),
    val scaleRunSeq: Int = 0,

    // Frontier Lab: connected circuits (MPS engine)
    val frontierPresetId: String = FrontierPresets.ALL.first().id,
    val frontierSource: String = FrontierPresets.ALL.first().source,
    val frontierBudget: FrontierPresets.BudgetPreset = FrontierPresets.ALL.first().budget,
    val isFrontierRunning: Boolean = false,
    val frontierGatesDone: Int = 0,
    val frontierGatesTotal: Int = 0,
    val frontierError: String? = null,
    val latestFrontier: FrontierRun? = null,
    val frontierRunSeq: Int = 0,
    val frontierBenchmarkDone: Int = 0,
    val frontierBenchmarkTotal: Int = 0,
    /** Receipt ids of the latest benchmark run, in suite order. */
    val frontierBenchmarkReceiptIds: List<String> = emptyList(),

    // Receipts & Verification workspace
    val receipts: List<SavedReceipt> = emptyList(),
    val selectedReceiptId: String? = null,
    val editableReceiptJson: String = "",
    val verificationResult: ReceiptVerificationResult? = null
)

class StudioViewModel : ViewModel() {
    companion object {
        const val MAX_RECEIPTS = 300
    }

    private val _uiState = MutableStateFlow(StudioUiState())
    val uiState: StateFlow<StudioUiState> = _uiState.asStateFlow()

    init {
        // Run the initial Bell circuit on startup so Compute opens populated. Lucid ODE is no longer on the mobile
        // navigation (v0.8.0); its engine, receipts and verification remain.
        runComputeInternal(userInitiated = false)
    }

    fun selectMode(mode: ComputeMode) {
        val defaultExample = SharkByteExamples.defaultFor(mode)
        _uiState.update {
            it.copy(
                mode = mode,
                sourceCode = defaultExample.source,
                selectedExampleId = defaultExample.id,
                computeError = null
            )
        }
    }

    fun loadExample(exampleId: String) {
        val ex = SharkByteExamples.ALL_EXAMPLES.firstOrNull { it.id == exampleId } ?: return
        _uiState.update {
            it.copy(
                mode = ex.mode,
                sourceCode = ex.source,
                selectedExampleId = ex.id,
                sparseSupportCap = when (ex.id) {
                    "million" -> 1 shl 20
                    "sparse40" -> maxOf(it.sparseSupportCap, 262_144)
                    else -> it.sparseSupportCap
                },
                computeError = null
            )
        }
    }

    fun updateSourceCode(code: String) {
        _uiState.update { it.copy(sourceCode = code, computeError = null) }
    }

    fun updateSparseSupportCap(cap: Int) {
        _uiState.update { it.copy(sparseSupportCap = cap) }
    }

    fun selectResultTab(tab: ResultTab) {
        _uiState.update { it.copy(activeResultTab = tab) }
    }

    fun updatePhaseFlipRate(rate: Float) {
        _uiState.update { it.copy(phaseFlipRate = rate.coerceIn(0f, 0.5f)) }
    }

    fun runCompute() = runComputeInternal(userInitiated = true)

    private fun runComputeInternal(userInitiated: Boolean) {
        val state = _uiState.value
        if (state.isComputeRunning) return
        val mode = state.mode
        val source = state.sourceCode
        val cap = state.sparseSupportCap

        _uiState.update { it.copy(isComputeRunning = true, computeError = null) }

        viewModelScope.launch {
            try {
                val output = withContext(Dispatchers.Default) {
                    executeCompute(mode, source, cap)
                }
                val receiptEntry = SavedReceipt(
                    id = output.executionId,
                    timestampUtc = utcNow(),
                    workspace = mode.label,
                    title = "${mode.badge} · ${output.executionId.take(8)}",
                    recordSha256 = output.recordSha256,
                    receiptJson = output.receiptJson,
                    sourceText = source
                )
                if (userInitiated) persist(receiptEntry)
                _uiState.update { current ->
                    val nextReceipts = (listOf(receiptEntry) + current.receipts).take(MAX_RECEIPTS)
                    current.copy(
                        isComputeRunning = false,
                        computeRunSeq = if (userInitiated) current.computeRunSeq + 1 else current.computeRunSeq,
                        latestCompute = output,
                        computeError = null,
                        receipts = nextReceipts,
                        selectedReceiptId = current.selectedReceiptId ?: receiptEntry.id,
                        editableReceiptJson = if (current.selectedReceiptId == null) receiptEntry.receiptJson else current.editableReceiptJson
                    )
                }
            } catch (e: Exception) {
                _uiState.update {
                    it.copy(
                        isComputeRunning = false,
                        computeRunSeq = if (userInitiated) it.computeRunSeq + 1 else it.computeRunSeq,
                        computeError = e.message ?: "Execution failed"
                    )
                }
            }
        }
    }

    private fun executeCompute(mode: ComputeMode, source: String, supportCap: Int): ComputeRunOutput {
        val execId = "sb-${UUID.randomUUID().toString().take(8)}"
        val now = utcNow()

        return when (mode) {
            ComputeMode.CLASSICAL -> {
                val res = SharkVmEngine.run(source)
                val receipt = HashUtil.sealReceipt(
                    JSONObject().apply {
                        put("schema", "sharkbyte.run.v1")
                        put("execution_id", execId)
                        put("timestamp_utc", now)
                        put("mode", "classical")
                        put("backend", "sharkvm_v2_kotlin")
                        put("compiler_version", SharkVmEngine.COMPILER_VERSION)
                        put("source_sha256", res.sourceSha256)
                        put("bytecode_sha256", res.bytecodeSha256)
                        put("result", JSONObject().apply {
                            put("stdout", res.stdout)
                            put("vm_instruction_count", res.instructionsExecuted)
                            put("vm_step_limit", res.stepLimit)
                            put("peak_frames", res.peakFrames)
                            put("heap_arrays", res.heapArrays)
                            put("heap_elements", res.heapElements)
                            put("wall_millis", res.wallMillis)
                        })
                    }
                )
                val metrics = buildString {
                    appendLine("execution_id         : $execId")
                    appendLine("backend              : SharkVM v2 (bounded i64)")
                    appendLine("instructions_executed: ${res.instructionsExecuted} / ${res.stepLimit}")
                    appendLine("peak_call_frames     : ${res.peakFrames}")
                    appendLine("heap_arrays          : ${res.heapArrays} (${res.heapElements} elements)")
                    appendLine("bytecode_bytes       : ${res.bytecode.size}")
                    appendLine("wall_time_ms         : ${res.wallMillis}")
                    appendLine("source_sha256        : ${res.sourceSha256}")
                    appendLine("bytecode_sha256      : ${res.bytecodeSha256}")
                    append("record_sha256        : ${receipt.getString("record_sha256")}")
                }
                val artifact = buildString {
                    appendLine(res.disassembly)
                    appendLine()
                    appendLine("Encoded SBVM v2 bytes (hex):")
                    append(HashUtil.bytesToHex(res.bytecode))
                }
                ComputeRunOutput(
                    executionId = execId,
                    mode = mode,
                    statusLine = "Completed · ${res.instructionsExecuted} VM instructions · ${res.wallMillis} ms",
                    outputText = res.stdout.ifEmpty { "(program halted with no stdout)" },
                    metricsText = metrics,
                    artifactText = artifact,
                    receiptJson = receipt.toString(2),
                    recordSha256 = receipt.getString("record_sha256"),
                    sourceSha256 = res.sourceSha256,
                    wallMillis = res.wallMillis
                )
            }

            ComputeMode.QUANTUM -> {
                val res = QuantumEngine.evaluateDense(source)
                val probsJson = JSONObject()
                val countsJson = JSONObject()
                res.probabilities.forEach { (k, v) -> probsJson.put(k, v) }
                res.counts.forEach { (k, v) -> countsJson.put(k, v) }
                val receipt = HashUtil.sealReceipt(
                    JSONObject().apply {
                        put("schema", "sharkbyte.quantum.v1")
                        put("execution_id", execId)
                        put("timestamp_utc", now)
                        put("mode", "quantum")
                        put("backend", "classical_statevector_simulator")
                        put("real_quantum_hardware_used", false)
                        put("circuit", res.circuitName)
                        put("source_sha256", res.sourceSha256)
                        put("qasm_sha256", HashUtil.sha256Hex(res.openQasm))
                        put("result", JSONObject().apply {
                            put("qubits", res.qubits)
                            put("gates", res.gateCount)
                            put("shots", res.shots)
                            put("seed", res.seed)
                            put("normalization", res.normalization)
                            put("reference_max_amplitude_error", res.referenceMaxAmplitudeError)
                            put("probabilities", probsJson)
                            put("counts", countsJson)
                        })
                    }
                )
                val bars = res.probabilities.entries
                    .filter { it.value > 1e-6 || (res.counts[it.key] ?: 0) > 0 }
                    .sortedByDescending { it.value }
                    .take(16)
                    .map { ProbabilityBarEntry(it.key, it.value, res.counts[it.key]) }

                val outText = buildString {
                    appendLine("Circuit: ${res.circuitName} (${res.qubits} qubits, ${res.gateCount} gates)")
                    appendLine("Reference check: PASS (max Δ = ${"%.2e".format(Locale.US, res.referenceMaxAmplitudeError)})")
                    appendLine("Norm: ${"%.12f".format(Locale.US, res.normalization)} · Shots: ${res.shots} (seed ${res.seed})")
                    appendLine()
                    appendLine("State   Probability   Counts")
                    appendLine("──────  ───────────   ──────")
                    bars.forEach { b ->
                        appendLine(
                            "|${b.bitstring}⟩  ${"%9.5f%%".format(Locale.US, b.probability * 100.0)}   ${b.count ?: 0}"
                        )
                    }
                }.trimEnd()

                val metrics = buildString {
                    appendLine("execution_id    : $execId")
                    appendLine("backend         : Dense CPU Statevector + Matrix Reference")
                    appendLine("hardware_used   : false (classical CPU simulation)")
                    appendLine("qubits / gates  : ${res.qubits} / ${res.gateCount}")
                    appendLine("shots / seed    : ${res.shots} / ${res.seed}")
                    appendLine("normalization   : ${res.normalization}")
                    appendLine("ref_max_error   : ${"%.3e".format(Locale.US, res.referenceMaxAmplitudeError)}")
                    appendLine("wall_time_ms    : ${res.wallMillis}")
                    appendLine("source_sha256   : ${res.sourceSha256}")
                    append("record_sha256   : ${receipt.getString("record_sha256")}")
                }

                ComputeRunOutput(
                    executionId = execId,
                    mode = mode,
                    statusLine = "Verified · ${res.qubits}q ${res.gateCount} gates · ref Δ ${"%.1e".format(Locale.US, res.referenceMaxAmplitudeError)}",
                    outputText = outText,
                    metricsText = metrics,
                    artifactText = res.openQasm,
                    receiptJson = receipt.toString(2),
                    recordSha256 = receipt.getString("record_sha256"),
                    sourceSha256 = res.sourceSha256,
                    wallMillis = res.wallMillis,
                    probabilityBars = bars
                )
            }

            ComputeMode.HYBRID -> {
                val res = HybridEngine.run(source)
                val historyArr = JSONArray()
                res.history.forEach { h ->
                    historyArr.put(
                        JSONObject().apply {
                            put("iteration", h.iteration)
                            put("theta_before", h.thetaBefore)
                            put("theta_after", h.thetaAfter)
                            put("feedback_stdout", h.feedbackStdout)
                            put("counts", JSONObject(h.counts))
                        }
                    )
                }
                val receipt = HashUtil.sealReceipt(
                    JSONObject().apply {
                        put("schema", "sharkbyte.hybrid.v1")
                        put("execution_id", execId)
                        put("timestamp_utc", now)
                        put("mode", "hybrid")
                        put("status", "HYBRID_ITERATIVE_EXECUTED")
                        put("real_quantum_hardware_used", false)
                        put("name", res.name)
                        put("qubits", res.qubits)
                        put("shots", res.shots)
                        put("iterations", res.iterations)
                        put("initial_theta", res.initialTheta)
                        put("final_theta", res.finalTheta)
                        put("source_sha256", res.sourceSha256)
                        put("history", historyArr)
                    }
                )
                val outText = buildString {
                    appendLine("Hybrid '${res.name}' · ${res.qubits}q · ${res.iterations} iterations")
                    appendLine("θ trajectory: ${"%.4f".format(Locale.US, res.initialTheta)} → ${"%.4f".format(Locale.US, res.finalTheta)} rad")
                    appendLine()
                    res.history.forEach { h ->
                        val c00 = h.counts["0".repeat(res.qubits)] ?: 0
                        appendLine("Iter ${h.iteration}: θ=${"%.4f".format(Locale.US, h.thetaBefore)} → ${"%.4f".format(Locale.US, h.thetaAfter)} | count_${"0".repeat(res.qubits)}=$c00 | fb=[${h.feedbackStdout.replace("\n", ", ")}]")
                    }
                }.trimEnd()

                val lastProbs = res.history.lastOrNull()?.let { last ->
                    last.probabilities.entries
                        .sortedByDescending { it.value }
                        .take(8)
                        .map { ProbabilityBarEntry(it.key, it.value, last.counts[it.key]) }
                } ?: emptyList()

                val metrics = buildString {
                    appendLine("execution_id  : $execId")
                    appendLine("status        : HYBRID_ITERATIVE_EXECUTED")
                    appendLine("qubits / shots: ${res.qubits} / ${res.shots}")
                    appendLine("iterations    : ${res.iterations}")
                    appendLine("theta_start   : ${res.initialTheta}")
                    appendLine("theta_final   : ${res.finalTheta}")
                    appendLine("wall_time_ms  : ${res.wallMillis}")
                    appendLine("source_sha256 : ${res.sourceSha256}")
                    append("record_sha256 : ${receipt.getString("record_sha256")}")
                }

                val artifact = res.history.joinToString("\n\n") { h ->
                    "// Iteration ${h.iteration} (θ = ${"%.6f".format(Locale.US, h.thetaBefore)})\n${h.generatedCircuit}"
                }

                ComputeRunOutput(
                    executionId = execId,
                    mode = mode,
                    statusLine = "Completed · ${res.iterations} hybrid iterations · θ=${"%.3f".format(Locale.US, res.finalTheta)}",
                    outputText = outText,
                    metricsText = metrics,
                    artifactText = artifact,
                    receiptJson = receipt.toString(2),
                    recordSha256 = receipt.getString("record_sha256"),
                    sourceSha256 = res.sourceSha256,
                    wallMillis = res.wallMillis,
                    probabilityBars = lastProbs,
                    hybridHistory = res.history
                )
            }

            ComputeMode.FRONTIER -> {
                val res = QuantumEngine.evaluateFrontierSparse(source, supportCap)
                val topJson = JSONObject()
                res.topProbabilities.forEach { (k, v) -> topJson.put(k, v) }
                val receipt = HashUtil.sealReceipt(
                    JSONObject().apply {
                        put("schema", "sharkbyte.frontier30.v1")
                        put("execution_id", execId)
                        put("timestamp_utc", now)
                        put("mode", "frontier_sparse")
                        put("status", res.status)
                        put("circuit", res.circuitName)
                        put("qubits", res.qubits)
                        put("gates", res.gateCount)
                        put("support_cap", res.supportCap)
                        put("peak_populated_states", res.peakPopulatedStates)
                        put("final_populated_states", res.finalPopulatedStates)
                        put("normalization", res.normalization)
                        put("source_sha256", res.sourceSha256)
                        put("top_probabilities", topJson)
                        put("scope_note", "Sparse CPU representation; wide register does not imply dense 2^n simulation.")
                    }
                )
                val bars = res.topProbabilities.take(12).map { (bits, prob) ->
                    val displayBits = if (bits.length > 14) "${bits.take(6)}…${bits.takeLast(6)}" else bits
                    ProbabilityBarEntry(displayBits, prob, null)
                }
                val outText = buildString {
                    appendLine("Frontier30 Sparse: ${res.circuitName} (${res.qubits}-qubit register)")
                    appendLine("Populated states: peak ${res.peakPopulatedStates} / cap ${res.supportCap} · final ${res.finalPopulatedStates}")
                    appendLine("Norm: ${"%.12f".format(Locale.US, res.normalization)} · Wall: ${res.wallMillis} ms")
                    appendLine()
                    appendLine("Top populated basis states (showing ${res.topProbabilities.size.coerceAtMost(16)} of ${res.finalPopulatedStates}):")
                    res.topProbabilities.take(16).forEach { (bits, p) ->
                        appendLine("|$bits⟩  ${"%9.5f%%".format(Locale.US, p * 100.0)}")
                    }
                }.trimEnd()

                val metrics = buildString {
                    appendLine("execution_id          : $execId")
                    appendLine("backend               : Frontier30 Sparse CPU (Long-keyed)")
                    appendLine("register_qubits       : ${res.qubits}")
                    appendLine("gates                 : ${res.gateCount}")
                    appendLine("support_cap           : ${res.supportCap}")
                    appendLine("peak_populated_states : ${res.peakPopulatedStates}")
                    appendLine("final_populated_states: ${res.finalPopulatedStates}")
                    appendLine("normalization         : ${res.normalization}")
                    appendLine("wall_time_ms          : ${res.wallMillis}")
                    appendLine("source_sha256         : ${res.sourceSha256}")
                    append("record_sha256         : ${receipt.getString("record_sha256")}")
                }

                ComputeRunOutput(
                    executionId = execId,
                    mode = mode,
                    statusLine = "Sparse OK · ${res.qubits}q · peak ${res.peakPopulatedStates}/${res.supportCap} states · ${res.wallMillis} ms",
                    outputText = outText,
                    metricsText = metrics,
                    artifactText = "Frontier30 Sparse mode operates directly on the bounded circuit gate list (${res.gateCount} gates on ${res.qubits} qubits).\nNo SharkVM bytecode artifact emitted.",
                    receiptJson = receipt.toString(2),
                    recordSha256 = receipt.getString("record_sha256"),
                    sourceSha256 = res.sourceSha256,
                    wallMillis = res.wallMillis,
                    probabilityBars = bars
                )
            }
        }
    }

    // ---- Lucid Dynamics Controls ----

    fun selectLucidPreset(preset: LucidPreset) {
        _uiState.update {
            it.copy(
                lucidPresetId = preset.id,
                lucidP0 = preset.p0.toFloat(),
                lucidLambdaSim = preset.lambdaSim.toFloat(),
                lucidLambdaLucid = preset.lambdaLucid.toFloat(),
                lucidKappaMeta = preset.kappaMeta.toFloat(),
                lucidError = null
            )
        }
    }

    fun updateLucidParams(
        p0: Float = _uiState.value.lucidP0,
        lambdaSim: Float = _uiState.value.lucidLambdaSim,
        lambdaLucid: Float = _uiState.value.lucidLambdaLucid,
        kappaMeta: Float = _uiState.value.lucidKappaMeta,
        duration: Float = _uiState.value.lucidDuration
    ) {
        _uiState.update {
            it.copy(
                lucidP0 = p0.coerceIn(0f, 6f),
                lucidLambdaSim = lambdaSim.coerceIn(0f, 10f),
                lucidLambdaLucid = lambdaLucid.coerceIn(0f, 1f),
                lucidKappaMeta = kappaMeta.coerceIn(0f, 4f),
                lucidDuration = duration.coerceIn(40f, 400f),
                lucidError = null
            )
        }
    }

    fun isLucidCustom(): Boolean {
        val s = _uiState.value
        val preset = LucidDynamicsEngine.PRESETS.firstOrNull { it.id == s.lucidPresetId } ?: return true
        return abs(s.lucidP0 - preset.p0) > 1e-3 ||
            abs(s.lucidLambdaSim - preset.lambdaSim) > 1e-3 ||
            abs(s.lucidLambdaLucid - preset.lambdaLucid) > 1e-3 ||
            abs(s.lucidKappaMeta - preset.kappaMeta) > 1e-3
    }

    fun runLucidDynamics() = runLucidInternal(userInitiated = true)

    private fun runLucidInternal(userInitiated: Boolean) {
        val state = _uiState.value
        if (state.isLucidRunning) return
        val cfg = LucidConfig(
            presetId = state.lucidPresetId,
            p0 = state.lucidP0.toDouble(),
            lambdaSim = state.lucidLambdaSim.toDouble(),
            lambdaLucid = state.lucidLambdaLucid.toDouble(),
            kappaMeta = state.lucidKappaMeta.toDouble(),
            duration = state.lucidDuration.toDouble(),
            samples = 600
        )

        _uiState.update { it.copy(isLucidRunning = true, lucidError = null) }

        viewModelScope.launch {
            try {
                val res = withContext(Dispatchers.Default) {
                    LucidDynamicsEngine.simulate(cfg)
                }
                val receiptEntry = SavedReceipt(
                    id = "lucid-${res.recordSha256.take(8)}",
                    timestampUtc = utcNow(),
                    workspace = "Lucid ODE",
                    title = "${res.effectiveRegime} · T=${res.config.duration.toInt()}",
                    recordSha256 = res.recordSha256,
                    receiptJson = res.receiptJson
                )
                if (userInitiated) persist(receiptEntry)
                _uiState.update { current ->
                    val nextReceipts = (listOf(receiptEntry) + current.receipts).take(MAX_RECEIPTS)
                    current.copy(
                        isLucidRunning = false,
                        latestLucid = res,
                        lucidError = null,
                        receipts = nextReceipts,
                        selectedReceiptId = current.selectedReceiptId ?: receiptEntry.id,
                        editableReceiptJson = if (current.selectedReceiptId == null) receiptEntry.receiptJson else current.editableReceiptJson
                    )
                }
            } catch (e: Exception) {
                _uiState.update {
                    it.copy(
                        isLucidRunning = false,
                        lucidError = e.message ?: "Lucid Dynamics ODE integration failed"
                    )
                }
            }
        }
    }

    // ---- Receipts & Verification Controls ----

    private var store: ReceiptStore? = null
    private val pendingSaves = mutableListOf<SavedReceipt>()

    /** Connects on-device receipt storage: loads saved receipts and keeps new ones across restarts. */
    fun attachStore(receiptStore: ReceiptStore) {
        if (store != null) return
        store = receiptStore
        viewModelScope.launch {
            val loaded = withContext(Dispatchers.IO) {
                synchronized(pendingSaves) { pendingSaves.forEach(receiptStore::save); pendingSaves.clear() }
                receiptStore.loadAll()
            }
            _uiState.update { current ->
                val merged = (current.receipts + loaded).distinctBy { it.id }
                    .sortedByDescending { it.timestampUtc }
                    .take(MAX_RECEIPTS)
                current.copy(receipts = merged)
            }
        }
    }

    private fun persist(receipt: SavedReceipt) {
        viewModelScope.launch(Dispatchers.IO) {
            // Sign with a fresh hardware-attested key first (about a second; longer with StrongBox). A device that
            // cannot attest keeps the receipt unsigned, exactly as before.
            val attested = if (receipt.attestationJson != null) receipt else runCatching {
                val canonical = ProofBundle.canonicalBytesOf(JSONObject(receipt.receiptJson)).toByteArray(Charsets.UTF_8)
                ReceiptAttestor.attest(receipt.recordSha256, canonical)
            }.getOrNull()?.let { receipt.copy(attestationJson = it) } ?: receipt
            if (attested !== receipt) _uiState.update { current ->
                current.copy(receipts = current.receipts.map { if (it.id == attested.id) attested else it })
            }
            val s = store
            if (s == null) synchronized(pendingSaves) { pendingSaves.add(attested) }
            else runCatching { s.save(attested) }
        }
    }

    fun deleteReceipt(id: String) {
        store?.let { s -> viewModelScope.launch(Dispatchers.IO) { s.delete(id) } }
        _uiState.update { current ->
            val remaining = current.receipts.filterNot { it.id == id }
            val wasSelected = current.selectedReceiptId == id
            current.copy(
                receipts = remaining,
                selectedReceiptId = if (wasSelected) remaining.firstOrNull()?.id else current.selectedReceiptId,
                editableReceiptJson = if (wasSelected) remaining.firstOrNull()?.receiptJson.orEmpty() else current.editableReceiptJson,
                verificationResult = if (wasSelected) null else current.verificationResult
            )
        }
    }

    // ---------------------------------------------------------------- Scale Lab
    private var scaleMonitor: ScaleEngine.Monitor? = null

    fun selectScaleBits(bits: Int) {
        if (_uiState.value.isScaleRunning) return
        _uiState.update { it.copy(scaleBits = bits.coerceIn(ScaleEngine.REPO_MIN_BITS, ScaleEngine.MAX_BITS)) }
    }

    fun setScaleCrossCheck(enabled: Boolean) {
        _uiState.update { it.copy(scaleCrossCheck = enabled) }
    }

    fun cancelScale() {
        scaleMonitor?.cancelled = true
    }

    fun runScale() {
        val state = _uiState.value
        if (state.isScaleRunning) return
        val bits = state.scaleBits
        val crossCheck = state.scaleCrossCheck
        val monitor = ScaleEngine.Monitor().also { scaleMonitor = it }
        val started = System.nanoTime()
        _uiState.update {
            it.copy(isScaleRunning = true, scaleError = null, scaleProgress = 0f, scaleProcessed = 0,
                scaleTotal = 1L shl bits, scalePhase = ScaleEngine.Phase.FACTORING.label, scaleElapsedMs = 0)
        }
        // Progress poller: reads the engine's atomics; never blocks the worker threads.
        val poller = viewModelScope.launch {
            while (isActive) {
                _uiState.update {
                    it.copy(
                        scalePhase = monitor.phase.label,
                        scaleProgress = monitor.fraction(),
                        scaleProcessed = monitor.done.get(),
                        scaleTotal = if (monitor.total > 0) monitor.total else it.scaleTotal,
                        scaleElapsedMs = (System.nanoTime() - started) / 1_000_000
                    )
                }
                delay(50)
            }
        }
        viewModelScope.launch {
            try {
                val res = withContext(Dispatchers.Default) { ScaleEngine.run(bits, crossCheck, monitor) }
                val receipt = HashUtil.sealReceipt(scaleReceipt(res))
                val sha = receipt.getString("record_sha256")
                val entry = SavedReceipt(
                    id = "scale-${sha.take(8)}",
                    timestampUtc = utcNow(),
                    workspace = "Scale Lab",
                    title = "2^${res.bits} · ${"%,d".format(Locale.US, res.states)} states",
                    recordSha256 = sha,
                    receiptJson = receipt.toString(2),
                    sourceText = ScaleEngine.sourceFor(res.bits)
                )
                persist(entry)
                _uiState.update { current ->
                    current.copy(
                        isScaleRunning = false,
                        latestScale = res,
                        scaleRecordSha256 = sha,
                        scaleProgress = 1f,
                        scaleProcessed = res.enumerated,
                        scaleElapsedMs = res.totalMillis.toLong(),
                        scaleHistory = (current.scaleHistory + res).takeLast(12),
                        scaleRunSeq = current.scaleRunSeq + 1,
                        receipts = (listOf(entry) + current.receipts).take(MAX_RECEIPTS),
                        selectedReceiptId = current.selectedReceiptId ?: entry.id,
                        editableReceiptJson = if (current.selectedReceiptId == null) entry.receiptJson else current.editableReceiptJson
                    )
                }
            } catch (e: ScaleEngine.Cancelled) {
                _uiState.update { it.copy(isScaleRunning = false, scaleError = "Cancelled after ${"%,d".format(Locale.US, it.scaleProcessed)} amplitudes.") }
            } catch (e: OutOfMemoryError) {
                _uiState.update { it.copy(isScaleRunning = false, scaleError = "RESOURCE_STOP: not enough memory on this device.") }
            } catch (e: Exception) {
                _uiState.update { it.copy(isScaleRunning = false, scaleError = e.message ?: "Scale run failed") }
            } finally {
                poller.cancel()
                scaleMonitor = null
            }
        }
    }

    // ---------------------------------------------------------------- Frontier Lab (connected circuits)
    private var frontierMonitor: MpsEngine.Monitor? = null

    fun selectFrontierPreset(id: String) {
        if (_uiState.value.isFrontierRunning) return
        val p = FrontierPresets.ALL.firstOrNull { it.id == id } ?: return
        _uiState.update { it.copy(frontierPresetId = p.id, frontierSource = p.source, frontierBudget = p.budget, frontierError = null) }
    }

    fun updateFrontierSource(text: String) {
        _uiState.update { it.copy(frontierSource = text, frontierPresetId = "custom") }
    }

    fun selectFrontierBudget(b: FrontierPresets.BudgetPreset) {
        if (!_uiState.value.isFrontierRunning) _uiState.update { it.copy(frontierBudget = b) }
    }

    fun cancelFrontier() { frontierMonitor?.cancelled = true }

    fun runFrontier() {
        val state = _uiState.value
        if (state.isFrontierRunning) return
        val source = state.frontierSource
        val budgetPreset = state.frontierBudget
        val circuit = try { FrontierCircuit.parse(source) } catch (e: FrontierParseException) {
            _uiState.update { it.copy(frontierError = "UNSUPPORTED: ${e.message}", frontierRunSeq = it.frontierRunSeq + 1) }
            return
        }
        viewModelScope.launch {
            _uiState.update { it.copy(isFrontierRunning = true, frontierError = null, frontierBenchmarkDone = 0, frontierBenchmarkTotal = 0) }
            try {
                executeFrontier(source, circuit, budgetPreset, "Frontier Lab", "")
            } finally {
                _uiState.update { it.copy(isFrontierRunning = false) }
            }
        }
    }

    /**
     * Runs FrontierPresets.BENCHMARK one workload after another on this device, each with its own sealed receipt
     * (workspace "Frontier Benchmark"). Cancel stops the current workload and the rest of the suite.
     */
    fun runFrontierBenchmark() {
        if (_uiState.value.isFrontierRunning) return
        val suite = FrontierPresets.BENCHMARK
        viewModelScope.launch {
            _uiState.update { it.copy(isFrontierRunning = true, frontierError = null, frontierBenchmarkDone = 0, frontierBenchmarkTotal = suite.size, frontierBenchmarkReceiptIds = emptyList()) }
            try {
                for ((i, w) in suite.withIndex()) {
                    val res = executeFrontier(w.source, FrontierCircuit.parse(w.source), w.budget, "Frontier Benchmark", "bench ${i + 1}/${suite.size} · ${w.id} · ")
                    _uiState.update { s ->
                        val id = if (res != null) s.receipts.firstOrNull()?.id else null
                        s.copy(frontierBenchmarkDone = i + 1,
                            frontierBenchmarkReceiptIds = if (id != null) s.frontierBenchmarkReceiptIds + id else s.frontierBenchmarkReceiptIds)
                    }
                    if (res == null || res.outcome == MpsEngine.Outcome.CANCELLED) break
                }
            } finally {
                _uiState.update { it.copy(isFrontierRunning = false) }
            }
        }
    }

    /** One engine run on a worker thread, receipted whatever the outcome. Returns null if the app itself failed. */
    private suspend fun executeFrontier(source: String, circuit: FrontierCircuit, budgetPreset: FrontierPresets.BudgetPreset,
                                        workspace: String, titlePrefix: String): MpsEngine.Result? {
        val monitor = MpsEngine.Monitor().also { frontierMonitor = it }
        _uiState.update { it.copy(frontierGatesDone = 0, frontierGatesTotal = circuit.gates.size) }
        val poller = viewModelScope.launch {
            while (isActive) { _uiState.update { it.copy(frontierGatesDone = monitor.gatesDone) }; delay(50) }
        }
        return try {
            val started = utcNow()
            val res = withContext(Dispatchers.Default) { MpsEngine.run(circuit, budgetPreset.budget, monitor) }
            // Every outcome is receipted, stops included: a receipt that says "stopped" is evidence too.
            val receipt = withContext(Dispatchers.Default) {
                HashUtil.sealReceipt(FrontierJson.receipt(source, circuit, budgetPreset.budget, res, BuildConfig.VERSION_NAME, started))
            }
            val sha = receipt.getString("record_sha256")
            val entry = SavedReceipt(
                id = "mps-${sha.take(8)}", timestampUtc = started, workspace = workspace,
                title = "$titlePrefix${circuit.name} · ${circuit.qubits}q · ${res.outcome.name.lowercase().replace('_', ' ')}",
                recordSha256 = sha, receiptJson = receipt.toString(2), sourceText = source,
            )
            persist(entry)
            _uiState.update { current ->
                current.copy(
                    latestFrontier = FrontierRun(circuit, res, sha, budgetPreset),
                    frontierGatesDone = res.gatesApplied,
                    frontierRunSeq = current.frontierRunSeq + 1,
                    receipts = (listOf(entry) + current.receipts).take(MAX_RECEIPTS),
                    selectedReceiptId = current.selectedReceiptId ?: entry.id,
                    editableReceiptJson = if (current.selectedReceiptId == null) entry.receiptJson else current.editableReceiptJson
                )
            }
            res
        } catch (e: OutOfMemoryError) {
            _uiState.update { it.copy(frontierError = "RESOURCE_STOP: the device ran out of memory before the declared budget.") }
            null
        } catch (e: Exception) {
            _uiState.update { it.copy(frontierError = e.message ?: "Frontier run failed") }
            null
        } finally {
            poller.cancel()
            frontierMonitor = null
        }
    }

    private fun scaleReceipt(r: ScaleEngine.Result): JSONObject = JSONObject().apply {
        put("schema", "sharkbyte.scale.v2")
        put("producer", JSONObject().apply {
            put("app", "SharkByte Studio Mobile")
            put("version", BuildConfig.VERSION_NAME)
            put("engine", "ScaleEngine factored exact streaming")
        })
        put("mode", if (r.repoWorkload) "support_scaling" else "support_scaling_mobile_extension")
        put("timestamp_utc", utcNow())
        put("backend", "factored_exact_streaming_cpu")
        put("real_quantum_hardware_used", false)
        put("dense_statevector_allocated", false)
        put("source_sha256", r.sourceSha256)
        put("base_source_sha256", ScaleEngine.BASE_SOURCE_SHA256)
        put("added_gates", JSONArray().apply { ScaleEngine.addedGates(r.bits).forEach { q -> put(JSONArray().put("h").put(q)) } })
        put("result", JSONObject().apply {
            put("status", if (r.passed) "PASS" else "FAIL")
            put("qubits", r.qubits)
            put("gates", r.gates)
            put("final_active_states", r.states)
            put("enumerated_amplitudes", r.enumerated)
            put("probability_sum", r.probabilitySum)
            put("max_uniform_probability_error", r.maxUniformProbabilityError)
            put("components", JSONArray().apply {
                r.components.forEach { c -> put(JSONObject().put("qubits", JSONArray(c.qubits)).put("support", c.support)) }
            })
            put("factored_state_sha256", r.factoredStateSha256)
            put("threads", r.threads)
            put("enumerate_millis", r.enumerateMillis)
            put("total_millis", r.totalMillis)
            put("states_per_second", r.statesPerSecond)
            put("enumeration_check", JSONObject().apply {
                put("method", "phase_weighted_sum_v1")
                put("count", r.fingerprint.count)
                put("sum_re", r.fingerprint.sumRe)
                put("sum_im", r.fingerprint.sumIm)
                put("analytic_re", r.fingerprint.analyticRe)
                put("analytic_im", r.fingerprint.analyticIm)
                put("tolerance", r.fingerprint.tolerance)
                put("status", if (r.fingerprint.passed) "PASS" else "FAIL")
            })
            put("partition", JSONObject().apply {
                put("chunks", r.partition.chunks)
                put("inner_size", r.partition.innerSize)
                put("outer_count", r.partition.outerCount)
            })
            r.crossCheckNote?.let { note ->
                put("cross_check", JSONObject().apply {
                    put("method", "brute_force_sparse_evolution_full_register")
                    put("note", note)
                    r.crossCheckStates?.let { put("states", it) }
                    r.crossCheckMaxAmplitudeDelta?.let { put("max_amplitude_delta", it) }
                    r.crossCheckMillis?.let { put("millis", it) }
                })
            }
        })
    }

    fun selectReceipt(receipt: SavedReceipt) {
        _uiState.update {
            it.copy(
                selectedReceiptId = receipt.id,
                editableReceiptJson = receipt.receiptJson,
                verificationResult = HashUtil.verifyReceiptJson(receipt.receiptJson)
            )
        }
    }

    fun updateEditableReceiptJson(json: String) {
        _uiState.update {
            it.copy(
                editableReceiptJson = json,
                verificationResult = null
            )
        }
    }

    fun verifyCurrentReceipt() {
        val json = _uiState.value.editableReceiptJson
        val res = HashUtil.verifyReceiptJson(json)
        _uiState.update { it.copy(verificationResult = res) }
    }

    fun simulateReceiptTamper() {
        val json = _uiState.value.editableReceiptJson
        if (json.isBlank()) return
        val tampered = try {
            val obj = JSONObject(json)
            obj.put("tampered_field", "injected_after_seal")
            obj.toString(2)
        } catch (_: Exception) {
            "$json\n// tampered"
        }
        val res = HashUtil.verifyReceiptJson(tampered)
        _uiState.update {
            it.copy(
                editableReceiptJson = tampered,
                verificationResult = res
            )
        }
    }

    private fun utcNow(): String {
        val sdf = SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss'Z'", Locale.US)
        sdf.timeZone = TimeZone.getTimeZone("UTC")
        return sdf.format(Date())
    }
}
