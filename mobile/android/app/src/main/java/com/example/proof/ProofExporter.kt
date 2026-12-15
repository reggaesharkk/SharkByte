package com.example.proof

import android.content.ContentValues
import android.content.Context
import android.content.Intent
import android.os.Build
import android.os.Environment
import android.provider.MediaStore
import androidx.core.content.FileProvider
import com.example.BuildConfig
import com.example.ui.SavedReceipt
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.TimeZone

/** Builds proof bundles on a background thread and saves them to Downloads or hands them to the share sheet. */
class ProofExporter(private val context: Context) {

    data class Built(val name: String, val bytes: ByteArray)

    suspend fun build(receipts: List<SavedReceipt>): Built = withContext(Dispatchers.Default) {
        val env = environment()
        val assets = context.assets
        val report = assets.open("proof/report.html").use { it.readBytes().toString(Charsets.UTF_8) }
        val verify = assets.open("proof/verify.py").use { it.readBytes().toString(Charsets.UTF_8) }
        Built(ProofBundle.fileName(receipts, env.generatedUtc), ProofBundle.build(receipts, env, report, verify))
    }

    /** Saves into the public Downloads/SharkByte folder. Returns a human-readable location. */
    suspend fun saveToDownloads(bundle: Built): String = withContext(Dispatchers.IO) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            val resolver = context.contentResolver
            val values = ContentValues().apply {
                put(MediaStore.Downloads.DISPLAY_NAME, bundle.name)
                put(MediaStore.Downloads.MIME_TYPE, "application/zip")
                put(MediaStore.Downloads.RELATIVE_PATH, Environment.DIRECTORY_DOWNLOADS + "/SharkByte")
                put(MediaStore.Downloads.IS_PENDING, 1)
            }
            val uri = resolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values)
                ?: throw IllegalStateException("Could not create the file in Downloads")
            resolver.openOutputStream(uri)?.use { it.write(bundle.bytes) }
                ?: throw IllegalStateException("Could not write to Downloads")
            values.clear()
            values.put(MediaStore.Downloads.IS_PENDING, 0)
            resolver.update(uri, values, null, null)
            "Downloads/SharkByte/${bundle.name}"
        } else {
            // Android 9 and older: app-specific Downloads folder (no storage permission needed).
            val dir = File(context.getExternalFilesDir(Environment.DIRECTORY_DOWNLOADS), "SharkByte").apply { mkdirs() }
            File(dir, bundle.name).writeBytes(bundle.bytes)
            "${dir.absolutePath}/${bundle.name}"
        }
    }

    /** Opens the system share sheet (Drive, Gmail, Nearby Share, Files…). */
    suspend fun share(bundle: Built) {
        val file = withContext(Dispatchers.IO) {
            val dir = File(context.cacheDir, "exports").apply { mkdirs() }
            dir.listFiles()?.forEach { it.delete() }
            File(dir, bundle.name).apply { writeBytes(bundle.bytes) }
        }
        val uri = FileProvider.getUriForFile(context, "${context.packageName}.proof", file)
        val send = Intent(Intent.ACTION_SEND).apply {
            type = "application/zip"
            putExtra(Intent.EXTRA_STREAM, uri)
            putExtra(Intent.EXTRA_SUBJECT, "SharkByte proof bundle")
            putExtra(
                Intent.EXTRA_TEXT,
                "SharkByte Studio receipts. Open report.html to re-check every result in your browser, or run python3 verify.py."
            )
            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        }
        context.startActivity(Intent.createChooser(send, "Share proof bundle").addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
    }

    private fun environment(): BundleEnv {
        val sdf = SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss'Z'", Locale.US).apply { timeZone = TimeZone.getTimeZone("UTC") }
        val maker = Build.MANUFACTURER.orEmpty().replaceFirstChar { it.uppercase() }
        val model = Build.MODEL.orEmpty()
        return BundleEnv(
            appVersion = BuildConfig.VERSION_NAME,
            device = if (model.startsWith(maker, ignoreCase = true)) model else "$maker $model".trim(),
            android = Build.VERSION.RELEASE.orEmpty(),
            cores = Runtime.getRuntime().availableProcessors(),
            generatedUtc = sdf.format(Date())
        )
    }
}
