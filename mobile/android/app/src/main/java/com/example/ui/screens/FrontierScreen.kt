package com.example.ui.screens

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Hub
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material.icons.filled.Close
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.SegmentedButton
import androidx.compose.material3.SegmentedButtonDefaults
import androidx.compose.material3.SingleChoiceSegmentedButtonRow
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.example.engine.frontier.FrontierCircuit
import com.example.engine.frontier.FrontierParseException
import com.example.engine.frontier.FrontierPresets
import com.example.engine.frontier.MpsEngine
import com.example.ui.FrontierRun
import com.example.ui.StudioUiState
import com.example.ui.components.FadingChipRow
import com.example.ui.components.ProofExportButtons
import com.example.ui.components.SharkByteCodeEditor
import com.example.ui.components.rememberProofExportController
import com.example.ui.theme.JetBrainsMonoFont
import com.example.ui.theme.SharkColors
import java.util.Locale
import kotlin.math.max

/** Frontier Lab: connected circuits on the MPS engine, and the factored Scale Lab workload beside it. */
@Composable
fun FrontierScreen(
    uiState: StudioUiState,
    onSelectPreset: (String) -> Unit,
    onSourceChange: (String) -> Unit,
    onSelectBudget: (FrontierPresets.BudgetPreset) -> Unit,
    onRun: () -> Unit,
    onCancel: () -> Unit,
    onOpenEvidence: () -> Unit,
    factored: @Composable () -> Unit,
    onRunBenchmark: () -> Unit = {},
    modifier: Modifier = Modifier,
) {
    var tab by rememberSaveable { mutableStateOf(0) }
    Column(modifier.fillMaxSize(), horizontalAlignment = Alignment.CenterHorizontally) {
        SingleChoiceSegmentedButtonRow(
            Modifier.widthIn(max = 880.dp).fillMaxWidth().padding(start = 16.dp, end = 16.dp, top = 12.dp)
        ) {
            listOf("Connected · MPS", "Factored · Scale").forEachIndexed { i, label ->
                SegmentedButton(
                    selected = tab == i, onClick = { tab = i },
                    shape = SegmentedButtonDefaults.itemShape(i, 2),
                    colors = SegmentedButtonDefaults.colors(
                        activeContainerColor = SharkColors.Lime, activeContentColor = SharkColors.OnLime,
                        inactiveContainerColor = SharkColors.Panel, inactiveContentColor = SharkColors.TextMuted,
                        activeBorderColor = SharkColors.Lime, inactiveBorderColor = SharkColors.Border),
                    modifier = Modifier.testTag("frontier_tab_$i"),
                ) { Text(label, maxLines = 1, softWrap = false) }
            }
        }
        if (tab == 1) factored() else ConnectedLab(uiState, onSelectPreset, onSourceChange, onSelectBudget, onRun, onCancel, onOpenEvidence, onRunBenchmark)
    }
}

@Composable
private fun ConnectedLab(
    uiState: StudioUiState,
    onSelectPreset: (String) -> Unit,
    onSourceChange: (String) -> Unit,
    onSelectBudget: (FrontierPresets.BudgetPreset) -> Unit,
    onRun: () -> Unit,
    onCancel: () -> Unit,
    onOpenEvidence: () -> Unit,
    onRunBenchmark: () -> Unit,
) {
    val listState = rememberLazyListState()
    val handled = remember { intArrayOf(uiState.frontierRunSeq) }
    LaunchedEffect(uiState.frontierRunSeq) {
        if (uiState.frontierRunSeq != handled[0]) { handled[0] = uiState.frontierRunSeq; listState.animateScrollToItem(3) }
    }
    val parsed: Result<FrontierCircuit> = remember(uiState.frontierSource) {
        runCatching { FrontierCircuit.parse(uiState.frontierSource) }
    }
    Box(Modifier.fillMaxSize(), contentAlignment = Alignment.TopCenter) {
        LazyColumn(
            state = listState,
            modifier = Modifier.fillMaxSize().widthIn(max = 880.dp).testTag("frontier_list"),
            contentPadding = PaddingValues(start = 16.dp, end = 16.dp, top = 16.dp, bottom = 32.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp),
        ) {
            item(key = "header") { Header() }
            item(key = "workload") { WorkloadCard(uiState, parsed, onSelectPreset, onSourceChange, onSelectBudget) }
            item(key = "run") { RunCard(uiState, parsed.isSuccess, onRun, onCancel) }
            item(key = "result") {
                when {
                    uiState.frontierError != null -> Card(SharkColors.ErrorCoral) {
                        Text(uiState.frontierError, color = SharkColors.ErrorCoral, style = MaterialTheme.typography.bodyMedium)
                    }
                    uiState.latestFrontier != null -> ResultCard(uiState, uiState.latestFrontier, onOpenEvidence)
                    else -> Card(SharkColors.Border) {
                        Text("Pick a workload and a budget, then run. Every run, including one that stops, produces a sealed receipt.",
                            color = SharkColors.TextMuted, style = MaterialTheme.typography.bodyMedium)
                    }
                }
            }
            item(key = "bench") { BenchmarkCard(uiState, onRunBenchmark) }
            item(key = "method") { MethodCard() }
        }
    }
}

