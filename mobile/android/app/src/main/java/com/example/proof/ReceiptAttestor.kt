package com.example.proof

import android.os.Build
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import org.json.JSONArray
import org.json.JSONObject
import java.security.KeyPairGenerator
import java.security.KeyStore
import java.security.Signature
import java.security.spec.ECGenParameterSpec

/**
 * Signs a sealed receipt with a fresh key generated inside the phone's secure hardware (StrongBox when the
 * phone has it, otherwise the TEE), using Android Key Attestation.
 *
 * - The key's attestation challenge is the receipt's 32-byte record_sha256, so the attestation certificate
 *   itself names this receipt.
 * - The key signs the receipt's canonical bytes (SHA256withECDSA), the same bytes the verifiers hash.
 * - The certificate chain (leaf to root) lets anyone check, offline, that the key was generated in secure
 *   hardware for this app's package and signing certificate, and the device's verified-boot state.
 *
 * It does not authenticate the computation or its timings: it shows which app, on which kind of device,
 * signed the receipt. The key is deleted after signing; the certificate chain is all that is kept.
 */
object ReceiptAttestor {
    const val FORMAT = "sharkbyte.android_key_attestation.v1"

    /** Returns the attestation JSON, or null when this device cannot produce one (it is then simply absent). */
    fun attest(recordSha256: String, canonical: ByteArray): String? {
        if (recordSha256.length != 64) return null
        val challenge = ByteArray(32) { i -> recordSha256.substring(2 * i, 2 * i + 2).toInt(16).toByte() }
        val strongBoxFirst = Build.VERSION.SDK_INT >= 28
        for (strongBox in if (strongBoxFirst) listOf(true, false) else listOf(false)) {
            val alias = "sharkbyte-receipt-" + recordSha256.take(16) + if (strongBox) "-sb" else "-tee"
            val ks = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
            try {
                val spec = KeyGenParameterSpec.Builder(alias, KeyProperties.PURPOSE_SIGN)
                    .setAlgorithmParameterSpec(ECGenParameterSpec("secp256r1"))
                    .setDigests(KeyProperties.DIGEST_SHA256)
                    .setAttestationChallenge(challenge)
                    .apply { if (strongBox && Build.VERSION.SDK_INT >= 28) setIsStrongBoxBacked(true) }
                    .build()
                val kpg = KeyPairGenerator.getInstance(KeyProperties.KEY_ALGORITHM_EC, "AndroidKeyStore")
                kpg.initialize(spec)
                val pair = kpg.generateKeyPair()
                val chain = ks.getCertificateChain(alias) ?: return null
                if (chain.size < 2) return null
                val sig = Signature.getInstance("SHA256withECDSA").run {
                    initSign(pair.private); update(canonical); sign()
                }
                return JSONObject().apply {
                    put("format", FORMAT)
                    put("record_sha256", recordSha256)
                    put("signed_file", "receipt.canonical.json")
                    put("signature_algorithm", "SHA256withECDSA")
                    put("signature_der_base64", b64(sig))
                    put("strongbox_requested", strongBox)
                    put("certificate_chain_der_base64", JSONArray().apply { chain.forEach { put(b64(it.encoded)) } })
                }.toString(2)
            } catch (_: Exception) {
                // StrongBox unavailable or busy: fall back to the TEE; any other failure leaves the receipt unsigned.
            } finally {
                runCatching { ks.deleteEntry(alias) }
            }
        }
        return null
    }

    private fun b64(b: ByteArray) = Base64.encodeToString(b, Base64.NO_WRAP)
}
