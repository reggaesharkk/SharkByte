package com.example.ui.components

import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Slider
import androidx.compose.material3.SliderDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.example.R
import com.example.ui.ProbabilityBarEntry
import com.example.ui.theme.JetBrainsMonoFont
import com.example.ui.theme.SharkColors
import java.util.Locale

@Composable
fun ProbabilityBarChart(
    entries: List<ProbabilityBarEntry>,
    accentColor: Color = SharkColors.Lime,
    modifier: Modifier = Modifier
) {
    Column(
        modifier = modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(10.dp))
            .background(SharkColors.CodeWell)
            .padding(12.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp)
    ) {
        Text(
            text = "STATE PROBABILITY DISTRIBUTION",
            style = MaterialTheme.typography.labelSmall,
            color = SharkColors.TextMuted
        )
        entries.take(8).forEach { entry ->
            val fraction = entry.probability.toFloat().coerceIn(0f, 1f)
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(10.dp)
            ) {
                Text(
                    text = "|${entry.bitstring}⟩",
                    fontFamily = JetBrainsMonoFont,
                    style = MaterialTheme.typography.labelMedium,
                    color = SharkColors.TextPrimary,
                    modifier = Modifier.width(if (entry.bitstring.length > 6) 112.dp else 64.dp)
                )
                Box(
                    modifier = Modifier
                        .weight(1f)
                        .height(10.dp)
                        .clip(RoundedCornerShape(5.dp))
                        .background(SharkColors.PanelElevated)
                ) {
                    Box(
                        modifier = Modifier
                            .fillMaxWidth(fraction.coerceAtLeast(0.015f))
                            .height(10.dp)
                            .clip(RoundedCornerShape(5.dp))
                            .background(accentColor)
                    )
                }
                Text(
                    text = "${"%.1f".format(Locale.US, entry.probability * 100.0)}%",
                    fontFamily = JetBrainsMonoFont,
                    style = MaterialTheme.typography.labelMedium,
                    color = accentColor,
                    modifier = Modifier.width(54.dp)
                )
            }
        }
    }
}

