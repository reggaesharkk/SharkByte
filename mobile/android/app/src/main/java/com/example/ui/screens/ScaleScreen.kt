package com.example.ui.screens

import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.animation.expandVertically
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.shrinkVertically
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Bolt
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.ErrorOutline
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material.icons.filled.Verified
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Slider
import androidx.compose.material3.SliderDefaults
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.material3.Text
import android.content.Intent
import android.content.IntentFilter
import android.os.BatteryManager
import android.os.Build
import android.os.PowerManager
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.AnnotatedString
import com.example.BuildConfig
import com.example.engine.bench.EngineBenchmark
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.drawText
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.text.style.BaselineShift
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.example.engine.ScaleEngine
import com.example.ui.SavedReceipt
import com.example.ui.StudioUiState
import com.example.ui.components.ProofExportButtons
import com.example.ui.components.rememberProofExportController
import com.example.ui.components.FadingChipRow
import com.example.ui.components.bleedHorizontal
import com.example.ui.theme.JetBrainsMonoFont
import com.example.ui.theme.SharkColors
import com.example.ui.theme.SpaceGroteskFont
import java.util.Locale
import kotlin.math.ln
import kotlin.math.max
import kotlin.math.roundToLong

private val PRESETS = listOf(20 to "1M", 24 to "16.8M", 28 to "268M", 30 to "1.07B", 32 to "4.29B", 34 to "17.2B")

@Composable
fun ScaleScreen(
    uiState: StudioUiState,
    onSelectBits: (Int) -> Unit,
    onToggleCrossCheck: (Boolean) -> Unit,
    onRun: () -> Unit,
    onCancel: () -> Unit,
    onOpenReceipts: () -> Unit,
    modifier: Modifier = Modifier
) {
    val listState = rememberLazyListState()
    val haptics = LocalHapticFeedback.current
    val handledRun = remember { intArrayOf(uiState.scaleRunSeq) }
    LaunchedEffect(uiState.scaleRunSeq) {
        if (uiState.scaleRunSeq != handledRun[0]) {
            handledRun[0] = uiState.scaleRunSeq
            haptics.performHapticFeedback(HapticFeedbackType.LongPress)
            listState.animateScrollToItem(2)
        }
    }

    Box(modifier = modifier.fillMaxSize(), contentAlignment = Alignment.TopCenter) {
        LazyColumn(
            state = listState,
            modifier = Modifier.fillMaxSize().widthIn(max = 880.dp).testTag("scale_list"),
            contentPadding = PaddingValues(start = 16.dp, end = 16.dp, top = 16.dp, bottom = 32.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp)
        ) {
            item(key = "header") { ScaleHeader() }
            item(key = "control") {
                ControlCard(uiState, onSelectBits, onToggleCrossCheck, onRun, onCancel)
            }
            item(key = "live") {
                AnimatedContent(
                    targetState = when {
                        uiState.isScaleRunning -> 1
                        uiState.scaleError != null -> 2
                        uiState.latestScale != null -> 3
                        else -> 0
                    },
                    transitionSpec = { fadeIn(tween(220)) togetherWith fadeOut(tween(160)) },
                    label = "scaleState"
                ) { s ->
                    when (s) {
                        1 -> ProgressCard(uiState)
                        2 -> ErrorCard(uiState.scaleError ?: "")
                        3 -> ResultCard(
                            uiState.latestScale!!,
                            uiState.scaleRecordSha256,
                            uiState.receipts.firstOrNull { it.recordSha256 == uiState.scaleRecordSha256 },
                            onOpenReceipts
                        )
                        else -> IdleCard()
                    }
                }
            }
            if (uiState.scaleHistory.size >= 2) {
                item(key = "history") { HistoryCard(uiState.scaleHistory) }
            }
            item(key = "method") { MethodCard() }
            item(key = "benchmark") { EngineBenchmarkCard(scaleBusy = uiState.isScaleRunning) }
        }
    }
}

// ------------------------------------------------------------------ header

