package com.example.ui.components

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.lazy.LazyListState
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawWithContent
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.BlendMode
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.CompositingStrategy
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.layout.layout
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.TextLayoutResult
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.drawText
import androidx.compose.ui.text.font.FontStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.OffsetMapping
import androidx.compose.ui.text.input.TransformedText
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import com.example.ui.theme.SharkColors

/**
 * Fades the start/end edges of horizontally scrolling content, but only on a side
 * that still has more content to reveal, so the user can tell the row scrolls.
 */
fun Modifier.horizontalEdgeFade(
    canScrollBackward: () -> Boolean,
    canScrollForward: () -> Boolean,
    fadeWidth: Dp = 28.dp
): Modifier = this
    .graphicsLayer { compositingStrategy = CompositingStrategy.Offscreen }
    .drawWithContent {
        drawContent()
        val w = fadeWidth.toPx().coerceAtMost(size.width / 2f)
        if (canScrollBackward()) {
            drawRect(
                brush = Brush.horizontalGradient(
                    0f to Color.Transparent, 1f to Color.Black, startX = 0f, endX = w
                ),
                topLeft = Offset.Zero,
                size = Size(w, size.height),
                blendMode = BlendMode.DstIn
            )
        }
        if (canScrollForward()) {
            drawRect(
                brush = Brush.horizontalGradient(
                    0f to Color.Black, 1f to Color.Transparent,
                    startX = size.width - w, endX = size.width
                ),
                topLeft = Offset(size.width - w, 0f),
                size = Size(w, size.height),
                blendMode = BlendMode.DstIn
            )
        }
    }

/**
 * Widens a child by [by] on both sides so it reaches past its parent's horizontal
 * padding (e.g. a scroll row that should run to the card/screen edge).
 */
fun Modifier.bleedHorizontal(by: Dp): Modifier = layout { measurable, constraints ->
    val extra = by.roundToPx()
    val widened = if (constraints.hasBoundedWidth) {
        constraints.copy(
            minWidth = constraints.minWidth + 2 * extra,
            maxWidth = constraints.maxWidth + 2 * extra
        )
    } else constraints
    val placeable = measurable.measure(widened)
    val width = (placeable.width - 2 * extra).coerceAtLeast(0)
    layout(width, placeable.height) { placeable.place(-extra, 0) }
}

/**
 * Horizontally scrollable chip row with start/end content padding and edge fades.
 * Combine with [bleedHorizontal] (same value as [contentPadding]) so chips scroll
 * edge-to-edge but rest aligned with the surrounding content.
 */
@Composable
fun FadingChipRow(
    modifier: Modifier = Modifier,
    state: LazyListState = rememberLazyListState(),
    contentPadding: Dp = 16.dp,
    spacing: Dp = 8.dp,
    verticalAlignment: Alignment.Vertical = Alignment.CenterVertically,
    content: LazyListScope.() -> Unit
) {
    LazyRow(
        state = state,
        modifier = modifier
            .fillMaxWidth()
            .horizontalEdgeFade(
                canScrollBackward = { state.canScrollBackward },
                canScrollForward = { state.canScrollForward }
            ),
        contentPadding = PaddingValues(horizontal = contentPadding),
        horizontalArrangement = Arrangement.spacedBy(spacing),
        verticalAlignment = verticalAlignment,
        content = content
    )
}

// ---------------------------------------------------------------------------
// .sb syntax highlighting
// ---------------------------------------------------------------------------

private val SB_STRUCTURE_KEYWORDS = setOf(
    "quantum", "hybrid", "prepare", "feedback", "update",
    "let", "fun", "if", "else", "while", "return", "print", "array"
)
private val SB_DIRECTIVES = setOf(
    "qubits", "shots", "seed", "theta", "step", "iterations", "measure_all"
)
private val SB_GATES = setOf("h", "x", "z", "cx", "cp", "rx", "ry", "rz")

/** `x` etc. are also legal classical identifiers; only treat them as gates in `gate <operand>` form. */
private val GATE_OPERAND = Regex("[ \\t]+(?:[+-]?[\\d.]|theta\\b)")

