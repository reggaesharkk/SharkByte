package com.example.ui.theme

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp
import com.example.R

// Authentic SharkByte Studio obsidian, electric lime, quantum cyan, and Lucid violet palette
object SharkColors {
    val Canvas = Color(0xFF101519)
    val Panel = Color(0xFF191F24)
    val PanelElevated = Color(0xFF212930)
    val CodeWell = Color(0xFF0D1216)
    val Border = Color(0xFF343E45)
    val TextPrimary = Color(0xFFEDF1EC)
    val TextMuted = Color(0xFFA7B4B6)

    val Lime = Color(0xFFC9EF81)
    val OnLime = Color(0xFF15200B)
    val QuantumBlue = Color(0xFF60B9FF)
    val LucidCyan = Color(0xFF56F3ED)
    val LucidViolet = Color(0xFFB99AFF)
    val LucidGold = Color(0xFFFFC87B)
    val LucidMint = Color(0xFF8CFFA6)
    val ErrorCoral = Color(0xFFFFAD9F)
    val ErrorSurface = Color(0xFF3B1D1B)
    val LucidBg = Color(0xFF0A0E1E)
    val LucidPanel = Color(0xFF131932)
}

val SpaceGroteskFont = FontFamily(
    Font(R.font.space_grotesk, FontWeight.Normal),
    Font(R.font.space_grotesk, FontWeight.Medium),
    Font(R.font.space_grotesk, FontWeight.Bold)
)

val InterFont = FontFamily(
    Font(R.font.inter, FontWeight.Normal),
    Font(R.font.inter, FontWeight.Medium),
    Font(R.font.inter, FontWeight.SemiBold)
)

val JetBrainsMonoFont = FontFamily(
    Font(R.font.jetbrains_mono, FontWeight.Normal),
    Font(R.font.jetbrains_mono, FontWeight.Medium)
)

private val SharkByteColorScheme = darkColorScheme(
    primary = SharkColors.Lime,
    onPrimary = SharkColors.OnLime,
    primaryContainer = Color(0xFF283617),
    onPrimaryContainer = SharkColors.Lime,
    secondary = SharkColors.QuantumBlue,
    onSecondary = Color(0xFF061E31),
    secondaryContainer = Color(0xFF172C3D),
    onSecondaryContainer = SharkColors.QuantumBlue,
    tertiary = SharkColors.LucidViolet,
    onTertiary = Color(0xFF1F123A),
    tertiaryContainer = Color(0xFF271E45),
    onTertiaryContainer = SharkColors.LucidViolet,
    background = SharkColors.Canvas,
    onBackground = SharkColors.TextPrimary,
    surface = SharkColors.Panel,
    onSurface = SharkColors.TextPrimary,
    surfaceVariant = SharkColors.PanelElevated,
    onSurfaceVariant = SharkColors.TextMuted,
    outline = SharkColors.Border,
    outlineVariant = Color(0xFF263038),
    error = SharkColors.ErrorCoral,
    onError = Color(0xFF3D0C08),
    errorContainer = SharkColors.ErrorSurface,
    onErrorContainer = SharkColors.ErrorCoral
)

val SharkByteTypography = Typography(
    displaySmall = TextStyle(
        fontFamily = SpaceGroteskFont,
        fontWeight = FontWeight.Bold,
        fontSize = 30.sp,
        lineHeight = 36.sp,
        letterSpacing = (-0.8).sp
    ),
    headlineSmall = TextStyle(
        fontFamily = SpaceGroteskFont,
        fontWeight = FontWeight.Bold,
        fontSize = 22.sp,
        lineHeight = 28.sp,
        letterSpacing = (-0.4).sp
    ),
    titleLarge = TextStyle(
        fontFamily = SpaceGroteskFont,
        fontWeight = FontWeight.Bold,
        fontSize = 18.sp,
        lineHeight = 24.sp
    ),
    titleMedium = TextStyle(
        fontFamily = SpaceGroteskFont,
        fontWeight = FontWeight.Medium,
        fontSize = 15.sp,
        lineHeight = 21.sp
    ),
    bodyLarge = TextStyle(
        fontFamily = InterFont,
        fontWeight = FontWeight.Normal,
        fontSize = 15.sp,
        lineHeight = 22.sp
    ),
    bodyMedium = TextStyle(
        fontFamily = InterFont,
        fontWeight = FontWeight.Normal,
        fontSize = 13.sp,
        lineHeight = 19.sp
    ),
    labelLarge = TextStyle(
        fontFamily = InterFont,
        fontWeight = FontWeight.SemiBold,
        fontSize = 13.sp,
        lineHeight = 18.sp
    ),
    labelMedium = TextStyle(
        fontFamily = JetBrainsMonoFont,
        fontWeight = FontWeight.Medium,
        fontSize = 11.sp,
        lineHeight = 16.sp
    ),
    labelSmall = TextStyle(
        fontFamily = JetBrainsMonoFont,
        fontWeight = FontWeight.Normal,
        fontSize = 10.sp,
        lineHeight = 14.sp
    )
)

@Composable
fun SharkByteStudioTheme(content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = SharkByteColorScheme,
        typography = SharkByteTypography,
        content = content
    )
}
