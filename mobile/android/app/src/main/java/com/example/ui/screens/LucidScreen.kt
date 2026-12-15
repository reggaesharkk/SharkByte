package com.example.ui.screens

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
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
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.AutoGraph
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Slider
import androidx.compose.material3.SliderDefaults
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.example.R
import com.example.engine.LucidDynamicsEngine
import com.example.engine.LucidPreset
import com.example.ui.StudioUiState
import com.example.ui.components.FadingChipRow
import com.example.ui.components.ProofExportButtons
import com.example.ui.components.rememberProofExportController
import com.example.ui.components.LucidPhasePortraitCanvas
import com.example.ui.components.bleedHorizontal
import com.example.ui.components.LucidTrajectoryCanvas
import com.example.ui.theme.JetBrainsMonoFont
import com.example.ui.theme.SharkColors
import java.util.Locale

@Composable
fun LucidScreen(
    uiState: StudioUiState,
    isCustomParameters: Boolean,
    onSelectPreset: (LucidPreset) -> Unit,
    onUpdateParams: (p0: Float, lambdaSim: Float, lambdaLucid: Float, kappaMeta: Float, duration: Float) -> Unit,
    onRunDynamics: () -> Unit,
    modifier: Modifier = Modifier
) {
    val proofExporter = rememberProofExportController()
    Box(
        modifier = modifier
            .fillMaxSize()
            .background(
                Brush.verticalGradient(
                    colors = listOf(Color(0xFF151332), SharkColors.LucidBg, SharkColors.Canvas)
                )
            ),
        contentAlignment = Alignment.TopCenter
    ) {
        LazyColumn(
            modifier = Modifier
                .fillMaxSize()
                .widthIn(max = 880.dp),
            contentPadding = PaddingValues(horizontal = 16.dp, vertical = 16.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp)
        ) {
            // Hero Header
            item {
                Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(8.dp)
                    ) {
                        Icon(
                            imageVector = Icons.Filled.AutoGraph,
                            contentDescription = null,
                            tint = SharkColors.LucidCyan,
                            modifier = Modifier.size(20.dp)
                        )
                        Text(
                            text = "LUCID DYNAMICS v0.1 · APPENDIX B",
                            style = MaterialTheme.typography.labelMedium,
                            color = SharkColors.LucidCyan
                        )
                    }
                    Text(
                        text = stringResource(R.string.lucid_hero_title),
                        style = MaterialTheme.typography.displaySmall,
                        color = SharkColors.TextPrimary
                    )
                    Text(
                        text = stringResource(R.string.lucid_hero_subtitle),
                        style = MaterialTheme.typography.bodyMedium,
                        color = SharkColors.TextMuted
                    )
                }
            }

            // Metrics Summary Row
            uiState.latestLucid?.let { res ->
                item {
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(10.dp)
                    ) {
                        LucidMetricCard(
                            label = "Observed period",
                            value = res.observedPeriod?.let { "%.4f".format(Locale.US, it) } ?: "none",
                            sub = res.referencePeriod?.let { "Ref %.4f".format(Locale.US, it) } ?: "No ref cycle",
                            accent = SharkColors.LucidCyan,
                            modifier = Modifier.weight(1f)
                        )
                        LucidMetricCard(
                            label = "Late γ range",
                            value = "%.4f".format(Locale.US, res.tailGammaRange),
                            sub = "${res.fieldEvaluations} evals",
                            accent = SharkColors.LucidViolet,
                            modifier = Modifier.weight(1f)
                        )
                        LucidMetricCard(
                            label = "Terminal norm",
                            value = "%.2e".format(Locale.US, res.finalStateNorm),
                            sub = "${res.wallMillis} ms",
                            accent = SharkColors.LucidMint,
                            modifier = Modifier.weight(1f)
                        )
                    }
                }

                // 4-State Trajectory Canvas
                item {
                    Card(
                        modifier = Modifier.fillMaxWidth(),
                        shape = RoundedCornerShape(16.dp),
                        colors = CardDefaults.cardColors(containerColor = SharkColors.LucidPanel),
                        border = BorderStroke(1.dp, Color(0xFF343A5E))
                    ) {
                        LucidTrajectoryCanvas(
                            gamma = res.gamma,
                            hObs = res.hObs,
                            iDot = res.iDot,
                            psi = res.psi,
                            duration = res.config.duration,
                            modifier = Modifier.padding(16.dp)
                        )
                    }
                }

                // Phase Portrait Canvas
                item {
                    Card(
                        modifier = Modifier.fillMaxWidth(),
                        shape = RoundedCornerShape(16.dp),
                        colors = CardDefaults.cardColors(containerColor = SharkColors.LucidPanel),
                        border = BorderStroke(1.dp, Color(0xFF343A5E))
                    ) {
                        LucidPhasePortraitCanvas(
                            gamma = res.gamma,
                            iDot = res.iDot,
                            upcrossingCount = res.poincareUpcrossings.size,
                            modifier = Modifier.padding(16.dp)
                        )
                    }
                }
            }

            // Parameter Controls Panel
            item {
                Card(
                    modifier = Modifier.fillMaxWidth(),
                    shape = RoundedCornerShape(16.dp),
                    colors = CardDefaults.cardColors(containerColor = SharkColors.LucidPanel),
                    border = BorderStroke(1.dp, Color(0xFF343A5E))
                ) {
                    Column(
                        modifier = Modifier.padding(16.dp),
                        verticalArrangement = Arrangement.spacedBy(12.dp)
                    ) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Text(
                                text = "Model Controls",
                                style = MaterialTheme.typography.titleLarge,
                                color = SharkColors.TextPrimary
                            )
                            Surface(
                                shape = RoundedCornerShape(8.dp),
                                color = if (isCustomParameters) SharkColors.LucidGold.copy(alpha = 0.16f) else SharkColors.LucidCyan.copy(alpha = 0.14f)
                            ) {
                                Text(
                                    text = if (isCustomParameters) "Custom override" else "Preset regime",
                                    style = MaterialTheme.typography.labelSmall,
                                    color = if (isCustomParameters) SharkColors.LucidGold else SharkColors.LucidCyan,
                                    modifier = Modifier.padding(horizontal = 10.dp, vertical = 5.dp)
                                )
                            }
                        }

                        // Preset Chips
                        FadingChipRow(
                            modifier = Modifier.bleedHorizontal(16.dp),
                            contentPadding = 16.dp
                        ) {
                            items(LucidDynamicsEngine.PRESETS, key = { it.id }) { preset ->
                                val selected = uiState.lucidPresetId == preset.id
                                FilterChip(
                                    selected = selected,
                                    onClick = { onSelectPreset(preset) },
                                    modifier = Modifier.testTag("lucid_preset_${preset.id}"),
                                    label = {
                                        Text(
                                            text = preset.label,
                                            style = MaterialTheme.typography.labelSmall,
                                            maxLines = 1,
                                            softWrap = false
                                        )
                                    },
                                    colors = FilterChipDefaults.filterChipColors(
                                        containerColor = Color(0xFF0A1027),
                                        labelColor = SharkColors.TextMuted,
                                        selectedContainerColor = SharkColors.LucidCyan.copy(alpha = 0.18f),
                                        selectedLabelColor = SharkColors.LucidCyan
                                    ),
                                    border = FilterChipDefaults.filterChipBorder(
                                        enabled = true,
                                        selected = selected,
                                        borderColor = Color(0xFF343A5E),
                                        selectedBorderColor = SharkColors.LucidCyan
                                    )
                                )
                            }
                        }

                        LucidSliderRow(
                            label = "P₀ · external drive",
                            value = uiState.lucidP0,
                            range = 0f..6f,
                            format = "%.2f",
                            tag = "slider_p0",
                            onChange = {
                                onUpdateParams(it, uiState.lucidLambdaSim, uiState.lucidLambdaLucid, uiState.lucidKappaMeta, uiState.lucidDuration)
                            }
                        )
                        LucidSliderRow(
                            label = "λ_sim · self-feedback",
                            value = uiState.lucidLambdaSim,
                            range = 0f..10f,
                            format = "%.2f",
                            tag = "slider_lambda_sim",
                            onChange = {
                                onUpdateParams(uiState.lucidP0, it, uiState.lucidLambdaLucid, uiState.lucidKappaMeta, uiState.lucidDuration)
                            }
                        )
                        LucidSliderRow(
                            label = "λ_lucid · Ψ-memory coupling",
                            value = uiState.lucidLambdaLucid,
                            range = 0f..1f,
                            format = "%.2f",
                            tag = "slider_lambda_lucid",
                            onChange = {
                                onUpdateParams(uiState.lucidP0, uiState.lucidLambdaSim, it, uiState.lucidKappaMeta, uiState.lucidDuration)
                            }
                        )
                        LucidSliderRow(
                            label = "κ_meta · memory formation",
                            value = uiState.lucidKappaMeta,
                            range = 0f..4f,
                            format = "%.2f",
                            tag = "slider_kappa_meta",
                            onChange = {
                                onUpdateParams(uiState.lucidP0, uiState.lucidLambdaSim, uiState.lucidLambdaLucid, it, uiState.lucidDuration)
                            }
                        )
                        LucidSliderRow(
                            label = "Duration (model units)",
                            value = uiState.lucidDuration,
                            range = 40f..400f,
                            format = "%.0f",
                            tag = "slider_duration",
                            onChange = {
                                onUpdateParams(uiState.lucidP0, uiState.lucidLambdaSim, uiState.lucidLambdaLucid, uiState.lucidKappaMeta, it)
                            }
                        )

                        Button(
                            onClick = onRunDynamics,
                            enabled = !uiState.isLucidRunning,
                            modifier = Modifier
                                .fillMaxWidth()
                                .height(48.dp)
                                .testTag("run_lucid_button"),
                            shape = RoundedCornerShape(12.dp),
                            colors = ButtonDefaults.buttonColors(
                                containerColor = SharkColors.LucidCyan,
                                contentColor = Color(0xFF071324)
                            )
                        ) {
                            if (uiState.isLucidRunning) {
                                CircularProgressIndicator(
                                    modifier = Modifier.size(18.dp),
                                    strokeWidth = 2.dp,
                                    color = Color(0xFF071324)
                                )
                            } else {
                                Icon(
                                    imageVector = Icons.Filled.PlayArrow,
                                    contentDescription = "Run ODE dynamics",
                                    modifier = Modifier.size(18.dp)
                                )
                            }
                            Spacer(modifier = Modifier.width(8.dp))
                            Text(
                                text = if (uiState.isLucidRunning) "Integrating RK45…" else stringResource(R.string.run_dynamics),
                                fontWeight = FontWeight.Bold
                            )
                        }

                        uiState.latestLucid?.let { res ->
                            Text(
                                text = "Canonical SHA-256: ${res.recordSha256.take(24)}… · Adaptive Dormand-Prince RK45",
                                fontFamily = JetBrainsMonoFont,
                                style = MaterialTheme.typography.labelSmall,
                                color = SharkColors.TextMuted
                            )
                            uiState.receipts.firstOrNull { it.recordSha256 == res.recordSha256 }?.let { rc ->
                                ProofExportButtons(proofExporter, listOf(rc), testTagPrefix = "lucid_proof")
                            }
                        }
                    }
                }
            }

            item { Spacer(modifier = Modifier.height(12.dp)) }
        }
    }
}

