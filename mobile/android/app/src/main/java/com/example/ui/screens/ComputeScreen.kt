package com.example.ui.screens

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.animateColorAsState
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.scaleIn
import androidx.compose.animation.scaleOut
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.IntrinsicSize
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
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
import androidx.compose.material.icons.filled.Bolt
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.Code
import androidx.compose.material.icons.filled.ContentCopy
import androidx.compose.material.icons.filled.ErrorOutline
import androidx.compose.material.icons.filled.Memory
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material.icons.filled.Science
import androidx.compose.material.icons.filled.Terminal
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExtendedFloatingActionButton
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedCard
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.example.R
import com.example.engine.ComputeMode
import com.example.engine.SharkByteExamples
import com.example.ui.ResultTab
import com.example.ui.StudioUiState
import com.example.ui.components.FadingChipRow
import com.example.ui.components.ProofExportButtons
import com.example.ui.components.rememberProofExportController
import com.example.ui.components.PhaseFlipNoiseSweepCard
import com.example.ui.components.SharkByteCodeEditor
import com.example.ui.components.bleedHorizontal
import com.example.ui.components.ProbabilityBarChart
import com.example.ui.theme.JetBrainsMonoFont
import com.example.ui.theme.SharkColors

@Composable
fun ComputeScreen(
    uiState: StudioUiState,
    onSelectMode: (ComputeMode) -> Unit,
    onLoadExample: (String) -> Unit,
    onSourceChange: (String) -> Unit,
    onSupportCapChange: (Int) -> Unit,
    onRun: () -> Unit,
    onSelectResultTab: (ResultTab) -> Unit,
    onNoiseRateChange: (Float) -> Unit,
    onOpenReceipts: () -> Unit,
    modifier: Modifier = Modifier
) {
    val proofExporter = rememberProofExportController()
    val clipboard = LocalClipboardManager.current
    val modeExamples = SharkByteExamples.forMode(uiState.mode)
    val listState = rememberLazyListState()
    val density = LocalDensity.current

    // After a run finishes (success or error), bring its outcome into view. Keyed on a
    // completion counter (not on isComputeRunning) so very fast runs are not missed and
    // re-entering the screen does not scroll again.
    val lastHandledRun = remember { intArrayOf(uiState.computeRunSeq) }
    LaunchedEffect(uiState.computeRunSeq) {
        if (uiState.computeRunSeq != lastHandledRun[0]) {
            lastHandledRun[0] = uiState.computeRunSeq
            if (uiState.computeError != null || uiState.latestCompute != null) {
                listState.animateScrollToItem(RESULT_ITEM_INDEX)
            }
        }
    }

    // Show a floating Run button once the editor's inline Run button has scrolled away.
    val showFloatingRun by remember {
        derivedStateOf {
            val first = listState.firstVisibleItemIndex
            first > EDITOR_ITEM_INDEX || (
                first == EDITOR_ITEM_INDEX &&
                    listState.firstVisibleItemScrollOffset > with(density) { 64.dp.roundToPx() }
                )
        }
    }

    Box(modifier = modifier.fillMaxSize(), contentAlignment = Alignment.TopCenter) {
        LazyColumn(
            state = listState,
            modifier = Modifier
                .fillMaxSize()
                .widthIn(max = 880.dp),
            contentPadding = PaddingValues(start = 16.dp, end = 16.dp, top = 16.dp, bottom = 88.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp)
        ) {
            // Header: title + one-line status badge on the first row, subtitle full-width below
            item(key = "header") {
                Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(12.dp)
                    ) {
                        Text(
                            text = buildAnnotatedString {
                                append("SharkByte ")
                                withStyle(SpanStyle(color = SharkColors.Lime)) { append("Studio") }
                            },
                            style = MaterialTheme.typography.headlineSmall,
                            color = SharkColors.TextPrimary,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                            modifier = Modifier.weight(1f)
                        )
                        Surface(
                            shape = RoundedCornerShape(50),
                            color = SharkColors.PanelElevated,
                            border = BorderStroke(1.dp, SharkColors.Border)
                        ) {
                            Row(
                                modifier = Modifier.padding(horizontal = 10.dp, vertical = 5.dp),
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(6.dp)
                            ) {
                                Box(
                                    modifier = Modifier
                                        .size(6.dp)
                                        .clip(RoundedCornerShape(50))
                                        .background(SharkColors.Lime)
                                )
                                Text(
                                    text = "CPU · Local",
                                    style = MaterialTheme.typography.labelSmall,
                                    color = SharkColors.Lime,
                                    maxLines = 1,
                                    softWrap = false
                                )
                            }
                        }
                    }
                    Text(
                        text = stringResource(R.string.studio_subtitle),
                        style = MaterialTheme.typography.bodyMedium,
                        color = SharkColors.TextMuted
                    )
                }
            }

            // Execution Mode Selector
            // Scrolls edge-to-edge with start/end padding and edge fades instead of clipping.
            item(key = "modes") {
                FadingChipRow(
                    modifier = Modifier
                        .bleedHorizontal(16.dp)
                        .testTag("mode_row"),
                    contentPadding = 16.dp
                ) {
                    items(ComputeMode.entries, key = { it.name }) { mode ->
                        val selected = uiState.mode == mode
                        FilterChip(
                            selected = selected,
                            onClick = { onSelectMode(mode) },
                            modifier = Modifier.testTag("mode_chip_${mode.name.lowercase()}"),
                            label = {
                                Text(
                                    text = mode.label,
                                    style = MaterialTheme.typography.labelLarge,
                                    maxLines = 1,
                                    softWrap = false
                                )
                            },
                            leadingIcon = {
                                Icon(
                                    imageVector = when (mode) {
                                        ComputeMode.CLASSICAL -> Icons.Filled.Terminal
                                        ComputeMode.QUANTUM -> Icons.Filled.Science
                                        ComputeMode.HYBRID -> Icons.Filled.Bolt
                                        ComputeMode.FRONTIER -> Icons.Filled.Memory
                                    },
                                    contentDescription = null,
                                    modifier = Modifier.size(16.dp)
                                )
                            },
                            colors = FilterChipDefaults.filterChipColors(
                                containerColor = SharkColors.Panel,
                                labelColor = SharkColors.TextMuted,
                                iconColor = SharkColors.TextMuted,
                                selectedContainerColor = SharkColors.Lime.copy(alpha = 0.16f),
                                selectedLabelColor = SharkColors.Lime,
                                selectedLeadingIconColor = SharkColors.Lime
                            ),
                            border = FilterChipDefaults.filterChipBorder(
                                enabled = true,
                                selected = selected,
                                borderColor = SharkColors.Border,
                                selectedBorderColor = SharkColors.Lime
                            )
                        )
                    }
                }
            }

            // Source Editor Card
            item(key = "editor") {
                Card(
                    modifier = Modifier.fillMaxWidth(),
                    shape = RoundedCornerShape(14.dp),
                    colors = CardDefaults.cardColors(containerColor = SharkColors.Panel),
                    border = BorderStroke(1.dp, SharkColors.Border)
                ) {
                    Column(
                        modifier = Modifier.padding(14.dp),
                        verticalArrangement = Arrangement.spacedBy(10.dp)
                    ) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Row(
                                modifier = Modifier.weight(1f),
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(8.dp)
                            ) {
                                Icon(
                                    imageVector = Icons.Filled.Code,
                                    contentDescription = null,
                                    tint = SharkColors.Lime,
                                    modifier = Modifier.size(18.dp)
                                )
                                Text(
                                    text = "Source (.sb)",
                                    style = MaterialTheme.typography.titleMedium,
                                    color = SharkColors.TextPrimary,
                                    maxLines = 1,
                                    softWrap = false
                                )
                                Text(
                                    text = "· ${uiState.mode.badge}",
                                    style = MaterialTheme.typography.labelMedium,
                                    color = SharkColors.TextMuted,
                                    maxLines = 1,
                                    overflow = TextOverflow.Ellipsis
                                )
                            }
                            Button(
                                onClick = onRun,
                                enabled = !uiState.isComputeRunning,
                                modifier = Modifier.testTag("run_compute_button"),
                                shape = RoundedCornerShape(10.dp),
                                colors = ButtonDefaults.buttonColors(
                                    containerColor = SharkColors.Lime,
                                    contentColor = SharkColors.OnLime
                                ),
                                contentPadding = PaddingValues(horizontal = 16.dp, vertical = 10.dp)
                            ) {
                                if (uiState.isComputeRunning) {
                                    CircularProgressIndicator(
                                        modifier = Modifier.size(16.dp),
                                        strokeWidth = 2.dp,
                                        color = SharkColors.OnLime
                                    )
                                } else {
                                    Icon(
                                        imageVector = Icons.Filled.PlayArrow,
                                        contentDescription = "Run program",
                                        modifier = Modifier.size(18.dp)
                                    )
                                }
                                Spacer(modifier = Modifier.width(6.dp))
                                Text(
                                    text = if (uiState.isComputeRunning) "Running" else stringResource(R.string.run_program),
                                    fontWeight = FontWeight.Bold
                                )
                            }
                        }

                        // Bundled Examples Row (runs to the card edges, fades where more chips hide)
                        FadingChipRow(
                            modifier = Modifier.bleedHorizontal(14.dp),
                            contentPadding = 14.dp
                        ) {
                            items(modeExamples, key = { it.id }) { ex ->
                                val isCurrent = uiState.selectedExampleId == ex.id
                                FilterChip(
                                    selected = isCurrent,
                                    onClick = { onLoadExample(ex.id) },
                                    modifier = Modifier.testTag("example_chip_${ex.id}"),
                                    label = {
                                        Text(
                                            text = ex.title,
                                            style = MaterialTheme.typography.labelSmall,
                                            maxLines = 1,
                                            softWrap = false
                                        )
                                    },
                                    colors = FilterChipDefaults.filterChipColors(
                                        containerColor = SharkColors.CodeWell,
                                        labelColor = SharkColors.TextMuted,
                                        selectedContainerColor = SharkColors.QuantumBlue.copy(alpha = 0.16f),
                                        selectedLabelColor = SharkColors.QuantumBlue
                                    ),
                                    border = FilterChipDefaults.filterChipBorder(
                                        enabled = true,
                                        selected = isCurrent,
                                        borderColor = SharkColors.Border,
                                        selectedBorderColor = SharkColors.QuantumBlue
                                    )
                                )
                            }
                        }

                        // Sparse State Cap selector for Frontier30 mode
                        AnimatedVisibility(visible = uiState.mode == ComputeMode.FRONTIER) {
                            FadingChipRow(
                                modifier = Modifier.bleedHorizontal(14.dp),
                                contentPadding = 14.dp
                            ) {
                                item(key = "cap_label") {
                                    Text(
                                        text = "Support cap:",
                                        style = MaterialTheme.typography.labelMedium,
                                        color = SharkColors.TextMuted
                                    )
                                }
                                items(listOf(2048, 16384, 65536, 262144, 1048576), key = { it }) { cap ->
                                    val selected = uiState.sparseSupportCap == cap
                                    FilterChip(
                                        selected = selected,
                                        onClick = { onSupportCapChange(cap) },
                                        modifier = Modifier.testTag("support_cap_$cap"),
                                        label = {
                                            Text(
                                                text = "%,d".format(cap),
                                                style = MaterialTheme.typography.labelSmall
                                            )
                                        },
                                        colors = FilterChipDefaults.filterChipColors(
                                            containerColor = SharkColors.CodeWell,
                                            labelColor = SharkColors.TextMuted,
                                            selectedContainerColor = SharkColors.Lime.copy(alpha = 0.16f),
                                            selectedLabelColor = SharkColors.Lime
                                        )
                                    )
                                }
                            }
                        }

                        // Editable Code Well: line numbers + .sb syntax highlighting
                        Box(
                            modifier = Modifier
                                .fillMaxWidth()
                                .heightIn(min = 170.dp, max = 300.dp)
                                .clip(RoundedCornerShape(10.dp))
                                .background(SharkColors.CodeWell)
                                .verticalScroll(rememberScrollState())
                                .padding(horizontal = 8.dp, vertical = 12.dp)
                        ) {
                            SharkByteCodeEditor(
                                value = uiState.sourceCode,
                                onValueChange = onSourceChange,
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .heightIn(min = 146.dp)
                                    .testTag("source_code_editor"),
                                textStyle = TextStyle(
                                    fontFamily = JetBrainsMonoFont,
                                    fontSize = 13.sp,
                                    lineHeight = 19.sp,
                                    color = SharkColors.TextPrimary
                                )
                            )
                        }
                    }
                }
            }

            // Error Banner if execution failed or hit resource bound
            uiState.computeError?.let { errorMsg ->
                item(key = "error") {
                    OutlinedCard(
                        modifier = Modifier.fillMaxWidth(),
                        shape = RoundedCornerShape(12.dp),
                        colors = CardDefaults.cardColors(containerColor = SharkColors.ErrorSurface),
                        border = BorderStroke(1.dp, SharkColors.ErrorCoral)
                    ) {
                        Row(
                            modifier = Modifier.padding(14.dp),
                            horizontalArrangement = Arrangement.spacedBy(10.dp),
                            verticalAlignment = Alignment.Top
                        ) {
                            Icon(
                                imageVector = Icons.Filled.ErrorOutline,
                                contentDescription = "Execution error",
                                tint = SharkColors.ErrorCoral
                            )
                            Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                                Text(
                                    text = "Execution Refused / Error",
                                    style = MaterialTheme.typography.titleMedium,
                                    color = SharkColors.ErrorCoral
                                )
                                Text(
                                    text = errorMsg,
                                    fontFamily = JetBrainsMonoFont,
                                    style = MaterialTheme.typography.bodyMedium,
                                    color = SharkColors.TextPrimary
                                )
                            }
                        }
                    }
                }
            }

            // Results Card
            uiState.latestCompute?.let { result ->
                item(key = "result") {
                    Card(
                        modifier = Modifier.fillMaxWidth(),
                        shape = RoundedCornerShape(14.dp),
                        colors = CardDefaults.cardColors(containerColor = SharkColors.Panel),
                        border = BorderStroke(1.dp, SharkColors.Border)
                    ) {
                        Column(
                            modifier = Modifier.padding(14.dp),
                            verticalArrangement = Arrangement.spacedBy(12.dp)
                        ) {
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                horizontalArrangement = Arrangement.SpaceBetween,
                                verticalAlignment = Alignment.CenterVertically
                            ) {
                                Row(
                                    verticalAlignment = Alignment.CenterVertically,
                                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                                    modifier = Modifier.weight(1f)
                                ) {
                                    Icon(
                                        imageVector = Icons.Filled.CheckCircle,
                                        contentDescription = "Run completed",
                                        tint = SharkColors.Lime,
                                        modifier = Modifier.size(18.dp)
                                    )
                                    Text(
                                        text = result.statusLine,
                                        style = MaterialTheme.typography.labelMedium,
                                        color = SharkColors.Lime
                                    )
                                }
                                IconButton(
                                    onClick = {
                                        clipboard.setText(AnnotatedString(result.receiptJson))
                                    },
                                    modifier = Modifier.testTag("copy_compute_receipt_button")
                                ) {
                                    Icon(
                                        imageVector = Icons.Filled.ContentCopy,
                                        contentDescription = "Copy JSON receipt",
                                        tint = SharkColors.TextMuted
                                    )
                                }
                            }

                            // Probability Distribution Bar Chart when applicable
                            if (result.probabilityBars.isNotEmpty() && uiState.activeResultTab == ResultTab.OUTPUT) {
                                ProbabilityBarChart(
                                    entries = result.probabilityBars,
                                    accentColor = if (result.mode == ComputeMode.FRONTIER) SharkColors.QuantumBlue else SharkColors.Lime
                                )
                            }

                            // Result Sub-tabs: underline tabs on a scrolling row that fades at the
                            // edge, so tabs past the card edge read as "more", never as clipped.
                            Column {
                                FadingChipRow(
                                    modifier = Modifier.bleedHorizontal(14.dp),
                                    contentPadding = 6.dp,
                                    spacing = 2.dp
                                ) {
                                    items(ResultTab.entries, key = { it.name }) { tab ->
                                        ResultTabItem(
                                            label = tab.label,
                                            selected = uiState.activeResultTab == tab,
                                            onClick = { onSelectResultTab(tab) },
                                            modifier = Modifier.testTag("result_tab_${tab.name.lowercase()}")
                                        )
                                    }
                                }
                                HorizontalDivider(
                                    modifier = Modifier.bleedHorizontal(14.dp),
                                    color = SharkColors.Border
                                )
                            }

                            val displayedText = when (uiState.activeResultTab) {
                                ResultTab.OUTPUT -> result.outputText
                                ResultTab.METRICS -> result.metricsText
                                ResultTab.ARTIFACT -> result.artifactText
                                ResultTab.RECEIPT -> result.receiptJson
                            }

                            Box(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .clip(RoundedCornerShape(10.dp))
                                    .background(SharkColors.CodeWell)
                                    .padding(12.dp)
                            ) {
                                Text(
                                    text = displayedText,
                                    fontFamily = JetBrainsMonoFont,
                                    fontSize = 12.sp,
                                    lineHeight = 18.sp,
                                    color = SharkColors.TextPrimary,
                                    modifier = Modifier.testTag("compute_result_text")
                                )
                            }

                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                horizontalArrangement = Arrangement.SpaceBetween,
                                verticalAlignment = Alignment.CenterVertically
                            ) {
                                Text(
                                    text = "SHA-256: ${result.recordSha256.take(16)}…",
                                    fontFamily = JetBrainsMonoFont,
                                    style = MaterialTheme.typography.labelSmall,
                                    color = SharkColors.TextMuted
                                )
                                Surface(
                                    onClick = onOpenReceipts,
                                    modifier = Modifier.testTag("inspect_receipt_link"),
                                    shape = RoundedCornerShape(8.dp),
                                    color = SharkColors.PanelElevated
                                ) {
                                    Text(
                                        text = "Verify in Receipts →",
                                        style = MaterialTheme.typography.labelSmall,
                                        color = SharkColors.QuantumBlue,
                                        modifier = Modifier.padding(horizontal = 10.dp, vertical = 6.dp)
                                    )
                                }
                            }
                            val runReceipt = uiState.receipts.firstOrNull { it.recordSha256 == result.recordSha256 }
                            if (runReceipt != null) {
                                ProofExportButtons(proofExporter, listOf(runReceipt), testTagPrefix = "compute_proof")
                            }
                        }
                    }
                }
            }

            // Phase-Flip Noise Sweep Analytical Chart (from SharkByte Studio)
            item(key = "noise_sweep") {
                PhaseFlipNoiseSweepCard(
                    noiseRate = uiState.phaseFlipRate,
                    onNoiseRateChange = onNoiseRateChange
                )
            }

            item { Spacer(modifier = Modifier.height(12.dp)) }
        }

        AnimatedVisibility(
            visible = showFloatingRun,
            enter = fadeIn() + scaleIn(initialScale = 0.85f),
            exit = fadeOut() + scaleOut(targetScale = 0.85f),
            modifier = Modifier
                .align(Alignment.BottomEnd)
                .padding(16.dp)
        ) {
            ExtendedFloatingActionButton(
                onClick = { if (!uiState.isComputeRunning) onRun() },
                modifier = Modifier.testTag("run_compute_fab"),
                containerColor = SharkColors.Lime,
                contentColor = SharkColors.OnLime,
                shape = RoundedCornerShape(16.dp),
                icon = {
                    if (uiState.isComputeRunning) {
                        CircularProgressIndicator(
                            modifier = Modifier.size(18.dp),
                            strokeWidth = 2.dp,
                            color = SharkColors.OnLime
                        )
                    } else {
                        Icon(Icons.Filled.PlayArrow, contentDescription = null)
                    }
                },
                text = {
                    Text(
                        text = if (uiState.isComputeRunning) "Running" else stringResource(R.string.run_program),
                        fontWeight = FontWeight.Bold
                    )
                }
            )
        }
    }
}

