package com.example.ui.components

import android.widget.Toast
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Download
import androidx.compose.material.icons.filled.Share
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.example.proof.ProofExporter
import com.example.ui.SavedReceipt
import com.example.ui.theme.SharkColors
import kotlinx.coroutines.launch

/** Export state shared by every "Download proof" button: one export at a time, results as a toast. */
class ProofExportController internal constructor(
    private val exporter: ProofExporter,
    private val launch: (suspend () -> Unit) -> Unit,
    private val toast: (String) -> Unit
) {
    var busy by mutableStateOf(false)
        private set

    fun download(receipts: List<SavedReceipt>) = run(receipts) {
        val where = exporter.saveToDownloads(exporter.build(receipts))
        toast("Saved to $where\nOpen report.html inside to verify.")
    }

    fun share(receipts: List<SavedReceipt>) = run(receipts) {
        exporter.share(exporter.build(receipts))
    }

    private fun run(receipts: List<SavedReceipt>, block: suspend () -> Unit) {
        if (busy || receipts.isEmpty()) return
        busy = true
        launch {
            try {
                block()
            } catch (e: Throwable) {
                toast("Export failed: ${e.message ?: e::class.simpleName}")
            } finally {
                busy = false
            }
        }
    }
}

@Composable
fun rememberProofExportController(): ProofExportController {
    val context = LocalContext.current.applicationContext
    val activityContext = LocalContext.current
    val scope = rememberCoroutineScope()
    return remember(context) {
        ProofExportController(
            exporter = ProofExporter(activityContext),
            launch = { block -> scope.launch { block() } },
            toast = { msg -> Toast.makeText(context, msg, Toast.LENGTH_LONG).show() }
        )
    }
}

/** "Download proof" + share buttons. [label] names what is exported. */
@Composable
fun ProofExportButtons(
    controller: ProofExportController,
    receipts: List<SavedReceipt>,
    modifier: Modifier = Modifier,
    label: String = "Download proof",
    testTagPrefix: String = "proof"
) {
    val enabled = receipts.isNotEmpty() && !controller.busy
    Row(
        modifier = modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.spacedBy(10.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        Button(
            onClick = { controller.download(receipts) },
            enabled = enabled,
            modifier = Modifier.weight(1f).height(48.dp).testTag("${testTagPrefix}_download"),
            shape = RoundedCornerShape(12.dp),
            contentPadding = PaddingValues(horizontal = 14.dp),
            colors = ButtonDefaults.buttonColors(containerColor = SharkColors.Lime, contentColor = SharkColors.OnLime)
        ) {
            if (controller.busy) {
                CircularProgressIndicator(modifier = Modifier.size(16.dp), strokeWidth = 2.dp, color = SharkColors.OnLime)
            } else {
                Icon(Icons.Filled.Download, contentDescription = null, modifier = Modifier.size(18.dp))
            }
            Spacer(Modifier.width(8.dp))
            Text(label, fontWeight = FontWeight.Bold, maxLines = 1, overflow = TextOverflow.Ellipsis)
        }
        OutlinedButton(
            onClick = { controller.share(receipts) },
            enabled = enabled,
            modifier = Modifier.height(48.dp).testTag("${testTagPrefix}_share"),
            shape = RoundedCornerShape(12.dp),
            contentPadding = PaddingValues(horizontal = 14.dp),
            border = BorderStroke(1.dp, SharkColors.Border)
        ) {
            Icon(Icons.Filled.Share, contentDescription = "Share proof bundle", tint = SharkColors.TextPrimary, modifier = Modifier.size(18.dp))
            Spacer(Modifier.width(6.dp))
            Text("Share", color = SharkColors.TextPrimary, maxLines = 1)
        }
    }
}
