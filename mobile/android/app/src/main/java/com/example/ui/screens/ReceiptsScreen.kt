package com.example.ui.screens

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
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
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.BugReport
import androidx.compose.material.icons.filled.DeleteOutline
import androidx.compose.material.icons.filled.Download
import androidx.compose.material.icons.filled.Inventory2
import androidx.compose.material.icons.filled.ContentCopy
import androidx.compose.material.icons.filled.GppBad
import androidx.compose.material.icons.filled.Info
import androidx.compose.material.icons.filled.VerifiedUser
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.TextButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedCard
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.example.R
import com.example.ui.SavedReceipt
import com.example.ui.StudioUiState
import com.example.ui.components.ProofExportButtons
import com.example.ui.components.ProofExportController
import com.example.ui.components.rememberProofExportController
import com.example.ui.theme.JetBrainsMonoFont
import com.example.ui.theme.SharkColors

@Composable
fun ReceiptsScreen(
    uiState: StudioUiState,
    onSelectReceipt: (SavedReceipt) -> Unit,
    onEditReceiptJson: (String) -> Unit,
    onVerifyReceipt: () -> Unit,
    onSimulateTamper: () -> Unit,
    modifier: Modifier = Modifier,
    onDeleteReceipt: (String) -> Unit = {}
) {
    val clipboard = LocalClipboardManager.current
    val proofExporter = rememberProofExportController()
    var showAll by remember { mutableStateOf(false) }
    val selectedReceipt = uiState.receipts.firstOrNull { it.id == uiState.selectedReceiptId }

    Box(modifier = modifier.fillMaxSize(), contentAlignment = Alignment.TopCenter) {
        LazyColumn(
            modifier = Modifier
                .fillMaxSize()
                .widthIn(max = 880.dp),
            contentPadding = PaddingValues(horizontal = 16.dp, vertical = 16.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp)
        ) {
            item {
                Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Text(
                        text = "Evidence · Receipts",
                        style = MaterialTheme.typography.headlineSmall,
                        color = SharkColors.TextPrimary
                    )
                    Text(
                        text = "Every run seals a canonical SHA-256 receipt, saved on this phone. Download them as a proof bundle anyone can check without this app.",
                        style = MaterialTheme.typography.bodyMedium,
                        color = SharkColors.TextMuted
                    )
                }
            }

            item(key = "proof_card") {
                ProofBundleCard(uiState.receipts, proofExporter)
            }

            // Saved receipts
            if (uiState.receipts.isNotEmpty()) {
                item {
                    Text(
                        text = "SAVED RECEIPTS (${uiState.receipts.size})",
                        style = MaterialTheme.typography.labelSmall,
                        color = SharkColors.TextMuted
                    )
                }
                val visible = if (showAll) uiState.receipts else uiState.receipts.take(RECEIPTS_PREVIEW)
                items(visible, key = { it.id }) { receipt ->
                    val selected = receipt.id == uiState.selectedReceiptId
                    Surface(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(12.dp))
                            .clickable { onSelectReceipt(receipt) }
                            .testTag("receipt_item_${receipt.id}"),
                        shape = RoundedCornerShape(12.dp),
                        color = if (selected) SharkColors.PanelElevated else SharkColors.Panel,
                        border = BorderStroke(
                            1.dp,
                            if (selected) SharkColors.Lime else SharkColors.Border
                        )
                    ) {
                        Row(
                            modifier = Modifier.padding(horizontal = 14.dp, vertical = 12.dp),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Column(verticalArrangement = Arrangement.spacedBy(2.dp), modifier = Modifier.weight(1f)) {
                                Text(
                                    text = receipt.workspace.uppercase(),
                                    style = MaterialTheme.typography.labelSmall,
                                    color = if (receipt.workspace == "Lucid ODE") SharkColors.LucidCyan else SharkColors.Lime,
                                    maxLines = 1
                                )
                                Text(
                                    text = receipt.title,
                                    style = MaterialTheme.typography.titleMedium,
                                    color = SharkColors.TextPrimary,
                                    maxLines = 1,
                                    overflow = TextOverflow.Ellipsis
                                )
                                Row(verticalAlignment = Alignment.CenterVertically) {
                                    Text(
                                        text = "sha256 ${receipt.recordSha256.take(16)}…",
                                        maxLines = 1,
                                        fontFamily = JetBrainsMonoFont,
                                        style = MaterialTheme.typography.labelSmall,
                                        color = SharkColors.TextMuted
                                    )
                                    receipt.attestationJson?.let { att ->
                                        // Signed by a fresh key in the phone's secure hardware (Android Key Attestation).
                                        val where = if (att.contains("\"strongbox_requested\": true")) "StrongBox" else "TEE"
                                        Spacer(Modifier.width(6.dp))
                                        Icon(Icons.Filled.VerifiedUser, contentDescription = null,
                                            tint = SharkColors.Lime, modifier = Modifier.size(12.dp))
                                        Text(
                                            text = " $where-signed",
                                            maxLines = 1,
                                            style = MaterialTheme.typography.labelSmall,
                                            color = SharkColors.Lime
                                        )
                                    }
                                }
                            }
                            Column(horizontalAlignment = Alignment.End) {
                                Text(
                                    text = receipt.timestampUtc.substringAfter("T").removeSuffix("Z"),
                                    fontFamily = JetBrainsMonoFont,
                                    style = MaterialTheme.typography.labelSmall,
                                    color = SharkColors.TextMuted
                                )
                                Text(
                                    text = receipt.timestampUtc.substringBefore("T"),
                                    fontFamily = JetBrainsMonoFont,
                                    style = MaterialTheme.typography.labelSmall,
                                    color = SharkColors.TextMuted.copy(alpha = 0.7f)
                                )
                            }
                            IconButton(
                                onClick = { proofExporter.download(listOf(receipt)) },
                                enabled = !proofExporter.busy,
                                modifier = Modifier.testTag("receipt_download_${receipt.id}")
                            ) {
                                Icon(Icons.Filled.Download, contentDescription = "Download proof for ${receipt.title}", tint = SharkColors.Lime)
                            }
                        }
                    }
                }
                if (uiState.receipts.size > RECEIPTS_PREVIEW) {
                    item(key = "show_all") {
                        TextButton(onClick = { showAll = !showAll }, modifier = Modifier.fillMaxWidth()) {
                            Text(
                                if (showAll) "Show fewer" else "Show all ${uiState.receipts.size} receipts",
                                color = SharkColors.QuantumBlue
                            )
                        }
                    }
                }
            }

            // Canonical SHA-256 Verifier Card
            item {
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
                            Text(
                                text = "Canonical Receipt Inspector",
                                style = MaterialTheme.typography.titleMedium,
                                color = SharkColors.TextPrimary,
                                modifier = Modifier.weight(1f).padding(end = 8.dp)
                            )
                            OutlinedButton(
                                onClick = { clipboard.setText(AnnotatedString(uiState.editableReceiptJson)) },
                                modifier = Modifier.testTag("copy_verifier_json_button"),
                                contentPadding = PaddingValues(horizontal = 12.dp, vertical = 6.dp)
                            ) {
                                Icon(
                                    imageVector = Icons.Filled.ContentCopy,
                                    contentDescription = "Copy JSON",
                                    modifier = Modifier.size(15.dp)
                                )
                                Spacer(modifier = Modifier.width(6.dp))
                                Text(
                                    text = stringResource(R.string.copy_receipt),
                                    style = MaterialTheme.typography.labelSmall,
                                    maxLines = 1,
                                    softWrap = false
                                )
                            }
                        }

                        Box(
                            modifier = Modifier
                                .fillMaxWidth()
                                .heightIn(min = 160.dp, max = 260.dp)
                                .clip(RoundedCornerShape(10.dp))
                                .background(SharkColors.CodeWell)
                                .padding(12.dp)
                        ) {
                            BasicTextField(
                                value = uiState.editableReceiptJson,
                                onValueChange = onEditReceiptJson,
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .testTag("receipt_json_editor"),
                                textStyle = TextStyle(
                                    fontFamily = JetBrainsMonoFont,
                                    fontSize = 11.5.sp,
                                    lineHeight = 16.sp,
                                    color = SharkColors.TextPrimary
                                ),
                                cursorBrush = SolidColor(SharkColors.Lime)
                            )
                        }

                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.spacedBy(10.dp)
                        ) {
                            Button(
                                onClick = onVerifyReceipt,
                                modifier = Modifier
                                    .weight(1f)
                                    .height(48.dp)
                                    .testTag("verify_receipt_button"),
                                shape = RoundedCornerShape(10.dp),
                                colors = ButtonDefaults.buttonColors(
                                    containerColor = SharkColors.Lime,
                                    contentColor = SharkColors.OnLime
                                )
                            ) {
                                Icon(
                                    imageVector = Icons.Filled.VerifiedUser,
                                    contentDescription = null,
                                    modifier = Modifier.size(18.dp)
                                )
                                Spacer(modifier = Modifier.width(6.dp))
                                Text(text = stringResource(R.string.verify_receipt), fontWeight = FontWeight.Bold)
                            }
                            OutlinedButton(
                                onClick = onSimulateTamper,
                                modifier = Modifier
                                    .height(48.dp)
                                    .testTag("simulate_tamper_button"),
                                shape = RoundedCornerShape(10.dp),
                                border = BorderStroke(1.dp, SharkColors.ErrorCoral)
                            ) {
                                Icon(
                                    imageVector = Icons.Filled.BugReport,
                                    contentDescription = "Simulate tamper",
                                    tint = SharkColors.ErrorCoral,
                                    modifier = Modifier.size(18.dp)
                                )
                                Spacer(modifier = Modifier.width(6.dp))
                                Text(text = "Tamper", color = SharkColors.ErrorCoral)
                            }
                        }

                        if (selectedReceipt != null) {
                            ProofExportButtons(
                                proofExporter,
                                listOf(selectedReceipt),
                                label = "Download this receipt",
                                testTagPrefix = "selected_proof"
                            )
                            TextButton(
                                onClick = { onDeleteReceipt(selectedReceipt.id) },
                                modifier = Modifier.testTag("delete_receipt_button")
                            ) {
                                Icon(Icons.Filled.DeleteOutline, contentDescription = null, tint = SharkColors.TextMuted, modifier = Modifier.size(16.dp))
                                Spacer(Modifier.width(6.dp))
                                Text("Delete from this phone", color = SharkColors.TextMuted, style = MaterialTheme.typography.labelMedium)
                            }
                        }

                        uiState.verificationResult?.let { vr ->
                            val bg = if (vr.isValid) SharkColors.Lime.copy(alpha = 0.12f) else SharkColors.ErrorSurface
                            val accent = if (vr.isValid) SharkColors.Lime else SharkColors.ErrorCoral
                            OutlinedCard(
                                modifier = Modifier.fillMaxWidth().testTag("verification_banner"),
                                shape = RoundedCornerShape(10.dp),
                                colors = CardDefaults.cardColors(containerColor = bg),
                                border = BorderStroke(1.dp, accent)
                            ) {
                                Row(
                                    modifier = Modifier.padding(12.dp),
                                    horizontalArrangement = Arrangement.spacedBy(10.dp),
                                    verticalAlignment = Alignment.Top
                                ) {
                                    Icon(
                                        imageVector = if (vr.isValid) Icons.Filled.VerifiedUser else Icons.Filled.GppBad,
                                        contentDescription = if (vr.isValid) "Valid digest" else "Invalid digest",
                                        tint = accent
                                    )
                                    Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                                        Text(
                                            text = if (vr.isValid) "INTEGRITY CHECK: PASS" else "INTEGRITY CHECK: FAIL",
                                            style = MaterialTheme.typography.labelLarge,
                                            color = accent
                                        )
                                        Text(
                                            text = vr.message,
                                            style = MaterialTheme.typography.bodyMedium,
                                            color = SharkColors.TextPrimary
                                        )
                                        if (vr.computedHash.isNotEmpty()) {
                                            Text(
                                                text = "Computed: ${vr.computedHash.take(24)}…",
                                                fontFamily = JetBrainsMonoFont,
                                                style = MaterialTheme.typography.labelSmall,
                                                color = SharkColors.TextMuted
                                            )
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }

            // Explicit Claim Boundaries (Core SharkByte Principle)
            item {
                Card(
                    modifier = Modifier.fillMaxWidth(),
                    shape = RoundedCornerShape(14.dp),
                    colors = CardDefaults.cardColors(containerColor = SharkColors.Panel),
                    border = BorderStroke(1.dp, SharkColors.Border)
                ) {
                    Column(
                        modifier = Modifier.padding(16.dp),
                        verticalArrangement = Arrangement.spacedBy(10.dp)
                    ) {
                        Row(
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(8.dp)
                        ) {
                            Icon(
                                imageVector = Icons.Filled.Info,
                                contentDescription = null,
                                tint = SharkColors.QuantumBlue,
                                modifier = Modifier.size(18.dp)
                            )
                            Text(
                                text = stringResource(R.string.claim_boundaries_title),
                                style = MaterialTheme.typography.titleMedium,
                                color = SharkColors.TextPrimary
                            )
                        }
                        BoundaryRow("Not quantum hardware", "Dense (1–6q) and Frontier30 sparse (≤40q) runs execute on the device CPU. A wide sparse register does not imply dense 2^n statevector simulation.")
                        BoundaryRow("Bounded SharkVM", "Classical .sb programs run in a deterministic i64 bytecode VM with explicit instruction, stack, call-depth, and array-heap bounds.")
                        BoundaryRow("Lucid Dynamics scope", "Integrates the dimensionless 4D Appendix B ODE over finite horizons. Numerical crossing periods are not physiological or cosmological claims.")
                        BoundaryRow("Integrity ≠ authorship", "SHA-256 receipts verify canonical byte integrity against tampering, not cryptographic identity or trusted hardware attestation.")
                    }
                }
            }

            item { Spacer(modifier = Modifier.height(12.dp)) }
        }
    }
}