private val TOKEN_REGEX = Regex(
    """(//[^\n]*)|([A-Za-z_][A-Za-z0-9_]*)|((?<![A-Za-z0-9_.])[+-]?(?:\d+\.?\d*|\.\d+))"""
)

private val KeywordStyle = SpanStyle(color = SharkColors.Lime, fontWeight = FontWeight.SemiBold)
private val DirectiveStyle = SpanStyle(color = SharkColors.QuantumBlue)
private val GateStyle = SpanStyle(color = SharkColors.LucidViolet, fontWeight = FontWeight.SemiBold)
private val NumberStyle = SpanStyle(color = SharkColors.LucidGold)
private val CommentStyle = SpanStyle(color = SharkColors.TextMuted.copy(alpha = 0.7f), fontStyle = FontStyle.Italic)

/** Colors SharkByte (.sb) source; text length is unchanged, so offsets map 1:1. */
fun highlightSharkByte(source: String): AnnotatedString = buildAnnotatedString {
    append(source)
    for (match in TOKEN_REGEX.findAll(source)) {
        val range = match.range
        val style = when {
            match.groups[1] != null -> CommentStyle
            match.groups[2] != null -> when (match.value) {
                in SB_STRUCTURE_KEYWORDS -> KeywordStyle
                in SB_DIRECTIVES -> DirectiveStyle
                in SB_GATES ->
                    if (GATE_OPERAND.matchesAt(source, range.last + 1)) GateStyle else null
                else -> null
            }
            else -> NumberStyle
        } ?: continue
        addStyle(style, range.first, range.last + 1)
    }
}

private object SharkByteHighlightTransformation : VisualTransformation {
    override fun filter(text: AnnotatedString): TransformedText =
        TransformedText(highlightSharkByte(text.text), OffsetMapping.Identity)
}

/**
 * Code editor for .sb sources: syntax highlighting plus a line-number gutter.
 * Numbers follow logical lines (a soft-wrapped line keeps one number).
 */
@Composable
fun SharkByteCodeEditor(
    value: String,
    onValueChange: (String) -> Unit,
    textStyle: TextStyle,
    modifier: Modifier = Modifier,
    gutterWidth: Dp = 30.dp
) {
    var layout by remember { mutableStateOf<TextLayoutResult?>(null) }
    val measurer = rememberTextMeasurer()
    val gutterStyle = textStyle.copy(color = SharkColors.TextMuted.copy(alpha = 0.55f))

    BasicTextField(
        value = value,
        onValueChange = onValueChange,
        modifier = modifier,
        textStyle = textStyle,
        cursorBrush = SolidColor(SharkColors.Lime),
        visualTransformation = SharkByteHighlightTransformation,
        onTextLayout = { layout = it },
        decorationBox = { innerTextField ->
            Box {
                Box(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(start = gutterWidth + 10.dp)
                ) {
                    innerTextField()
                }
                Canvas(modifier = Modifier.matchParentSize()) {
                    val l = layout ?: return@Canvas
                    // Gutter divider
                    val dividerX = gutterWidth.toPx() + 4.dp.toPx()
                    drawLine(
                        color = SharkColors.Border,
                        start = Offset(dividerX, 0f),
                        end = Offset(dividerX, size.height),
                        strokeWidth = 1.dp.toPx()
                    )
                    var lineNo = 1
                    var offset = 0
                    while (offset <= value.length) {
                        val safeOffset = offset.coerceAtMost(l.layoutInput.text.length)
                        val top = l.getLineTop(l.getLineForOffset(safeOffset))
                        val label = measurer.measure(lineNo.toString(), gutterStyle)
                        drawText(
                            textLayoutResult = label,
                            topLeft = Offset(gutterWidth.toPx() - label.size.width, top)
                        )
                        val next = value.indexOf('\n', offset)
                        if (next < 0) break
                        offset = next + 1
                        lineNo++
                    }
                }
            }
        }
    )
}