@Composable
private fun Header() {
    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Icon(Icons.Filled.Hub, null, tint = SharkColors.Lime, modifier = Modifier.size(18.dp))
            Text("FRONTIER LAB · CONNECTED CIRCUITS", style = MaterialTheme.typography.labelMedium,
                fontFamily = JetBrainsMonoFont, color = SharkColors.Lime, letterSpacing = 1.sp)
        }
        Text("Entangled circuits, under a declared budget.", style = MaterialTheme.typography.headlineSmall, color = SharkColors.TextPrimary)
        Text("A matrix-product-state engine on this phone's CPU. It answers selected amplitudes and Pauli expectations; " +
            "it does not enumerate the state. It stops, without an answer, when a budget or tolerance would be exceeded.",
            style = MaterialTheme.typography.bodyMedium, color = SharkColors.TextMuted)
    }
}

@Composable
private fun WorkloadCard(
    uiState: StudioUiState,
    parsed: Result<FrontierCircuit>,
    onSelectPreset: (String) -> Unit,
    onSourceChange: (String) -> Unit,
    onSelectBudget: (FrontierPresets.BudgetPreset) -> Unit,
) {
    var editing by rememberSaveable { mutableStateOf(false) }
    Card(SharkColors.Lime) {
        Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Label("Workload")
            FadingChipRow(modifier = Modifier.testTag("frontier_presets"), contentPadding = 0.dp) {
                items(FrontierPresets.ALL, key = { it.id }) { p ->
                    Chip(p.title, uiState.frontierPresetId == p.id, enabled = !uiState.isFrontierRunning, tag = "frontier_preset_${p.id}") { onSelectPreset(p.id) }
                }
            }
            val preset = FrontierPresets.ALL.firstOrNull { it.id == uiState.frontierPresetId }
            Text(preset?.note ?: "Custom source", color = SharkColors.TextMuted, style = MaterialTheme.typography.bodySmall)
            parsed.fold(
                onSuccess = { c ->
                    Row(horizontalArrangement = Arrangement.spacedBy(18.dp)) {
                        Stat("qubits", "${c.qubits}"); Stat("gates", "${c.gates.size}"); Stat("2-qubit", "${c.twoQubitGates}")
                        Stat("non-Clifford", "${c.nonCliffordGates}"); Stat("depth", "${c.depth()}")
                    }
                    if (!c.interactionGraphConnected()) Text("Interaction graph is not connected.", color = SharkColors.LucidGold, style = MaterialTheme.typography.bodySmall)
                },
                onFailure = { e -> Text("UNSUPPORTED: ${(e as? FrontierParseException)?.message ?: e.message}", color = SharkColors.ErrorCoral, style = MaterialTheme.typography.bodySmall) },
            )
            TextButton(onClick = { editing = !editing }, enabled = !uiState.isFrontierRunning, modifier = Modifier.testTag("frontier_edit")) {
                Text(if (editing) "Hide source" else "View or edit source", color = SharkColors.Lime)
            }
            if (editing) {
                Box(Modifier.fillMaxWidth().heightIn(max = 280.dp).clip(RoundedCornerShape(12.dp)).background(SharkColors.CodeWell)
                    .verticalScroll(rememberScrollState()).padding(8.dp)) {
                    SharkByteCodeEditor(uiState.frontierSource, onSourceChange,
                        TextStyle(fontFamily = JetBrainsMonoFont, fontSize = 12.sp, color = SharkColors.TextPrimary), Modifier.fillMaxWidth())
                }
            }
            Label("Budget")
            FadingChipRow(contentPadding = 0.dp) {
                items(FrontierPresets.BudgetPreset.entries.toList(), key = { it.name }) { b ->
                    Chip(b.label, uiState.frontierBudget == b, enabled = !uiState.isFrontierRunning, tag = "frontier_budget_${b.name}") { onSelectBudget(b) }
                }
            }
            val b = uiState.frontierBudget.budget
            Text("bond ≤ ${b.maxBond} · memory ≤ ${b.maxMemoryBytes shr 20} MiB · work ≤ ${"%.0e".format(Locale.US, b.maxWork.toDouble())} · " +
                "wall ≤ ${b.maxWallMillis / 1000} s · ${if (b.policy == MpsEngine.Policy.NO_TRUNCATION) "no truncation" else "truncation allowed"}" +
                (b.tolerance?.let { " · bound ≤ $it" } ?: if (b.policy == MpsEngine.Policy.NO_TRUNCATION) "" else " · no tolerance (uncertified)"),
                fontFamily = JetBrainsMonoFont, fontSize = 11.sp, color = SharkColors.TextMuted)
        }
    }
}