@Composable
private fun ScaleHeader() {
    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Icon(Icons.Filled.Bolt, contentDescription = null, tint = SharkColors.Lime, modifier = Modifier.size(18.dp))
            Text(
                "SCALE LAB · EXACT STREAMING",
                style = MaterialTheme.typography.labelMedium,
                fontFamily = JetBrainsMonoFont,
                color = SharkColors.Lime,
                letterSpacing = 1.sp
            )
        }
        Text(
            "Millions to billions of amplitudes, on this phone.",
            style = MaterialTheme.typography.displaySmall,
            color = SharkColors.TextPrimary
        )
        Text(
            "The SharkByte support-scaling family: every populated amplitude of a 40-qubit register is computed and checked on all CPU cores — streamed, never stored.",
            style = MaterialTheme.typography.bodyMedium,
            color = SharkColors.TextMuted
        )
    }
}

// ------------------------------------------------------------------ controls

@Composable
private fun ControlCard(
    uiState: StudioUiState,
    onSelectBits: (Int) -> Unit,
    onToggleCrossCheck: (Boolean) -> Unit,
    onRun: () -> Unit,
    onCancel: () -> Unit
) {
    val bits = uiState.scaleBits
    val repo = ScaleEngine.isRepoWorkload(bits)
    val states = 1L shl bits
    val gateCount = remember(bits) {
        com.example.engine.QuantumEngine.parseCircuit(ScaleEngine.sourceFor(bits), 40).gates.size
    }
    GlowCard(accent = if (repo) SharkColors.Lime else SharkColors.QuantumBlue) {
        Column(verticalArrangement = Arrangement.spacedBy(14.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(
                    "WORKLOAD",
                    style = MaterialTheme.typography.labelSmall,
                    fontFamily = JetBrainsMonoFont,
                    color = SharkColors.TextMuted,
                    modifier = Modifier.weight(1f)
                )
                Pill(
                    text = if (repo) "Repo family · desktop receipts" else "Mobile extension",
                    color = if (repo) SharkColors.Lime else SharkColors.QuantumBlue
                )
            }
            // Big number + exponent
            Text(
                text = buildAnnotatedString {
                    append("%,d".format(Locale.US, states))
                },
                style = MaterialTheme.typography.displaySmall.copy(fontSize = 38.sp, lineHeight = 42.sp),
                color = SharkColors.TextPrimary,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
                modifier = Modifier.testTag("scale_states_label")
            )
            Text(
                text = buildAnnotatedString {
                    append("populated amplitudes · 2")
                    withStyle(SpanStyle(baselineShift = BaselineShift.Superscript, fontSize = 10.sp)) { append("$bits") }
                    append("\n40-qubit register · $gateCount gates")
                },
                style = MaterialTheme.typography.bodySmall,
                fontFamily = JetBrainsMonoFont,
                color = SharkColors.TextMuted
            )

            Slider(
                value = bits.toFloat(),
                onValueChange = { onSelectBits(it.roundToLong().toInt()) },
                valueRange = ScaleEngine.REPO_MIN_BITS.toFloat()..ScaleEngine.MAX_BITS.toFloat(),
                steps = ScaleEngine.MAX_BITS - ScaleEngine.REPO_MIN_BITS - 1,
                enabled = !uiState.isScaleRunning,
                modifier = Modifier.testTag("scale_slider"),
                colors = SliderDefaults.colors(
                    thumbColor = if (repo) SharkColors.Lime else SharkColors.QuantumBlue,
                    activeTrackColor = if (repo) SharkColors.Lime else SharkColors.QuantumBlue,
                    inactiveTrackColor = SharkColors.Border,
                    activeTickColor = SharkColors.OnLime.copy(alpha = 0.4f),
                    inactiveTickColor = SharkColors.TextMuted.copy(alpha = 0.35f)
                )
            )

            FadingChipRow(modifier = Modifier.bleedHorizontal(18.dp), contentPadding = 18.dp) {
                items(PRESETS, key = { it.first }) { (b, label) ->
                    val selected = bits == b
                    val tint = if (ScaleEngine.isRepoWorkload(b)) SharkColors.Lime else SharkColors.QuantumBlue
                    FilterChip(
                        selected = selected,
                        onClick = { onSelectBits(b) },
                        enabled = !uiState.isScaleRunning,
                        modifier = Modifier.testTag("scale_preset_$b"),
                        label = { Text(label, style = MaterialTheme.typography.labelMedium, fontFamily = JetBrainsMonoFont, maxLines = 1, softWrap = false) },
                        colors = FilterChipDefaults.filterChipColors(
                            containerColor = SharkColors.CodeWell,
                            labelColor = SharkColors.TextMuted,
                            selectedContainerColor = tint.copy(alpha = 0.16f),
                            selectedLabelColor = tint
                        ),
                        border = FilterChipDefaults.filterChipBorder(
                            enabled = true, selected = selected,
                            borderColor = SharkColors.Border, selectedBorderColor = tint
                        )
                    )
                }
            }

            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(12.dp))
                    .background(SharkColors.CodeWell)
                    .padding(horizontal = 14.dp, vertical = 10.dp),
                verticalAlignment = Alignment.CenterVertically
            ) {
                Column(Modifier.weight(1f)) {
                    Text("Brute-force cross-check", style = MaterialTheme.typography.titleMedium, color = SharkColors.TextPrimary)
                    Text(
                        if (bits <= ScaleEngine.CROSS_CHECK_MAX_BITS)
                            "Re-simulates the whole register without factoring and compares every amplitude."
                        else "Available up to 2^${ScaleEngine.CROSS_CHECK_MAX_BITS} (1,048,576) states on a phone.",
                        style = MaterialTheme.typography.bodySmall,
                        color = SharkColors.TextMuted
                    )
                }
                Spacer(Modifier.width(12.dp))
                Switch(
                    checked = uiState.scaleCrossCheck && bits <= ScaleEngine.CROSS_CHECK_MAX_BITS,
                    onCheckedChange = onToggleCrossCheck,
                    enabled = !uiState.isScaleRunning && bits <= ScaleEngine.CROSS_CHECK_MAX_BITS,
                    modifier = Modifier.testTag("scale_crosscheck_switch"),
                    colors = SwitchDefaults.colors(
                        checkedThumbColor = SharkColors.OnLime,
                        checkedTrackColor = SharkColors.Lime,
                        uncheckedTrackColor = SharkColors.PanelElevated
                    )
                )
            }

            if (uiState.isScaleRunning) {
                Button(
                    onClick = onCancel,
                    modifier = Modifier.fillMaxWidth().height(56.dp).testTag("scale_cancel_button"),
                    shape = RoundedCornerShape(16.dp),
                    colors = ButtonDefaults.buttonColors(containerColor = SharkColors.ErrorSurface, contentColor = SharkColors.ErrorCoral),
                    border = BorderStroke(1.dp, SharkColors.ErrorCoral)
                ) {
                    Icon(Icons.Filled.Close, contentDescription = null)
                    Spacer(Modifier.width(8.dp))
                    Text("Cancel run", fontWeight = FontWeight.Bold)
                }
            } else {
                Button(
                    onClick = onRun,
                    modifier = Modifier.fillMaxWidth().height(56.dp).testTag("scale_run_button"),
                    shape = RoundedCornerShape(16.dp),
                    colors = ButtonDefaults.buttonColors(containerColor = SharkColors.Lime, contentColor = SharkColors.OnLime)
                ) {
                    Icon(Icons.Filled.PlayArrow, contentDescription = null)
                    Spacer(Modifier.width(8.dp))
                    Text("Run ${compact(states)} states", fontWeight = FontWeight.Bold, style = MaterialTheme.typography.titleMedium)
                }
            }
        }
    }
}