@Composable
private fun LucidMetricCard(
    label: String,
    value: String,
    sub: String,
    accent: Color,
    modifier: Modifier = Modifier
) {
    Column(
        modifier = modifier
            .clip(RoundedCornerShape(12.dp))
            .background(Color(0xFF0A1027))
            .padding(12.dp),
        verticalArrangement = Arrangement.spacedBy(4.dp)
    ) {
        Text(text = label, style = MaterialTheme.typography.labelSmall, color = SharkColors.TextMuted)
        Text(
            text = value,
            fontFamily = JetBrainsMonoFont,
            fontWeight = FontWeight.Bold,
            style = MaterialTheme.typography.titleMedium,
            color = accent
        )
        Text(text = sub, style = MaterialTheme.typography.labelSmall, color = SharkColors.TextMuted)
    }
}

@Composable
private fun LucidSliderRow(
    label: String,
    value: Float,
    range: ClosedFloatingPointRange<Float>,
    format: String,
    tag: String,
    onChange: (Float) -> Unit
) {
    Column {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween
        ) {
            Text(text = label, style = MaterialTheme.typography.bodyMedium, color = SharkColors.TextPrimary)
            Text(
                text = format.format(Locale.US, value),
                fontFamily = JetBrainsMonoFont,
                style = MaterialTheme.typography.labelMedium,
                color = SharkColors.LucidCyan
            )
        }
        Slider(
            value = value,
            onValueChange = onChange,
            valueRange = range,
            modifier = Modifier.testTag(tag),
            colors = SliderDefaults.colors(
                thumbColor = SharkColors.LucidCyan,
                activeTrackColor = SharkColors.LucidCyan,
                inactiveTrackColor = Color(0xFF2B355B)
            )
        )
    }
}
