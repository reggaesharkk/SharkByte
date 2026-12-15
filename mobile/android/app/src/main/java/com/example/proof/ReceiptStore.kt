package com.example.proof

import com.example.ui.SavedReceipt
import org.json.JSONObject
import java.io.File

/** Keeps receipts on the device (app-private storage) so they survive restarts and can be exported later. */
class ReceiptStore(private val dir: File, private val maxReceipts: Int = 300) {

    fun loadAll(): List<SavedReceipt> {
        val files = dir.listFiles { f -> f.isFile && f.name.endsWith(".json") } ?: return emptyList()
        return files.mapNotNull { f ->
            try {
                val o = JSONObject(f.readText())
                SavedReceipt(
                    id = o.getString("id"),
                    timestampUtc = o.getString("timestamp_utc"),
                    workspace = o.getString("workspace"),
                    title = o.getString("title"),
                    recordSha256 = o.getString("record_sha256"),
                    receiptJson = o.getString("receipt"),
                    sourceText = if (o.isNull("source")) null else o.optString("source"),
                    attestationJson = if (o.isNull("attestation")) null else o.optString("attestation").ifEmpty { null }
                )
            } catch (_: Exception) {
                null
            }
        }.sortedByDescending { it.timestampUtc }
    }

    fun save(r: SavedReceipt) {
        dir.mkdirs()
        val o = JSONObject().apply {
            put("id", r.id)
            put("timestamp_utc", r.timestampUtc)
            put("workspace", r.workspace)
            put("title", r.title)
            put("record_sha256", r.recordSha256)
            put("receipt", r.receiptJson)
            put("source", r.sourceText ?: JSONObject.NULL)
            put("attestation", r.attestationJson ?: JSONObject.NULL)
        }
        val target = File(dir, fileFor(r.id))
        val tmp = File(dir, target.name + ".tmp")
        tmp.writeText(o.toString())
        if (!tmp.renameTo(target)) {
            target.delete()
            tmp.renameTo(target)
        }
        prune()
    }

    fun delete(id: String) {
        File(dir, fileFor(id)).delete()
    }

    fun clear() {
        dir.listFiles()?.forEach { it.delete() }
    }

    private fun prune() {
        val files = dir.listFiles { f -> f.name.endsWith(".json") } ?: return
        if (files.size <= maxReceipts) return
        files.sortedBy { it.lastModified() }.take(files.size - maxReceipts).forEach { it.delete() }
    }

    private fun fileFor(id: String) = id.replace(Regex("[^A-Za-z0-9._-]"), "_") + ".json"
}