// ------------------------------------------------------------------ live progress

@Composable
private fun ProgressCard(uiState: StudioUiState) {
    val animated by animateFloatAsState(uiState.scaleProgress, tween(120, easing = LinearEasing), label = "progress")
    val spin = rememberInfiniteTransition(label = "spin")
    val sweepStart by spin.animateFloat(0f, 360f, infiniteRepeatable(tween(1400, easing = LinearEasing), RepeatMode.Restart), label = "sweep")
    val rate = if (uiState.scaleElapsedMs > 0) uiState.scaleProcessed / (uiState.scaleElapsedMs / 1000.0) else 0.0
    GlowCard(accent = SharkColors.QuantumBlue, testTag = "scale_progress_card") {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(18.dp)) {
            Box(contentAlignment = Alignment.Center, modifier = Modifier.size(112.dp)) {
                Canvas(Modifier.fillMaxSize()) {
                    val stroke = 10.dp.toPx()
                    val inset = stroke / 2
                    val arcSize = Size(size.width - stroke, size.height - stroke)
                    drawArc(SharkColors.Border, 0f, 360f, false, Offset(inset, inset), arcSize, style = Stroke(stroke))
                    if (animated <= 0.001f) {
                        drawArc(SharkColors.QuantumBlue, sweepStart, 70f, false, Offset(inset, inset), arcSize, style = Stroke(stroke, cap = StrokeCap.Round))
                    } else {
                        drawArc(
                            Brush.sweepGradient(listOf(SharkColors.QuantumBlue, SharkColors.Lime, SharkColors.QuantumBlue)),
                            -90f, 360f * animated, false, Offset(inset, inset), arcSize, style = Stroke(stroke, cap = StrokeCap.Round)
                        )
                    }
                }
                Text(
                    "${(animated * 100).toInt()}%",
                    style = MaterialTheme.typography.headlineSmall,
                    color = SharkColors.TextPrimary
                )
            }
            Column(verticalArrangement = Arrangement.spacedBy(4.dp), modifier = Modifier.weight(1f)) {
                Text(uiState.scalePhase, style = MaterialTheme.typography.titleMedium, color = SharkColors.QuantumBlue)
                Text(
                    "${compact(uiState.scaleProcessed)} / ${compact(uiState.scaleTotal)}",
                    style = MaterialTheme.typography.titleLarge,
                    color = SharkColors.TextPrimary
                )
                MonoLine("rate", "${compact(rate.toLong())} amp/s")
                MonoLine("elapsed", "%.1f s".format(Locale.US, uiState.scaleElapsedMs / 1000.0))
                MonoLine("cores", "${Runtime.getRuntime().availableProcessors()}")
            }
        }
    }
}