@Composable
fun PhaseFlipNoiseSweepCard(
    noiseRate: Float,
    onNoiseRateChange: (Float) -> Unit,
    modifier: Modifier = Modifier
) {
    val p = noiseRate.toDouble()
    val direct = 1.0 - 0.75 * p
    val twoOrMore = 3.0 * p * p - 2.0 * p * p * p
    val encoded = 1.0 - 0.75 * twoOrMore

    Card(
        modifier = modifier.fillMaxWidth(),
        shape = RoundedCornerShape(14.dp),
        colors = CardDefaults.cardColors(containerColor = SharkColors.Panel),
        border = BorderStroke(1.dp, SharkColors.Border)
    ) {
        Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text(
                    text = stringResource(R.string.phase_sweep_title),
                    style = MaterialTheme.typography.titleMedium,
                    color = SharkColors.TextPrimary
                )
                Text(
                    text = "p = ${"%.1f".format(Locale.US, p * 100.0)}%",
                    fontFamily = JetBrainsMonoFont,
                    style = MaterialTheme.typography.labelMedium,
                    color = SharkColors.Lime
                )
            }
            Text(
                text = stringResource(R.string.phase_sweep_caption),
                style = MaterialTheme.typography.bodyMedium,
                color = SharkColors.TextMuted
            )

            Slider(
                value = noiseRate,
                onValueChange = onNoiseRateChange,
                valueRange = 0f..0.5f,
                modifier = Modifier.testTag("noise_rate_slider"),
                colors = SliderDefaults.colors(
                    thumbColor = SharkColors.Lime,
                    activeTrackColor = SharkColors.Lime,
                    inactiveTrackColor = SharkColors.Border
                )
            )

            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(10.dp)
            ) {
                MetricMiniPill(
                    label = "Unencoded |000⟩",
                    value = "${"%.1f".format(Locale.US, direct * 100.0)}%",
                    accent = SharkColors.QuantumBlue,
                    modifier = Modifier.weight(1f)
                )
                MetricMiniPill(
                    label = "3-Qubit Encoded",
                    value = "${"%.1f".format(Locale.US, encoded * 100.0)}%",
                    accent = SharkColors.Lime,
                    modifier = Modifier.weight(1f)
                )
            }

            Box(
                modifier = Modifier
                    .fillMaxWidth()
                    .height(170.dp)
                    .clip(RoundedCornerShape(10.dp))
                    .background(SharkColors.CodeWell)
                    .padding(12.dp)
            ) {
                Canvas(modifier = Modifier.matchParentSize()) {
                    val left = 12.dp.toPx()
                    val right = size.width - 12.dp.toPx()
                    val top = 10.dp.toPx()
                    val bottom = size.height - 14.dp.toPx()
                    val w = right - left
                    val h = bottom - top

                    // Horizontal grid lines (100%, 50%, 0%)
                    for (step in 0..2) {
                        val y = top + h * (step / 2f)
                        drawLine(
                            color = SharkColors.Border.copy(alpha = 0.7f),
                            start = Offset(left, y),
                            end = Offset(right, y),
                            strokeWidth = 1.dp.toPx()
                        )
                    }

                    val directPath = Path()
                    val encodedPath = Path()
                    val steps = 80
                    for (i in 0..steps) {
                        val pv = 0.5 * i / steps
                        val x = left + (pv / 0.5).toFloat() * w
                        val dVal = 1.0 - 0.75 * pv
                        val eVal = 1.0 - 0.75 * (3.0 * pv * pv - 2.0 * pv * pv * pv)
                        val yd = top + (1.0 - dVal).toFloat() * h
                        val ye = top + (1.0 - eVal).toFloat() * h
                        if (i == 0) {
                            directPath.moveTo(x, yd)
                            encodedPath.moveTo(x, ye)
                        } else {
                            directPath.lineTo(x, yd)
                            encodedPath.lineTo(x, ye)
                        }
                    }

                    drawPath(
                        path = directPath,
                        color = SharkColors.QuantumBlue,
                        style = Stroke(width = 2.5.dp.toPx(), cap = StrokeCap.Round)
                    )
                    drawPath(
                        path = encodedPath,
                        color = SharkColors.Lime,
                        style = Stroke(width = 2.5.dp.toPx(), cap = StrokeCap.Round)
                    )

                    // Interactive vertical cursor
                    val cx = left + (p / 0.5).toFloat() * w
                    drawLine(
                        color = SharkColors.TextPrimary.copy(alpha = 0.55f),
                        start = Offset(cx, top),
                        end = Offset(cx, bottom),
                        strokeWidth = 1.dp.toPx(),
                        pathEffect = PathEffect.dashPathEffect(floatArrayOf(10f, 10f))
                    )
                    val cyDirect = top + (1.0 - direct).toFloat() * h
                    val cyEncoded = top + (1.0 - encoded).toFloat() * h
                    drawCircle(color = SharkColors.QuantumBlue, radius = 5.dp.toPx(), center = Offset(cx, cyDirect))
                    drawCircle(color = SharkColors.Lime, radius = 5.dp.toPx(), center = Offset(cx, cyEncoded))
                }
            }

            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(16.dp)
            ) {
                LegendChip("Single unencoded qubit", SharkColors.QuantumBlue)
                LegendChip("3-qubit code, ideal recovery", SharkColors.Lime)
            }
        }
    }
}