private const val RECEIPTS_PREVIEW = 8

@Composable
private fun ProofBundleCard(receipts: List<SavedReceipt>, controller: ProofExportController) {
    Card(
        modifier = Modifier.fillMaxWidth().testTag("proof_bundle_card"),
        shape = RoundedCornerShape(18.dp),
        colors = CardDefaults.cardColors(containerColor = SharkColors.Panel),
        border = BorderStroke(1.dp, SharkColors.Lime.copy(alpha = 0.45f))
    ) {
        Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                Box(
                    modifier = Modifier.size(36.dp).clip(RoundedCornerShape(10.dp)).background(SharkColors.Lime.copy(alpha = 0.14f)),
                    contentAlignment = Alignment.Center
                ) {
                    Icon(Icons.Filled.Inventory2, contentDescription = null, tint = SharkColors.Lime, modifier = Modifier.size(20.dp))
                }
                Column(Modifier.weight(1f)) {
                    Text("Proof bundle", style = MaterialTheme.typography.titleMedium, color = SharkColors.TextPrimary)
                    Text("Don't take our word for it", style = MaterialTheme.typography.labelSmall, color = SharkColors.Lime)
                }
            }
            ProofLine("report.html", "Open in any browser, offline. Re-hashes every seal and re-simulates small circuits; verify.py replays larger ones within its limits.")
            ProofLine("verify.py", "Independent Python checker, standard library only. Re-simulates from source.")
            ProofLine("MANIFEST.sha256", "Every file's hash. Works with sha256sum -c.")
            ProofExportButtons(
                controller,
                receipts,
                label = if (receipts.size == 1) "Download 1 receipt" else "Download all ${receipts.size}",
                testTagPrefix = "all_proof"
            )
            Text(
                "Saved to Downloads/SharkByte. Receipts stay on this phone until you delete them.",
                style = MaterialTheme.typography.bodySmall,
                color = SharkColors.TextMuted
            )
        }
    }
}

@Composable
private fun ProofLine(file: String, detail: String) {
    Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        Text(
            file,
            fontFamily = JetBrainsMonoFont,
            style = MaterialTheme.typography.labelMedium,
            color = SharkColors.QuantumBlue,
            modifier = Modifier.width(118.dp)
        )
        Text(detail, style = MaterialTheme.typography.bodySmall, color = SharkColors.TextMuted, modifier = Modifier.weight(1f))
    }
}

@Composable
private fun BoundaryRow(title: String, detail: String) {
    Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
        Text(
            text = title,
            style = MaterialTheme.typography.labelLarge,
            color = SharkColors.Lime
        )
        Text(
            text = detail,
            style = MaterialTheme.typography.bodyMedium,
            color = SharkColors.TextMuted
        )
    }
}