@Composable
private fun IdleCard() {
    GlowCard(accent = SharkColors.Border) {
        Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Text("Ready", style = MaterialTheme.typography.titleLarge, color = SharkColors.TextPrimary)
            Text(
                "Pick a size and run. 2^17–2^24 are the exact repository workloads behind the desktop Studio's million- and 16-million-state receipts; 2^25–2^34 extend the same circuit into the billions.",
                style = MaterialTheme.typography.bodyMedium,
                color = SharkColors.TextMuted
            )
        }
    }
}

@Composable
private fun ErrorCard(message: String) {
    GlowCard(accent = SharkColors.ErrorCoral, container = SharkColors.ErrorSurface) {
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            Icon(Icons.Filled.ErrorOutline, contentDescription = null, tint = SharkColors.ErrorCoral)
            Text(message, style = MaterialTheme.typography.bodyMedium, color = SharkColors.TextPrimary)
        }
    }
}

// ------------------------------------------------------------------ result

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun ResultCard(r: ScaleEngine.Result, recordSha: String?, receipt: SavedReceipt?, onOpenReceipts: () -> Unit) {
    val exporter = rememberProofExportController()
    val counter = remember(r) { Animatable(0f) }
    LaunchedEffect(r) { counter.animateTo(1f, tween(900, easing = FastOutSlowInEasing)) }
    val shown = (r.enumerated * counter.value.toDouble()).roundToLong()
    val accent = if (r.passed) SharkColors.Lime else SharkColors.ErrorCoral

    GlowCard(accent = accent, testTag = "scale_result_card") {
        Column(verticalArrangement = Arrangement.spacedBy(14.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Icon(if (r.passed) Icons.Filled.CheckCircle else Icons.Filled.ErrorOutline, null, tint = accent, modifier = Modifier.size(20.dp))
                Spacer(Modifier.width(8.dp))
                Text(
                    if (r.passed) "PASS · all verified" else "FAIL",
                    style = MaterialTheme.typography.titleMedium,
                    color = accent,
                    modifier = Modifier.weight(1f)
                )
                Pill(if (r.repoWorkload) "Repo 2^${r.bits}" else "Ext 2^${r.bits}", if (r.repoWorkload) SharkColors.Lime else SharkColors.QuantumBlue)
            }
            Column {
                Text(
                    "%,d".format(Locale.US, shown),
                    style = MaterialTheme.typography.displaySmall.copy(fontSize = 36.sp, lineHeight = 40.sp),
                    color = SharkColors.TextPrimary,
                    maxLines = 1,
                    modifier = Modifier.testTag("scale_result_count")
                )
                Text("amplitudes enumerated and verified", style = MaterialTheme.typography.bodySmall, color = SharkColors.TextMuted)
            }

            // Metric grid (2 columns)
            val tiles = listOf(
                Triple("Throughput", rate(r.statesPerSecond), SharkColors.Lime),
                Triple("Enumerate", ms(r.enumerateMillis), SharkColors.QuantumBlue),
                Triple("Σ probability", sumLabel(r.probabilitySum), SharkColors.TextPrimary),
                Triple("Max uniform err", "%.2e".format(Locale.US, r.maxUniformProbabilityError), SharkColors.TextPrimary),
                Triple("Cores", "${r.threads}", SharkColors.LucidViolet),
                Triple("State memory", bytes(r.factoredBytes), SharkColors.LucidGold)
            )
            tiles.chunked(2).forEach { row ->
                Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    row.forEach { (label, value, color) -> MetricTile(label, value, color, Modifier.weight(1f)) }
                }
            }

            // Dense comparison bar
            DenseComparison(r)

            // Components
            Text("INDEPENDENT COMPONENTS (${r.components.size})", style = MaterialTheme.typography.labelSmall, fontFamily = JetBrainsMonoFont, color = SharkColors.TextMuted)
            FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                r.components.forEach { c ->
                    Surface(shape = RoundedCornerShape(8.dp), color = SharkColors.CodeWell, border = BorderStroke(1.dp, SharkColors.Border)) {
                        Text(
                            "${c.qubits.size}q × ${c.support}",
                            style = MaterialTheme.typography.labelSmall,
                            fontFamily = JetBrainsMonoFont,
                            color = SharkColors.TextPrimary,
                            modifier = Modifier.padding(horizontal = 8.dp, vertical = 5.dp)
                        )
                    }
                }
            }
            Text(
                r.components.joinToString(" × ") { "${it.support}" } + " = ${"%,d".format(Locale.US, r.states)}",
                style = MaterialTheme.typography.bodySmall,
                fontFamily = JetBrainsMonoFont,
                color = SharkColors.TextMuted
            )

            r.crossCheckNote?.let { note ->
                val ok = note == "PASS"
                Row(
                    modifier = Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp)).background(SharkColors.CodeWell).padding(12.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(10.dp)
                ) {
                    Icon(if (ok) Icons.Filled.Verified else Icons.Filled.ErrorOutline, null,
                        tint = if (ok) SharkColors.Lime else SharkColors.LucidGold, modifier = Modifier.size(18.dp))
                    Column {
                        Text(
                            if (ok) "Brute-force cross-check PASS" else "Cross-check",
                            style = MaterialTheme.typography.titleMedium,
                            color = SharkColors.TextPrimary
                        )
                        Text(
                            if (r.crossCheckStates != null)
                                "${"%,d".format(Locale.US, r.crossCheckStates)} states re-simulated · max |Δamp| ${"%.1e".format(Locale.US, r.crossCheckMaxAmplitudeDelta)} · ${ms(r.crossCheckMillis ?: 0.0)}"
                            else note,
                            style = MaterialTheme.typography.bodySmall,
                            fontFamily = JetBrainsMonoFont,
                            color = SharkColors.TextMuted
                        )
                    }
                }
            }

            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(
                    "SHA-256 ${recordSha?.take(16) ?: ""}…",
                    style = MaterialTheme.typography.labelSmall,
                    fontFamily = JetBrainsMonoFont,
                    color = SharkColors.TextMuted,
                    modifier = Modifier.weight(1f)
                )
                Surface(onClick = onOpenReceipts, shape = RoundedCornerShape(8.dp), color = SharkColors.PanelElevated) {
                    Text(
                        "Receipt →",
                        style = MaterialTheme.typography.labelMedium,
                        color = SharkColors.QuantumBlue,
                        modifier = Modifier.padding(horizontal = 10.dp, vertical = 6.dp)
                    )
                }
            }
            if (receipt != null) {
                ProofExportButtons(exporter, listOf(receipt), testTagPrefix = "scale_proof")
                Text(
                    "Zip with the receipt, its source, an offline report.html and verify.py. Anyone can re-run the checks without this app.",
                    style = MaterialTheme.typography.bodySmall,
                    color = SharkColors.TextMuted
                )
            }
        }
    }
}