@Composable
private fun MetricMiniPill(
    label: String,
    value: String,
    accent: Color,
    modifier: Modifier = Modifier
) {
    Column(
        modifier = modifier
            .clip(RoundedCornerShape(10.dp))
            .background(SharkColors.CodeWell)
            .padding(horizontal = 12.dp, vertical = 10.dp),
        verticalArrangement = Arrangement.spacedBy(2.dp)
    ) {
        Text(text = label, style = MaterialTheme.typography.labelSmall, color = SharkColors.TextMuted)
        Text(
            text = value,
            fontFamily = JetBrainsMonoFont,
            fontWeight = FontWeight.Bold,
            style = MaterialTheme.typography.titleMedium,
            color = accent
        )
    }
}

@Composable
fun LegendChip(label: String, color: Color) {
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        Box(
            modifier = Modifier
                .size(8.dp)
                .clip(CircleShape)
                .background(color)
        )
        Text(text = label, style = MaterialTheme.typography.labelSmall, color = SharkColors.TextMuted)
    }
}

@Composable
fun LucidTrajectoryCanvas(
    gamma: DoubleArray,
    hObs: DoubleArray,
    iDot: DoubleArray,
    psi: DoubleArray,
    duration: Double,
    modifier: Modifier = Modifier
) {
    val transition = rememberInfiniteTransition(label = "lucid_tracer")
    val progress by transition.animateFloat(
        initialValue = 0f,
        targetValue = 1f,
        animationSpec = infiniteRepeatable(
            animation = tween(durationMillis = 12000, easing = LinearEasing),
            repeatMode = RepeatMode.Restart
        ),
        label = "tracer_progress"
    )

    Column(modifier = modifier, verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically
        ) {
            Text(
                text = "Trajectory · all 4 states",
                style = MaterialTheme.typography.titleMedium,
                color = SharkColors.TextPrimary
            )
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                LegendChip("γ", SharkColors.LucidCyan)
                LegendChip("H", SharkColors.LucidViolet)
                LegendChip("İ", SharkColors.LucidGold)
                LegendChip("Ψ", SharkColors.LucidMint)
            }
        }

        Box(
            modifier = Modifier
                .fillMaxWidth()
                .height(190.dp)
                .clip(RoundedCornerShape(12.dp))
                .background(Color(0xFF080D22))
                .padding(10.dp)
        ) {
            Canvas(modifier = Modifier.matchParentSize()) {
                val series = listOf(gamma, hObs, iDot, psi)
                val colors = listOf(
                    SharkColors.LucidCyan,
                    SharkColors.LucidViolet,
                    SharkColors.LucidGold,
                    SharkColors.LucidMint
                )
                val padX = 8.dp.toPx()
                val padY = 8.dp.toPx()
                val w = size.width - padX * 2
                val h = size.height - padY * 2

                for (g in 0..4) {
                    val y = padY + h * g / 4f
                    drawLine(
                        color = Color(0xFF283455),
                        start = Offset(padX, y),
                        end = Offset(padX + w, y),
                        strokeWidth = 1.dp.toPx()
                    )
                }

                val count = gamma.size
                if (count < 2) return@Canvas
                val markerIdx = ((count - 1) * progress).toInt().coerceIn(0, count - 1)

                series.forEachIndexed { sIdx, arr ->
                    var minV = Double.POSITIVE_INFINITY
                    var maxV = Double.NEGATIVE_INFINITY
                    for (v in arr) {
                        if (v < minV) minV = v
                        if (v > maxV) maxV = v
                    }
                    val span = (maxV - minV).let { if (it < 1e-12) 1.0 else it }
                    val path = Path()
                    for (i in 0 until count) {
                        val x = padX + w * i / (count - 1).toFloat()
                        val y = padY + h * (1.0 - (arr[i] - minV) / span).toFloat()
                        if (i == 0) path.moveTo(x, y) else path.lineTo(x, y)
                    }
                    drawPath(
                        path = path,
                        color = colors[sIdx],
                        style = Stroke(width = 1.8.dp.toPx(), cap = StrokeCap.Round, join = StrokeJoin.Round)
                    )
                    if (sIdx == 0) {
                        val mx = padX + w * markerIdx / (count - 1).toFloat()
                        val my = padY + h * (1.0 - (arr[markerIdx] - minV) / span).toFloat()
                        drawCircle(color = Color.White, radius = 4.dp.toPx(), center = Offset(mx, my))
                    }
                }
            }
        }
        Text(
            text = "Model time 0 → ${duration.toInt()} · Channels normalized independently for shape comparison.",
            style = MaterialTheme.typography.labelSmall,
            color = SharkColors.TextMuted
        )
    }
}

