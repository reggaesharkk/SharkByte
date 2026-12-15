package com.example.engine

import org.json.JSONArray
import org.json.JSONObject
import java.security.MessageDigest

object HashUtil {
    fun sha256Hex(bytes: ByteArray): String {
        val digest = MessageDigest.getInstance("SHA-256").digest(bytes)
        return digest.joinToString("") { "%02x".format(it) }
    }

    fun sha256Hex(text: String): String = sha256Hex(text.toByteArray(Charsets.UTF_8))

    fun bytesToHex(bytes: ByteArray, maxBytes: Int = 256): String {
        val slice = if (bytes.size > maxBytes) bytes.copyOf(maxBytes) else bytes
        val hex = slice.joinToString(" ") { "%02x".format(it) }
        return if (bytes.size > maxBytes) "$hex … (${bytes.size} bytes total)" else hex
    }

    /**
     * Canonical deterministic JSON serialization with sorted keys and compact separators
     * so SHA-256 receipt integrity checks are reproducible.
     */
    fun canonicalJson(value: Any?): String {
        return when (value) {
            null, JSONObject.NULL -> "null"
            is JSONObject -> {
                val keys = value.keys().asSequence().toList().sorted()
                keys.joinToString(prefix = "{", postfix = "}", separator = ",") { key ->
                    "${JSONObject.quote(key)}:${canonicalJson(value.get(key))}"
                }
            }
            is JSONArray -> {
                (0 until value.length()).joinToString(prefix = "[", postfix = "]", separator = ",") { idx ->
                    canonicalJson(value.get(idx))
                }
            }
            is String -> JSONObject.quote(value)
            is Boolean -> value.toString()
            is Double -> {
                if (!value.isFinite()) throw IllegalArgumentException("Non-finite number in canonical JSON")
                if (value == 0.0) "0.0" else value.toString()
            }
            is Float -> {
                if (!value.isFinite()) throw IllegalArgumentException("Non-finite number in canonical JSON")
                value.toDouble().toString()
            }
            is Number -> value.toString()
            else -> JSONObject.quote(value.toString())
        }
    }

    fun sealReceipt(payload: JSONObject): JSONObject {
        val copy = JSONObject(payload.toString())
        copy.remove("record_sha256")
        val hash = sha256Hex(canonicalJson(copy))
        copy.put("record_sha256", hash)
        return copy
    }

    fun verifyReceiptJson(receiptJson: String): ReceiptVerificationResult {
        return try {
            val obj = JSONObject(receiptJson)
            val recorded = obj.optString("record_sha256", "")
            if (recorded.isBlank()) {
                return ReceiptVerificationResult(
                    isValid = false,
                    recordedHash = "",
                    computedHash = "",
                    message = "Missing record_sha256 field."
                )
            }
            val copy = JSONObject(obj.toString())
            copy.remove("record_sha256")
            val computed = sha256Hex(canonicalJson(copy))
            val matches = computed.equals(recorded, ignoreCase = true)
            ReceiptVerificationResult(
                isValid = matches,
                recordedHash = recorded,
                computedHash = computed,
                message = if (matches) {
                    "Canonical SHA-256 digest matches recorded hash (integrity verified; not cryptographic authorship)."
                } else {
                    "Digest mismatch — receipt content was modified after sealing."
                }
            )
        } catch (e: Exception) {
            ReceiptVerificationResult(
                isValid = false,
                recordedHash = "",
                computedHash = "",
                message = "Invalid JSON: ${e.message}"
            )
        }
    }
}

data class ReceiptVerificationResult(
    val isValid: Boolean,
    val recordedHash: String,
    val computedHash: String,
    val message: String
)