@Composable
private fun DenseComparison(r: ScaleEngine.Result) {
    // A dense 2^40 complex128 statevector would need 16 TiB.
    val denseBytes = 16.0 * (1L shl 40).toDouble()
    val frac = (ln(max(r.factoredBytes.toDouble(), 1.0)) / ln(denseBytes)).toFloat().coerceIn(0.02f, 1f)
    Column(
        modifier = Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp)).background(SharkColors.CodeWell).padding(12.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp)
    ) {
        Text("MEMORY (log scale)", style = MaterialTheme.typography.labelSmall, fontFamily = JetBrainsMonoFont, color = SharkColors.TextMuted)
        BarLine("Factored state", bytes(r.factoredBytes), frac, SharkColors.Lime)
        BarLine("Stored N amplitudes", bytes(r.states * 16), (ln(r.states * 16.0) / ln(denseBytes)).toFloat(), SharkColors.LucidGold)
        BarLine("Dense 2^40 vector", "16 TiB", 1f, SharkColors.ErrorCoral)
    }
}

@Composable
private fun BarLine(label: String, value: String, fraction: Float, color: Color) {
    Column(verticalArrangement = Arrangement.spacedBy(3.dp)) {
        Row {
            Text(label, style = MaterialTheme.typography.bodySmall, color = SharkColors.TextPrimary, modifier = Modifier.weight(1f))
            Text(value, style = MaterialTheme.typography.bodySmall, fontFamily = JetBrainsMonoFont, color = color)
        }
        Box(Modifier.fillMaxWidth().height(6.dp).clip(RoundedCornerShape(3.dp)).background(SharkColors.Border)) {
            Box(Modifier.fillMaxWidth(fraction.coerceIn(0f, 1f)).height(6.dp).clip(RoundedCornerShape(3.dp)).background(color))
        }
    }
}