@Composable
private fun RunCard(uiState: StudioUiState, canRun: Boolean, onRun: () -> Unit, onCancel: () -> Unit) {
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            Button(onClick = onRun, enabled = canRun && !uiState.isFrontierRunning, modifier = Modifier.weight(1f).height(52.dp).testTag("frontier_run"),
                colors = ButtonDefaults.buttonColors(containerColor = SharkColors.Lime, contentColor = SharkColors.OnLime)) {
                Icon(Icons.Filled.PlayArrow, null); Text(if (uiState.isFrontierRunning) "Running…" else "Run on this phone", maxLines = 1)
            }
            if (uiState.isFrontierRunning) OutlinedButton(onClick = onCancel, modifier = Modifier.height(52.dp).testTag("frontier_cancel")) {
                Icon(Icons.Filled.Close, null, tint = SharkColors.ErrorCoral); Text("Cancel", color = SharkColors.ErrorCoral)
            }
        }
        if (uiState.isFrontierRunning && uiState.frontierGatesTotal > 0) {
            LinearProgressIndicator(progress = { uiState.frontierGatesDone.toFloat() / uiState.frontierGatesTotal },
                modifier = Modifier.fillMaxWidth(), color = SharkColors.Lime, trackColor = SharkColors.Border)
            Text("${uiState.frontierGatesDone} of ${uiState.frontierGatesTotal} gates", fontFamily = JetBrainsMonoFont, fontSize = 11.sp, color = SharkColors.TextMuted)
        }
    }
}

private fun outcomeColor(o: MpsEngine.Outcome) = when (o) {
    MpsEngine.Outcome.NUMERICAL -> SharkColors.Lime
    MpsEngine.Outcome.TRUNCATION_BOUNDED_APPROXIMATION -> SharkColors.LucidCyan
    MpsEngine.Outcome.UNCERTIFIED_APPROXIMATION -> SharkColors.LucidGold
    else -> SharkColors.ErrorCoral
}

