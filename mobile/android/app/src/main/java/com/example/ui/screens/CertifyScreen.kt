package com.example.ui.screens

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Shield
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.Icon
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.example.engine.HashUtil
import com.example.ui.SavedReceipt
import com.example.ui.StudioUiState
import com.example.ui.components.ProofExportButtons
import com.example.ui.components.rememberProofExportController
import com.example.ui.theme.JetBrainsMonoFont
import com.example.ui.theme.SharkColors
import org.json.JSONObject

/**
 * Certify: what a receipt does and does not establish, as six separate questions.
 * The phone answers only what it can check itself (the seal, whether an attestation is attached,
 * and what the receipt declares). Mathematical correctness is left to the offline verifiers.
 */
@Composable
fun CertifyScreen(uiState: StudioUiState, onOpenEvidence: () -> Unit, modifier: Modifier = Modifier) {
    var selectedId by rememberSaveable { mutableStateOf<String?>(null) }
    val receipt = uiState.receipts.firstOrNull { it.id == selectedId } ?: uiState.receipts.firstOrNull()
    val exporter = rememberProofExportController()
    Box(modifier.fillMaxSize(), contentAlignment = Alignment.TopCenter) {
        LazyColumn(
            Modifier.fillMaxSize().widthIn(max = 880.dp).testTag("certify_list"),
            contentPadding = PaddingValues(16.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp),
        ) {
            item {
                Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Icon(Icons.Filled.Shield, null, tint = SharkColors.Lime, modifier = Modifier.size(18.dp))
                        Text("CERTIFY · WHAT A RECEIPT PROVES", style = MaterialTheme.typography.labelMedium,
                            fontFamily = JetBrainsMonoFont, color = SharkColors.Lime, letterSpacing = 1.sp)
                    }
                    Text("Six questions, answered separately.", style = MaterialTheme.typography.headlineSmall, color = SharkColors.TextPrimary)
                    Text("A valid seal or a hardware signature never proves that the mathematics is right. " +
                        "Export a bundle and run verify.py or report.html, which replay the computation where they can.",
                        style = MaterialTheme.typography.bodyMedium, color = SharkColors.TextMuted)
                }
            }
            if (receipt == null) {
                item { Panel(SharkColors.Border) { Text("No receipts yet. Run something in Compute or Frontier Lab.", color = SharkColors.TextMuted) } }
            } else {
                item { Picker(uiState.receipts, receipt) { selectedId = it } }
                item { Assessment(receipt) }
                item {
                    Panel(SharkColors.Lime) {
                        Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                            Text("Check it yourself", color = SharkColors.TextPrimary, style = MaterialTheme.typography.titleMedium)
                            Text("1. Download the proof bundle (zip).\n2. On any computer: python3 verify.py   (no installs)\n" +
                                "3. Or open report.html in a browser, offline.\n4. sha256sum -c MANIFEST.sha256 checks every file.",
                                fontFamily = JetBrainsMonoFont, fontSize = 11.sp, color = SharkColors.TextMuted)
                            ProofExportButtons(exporter, listOf(receipt), testTagPrefix = "certify_proof")
                            TextButton(onClick = onOpenEvidence) { Text("Open in Evidence", color = SharkColors.Lime) }
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun Picker(all: List<SavedReceipt>, current: SavedReceipt, onPick: (String) -> Unit) {
    var open by rememberSaveable { mutableStateOf(false) }
    Panel(SharkColors.Border) {
        Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Row(Modifier.fillMaxWidth().clickable { open = !open }.testTag("certify_picker"), verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text(current.title, color = SharkColors.TextPrimary, maxLines = 1, overflow = TextOverflow.Ellipsis)
                    Text("${current.workspace} · ${current.timestampUtc} · ${current.recordSha256.take(12)}…",
                        fontFamily = JetBrainsMonoFont, fontSize = 10.sp, color = SharkColors.TextMuted, maxLines = 1, overflow = TextOverflow.Ellipsis)
                }
                Text(if (open) "Close" else "Change", color = SharkColors.Lime)
            }
            if (open) all.take(40).forEach { r ->
                Text("${r.title} · ${r.recordSha256.take(8)}", color = if (r.id == current.id) SharkColors.Lime else SharkColors.TextMuted,
                    maxLines = 1, overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.fillMaxWidth().clickable { onPick(r.id); open = false }.padding(vertical = 6.dp))
            }
        }
    }
}

private enum class Level(val color: Color, val word: String) {
    PASS(SharkColors.Lime, "CHECKED"), INFO(SharkColors.LucidCyan, "DECLARED"),
    OPEN(SharkColors.LucidGold, "NOT ON PHONE"), NONE(SharkColors.TextMuted, "NOT CLAIMED"), FAIL(SharkColors.ErrorCoral, "FAILED")
}

private class Row6(val title: String, val level: Level, val detail: String)

private fun assess(r: SavedReceipt): List<Row6> {
    val seal = HashUtil.verifyReceiptJson(r.receiptJson)
    val obj = runCatching { JSONObject(r.receiptJson) }.getOrNull()
    val schema = obj?.optString("schema").orEmpty()
    val frontier = schema == "sharkbyte.frontier_mps.v1"
    val numeric: Row6 = if (frontier && obj != null) {
        val outcome = obj.optJSONObject("result")?.optString("outcome").orEmpty()
        val err = obj.optJSONObject("error")
        val bound = err?.optDouble("truncation_bound", Double.NaN) ?: Double.NaN
        when (outcome) {
            "NUMERICAL" -> Row6("Numerical error", Level.INFO, "Floating point, no truncation beyond the counted 1e-12 floor (bound %.1e). Not an exact result; rounding is not bounded.".format(bound))
            "TRUNCATION_BOUNDED_APPROXIMATION" -> Row6("Numerical error", Level.INFO, "Truncated. ‖ψ−φ‖ ≤ %.2e in exact arithmetic, within the declared tolerance. Rounding is not bounded.".format(bound))
            "UNCERTIFIED_APPROXIMATION" -> Row6("Numerical error", Level.OPEN, "Truncated with no declared tolerance. Bound %.2e is reported, but no accuracy is claimed.".format(bound))
            else -> Row6("Numerical error", Level.NONE, "Run stopped ($outcome). No values are claimed.")
        }
    } else Row6("Numerical error", Level.NONE, "This receipt type declares no error bound.")
    return listOf(
        Row6("Receipt integrity", if (seal.isValid) Level.PASS else Level.FAIL,
            if (seal.isValid) "SHA-256 seal recomputed on this phone and it matches. Any edit after sealing breaks it." else seal.message),
        Row6("Signer identity", if (r.attestationJson != null) Level.INFO else Level.NONE,
            if (r.attestationJson != null) "A hardware-attested signature is attached. The offline verifiers check its chain to Google's root."
            else "No hardware attestation attached."),
        Row6("Mathematical correctness", Level.OPEN,
            if (frontier) "Not established here. verify.py replays dense (≤12 qubits), closed forms (GHZ, cluster) and a bounded MPS replay."
            else "Not established here. The offline verifiers replay what they support for this receipt type."),
        numeric,
        Row6("Execution provenance", Level.NONE, "Not observed. A signature shows which app and device class signed, not that this computation ran."),
        Row6("Performance", Level.NONE, "Timings are the phone's own report. Nothing verifies them."),
    )
}

@Composable
private fun Assessment(r: SavedReceipt) {
    val rows = remember(r.recordSha256, r.attestationJson) { assess(r) }
    Panel(SharkColors.Border, tag = "certify_assessment") {
        Column(verticalArrangement = Arrangement.spacedBy(14.dp)) {
            rows.forEach { row ->
                Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                        Text(row.title, color = SharkColors.TextPrimary, style = MaterialTheme.typography.titleSmall, modifier = Modifier.weight(1f))
                        Surface(shape = RoundedCornerShape(50), color = row.level.color.copy(alpha = 0.12f),
                            border = BorderStroke(1.dp, row.level.color.copy(alpha = 0.5f))) {
                            Text(row.level.word, fontFamily = JetBrainsMonoFont, fontSize = 10.sp, color = row.level.color, maxLines = 1,
                                modifier = Modifier.padding(horizontal = 8.dp, vertical = 3.dp))
                        }
                    }
                    Text(row.detail, color = SharkColors.TextMuted, style = MaterialTheme.typography.bodySmall)
                }
            }
        }
    }
}

@Composable
private fun Panel(accent: Color, tag: String? = null, content: @Composable () -> Unit) {
    Box(
        Modifier.fillMaxWidth().then(if (tag != null) Modifier.testTag(tag) else Modifier)
            .clip(RoundedCornerShape(16.dp)).background(SharkColors.Panel)
            .border(1.dp, accent.copy(alpha = 0.45f), RoundedCornerShape(16.dp)).padding(16.dp)
    ) { content() }
}