// ------------------------------------------------------------------ history chart

@Composable
private fun HistoryCard(history: List<ScaleEngine.Result>) {
    val measurer = rememberTextMeasurer()
    val labelStyle = MaterialTheme.typography.labelSmall.copy(fontFamily = JetBrainsMonoFont, color = SharkColors.TextMuted)
    GlowCard(accent = SharkColors.Border) {
        Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
            Text("Run history · throughput", style = MaterialTheme.typography.titleMedium, color = SharkColors.TextPrimary)
            Canvas(Modifier.fillMaxWidth().height(150.dp)) {
                val maxRate = history.maxOf { it.statesPerSecond }.coerceAtLeast(1.0)
                val n = history.size
                val gap = 8.dp.toPx()
                val labelH = 16.dp.toPx()
                val barW = (size.width - gap * (n - 1)) / n
                history.forEachIndexed { i, r ->
                    val h = ((r.statesPerSecond / maxRate) * (size.height - labelH - 4.dp.toPx())).toFloat().coerceAtLeast(3f)
                    val x = i * (barW + gap)
                    val color = if (r.repoWorkload) SharkColors.Lime else SharkColors.QuantumBlue
                    drawRoundRect(
                        brush = Brush.verticalGradient(listOf(color, color.copy(alpha = 0.35f))),
                        topLeft = Offset(x, size.height - labelH - h),
                        size = Size(barW, h),
                        cornerRadius = CornerRadius(4.dp.toPx())
                    )
                    val t = measurer.measure("2^${r.bits}", labelStyle)
                    if (t.size.width <= barW + gap) {
                        drawText(t, topLeft = Offset(x + (barW - t.size.width) / 2, size.height - t.size.height))
                    }
                }
            }
            Text(
                "Peak ${"%.2f".format(Locale.US, history.maxOf { it.statesPerSecond } / 1e9)} G amplitudes/s · lime = repo family, blue = extension",
                style = MaterialTheme.typography.bodySmall,
                color = SharkColors.TextMuted
            )
        }
    }
}

// ------------------------------------------------------------------ method + claims

@Composable
private fun MethodCard() {
    GlowCard(accent = SharkColors.Border) {
        Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
            Text("How it scales — and what it isn't", style = MaterialTheme.typography.titleMedium, color = SharkColors.TextPrimary)
            Bullet("Same circuit as the desktop Studio: frontier_sparse_40_131072.sb (SHA-256 a24d8f38…) plus the documented extra h gates; 2^17–2^24 match support_scaling.py exactly.")
            Bullet("The circuit splits into independent qubit components. Each is simulated exactly; the full state is their tensor product, so every amplitude is a product of a few component amplitudes.")
            Bullet("All N amplitudes are computed and checked in parallel against the repo's pass rule (Σp within 1e-12 of 1, uniform error ≤ 1e-12/N). Nothing of size N is stored.")
            Bullet("Up to 2^20 an independent brute-force sparse simulation of the full register cross-checks every amplitude.")
            Bullet("Not a general dense 40-qubit simulator and not quantum hardware: the speed comes from this circuit family's structure. Classical CPU only.", muted = true)
        }
    }
}