@Composable
private fun ResultCard(uiState: StudioUiState, run: FrontierRun, onOpenEvidence: () -> Unit) {
    val r = run.result
    val color = outcomeColor(r.outcome)
    val exporter = rememberProofExportController()
    val receipt = uiState.receipts.firstOrNull { it.recordSha256 == run.recordSha256 }
    Card(color, tag = "frontier_result") {
        Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Pill(r.outcome.name.replace('_', ' '), color)
            Text(r.outcome.label + (r.reason?.let { " — $it" } ?: ""), color = SharkColors.TextPrimary, style = MaterialTheme.typography.titleMedium)
            if (r.outcome.success) {
                Label("Amplitudes ⟨x|ψ⟩ (unnormalised)")
                r.amplitudes.forEach { a -> ValueRow(shortBits(a.bits), "%+.6e %+.6ei".format(Locale.US, a.re, a.im)) }
                if (r.expectations.isNotEmpty()) Label("Pauli expectations ⟨ψ|P|ψ⟩")
                r.expectations.forEach { e -> ValueRow(shortPauli(e.pauli), "%+.10f".format(Locale.US, e.re)) }
                Label("Error accounting")
                ValueRow("‖ψ‖²", "%.15f".format(Locale.US, r.normSquared ?: 0.0))
                ValueRow("discarded weight", "%.2e".format(Locale.US, r.floorWeight + r.truncatedWeight))
                ValueRow("state-error bound", "%.2e  (exact arithmetic)".format(Locale.US, r.truncationBound))
                ValueRow("norm identity residual", "%.1e  (rounding)".format(Locale.US, r.normIdentityResidual ?: 0.0))
            }
            Label("Resources")
            ValueRow("max bond / required rank", "${r.maxBond} / ${r.maxRankBeforeTruncation}")
            ValueRow("two-site updates · swaps", "${r.twoSiteUpdates} · ${r.swaps}")
            ValueRow("stored vs state space", "${"%,d".format(Locale.US, stored(r, run.circuit.qubits))} of 2^${run.circuit.qubits}")
            ValueRow("accounted peak memory", "%.1f MiB".format(Locale.US, r.accountedPeakBytes / 1048576.0))
            ValueRow("work · wall time", "%.2e madds · %.0f ms".format(Locale.US, r.work.toDouble(), r.wallMillis))
            r.entropyBits?.let { ent -> Label("Entanglement entropy per cut (bits)"); EntropyBars(ent) }
            Text("Sealed receipt ${run.recordSha256.take(16)}… · values are the phone's floating-point results; " +
                "independent replay happens in verify.py or report.html.", fontFamily = JetBrainsMonoFont, fontSize = 10.sp, color = SharkColors.TextMuted)
            if (receipt != null) ProofExportButtons(exporter, listOf(receipt), testTagPrefix = "frontier_proof")
            TextButton(onClick = onOpenEvidence) { Text("Open in Evidence", color = SharkColors.Lime) }
        }
    }
}

private fun stored(r: MpsEngine.Result, n: Int): Long {
    var s = 0L
    for (k in 0 until n) s += 2L * (if (k == 0) 1 else r.finalBonds[k - 1]) * (if (k == n - 1) 1 else r.finalBonds[k])
    return s
}

private fun shortBits(b: String) = if (b.length <= 24) b else b.take(10) + "…" + b.takeLast(10) + " (${b.length})"
private fun shortPauli(p: String) = if (p.length <= 28) p else p.take(24) + "…"

@Composable
private fun EntropyBars(ent: DoubleArray) {
    val top = max(1.0, ent.maxOrNull() ?: 1.0)
    Canvas(Modifier.fillMaxWidth().height(64.dp)) {
        val w = size.width / ent.size
        ent.forEachIndexed { i, e ->
            val h = (e / top).toFloat() * size.height
            drawRect(SharkColors.LucidCyan, Offset(i * w, size.height - h), Size(max(1f, w * 0.8f), h))
        }
    }
    Text("max %.2f bits".format(Locale.US, ent.maxOrNull() ?: 0.0), fontFamily = JetBrainsMonoFont, fontSize = 10.sp, color = SharkColors.TextMuted)
}

@Composable
private fun BenchmarkCard(uiState: StudioUiState, onRunBenchmark: () -> Unit) {
    val exporter = rememberProofExportController()
    val total = FrontierPresets.BENCHMARK.size
    Card(SharkColors.Border, tag = "frontier_benchmark") {
        Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Label("Benchmark suite · $total workloads")
            Text("GHZ and cluster controls and brickwork at 20–100 qubits, a depth sweep, truncated runs and adversarial " +
                "circuits that should stop. Each workload gets its own receipt; download the whole run below or from Evidence. " +
                "The same list runs in the development container, so phone and container numbers stay separate but comparable.",
                color = SharkColors.TextMuted, style = MaterialTheme.typography.bodySmall)
            if (uiState.frontierBenchmarkTotal > 0) {
                Text("${uiState.frontierBenchmarkDone} of ${uiState.frontierBenchmarkTotal} workloads done" +
                    if (uiState.isFrontierRunning) " · running" else "", fontFamily = JetBrainsMonoFont, fontSize = 11.sp, color = SharkColors.Lime)
            }
            OutlinedButton(onClick = onRunBenchmark, enabled = !uiState.isFrontierRunning, modifier = Modifier.testTag("frontier_benchmark_run")) {
                Text("Run all $total on this phone", color = if (uiState.isFrontierRunning) SharkColors.TextMuted else SharkColors.Lime)
            }
            val runIds = uiState.frontierBenchmarkReceiptIds
            if (!uiState.isFrontierRunning && runIds.isNotEmpty()) {
                val byId = uiState.receipts.associateBy { it.id }
                val runReceipts = runIds.mapNotNull { byId[it] }
                if (runReceipts.isNotEmpty()) {
                    ProofExportButtons(exporter, runReceipts,
                        label = "Download all ${runReceipts.size}", testTagPrefix = "frontier_bench_proof")
                }
            }
        }
    }
}