@Composable
fun LucidPhasePortraitCanvas(
    gamma: DoubleArray,
    iDot: DoubleArray,
    upcrossingCount: Int,
    modifier: Modifier = Modifier
) {
    val transition = rememberInfiniteTransition(label = "phase_tracer")
    val progress by transition.animateFloat(
        initialValue = 0f,
        targetValue = 1f,
        animationSpec = infiniteRepeatable(
            animation = tween(durationMillis = 12000, easing = LinearEasing),
            repeatMode = RepeatMode.Restart
        ),
        label = "phase_progress"
    )

    Column(modifier = modifier, verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically
        ) {
            Text(
                text = "Phase portrait · γ vs İ",
                style = MaterialTheme.typography.titleMedium,
                color = SharkColors.TextPrimary
            )
            Text(
                text = "$upcrossingCount late γ=2 crossings",
                style = MaterialTheme.typography.labelSmall,
                color = SharkColors.LucidCyan
            )
        }

        Box(
            modifier = Modifier
                .fillMaxWidth()
                .height(170.dp)
                .clip(RoundedCornerShape(12.dp))
                .background(Color(0xFF080D22))
                .padding(10.dp)
        ) {
            Canvas(modifier = Modifier.matchParentSize()) {
                val count = gamma.size.coerceAtMost(iDot.size)
                if (count < 2) return@Canvas
                val pad = 10.dp.toPx()
                val w = size.width - pad * 2
                val h = size.height - pad * 2

                for (g in 0..3) {
                    val y = pad + h * g / 3f
                    drawLine(
                        color = Color(0xFF283455),
                        start = Offset(pad, y),
                        end = Offset(pad + w, y),
                        strokeWidth = 1.dp.toPx()
                    )
                }

                var minG = Double.POSITIVE_INFINITY
                var maxG = Double.NEGATIVE_INFINITY
                var minI = Double.POSITIVE_INFINITY
                var maxI = Double.NEGATIVE_INFINITY
                for (i in 0 until count) {
                    if (gamma[i] < minG) minG = gamma[i]
                    if (gamma[i] > maxG) maxG = gamma[i]
                    if (iDot[i] < minI) minI = iDot[i]
                    if (iDot[i] > maxI) maxI = iDot[i]
                }
                val spanG = (maxG - minG).let { if (it < 1e-12) 1.0 else it }
                val spanI = (maxI - minI).let { if (it < 1e-12) 1.0 else it }

                val path = Path()
                for (i in 0 until count) {
                    val x = pad + ((gamma[i] - minG) / spanG).toFloat() * w
                    val y = pad + (1.0 - (iDot[i] - minI) / spanI).toFloat() * h
                    if (i == 0) path.moveTo(x, y) else path.lineTo(x, y)
                }
                drawPath(
                    path = path,
                    color = SharkColors.LucidViolet,
                    style = Stroke(width = 2.2.dp.toPx(), cap = StrokeCap.Round, join = StrokeJoin.Round)
                )

                val idx = ((count - 1) * progress).toInt().coerceIn(0, count - 1)
                val mx = pad + ((gamma[idx] - minG) / spanG).toFloat() * w
                val my = pad + (1.0 - (iDot[idx] - minI) / spanI).toFloat() * h
                drawCircle(color = SharkColors.LucidCyan, radius = 6.dp.toPx(), center = Offset(mx, my))
                drawCircle(color = Color.White, radius = 3.dp.toPx(), center = Offset(mx, my))
            }
        }
    }
}