@Composable
private fun ResultTabItem(
    label: String,
    selected: Boolean,
    onClick: () -> Unit,
    modifier: Modifier = Modifier
) {
    val color by animateColorAsState(
        if (selected) SharkColors.Lime else SharkColors.TextMuted, label = "tabColor"
    )
    val indicator by animateColorAsState(
        if (selected) SharkColors.Lime else Color.Transparent, label = "tabIndicator"
    )
    Column(
        modifier = modifier
            .width(IntrinsicSize.Max)
            .clip(RoundedCornerShape(8.dp))
            .clickable(role = Role.Tab, onClick = onClick)
            .padding(top = 10.dp),
        horizontalAlignment = Alignment.CenterHorizontally
    ) {
        Text(
            text = label,
            style = MaterialTheme.typography.labelMedium,
            fontWeight = if (selected) FontWeight.Bold else FontWeight.Normal,
            color = color,
            maxLines = 1,
            softWrap = false,
            modifier = Modifier.padding(horizontal = 12.dp)
        )
        Spacer(Modifier.height(8.dp))
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 8.dp)
                .height(3.dp)
                .clip(RoundedCornerShape(topStart = 3.dp, topEnd = 3.dp))
                .background(indicator)
        )
    }
}

// LazyColumn item positions used for scrolling: header(0), modes(1), editor(2), then the
// error banner or the result card (3) — whichever comes first is the run's outcome.
private const val EDITOR_ITEM_INDEX = 2
private const val RESULT_ITEM_INDEX = 3