@Composable
private fun Bullet(text: String, muted: Boolean = false) {
    Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        Box(Modifier.padding(top = 7.dp).size(6.dp).clip(RoundedCornerShape(3.dp)).background(if (muted) SharkColors.LucidGold else SharkColors.Lime))
        Text(text, style = MaterialTheme.typography.bodyMedium, color = if (muted) SharkColors.TextMuted else SharkColors.TextPrimary)
    }
}

// ------------------------------------------------------------------ small parts

@Composable
private fun GlowCard(
    accent: Color,
    container: Color = SharkColors.Panel,
    testTag: String? = null,
    content: @Composable () -> Unit
) {
    Box(
        modifier = Modifier
            .fillMaxWidth()
            .then(if (testTag != null) Modifier.testTag(testTag) else Modifier)
            .clip(RoundedCornerShape(20.dp))
            .background(
                Brush.verticalGradient(listOf(accent.copy(alpha = 0.10f), container, container))
            )
            .background(container.copy(alpha = 0.6f))
            .border(1.dp, Brush.verticalGradient(listOf(accent.copy(alpha = 0.55f), SharkColors.Border)), RoundedCornerShape(20.dp))
            .padding(18.dp)
    ) { content() }
}

@Composable
private fun Pill(text: String, color: Color) {
    Surface(shape = RoundedCornerShape(50), color = color.copy(alpha = 0.12f), border = BorderStroke(1.dp, color.copy(alpha = 0.5f))) {
        Text(
            text,
            style = MaterialTheme.typography.labelSmall,
            fontFamily = JetBrainsMonoFont,
            color = color,
            maxLines = 1,
            softWrap = false,
            modifier = Modifier.padding(horizontal = 10.dp, vertical = 4.dp)
        )
    }
}

@Composable
private fun MetricTile(label: String, value: String, color: Color, modifier: Modifier = Modifier) {
    Column(
        modifier = modifier.clip(RoundedCornerShape(12.dp)).background(SharkColors.CodeWell).padding(12.dp),
        verticalArrangement = Arrangement.spacedBy(4.dp)
    ) {
        Text(label, style = MaterialTheme.typography.labelSmall, color = SharkColors.TextMuted, maxLines = 1)
        Text(
            value,
            style = MaterialTheme.typography.titleMedium.copy(fontFamily = SpaceGroteskFont),
            color = color,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis
        )
    }
}

@Composable
private fun MonoLine(label: String, value: String) {
    Row {
        Text(label.padEnd(8), style = MaterialTheme.typography.labelSmall, fontFamily = JetBrainsMonoFont, color = SharkColors.TextMuted)
        Text(value, style = MaterialTheme.typography.labelSmall, fontFamily = JetBrainsMonoFont, color = SharkColors.TextPrimary)
    }
}

private fun compact(n: Long): String = when {
    n >= 1_000_000_000L -> "%.2fB".format(Locale.US, n / 1e9)
    n >= 1_000_000L -> "%.1fM".format(Locale.US, n / 1e6)
    n >= 1_000L -> "%.0fK".format(Locale.US, n / 1e3)
    else -> n.toString()
}

private fun rate(perSecond: Double): String = when {
    perSecond >= 1e9 -> "%.2f G/s".format(Locale.US, perSecond / 1e9)
    perSecond >= 1e6 -> "%.0f M/s".format(Locale.US, perSecond / 1e6)
    else -> "%.0f k/s".format(Locale.US, perSecond / 1e3)
}

private fun sumLabel(sum: Double): String {
    val d = 1.0 - sum
    return when {
        d == 0.0 -> "1 exactly"
        d > 0 -> "1 − %.1e".format(Locale.US, d)
        else -> "1 + %.1e".format(Locale.US, -d)
    }
}

private fun ms(v: Double): String = if (v >= 1000) "%.2f s".format(Locale.US, v / 1000) else "%.0f ms".format(Locale.US, v)

private fun bytes(b: Long): String = when {
    b >= 1L shl 40 -> "%.1f TiB".format(Locale.US, b / (1L shl 40).toDouble())
    b >= 1L shl 30 -> "%.1f GiB".format(Locale.US, b / (1L shl 30).toDouble())
    b >= 1L shl 20 -> "%.1f MiB".format(Locale.US, b / (1L shl 20).toDouble())
    b >= 1L shl 10 -> "%.1f KiB".format(Locale.US, b / 1024.0)
    else -> "$b B"
}


// ------------------------------------------------------------------ engine benchmark (diagnostic)