@Composable
private fun MethodCard() {
    Card(SharkColors.Border) {
        Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Label("Method and limits")
            listOf(
                "Qubits sit on a chain. Two-qubit gates contract two neighbouring tensors and split them by SVD in canonical form; distant gates are routed with SWAPs.",
                "NUMERICAL means floating point with no truncation beyond a 1e-12 numerical-zero floor (counted). It is not an exact result.",
                "When truncation is allowed, the bound Σ√wₖ on ‖ψ−φ‖ holds in exact arithmetic; rounding is not bounded.",
                "Cost grows with entanglement, not qubit count: a 100-qubit GHZ state needs bond 2, while random long-range circuits exhaust any phone budget.",
                "GHZ and cluster states are controls with closed forms, not evidence of general quantum simulation.",
            ).forEach { Text("• $it", color = SharkColors.TextMuted, style = MaterialTheme.typography.bodySmall) }
        }
    }
}

// ------------------------------------------------------------------ small parts

@Composable
private fun Card(accent: Color, tag: String? = null, content: @Composable () -> Unit) {
    Box(
        Modifier.fillMaxWidth().then(if (tag != null) Modifier.testTag(tag) else Modifier)
            .clip(RoundedCornerShape(16.dp)).background(SharkColors.Panel)
            .border(1.dp, accent.copy(alpha = 0.45f), RoundedCornerShape(16.dp)).padding(16.dp)
    ) { content() }
}

@Composable
private fun Label(text: String) = Text(text.uppercase(), style = MaterialTheme.typography.labelSmall,
    fontFamily = JetBrainsMonoFont, color = SharkColors.TextMuted, letterSpacing = 1.sp)

@Composable
private fun Chip(text: String, selected: Boolean, enabled: Boolean, tag: String, onClick: () -> Unit) {
    FilterChip(selected = selected, onClick = onClick, enabled = enabled, label = { Text(text, maxLines = 1, softWrap = false) },
        modifier = Modifier.testTag(tag),
        colors = FilterChipDefaults.filterChipColors(selectedContainerColor = SharkColors.Lime, selectedLabelColor = SharkColors.OnLime,
            containerColor = SharkColors.PanelElevated, labelColor = SharkColors.TextPrimary))
}

@Composable
private fun Stat(label: String, value: String) {
    Column {
        Text(value, fontFamily = JetBrainsMonoFont, color = SharkColors.TextPrimary, style = MaterialTheme.typography.titleSmall, maxLines = 1)
        Text(label, color = SharkColors.TextMuted, fontSize = 10.sp, maxLines = 1)
    }
}

@Composable
private fun ValueRow(k: String, v: String) {
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
        Text(k, fontFamily = JetBrainsMonoFont, fontSize = 11.sp, color = SharkColors.TextMuted, maxLines = 1,
            overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f))
        Text(v, fontFamily = JetBrainsMonoFont, fontSize = 11.sp, color = SharkColors.TextPrimary, maxLines = 1)
    }
}

@Composable
private fun Pill(text: String, color: Color) {
    Surface(shape = RoundedCornerShape(50), color = color.copy(alpha = 0.12f), border = BorderStroke(1.dp, color.copy(alpha = 0.5f))) {
        Text(text, style = MaterialTheme.typography.labelSmall, fontFamily = JetBrainsMonoFont, color = color, maxLines = 1,
            softWrap = false, modifier = Modifier.padding(horizontal = 10.dp, vertical = 4.dp))
    }
}