@Composable
private fun EngineBenchmarkCard(scaleBusy: Boolean) {
    val context = LocalContext.current
    val clipboard = LocalClipboardManager.current
    val scope = rememberCoroutineScope()
    var running by remember { mutableStateOf(false) }
    var status by remember { mutableStateOf("") }
    var report by remember { mutableStateOf<EngineBenchmark.Report?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    var copied by remember { mutableStateOf(false) }
    DisposableEffect(Unit) { onDispose { EngineBenchmark.cancel() } }
    val probe = {
        val pm = context.getSystemService(PowerManager::class.java)
        val thermal = if (Build.VERSION.SDK_INT >= 29 && pm != null) pm.currentThermalStatus else -1
        val battery = context.registerReceiver(null, IntentFilter(Intent.ACTION_BATTERY_CHANGED))
        val temp = battery?.getIntExtra(BatteryManager.EXTRA_TEMPERATURE, Int.MIN_VALUE) ?: Int.MIN_VALUE
        EngineBenchmark.Probe(thermal, if (temp == Int.MIN_VALUE) Double.NaN else temp / 10.0)
    }
    GlowCard(accent = SharkColors.Border) {
        Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
            Text("Engine benchmark", style = MaterialTheme.typography.titleMedium, color = SharkColors.TextPrimary)
            Text("Runs the 0.6.0 engine, the 0.7.0 engine and the current one on 2^32 amplitudes, three rounds each, " +
                "in rotating order so a warming phone penalises all three equally. About a minute. Keep the screen on " +
                "and close other apps. Makes no receipt.",
                style = MaterialTheme.typography.bodySmall, color = SharkColors.TextMuted)
            if (running) {
                Text(status, style = MaterialTheme.typography.bodyMedium, color = SharkColors.Lime)
                OutlinedButton(onClick = { EngineBenchmark.cancel() }) { Text("Cancel") }
            } else {
                Button(
                    onClick = {
                        running = true; error = null; report = null; copied = false
                        scope.launch {
                            try {
                                report = withContext(Dispatchers.Default) {
                                    EngineBenchmark.run(probe = probe) { msg -> scope.launch { status = msg } }
                                }
                            } catch (e: Throwable) {
                                error = if (e is InterruptedException || e.javaClass.simpleName == "Cancelled") "Cancelled."
                                    else e.message ?: e.javaClass.simpleName
                            } finally { running = false }
                        }
                    },
                    enabled = !scaleBusy,
                    colors = ButtonDefaults.buttonColors(containerColor = SharkColors.Lime, contentColor = SharkColors.OnLime)
                ) { Text(if (scaleBusy) "Wait for the Scale run to finish" else "Run engine benchmark") }
            }
            error?.let { Text(it, style = MaterialTheme.typography.bodyMedium, color = SharkColors.ErrorCoral) }
            report?.let { r ->
                val base = r.median("A")
                EngineBenchmark.VARIANTS.forEach { v ->
                    val m = r.median(v)
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                        Text("$v · ${EngineBenchmark.LABELS[v]}", style = MaterialTheme.typography.bodyMedium, color = SharkColors.TextPrimary)
                        Text("%.2f s  (%+.1f%%)".format(Locale.US, m / 1000, (m / base - 1) * 100),
                            style = MaterialTheme.typography.bodyMedium, color = SharkColors.TextPrimary)
                    }
                }
                val temps = r.runs.flatMap { listOf(it.before.batteryTempC, it.after.batteryTempC) }.filter { !it.isNaN() }
                val thermal = r.runs.maxOf { maxOf(it.before.thermalStatus, it.after.thermalStatus) }
                Text("Median of ${r.runs.size / 3} runs each · ${r.threads} threads · arithmetic " +
                    (if (r.identicalArithmetic) "bit-identical" else "DIFFERENT") +
                    (if (temps.isNotEmpty()) " · battery %.1f–%.1f °C".format(Locale.US, temps.min(), temps.max()) else "") +
                    " · max thermal status $thermal",
                    style = MaterialTheme.typography.bodySmall, color = SharkColors.TextMuted)
                OutlinedButton(onClick = {
                    clipboard.setText(AnnotatedString(r.toJson(BuildConfig.VERSION_NAME, Build.MANUFACTURER + " " + Build.MODEL)))
                    copied = true
                }) { Text(if (copied) "Copied" else "Copy results") }
            }
        }
    }
}
